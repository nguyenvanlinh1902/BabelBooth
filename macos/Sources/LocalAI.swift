import AVFoundation
import Foundation

/// Nghe, dịch và đọc chạy offline trong một tiến trình Python phụ
/// (xem Resources/ai_helper.py).
@MainActor
final class LocalAI: ObservableObject {
    enum State { case missing, loading, ready, failed }
    struct TranslationFailed: LocalizedError {
        var errorDescription: String? { tr("the on-device translator failed", "bộ dịch trên máy gặp lỗi") }
    }
    struct Preset: Identifiable, Hashable {
        let id: String
        let label: String
        /// "vi", "en", hoặc "other" cho các tiếng nước ngoài còn lại.
        let group: String
    }
    struct Choice: Identifiable, Hashable {
        let lang: Lang
        let isExperimental: Bool
        /// Nhóm giọng trên máy, nil nếu chỉ có giọng của macOS.
        let voiceGroup: String?
        let isInstalled: Bool
        let isRemovable: Bool
        /// Số byte sẽ tải nếu chưa cài, hoặc sẽ trống ra nếu gỡ.
        let size: Int64
        var id: String { lang.code }
        var label: String { isExperimental ? tr("\(lang.label) (experimental)", "\(lang.label) (thử nghiệm)") : lang.label }
    }

    static let directory = FileManager.default.urls(for: .applicationSupportDirectory, in: .userDomainMask)[0]
        .appendingPathComponent("BabelBooth/voice")

    @Published private(set) var state: State = .missing
    @Published private(set) var presets: [Preset] = []
    /// Các tiếng nước ngoài chọn được.
    @Published private(set) var choices: [Choice] = []

    enum ListenEvent { case listening, sentence(String, Lang, ClosedRange<Double>?), partial(String, Lang), language(String), failed(String) }
    var onListen: ((ListenEvent) -> Void)?
    /// Đã đổi tiếng nước ngoài, hoặc `false` nếu tiếng đó chưa cài.
    var onForeign: ((Lang, Bool) -> Void)?
    /// Các tiếng đang tải: phần đã xong từ 0 tới 1.
    @Published private(set) var installing: [Lang: Double] = [:]
    @Published var installError: String?

    private let format = AVAudioFormat(standardFormatWithSampleRate: 48_000, channels: 1)!
    private var process: Process?
    private var input: FileHandle?
    private var streams: [Int32: AsyncStream<AVAudioPCMBuffer>.Continuation] = [:]
    private var translations: [Int32: CheckedContinuation<String, Error>] = [:]
    private var nextID: Int32 = 0

    func start(helper: URL?) {
        let python = Self.directory.appendingPathComponent(".venv/bin/python")
        guard process == nil, let helper, FileManager.default.isExecutableFile(atPath: python.path) else { return }
        // Tiến trình phụ chết giữa chừng không được kéo app chết theo khi ghi vào pipe.
        signal(SIGPIPE, SIG_IGN)

        let process = Process()
        let stdin = Pipe(), stdout = Pipe()
        process.executableURL = python
        process.arguments = ["-I", helper.path]
        process.environment = ProcessInfo.processInfo.environment.merging([
            "HF_HOME": Self.directory.appendingPathComponent("models").path,
            "HF_HUB_OFFLINE": "1",
        ]) { $1 }
        process.standardInput = stdin
        process.standardOutput = stdout
        process.standardError = FileHandle.nullDevice
        do { try process.run() } catch {
            state = .failed
            return
        }
        self.process = process
        input = stdin.fileHandleForWriting
        state = .loading

        let output = stdout.fileHandleForReading
        Thread.detachNewThread { [weak self] in
            while let header = Self.read(8, from: output) {
                let id = header.withUnsafeBytes { $0.loadUnaligned(fromByteOffset: 0, as: Int32.self) }
                let size = header.withUnsafeBytes { $0.loadUnaligned(fromByteOffset: 4, as: Int32.self) }
                guard let body = Self.read(Int(size), from: output) else { break }
                DispatchQueue.main.async { MainActor.assumeIsolated { self?.receive(id, body) } }
            }
            DispatchQueue.main.async { MainActor.assumeIsolated { self?.closed() } }
        }
    }

