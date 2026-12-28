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
        /// "vi", "en", "zh", "th", hoặc "other" cho các tiếng còn lại.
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
        .appendingPathComponent("Hearover/voice")
    /// Lỗi của lần chạy gần nhất.
    static let log = directory.appendingPathComponent("helper.log")

    @Published private(set) var state: State = .missing
    @Published private(set) var presets: [Preset] = []
    /// Các tiếng chọn được.
    @Published private(set) var choices: [Choice] = []

    enum ListenEvent { case listening, sentence(String, Lang, ClosedRange<Double>?), partial(String, Lang), language(String), failed(String) }
    var onListen: ((ListenEvent) -> Void)?
    /// (tiếng của người dùng, tiếng kia, số byte còn phải tải): 0 là đã đổi sang cặp này.
    var onPair: ((Lang, Lang, Int64) -> Void)?
    /// Các tiếng đang tải, hoặc cả cặp "vi+en" lúc mới cài app: phần đã xong từ 0 tới 1.
    @Published private(set) var installing: [String: Double] = [:]
    @Published var installError: String?
    var onInstalled: ((String) -> Void)?

    private let format = AVAudioFormat(standardFormatWithSampleRate: 48_000, channels: 1)!
    private var process: Process?
    private var input: FileHandle?
    private var streams: [Int32: AsyncStream<AVAudioPCMBuffer>.Continuation] = [:]
    private var translations: [Int32: CheckedContinuation<String, Error>] = [:]
    private var nextID: Int32 = 0

    /// Tới bản 0.10 app tên là BabelBooth: chuyển model và bản ghi sang chỗ mới, khỏi tải lại.
    private static func moveOldData() {
        let new = directory.deletingLastPathComponent()
        let old = new.deletingLastPathComponent().appendingPathComponent("BabelBooth")
        guard !FileManager.default.fileExists(atPath: new.path) else { return }
        try? FileManager.default.moveItem(at: old, to: new)
    }

    func start(helper: URL?) {
        Self.moveOldData()
        // Bản phát hành mang sẵn Python trong app; bản tự build thì dùng cái do setup-ai.sh tạo.
        let python = [
            Bundle.main.resourceURL?.appendingPathComponent("python/bin/python3"), Self.directory.appendingPathComponent(".venv/bin/python"),
        ].compactMap { $0 }.first { FileManager.default.isExecutableFile(atPath: $0.path) }
        guard process == nil, let helper, let python else { return }
        // Tiến trình phụ chết giữa chừng không được kéo app chết theo khi ghi vào pipe.
        signal(SIGPIPE, SIG_IGN)

        let process = Process()
        let stdin = Pipe(), stdout = Pipe()
        process.executableURL = python
        process.arguments = ["-I", "-B", helper.path]  // -B: ghi file .pyc vào trong app là hỏng chữ ký
        process.environment = ProcessInfo.processInfo.environment.merging([
            "HF_HOME": Self.directory.appendingPathComponent("models").path,
            "HF_HUB_OFFLINE": "1",
        ]) { $1 }
        process.standardInput = stdin
        process.standardOutput = stdout
        try? FileManager.default.createDirectory(at: Self.directory, withIntermediateDirectories: true)
        FileManager.default.createFile(atPath: Self.log.path, contents: nil)
        process.standardError = (try? FileHandle(forWritingTo: Self.log)) ?? .nullDevice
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

    func sessions(matching query: String, home: Lang) async -> [Session] {
        guard let reply = try? await ask(["op": "sessions", "query": query, "home": home.code]) else { return [] }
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

    /// `code` là một tiếng, hoặc cả cặp "vi+en" thì kèm luôn những gói cặp nào cũng cần.
    func install(_ code: String) {
        installError = nil
        installing[code] = 0
        _ = send(["op": "install", "code": code])
    }

    func cancelInstall(_ code: String) {
        installing[code] = nil
        _ = send(["op": "cancel", "code": code])
    }

    func remove(_ lang: Lang) {
        installError = nil
        _ = send(["op": "remove", "code": lang.code])
    }

    /// Đổi cặp tiếng, kết quả về qua `onPair`.
    func setPair(_ home: Lang, _ foreign: Lang) { _ = send(["op": "pair", "codes": [home.code, foreign.code]]) }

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

    private func receivePackages(_ body: Data) {
        guard let info = try? JSONSerialization.jsonObject(with: body) as? [String: Any] else { return }
        if let codes = info["pair"] as? [String], codes.count == 2 {
            onPair?(Lang(code: codes[0]), Lang(code: codes[1]), (info["size"] as? NSNumber)?.int64Value ?? 0)
        }
        if let items = info["languages"] as? [[String: Any]] { choices = items.compactMap(Self.choice) }
        guard let code = info["install"] as? String else { return }
        if let progress = info["progress"] as? Double {
            // Vừa bấm huỷ thì vẫn có thể còn một tin tiến độ tới sau.
            if installing[code] != nil { installing[code] = progress }
        } else {
            if info["cancelled"] == nil { installing[code] = nil }
            if let error = info["error"] as? String {
                installError = tr("Download failed: \(error)", "Tải bị lỗi: \(error)")
            } else if info["done"] != nil {
                onInstalled?(code)
            }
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
            receivePackages(body)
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
