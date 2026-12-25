import Compression
import CryptoKit
import Foundation

/// Gói nghe tải thêm cho các tiếng nước ngoài. Tự tải khi chọn tiếng và có Wi-Fi, không cần bấm gì.
@MainActor
final class Packs: ObservableObject {
    static let shared = Packs()
    /// Gói đang tải và phần đã xong, từ 0 đến 1.
    @Published private(set) var progress: [String: Double] = [:]

    private struct Catalog: Decodable {
        struct Component: Decodable { let files: [File] }
        struct File: Decodable { let url: URL, size: Int, sha256: String }
        let components: [String: Component]
    }
    struct Broken: Error {}

    /// Dùng chung danh mục với app máy tính.
    private lazy var catalog = Bundle.main.url(forResource: "languages", withExtension: "json")
        .flatMap { try? JSONDecoder().decode(Catalog.self, from: Data(contentsOf: $0)) }
    private lazy var session: URLSession = {
        let settings = URLSessionConfiguration.default
        settings.allowsExpensiveNetworkAccess = false  // gói nặng 120–240 MB, không tốn dữ liệu di động của người dùng
        settings.allowsConstrainedNetworkAccess = false
        settings.waitsForConnectivity = true
        return URLSession(configuration: settings)
    }()

    nonisolated static func name(for lang: Lang) -> String? {
        ["en": "sensevoice", "zh": "sensevoice", "ja": "sensevoice", "ko": "sensevoice", "th": "thai"][lang.code]
    }

    nonisolated static var root: URL { .applicationSupportDirectory.appending(path: "packs") }

    nonisolated static func installed(_ name: String) -> URL? {
        let folder = root.appending(path: name)
        return FileManager.default.fileExists(atPath: folder.path) ? folder : nil
    }

    func size(_ name: String) -> Int { catalog?.components[name]?.files.reduce(0) { $0 + $1.size } ?? 0 }

    func fetch(for lang: Lang) {
        guard let name = Self.name(for: lang), Self.installed(name) == nil, progress[name] == nil, let files = catalog?.components[name]?.files else { return }
        progress[name] = 0
        Task {
            // Lỗi thì thôi: vẫn nghe được qua mạng, lần mở app sau thử lại.
            try? await install(name, files)
            progress[name] = nil
        }
    }

    private func install(_ name: String, _ files: [Catalog.File]) async throws {
        let manager = FileManager.default
        let partial = Self.root.appending(path: "partial-" + name)
        try? manager.removeItem(at: partial)
        try manager.createDirectory(at: partial, withIntermediateDirectories: true)
        defer { try? manager.removeItem(at: partial) }
        let total = Double(files.reduce(0) { $0 + $1.size })
        var done = 0.0
        for file in files {
            let target = partial.appending(path: file.url.lastPathComponent)
            try await download(file.url, to: target) { [done] part in
                self.progress[name] = (done + part * Double(file.size)) / total
            }
            try await Task.detached { try Self.check(target, file.sha256) }.value
            done += Double(file.size)
        }
        // Thư mục chỉ mang tên thật khi đã đủ và đúng.
        var folder = Self.root.appending(path: name)
        try manager.moveItem(at: partial, to: folder)
        var values = URLResourceValues()
        values.isExcludedFromBackup = true
        try? folder.setResourceValues(values)
    }

    private func download(_ url: URL, to target: URL, onProgress: @escaping @MainActor (Double) -> Void) async throws {
        var watcher: NSKeyValueObservation?
        defer { watcher?.invalidate() }
        try await withCheckedThrowingContinuation { (reply: CheckedContinuation<Void, Error>) in
            let task = session.downloadTask(with: url) { file, response, error in
                do {
                    guard let file, (response as? HTTPURLResponse)?.statusCode == 200 else { throw error ?? Broken() }
                    try FileManager.default.moveItem(at: file, to: target)
                    reply.resume()
                } catch {
                    reply.resume(throwing: error)
                }
            }
            watcher = task.progress.observe(\.fractionCompleted) { progress, _ in
                let part = progress.fractionCompleted
                Task { @MainActor in onProgress(part) }
            }
            task.resume()
        }
    }

    nonisolated static func check(_ file: URL, _ sum: String) throws {
        let data = try Data(contentsOf: file, options: .alwaysMapped)
        guard SHA256.hash(data: data).map({ String(format: "%02x", $0) }).joined() == sum else { throw Broken() }
        if file.lastPathComponent.hasSuffix(".tar.xz") { try unpack(file) }
    }

    /// Giải nén .tar.xz ngay tại chỗ. Chỉ nhận file nằm thẳng trong gói.
    nonisolated static func unpack(_ archive: URL) throws {
        let folder = archive.deletingLastPathComponent(), tar = folder.appending(path: "unpacked.tar")
        defer { [archive, tar].forEach { try? FileManager.default.removeItem(at: $0) } }
        FileManager.default.createFile(atPath: tar.path, contents: nil)
        let input = try FileHandle(forReadingFrom: archive), output = try FileHandle(forWritingTo: tar)
        let filter = try OutputFilter(.decompress, using: .lzma) { if let data = $0 { try output.write(contentsOf: data) } }
        while let block = try input.read(upToCount: 1 << 20), !block.isEmpty { try filter.write(block) }
        try filter.finalize()
        try output.close()

        let data = try Data(contentsOf: tar, options: .alwaysMapped)
        func text(_ range: Range<Int>) -> String { String(decoding: data[range].prefix { $0 != 0 }, as: UTF8.self).trimmingCharacters(in: .whitespaces) }
        var start = 0
        while start + 512 <= data.count, data[start] != 0 {
            let name = text(start..<start + 100), body = start + 512
            guard let size = Int(text(start + 124..<start + 136), radix: 8), body + size <= data.count else { throw Broken() }
            if data[start + 156] == UInt8(ascii: "0") || data[start + 156] == 0 {
                guard !name.contains("/"), !name.hasPrefix(".") else { throw Broken() }
                try data[body..<body + size].write(to: folder.appending(path: name))
            }
            start = body + (size + 511) / 512 * 512
        }
    }
}