    /// Trả về nil nếu chưa sẵn sàng, để nơi gọi dùng giọng Apple.
    func speak(_ text: String, voice: String, lang: Lang) -> AsyncStream<AVAudioPCMBuffer>? {
        let (stream, continuation) = AsyncStream<AVAudioPCMBuffer>.makeStream()
        guard let id = send(["op": "speak", "text": text, "voice": voice, "lang": lang.code]) else { return nil }
        streams[id] = continuation
        return stream
    }

    /// Có `saving` thì câu được lưu vào bản ghi của buổi.
    func translate(_ text: String, from source: Lang, to target: Lang, saving time: ClosedRange<Double>? = nil) async throws -> String {
        var request: [String: Any] = ["op": "translate", "text": text, "source": source.code, "target": target.code]
        if let time {
            request["start"] = time.lowerBound
            request["end"] = time.upperBound
        }
        return try await ask(request)
    }

    // MARK: - Bản ghi

    struct Session: Identifiable, Decodable, Hashable {
        let name: String
        let start, end: Double
        let count: Int
        let langs: [String]
        let preview: String
        var id: String { name }
        var date: Date { Date(timeIntervalSince1970: start) }
    }

    func sessions(matching query: String) async -> [Session] {
        guard let reply = try? await ask(["op": "sessions", "query": query]) else { return [] }
        return (try? JSONDecoder().decode([Session].self, from: Data(reply.utf8))) ?? []
    }

    /// `kind`: "srt", "srt-translation" hoặc "txt".
    func export(_ session: Session, as kind: String) async throws -> String {
        try await ask(["op": "export", "name": session.name, "kind": kind])
    }

    func delete(_ sessions: [Session]) async { _ = try? await ask(["op": "delete", "names": sessions.map(\.name)]) }

    private func ask(_ request: [String: Any]) async throws -> String {
        try await withCheckedThrowingContinuation { continuation in
            guard let id = send(request) else {
                continuation.resume(throwing: TranslationFailed())
                return
            }
            translations[id] = continuation
        }
    }

    /// Chỉ những tiếng này được dịch, tiếng khác nghe thấy thì bỏ qua.
    func setLanguages(_ langs: [Lang]) { _ = send(["op": "languages", "codes": langs.map(\.code)]) }

    func install(_ lang: Lang) {
        installError = nil
        installing[lang] = 0
        _ = send(["op": "install", "code": lang.code])
    }

    func cancelInstall(_ lang: Lang) {
        installing[lang] = nil
        _ = send(["op": "cancel", "code": lang.code])
    }

    func remove(_ lang: Lang) {
        installError = nil
        _ = send(["op": "remove", "code": lang.code])
    }

    /// Chuyển sang một tiếng đã cài, kết quả về qua `onForeign`.
    func setForeign(_ lang: Lang) { _ = send(["op": "foreign", "code": lang.code]) }

    /// Bật/tắt nghe liên tục. Lần bật đầu mất vài giây để nạp model.
    func listen(_ on: Bool) { _ = send(["op": "listen", "on": on]) }

    func feed(_ pcm: Data) { _ = send(["op": "audio", "pcm": pcm.base64EncodedString()]) }

    private func receiveListen(_ body: Data) {
        guard let info = try? JSONSerialization.jsonObject(with: body) as? [String: Any] else { return }
        if let text = info["text"] as? String, let code = info["lang"] as? String {
            var time: ClosedRange<Double>?
            if let start = info["start"] as? Double, let end = info["end"] as? Double, start <= end { time = start...end }
            onListen?(.sentence(text, Lang(code: code), time))
        }
        if let text = info["partial"] as? String {
            onListen?(.partial(text, Lang(code: info["lang"] as? String ?? "")))
        }
        if let code = info["language"] as? String { onListen?(.language(code)) }
        if let error = info["error"] as? String { onListen?(.failed(error)) }
        if info["listening"] != nil { onListen?(.listening) }
    }

