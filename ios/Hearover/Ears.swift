import Foundation
import SherpaOnnx

/// Nghe ngay trên máy, không cần mạng. Tiếng Việt có sẵn trong app, vài tiếng khác tải thêm qua `Packs`.
actor Ears {
    struct Heard: Sendable { var text = "", confidence = 0.0 }

    static let shared = Ears()
    static let rate = 16_000.0
    /// Bộ nghe tiếng Việt tự tin trên mức này thì đúng là tiếng Việt. Đo với Anh, Nhật, Hàn, Trung, Thái: tiếng Việt
    /// cả câu đạt 0,76–0,96, tiếng khác bị ép nghe thành tiếng Việt thường dưới 0,75.
    static let sureVietnamese = 0.74

    private var models: [String: SherpaOnnxOfflineRecognizer] = [:]

    /// Nạp sẵn để câu đầu không phải đợi, và bỏ model của tiếng không dùng nữa.
    func prepare(_ langs: [Lang]) {
        let wanted = Set(langs.compactMap { Self.folder(for: $0)?.path })
        models = models.filter { wanted.contains($0.key) }
        langs.forEach { _ = model(for: $0) }
    }

    func release() { models.removeAll() }

    func hear(_ samples: [Float], as lang: Lang) -> Heard {
        guard samples.count > Int(Self.rate / 5), let model = model(for: lang) else { return Heard() }
        // Người nói xa micro thì tiếng rất nhỏ, kéo lên cho đều.
        let peak = samples.reduce(0) { max($0, abs($1)) }
        guard peak > 0.001 else { return Heard() }
        let result = model.decode(samples: samples.map { $0 / peak * 0.6 })
        let text = result.text.trimmingCharacters(in: .whitespaces)
        guard text.filter(\.isLetter).count > 1 else { return Heard() }  // tiếng ồn hay bị nghe thành một chữ lẻ
        guard lang == .vi else {
            // Bộ nghe tiếng Thái viết "ำ" thành hai ký tự rời.
            let joined = text.replacingOccurrences(of: "\u{0e4d}([\u{0e48}-\u{0e4b}]?)\u{0e32}", with: "$1\u{0e33}", options: .regularExpression)
            return Heard(text: joined, confidence: 1)
        }
        let raw = result.result.pointee
        let chances = raw.ys_log_probs.map { p in (0..<Int(raw.count)).map { exp(Double(p[$0])) } } ?? []
        return Heard(text: Self.written(text), confidence: chances.isEmpty ? 0 : chances.reduce(0, +) / Double(chances.count))
    }

    static func canHear(_ lang: Lang) -> Bool { folder(for: lang) != nil }

    /// nil nếu gói chưa có trên máy.
    private static func folder(for lang: Lang) -> URL? {
        if lang == .vi { return Bundle.main.url(forResource: "vi", withExtension: nil) ?? debugFolder }
        return Packs.name(for: lang).flatMap(Packs.installed)
    }

    nonisolated(unsafe) static var debugFolder: URL?

    private func model(for lang: Lang) -> SherpaOnnxOfflineRecognizer? {
        guard let folder = Self.folder(for: lang) else { return nil }
        if let model = models[folder.path] { return model }
        func file(_ name: String) -> String { folder.appending(path: name).path }
        let model = FileManager.default.fileExists(atPath: file("model.int8.onnx"))
            ? sherpaOnnxOfflineModelConfig(tokens: file("tokens.txt"), numThreads: 2, senseVoice: sherpaOnnxOfflineSenseVoiceModelConfig(model: file("model.int8.onnx"), language: lang.code, useInverseTextNormalization: true))
            : sherpaOnnxOfflineModelConfig(tokens: file("tokens.txt"), transducer: sherpaOnnxOfflineTransducerModelConfig(encoder: file("encoder.onnx"), decoder: file("decoder.onnx"), joiner: file("joiner.onnx")), numThreads: 2)
        var config = sherpaOnnxOfflineRecognizerConfig(featConfig: sherpaOnnxFeatureConfig(), modelConfig: model)
        let recognizer = SherpaOnnxOfflineRecognizer(config: &config)
        models[folder.path] = recognizer
        return recognizer
    }

    private static let punctuator = (Bundle.main.url(forResource: "vi_punctuation", withExtension: "bin") ?? debugPunctuation)
        .flatMap(Punctuator.init)
    nonisolated(unsafe) static var debugPunctuation: URL?

    /// Bộ nghe tiếng Việt trả về toàn chữ hoa, không dấu câu. Có dấu câu thì bản dịch và giọng đọc mới đúng.
    static func written(_ text: String) -> String {
        let text = punctuator?(text) ?? text.lowercased()
        return text.hasSuffix(".") || text.hasSuffix("?") ? text : text.trimmingCharacters(in: [","]) + "."
    }
}
