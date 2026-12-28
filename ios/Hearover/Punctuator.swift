import Accelerate
import Foundation

/// Thêm dấu câu và chữ hoa cho chữ tiếng Việt mà bộ nghe viết ra trơn tuột.
/// Cùng model và cùng cách tính với `core/punctuate.py`.
struct Punctuator {
    private struct Header: Decodable {
        let words: [String]
        let weights: [String: Entry]
    }

    /// Trong file là một mảng: [kích thước, vị trí, đã nén int8].
    private struct Entry: Decodable {
        let shape: [Int], offset: Int, quantised: Bool
        init(from decoder: Decoder) throws {
            var list = try decoder.unkeyedContainer()
            shape = try list.decode([Int].self)
            offset = try list.decode(Int.self)
            quantised = try list.decode(Bool.self)
        }
    }

    private static let marks = ["", ",", ".", "?"]
    // "hòa" và "hoà" là một: đưa dấu về cùng một chỗ trước khi tra từ.
    private static let tones: [String: String] = {
        var tones: [String: String] = [:]
        for (plain, first, last) in [("oa", "òóỏõọ", "àáảãạ"), ("oe", "òóỏõọ", "èéẻẽẹ"), ("uy", "ùúủũụ", "ỳýỷỹỵ")] {
            for (toned, marked) in zip(first, last) {
                tones["\(plain.first!)\(marked)"] = "\(toned)\(plain.last!)"
            }
        }
        return tones
    }()

    private let words: [String: Int]
    private let weights: [String: [Float]]

    init?(_ file: URL) {
        guard let data = try? Data(contentsOf: file), let end = data.firstIndex(of: 10),
              let header = try? JSONDecoder().decode(Header.self, from: data[..<end]) else { return nil }
        words = Dictionary(uniqueKeysWithValues: header.words.enumerated().map { ($1, $0 + 1) })
        let body = data[(end + 1)...]
        func floats(_ offset: Int, _ count: Int) -> [Float] {
            [Float](unsafeUninitializedCapacity: count) { buffer, filled in
                let start = body.startIndex + offset
                body.copyBytes(to: UnsafeMutableRawBufferPointer(buffer), from: start..<start + 4 * count)
                filled = count
            }
        }
        weights = header.weights.mapValues { entry in
            let size = entry.shape.reduce(1, *)
            guard entry.quantised else { return floats(entry.offset, size) }
            // Mỗi hàng một hệ số, rồi tới các số int8.
            let rows = entry.shape[0], width = size / rows
            let scale = floats(entry.offset, rows), start = body.startIndex + entry.offset + 4 * rows
            return body[start..<start + size].enumerated().map { Float(Int8(bitPattern: $1)) * scale[$0 / width] }
        }
    }

    private func id(_ word: String) -> Int {
        let ending = String(word.suffix(2))
        let word = word.dropLast(2) + (Self.tones[ending] ?? ending)
        if let known = words[String(word)] { return known }
        var code: UInt32 = 2_166_136_261
        for byte in word.utf8 { code = (code ^ UInt32(byte)) &* 16_777_619 }
        return 16_001 + Int(code % 512)
    }

    private func linear(_ name: String, _ x: [Float], rows: Int) -> [Float] {
        let weight = weights[name + ".weight"]!, bias = weights[name + ".bias"]!
        let inputs = x.count / rows, outputs = bias.count
        var turned = [Float](repeating: 0, count: weight.count), y = [Float](repeating: 0, count: rows * outputs)
        vDSP_mtrans(weight, 1, &turned, 1, vDSP_Length(inputs), vDSP_Length(outputs))
        vDSP_mmul(x, 1, turned, 1, &y, 1, vDSP_Length(rows), vDSP_Length(outputs), vDSP_Length(inputs))
        for i in y.indices { y[i] += bias[i % outputs] }
        return y
    }

    private func norm(_ name: String, _ x: [Float], rows: Int) -> [Float] {
        let weight = weights[name + ".weight"]!, bias = weights[name + ".bias"]!, width = weight.count
        var y = x
        for row in 0..<rows {
            let range = row * width..<(row + 1) * width
            let mean = vDSP.mean(x[range])
            let spread = sqrt(vDSP.meanSquare(vDSP.add(-mean, x[range])) + 1e-5)
            for i in range { y[i] = (x[i] - mean) / spread * weight[i - range.lowerBound] + bias[i - range.lowerBound] }
        }
        return y
    }

    private func scores(_ words: [String]) -> [Float] {
        let rows = words.count, table = weights["e.weight"]!, width = table.count / 16_513
        var h = linear("i", words.flatMap { word in
            let start = id(word) * width
            return table[start..<start + width]
        }, rows: rows)
        let size = h.count / rows
        for (block, step) in [1, 2, 4, 1, 2, 4].enumerated() {
            let x = norm("b.\(block).n", h, rows: rows)
            let kernel = weights["b.\(block).d.weight"]!, bias = weights["b.\(block).d.bias"]!
            var mixed = [Float](repeating: 0, count: h.count)
            for row in 0..<rows {
                for i in 0..<size { mixed[row * size + i] = bias[i] }
                for k in 0..<5 {
                    let from = row + (k - 2) * step
                    guard (0..<rows).contains(from) else { continue }
                    for i in 0..<size { mixed[row * size + i] += x[from * size + i] * kernel[i * 5 + k] }
                }
            }
            let both = linear("b.\(block).a", mixed, rows: rows)
            for row in 0..<rows {
                for i in 0..<size {
                    let at = row * 2 * size + i
                    mixed[row * size + i] = both[at] / (1 + exp(-both[at + size]))
                }
            }
            h = vDSP.add(h, linear("b.\(block).b", mixed, rows: rows))
        }
        return linear("o", norm("n", h, rows: rows), rows: rows)
    }

    func callAsFunction(_ text: String) -> String {
        let words = text.lowercased().split(separator: " ").map(String.init)
        guard !words.isEmpty else { return "" }
        let scores = scores(words)
        var written: [String] = []
        for (i, word) in words.enumerated() {
            let row = scores[i * 7..<i * 7 + 7]
            let mark = row.prefix(4).enumerated().max { $0.element < $1.element }!.offset
            let letters = row.suffix(3).enumerated().max { $0.element < $1.element }!.offset
            let begins = written.last.map { $0.hasSuffix(".") || $0.hasSuffix("?") } ?? true
            let cased = letters == 2 ? word.uppercased()
                : letters == 1 || begins ? word.prefix(1).uppercased() + word.dropFirst() : word
            written.append(cased + Self.marks[mark])
        }
        return written.joined(separator: " ")
    }
}