    private func receiveForeign(_ body: Data) {
        guard let info = try? JSONSerialization.jsonObject(with: body) as? [String: Any] else { return }
        if let code = info["foreign"] as? String { onForeign?(Lang(code: code), info["ready"] as? Bool ?? false) }
        if let items = info["languages"] as? [[String: Any]] { choices = items.compactMap(Self.choice) }
        guard let code = info["install"] as? String else { return }
        let lang = Lang(code: code)
        if let progress = info["progress"] as? Double {
            // Vừa bấm huỷ thì vẫn có thể còn một tin tiến độ tới sau.
            if installing[lang] != nil { installing[lang] = progress }
        } else {
            if info["cancelled"] == nil { installing[lang] = nil }
            if let error = info["error"] as? String { installError = "\(lang.label): \(error)" }
        }
    }

    private static func choice(_ item: [String: Any]) -> Choice? {
        guard let code = item["code"] as? String else { return nil }
        return Choice(
            lang: Lang(code: code), isExperimental: item["experimental"] as? Bool ?? false, voiceGroup: item["voice"] as? String,
            isInstalled: item["installed"] as? Bool ?? false, isRemovable: item["removable"] as? Bool ?? false,
            size: (item["size"] as? NSNumber)?.int64Value ?? 0
        )
    }

    /// Đợi nạp xong. `false` nếu chưa cài hoặc bị lỗi.
    func waitUntilReady() async -> Bool {
        for await value in $state.values where value != .loading { return value == .ready }
        return false
    }

    /// Phản hồi được xử lý trên main thread nên luôn tới sau khi nơi gọi đã đăng ký id.
    private func send(_ request: [String: Any]) -> Int32? {
        guard state == .ready, let input else { return nil }
        nextID += 1
        var request = request
        request["id"] = Int(nextID)
        guard var data = try? JSONSerialization.data(withJSONObject: request) else { return nil }
        data.append(0x0A)
        do { try input.write(contentsOf: data) } catch { return nil }
        return nextID
    }

    private func receive(_ id: Int32, _ body: Data) {
        if id == -1 {
            let info = try? JSONSerialization.jsonObject(with: body) as? [String: [[String: Any]]]
            presets = (info?["voices"] ?? []).compactMap { item in
                guard let id = item["id"] as? String, let label = item["label"] as? String, let group = item["lang"] as? String else { return nil }
                return Preset(id: id, label: label, group: group)
            }
            choices = (info?["languages"] ?? []).compactMap(Self.choice)
            state = .ready
        } else if id == -2 {
            receiveListen(body)
        } else if id == -3 {
            receiveForeign(body)
        } else if let translation = translations.removeValue(forKey: id) {
            if let text = String(data: body, encoding: .utf8), !text.isEmpty {
                translation.resume(returning: text)
            } else {
                translation.resume(throwing: TranslationFailed())
            }
        } else if body.isEmpty {
            streams.removeValue(forKey: id)?.finish()
        } else if let stream = streams[id] {
            let frames = body.count / 4
            guard let buffer = AVAudioPCMBuffer(pcmFormat: format, frameCapacity: AVAudioFrameCount(frames)),
                  let target = buffer.floatChannelData else { return }
            buffer.frameLength = AVAudioFrameCount(frames)
            body.withUnsafeBytes { UnsafeMutableRawPointer(target[0]).copyMemory(from: $0.baseAddress!, byteCount: frames * 4) }
            stream.yield(buffer)
        }
    }

    private func closed() {
        state = .failed
        streams.values.forEach { $0.finish() }
        streams.removeAll()
        translations.values.forEach { $0.resume(throwing: TranslationFailed()) }
        translations.removeAll()
        input = nil
    }

    nonisolated private static func read(_ count: Int, from handle: FileHandle) -> Data? {
        var data = Data()
        while data.count < count {
            guard let part = try? handle.read(upToCount: count - data.count), !part.isEmpty else { return nil }
            data.append(part)
        }
        return data
    }
}
