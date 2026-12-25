import AVFoundation
import Foundation
import NaturalLanguage

/// Đổi tiếng micro sang int16 mono 16 kHz cho bộ nghe. Tap của AVAudioEngine chạy ở thread riêng nên cần khoá.
private final class MicrophoneFeed: @unchecked Sendable {
    private let lock = NSLock()
    private let target = AVAudioFormat(commonFormat: .pcmFormatInt16, sampleRate: 16_000, channels: 1, interleaved: true)!
    private var converter: AVAudioConverter?
    private var pending = Data()
    private var paused = false
    let onSamples: (Data) -> Void

    init(onSamples: @escaping (Data) -> Void) { self.onSamples = onSamples }

    func setPaused(_ value: Bool) {
        lock.lock(); defer { lock.unlock() }
        paused = value
        pending.removeAll()
    }

    func append(_ buffer: AVAudioPCMBuffer) {
        lock.lock(); defer { lock.unlock() }
        guard !paused else { return }
        if converter?.inputFormat != buffer.format { converter = AVAudioConverter(from: buffer.format, to: target) }
        let capacity = AVAudioFrameCount(Double(buffer.frameLength) * 16_000 / buffer.format.sampleRate) + 64
        guard let converter, let output = AVAudioPCMBuffer(pcmFormat: target, frameCapacity: capacity) else { return }
        var used = false
        converter.convert(to: output, error: nil) { _, status in
            status.pointee = used ? .noDataNow : .haveData
            defer { used = true }
            return used ? nil : buffer
        }
        guard let samples = output.int16ChannelData?[0] else { return }
        pending.append(Data(bytes: samples, count: Int(output.frameLength) * 2))
        guard pending.count >= 6_400 else { return }
        let chunk = pending
        pending.removeAll()
        DispatchQueue.main.async { self.onSamples(chunk) }
    }
}

@MainActor
final class Interpreter: ObservableObject {
    @Published var mode = Mode(rawValue: UserDefaults.standard.string(forKey: "mode") ?? "") ?? .auto {
        didSet {
            UserDefaults.standard.set(mode.rawValue, forKey: "mode")
            ai.setLanguages(mode.langs(foreign))
        }
    }
    /// Tiếng nước ngoài đang dịch qua lại với tiếng Việt.
    @Published private(set) var foreign = Lang(code: UserDefaults.standard.string(forKey: "foreign") ?? "en")
    /// Ngôn ngữ giao diện: "" là theo máy.
    @Published var interface = UserDefaults.standard.string(forKey: "interface") ?? "" {
        willSet { UserDefaults.standard.set(newValue, forKey: "interface") }
    }
    @Published var voiceMode: VoiceMode = .parallel { didSet { if isRunning, source == .microphone, oldValue != voiceMode { restart() } } }
    /// Đang đọc bản dịch trong lúc vẫn nghe.
    @Published private(set) var isDubbing = false
    @Published var source = Source(rawValue: UserDefaults.standard.string(forKey: "source") ?? "") ?? .system {
        didSet {
            guard oldValue != source else { return }
            UserDefaults.standard.set(source.rawValue, forKey: "source")
            errorMessage = nil
            if isRunning { restart() }
        }
    }
    /// Âm lượng tiếng gốc trong lúc đọc bản dịch.
    @Published var originalVolume = UserDefaults.standard.object(forKey: "originalVolume") as? Double ?? 0.2 {
        didSet {
            UserDefaults.standard.set(originalVolume, forKey: "originalVolume")
            updateOriginalGain()
        }
    }
    /// Lưu các câu nghe được thành bản ghi trên máy.
    @Published var savesTranscripts = UserDefaults.standard.object(forKey: "savesTranscripts") as? Bool ?? true {
        didSet { UserDefaults.standard.set(savesTranscripts, forKey: "savesTranscripts") }
    }
    /// Đọc bản dịch thành tiếng, tắt thì chỉ hiện chữ.
    @Published var readsAloud = UserDefaults.standard.object(forKey: "readsAloud") as? Bool ?? true {
        didSet {
            UserDefaults.standard.set(readsAloud, forKey: "readsAloud")
            if !readsAloud { stopDubbing() }
        }
    }
    /// Phần đang nói dở, hiện ngay trong lúc đợi đủ vế để dịch.
    @Published private(set) var partial = ""
    @Published private(set) var isRunning = false
    /// Câu đang được đọc, để phụ đề khớp với giọng.
    @Published private(set) var speakingID: UUID?
    @Published private(set) var status = ""
    /// Chế độ lần lượt: đang đọc nên tạm ngừng nghe micro.
    @Published private(set) var isSpeaking = false
    @Published private(set) var entries: [Entry] = []
    @Published var errorMessage: String?

    /// Giọng đọc; rỗng là dùng giọng của macOS.
    /// Mặc định chọn giọng nhiều ngữ điệu và nói nhanh sẵn, để đỡ phải tua nhanh.
    private static let defaultVoices = ["vi": "Trúc Ly", "en": "Easton", "other": "M3"]
    private static let voiceKeys = ["vi": "vietnameseVoice", "en": "englishVoice", "other": "foreignVoice"]
    /// Theo nhóm giọng, xem `LocalAI.Preset`.
    @Published var voices = defaultVoices.reduce(into: [String: String]()) {
        $0[$1.key] = UserDefaults.standard.string(forKey: voiceKeys[$1.key]!) ?? $1.value
    } {
        didSet { for (group, key) in Self.voiceKeys { UserDefaults.standard.set(voices[group], forKey: key) } }
    }

    let hub = TranslationHub()
    let ai = LocalAI()
    let meter = Meter()

    private let engine = AVAudioEngine()
    private lazy var microphone = MicrophoneFeed { [weak self] data in
        MainActor.assumeIsolated { self?.hear(data) }
    }
    private let systemAudio = SystemAudio()
    private var session = 0
    private let soloEngine = AVAudioEngine()
    private let voiceTrack: VoiceTrack
    /// Dùng khi không nghe song song: engine riêng, không đụng tới micro.
    private let soloTrack: VoiceTrack
    private var voiceQueue: [(text: String, lang: Lang, ready: AsyncStream<AVAudioPCMBuffer>?, queued: Date, entry: UUID?)] = []
    /// Đọc nhanh làm mất ngữ điệu, nên chỉ nhích hơn bình thường một chút rồi tăng dần khi bị trễ.
    private let cabinRate: Float = 1.05
    private var voiceTask: Task<Void, Never>?
    private var echoGuard = EchoGuard()
    @Published private var parallelActive = false
    /// macOS chỉ cho chọn Voice Isolation khi micro đang mở và có khử vọng.
    var canIsolateVoice: Bool { isRunning && parallelActive }
    private var observers: [NSObjectProtocol] = []

    init() {
        voiceTrack = VoiceTrack(engine: engine)
        soloTrack = VoiceTrack(engine: soloEngine)
        soloTrack.connect()
        ai.start(helper: Bundle.main.url(forResource: "ai_helper", withExtension: "py"))
        ai.onForeign = { [weak self] in self?.foreignChanged($0, ready: $1) }
        Task {
            guard await ai.waitUntilReady() else {
                foreign = .en  // bộ dịch của Apple chỉ được nối cho Anh ↔ Việt
                return
            }
            replaceMissingVoices()
            if foreign != .en { ai.setForeign(foreign) }
        }
        // Cắm/rút tai nghe làm engine tự dừng, phải mở lại với thiết bị mới.
        observers.append(NotificationCenter.default.addObserver(
            forName: .AVAudioEngineConfigurationChange, object: engine, queue: .main
        ) { [weak self] _ in
            Task { @MainActor in
                guard let self, self.isRunning, self.source == .microphone, !self.engine.isRunning else { return }
                self.restart()
            }
        })
        observers.append(NotificationCenter.default.addObserver(
            forName: .AVAudioEngineConfigurationChange, object: soloEngine, queue: .main
        ) { [weak self] _ in
            Task { @MainActor in
                guard let self, !self.soloEngine.isRunning else { return }
                self.soloTrack.stop()
            }
        })
    }

    /// Giọng đã chọn ở bản cũ có thể không còn, khi đó về giọng mặc định.
    private func replaceMissingVoices() {
        for (group, fallback) in Self.defaultVoices {
            guard let voice = voices[group], !voice.isEmpty, !ai.presets.contains(where: { $0.id == voice }) else { continue }
            voices[group] = fallback
        }
    }

    // MARK: - Tiếng nước ngoài

    func choose(_ lang: Lang) {
        guard lang != foreign else { return }
        errorMessage = nil
        ai.setForeign(lang)
    }

    private func foreignChanged(_ lang: Lang, ready: Bool) {
        // Gói của tiếng đã lưu bị mất thì về tiếng Anh, vốn luôn có sẵn.
        guard ready else { return ai.setForeign(.en) }
        foreign = lang
        UserDefaults.standard.set(lang.code, forKey: "foreign")
        ai.setLanguages(mode.langs(lang))
    }

    /// Nhóm giọng trên máy đọc được tiếng này, nil nếu chỉ có giọng của macOS.
    func voiceGroup(_ lang: Lang) -> String? {
        if lang == .vi || lang == .en { return lang.code }
        return ai.choices.first { $0.lang == lang }?.voiceGroup
    }

    func previewVoice(_ lang: Lang) {
        let sample = "Xin chào! Rất vui được gặp bạn. Hôm nay bạn thế nào?"
        guard lang != .vi else { return say(sample, in: lang) }
        Task { if let text = try? await ai.translate(sample, from: .vi, to: lang) { say(text, in: lang) } }
    }

    // MARK: - Bật / tắt

    func toggle() {
        isRunning ? stop() : start()
    }

    func start() {
        guard !isRunning else { return }
        errorMessage = nil
        isRunning = true
        session += 1
        let session = session
        status = tr("Getting ready, a few seconds…", "Đang chuẩn bị, đợi vài giây…")
        Task {
            guard await ai.waitUntilReady() else {
                isRunning = false
                errorMessage = tr("The on-device models are not installed. Run ./setup-ai.sh, then reopen the app.", "Chưa cài bộ dịch trên máy. Chạy ./setup-ai.sh rồi mở lại app.")
                return
            }
            guard isRunning, session == self.session else { return }
            ai.onListen = { [weak self] in self?.handle($0) }
            ai.setLanguages(mode.langs(foreign))
            ai.listen(true)
        }
    }

    func stop() {
        guard isRunning else { return }
        isRunning = false
        partial = ""
        meter.reset()
        ai.listen(false)
        stopDubbing()
        systemAudio.stop()
        closeMicrophone()
    }

    private func restart() {
        stop()
        start()
    }

    private func handle(_ event: LocalAI.ListenEvent) {
        guard isRunning else { return }
        switch event {
        case .listening:
            Task { source == .system ? await openSystemAudio() : await openMicrophone() }
        case .sentence(let text, let lang, let time):
            if isEcho(text, lang) { return }
            var entry = entry(text, lang)
            entry.time = time
            addEntry(entry)
        case .partial(let text, let lang):
            partial = isEcho(text, lang) ? "" : text
        case .language(let code):
            let lang = Lang(code: code)
            if mode.langs(foreign).contains(lang) {
                status = tr("Translating \(lang.name) → \(other(lang).name)…", "Đang dịch \(lang.name) → \(other(lang).name)…")
            } else if lang == foreign || lang == .vi {
                status = tr("Listening to \(lang.label), left as is for the chosen direction.", "Đang nghe \(lang.label.lowercasedFirst), để nguyên theo chiều dịch đã chọn.")
            } else {
                status = tr("Hearing \(lang.label), left as is. Choose this language to translate it.", "Nghe như \(lang.label.lowercasedFirst) nên để nguyên. Muốn dịch thì chọn tiếng này.")
            }
        case .failed(let message):
            stop()
            errorMessage = tr("Listening failed: \(message)", "Bộ nghe gặp lỗi: \(message)")
        }
    }

    /// Khử vọng đôi khi để lọt giọng máy vào micro.
    private func isEcho(_ text: String, _ lang: Lang) -> Bool {
        source == .microphone && echoGuard.isEcho(text, lang: lang, from: Date().addingTimeInterval(-8), to: Date())
    }

    private func hear(_ pcm: Data) {
        ai.feed(pcm)
        meter.push(pcm)
    }

    // MARK: - Âm thanh của máy

    private func openSystemAudio() async {
        // Engine phải chạy thì macOS mới biết app này là một nguồn phát, để loại nó khỏi phần thu.
        if !soloEngine.isRunning { try? soloEngine.start() }
        systemAudio.onSamples = { [weak self] data in
            MainActor.assumeIsolated { self?.hear(data) }
        }
        systemAudio.onDeviceChange = { [weak self] in
            MainActor.assumeIsolated {
                guard let self, self.isRunning, self.source == .system else { return }
                self.stopDubbing()
                Task { await self.openSystemAudio() }
            }
        }
        updateOriginalGain()
        let session = session
        status = tr("If macOS asks to record system audio, click “Allow”.", "Nếu macOS hỏi quyền ghi âm thanh hệ thống, bấm “Cho phép”.")
        do {
            try await systemAudio.start()
            // Người dùng đã tắt trong lúc đợi cấp quyền.
            guard isRunning, session == self.session else {
                if !isRunning { systemAudio.stop() }
                return
            }
            status = tr("Ready. Play a video and it is translated automatically.", "Đã sẵn sàng. Mở video là app tự dịch.")
        } catch {
            stop()
            errorMessage = tr("\(error.localizedDescription). Turn on BabelBooth in System Settings → Privacy & Security → Screen & System Audio Recording, then try again.", "\(error.localizedDescription). Kiểm tra System Settings → Privacy & Security → Screen & System Audio Recording, bật BabelBooth rồi thử lại.")
            return
        }
        DispatchQueue.main.asyncAfter(deadline: .now() + 20) { [weak self] in
            guard let self, self.isRunning, session == self.session, !self.systemAudio.hasHeardAnything else { return }
            self.status = tr("Nothing heard yet. If a video is playing, turn on BabelBooth in System Settings → Privacy & Security → Screen & System Audio Recording.", "Chưa nghe thấy gì. Nếu video đang phát, bật BabelBooth trong System Settings → Privacy & Security → Screen & System Audio Recording.")
        }
    }

    private func updateOriginalGain() {
        systemAudio.setGain(isRunning && isDubbing ? Float(originalVolume) : 1)
    }

    // MARK: - Micro

    private func openMicrophone() async {
        let session = session
        guard await AVCaptureDevice.requestAccess(for: .audio) else {
            stop()
            errorMessage = tr("No microphone access. Turn on BabelBooth in System Settings → Privacy & Security → Microphone.", "Chưa cấp quyền micro. Mở System Settings → Privacy & Security → Microphone và bật BabelBooth.")
            return
        }
        // Người dùng đã tắt trong lúc đợi cấp quyền.
        guard isRunning, session == self.session else { return }

        let input = engine.inputNode
        parallelActive = configureParallel(voiceMode == .parallel)
        let format = input.outputFormat(forBus: 0)
        guard format.sampleRate > 0, format.channelCount > 0 else {
            stop()
            errorMessage = tr("No microphone found.", "Không tìm thấy micro.")
            return
        }
        input.removeTap(onBus: 0)
        let microphone = microphone
        input.installTap(onBus: 0, bufferSize: 1024, format: format) { buffer, _ in
            microphone.append(firstChannel(of: buffer))
        }
        do {
            engine.prepare()
            try engine.start()
            status = tr("Listening. Speak \(foreign.label) or Vietnamese.", "Đang nghe. Bạn nói \(foreign.label.lowercasedFirst) hoặc tiếng Việt.")
        } catch {
            stop()
            errorMessage = tr("Could not open the microphone: \(error.localizedDescription)", "Không mở được micro: \(error.localizedDescription)")
        }
    }

    private func closeMicrophone() {
        parallelActive = false
        guard engine.isRunning else { return }
        engine.inputNode.removeTap(onBus: 0)
        engine.stop()
    }

    /// Bật/tắt khử vọng và đường phát giọng đọc. Phải gọi khi engine đang dừng.
    private func configureParallel(_ wanted: Bool) -> Bool {
        let input = engine.inputNode
        do {
            if input.isVoiceProcessingEnabled != wanted { try input.setVoiceProcessingEnabled(wanted) }
        } catch {
            errorMessage = tr("Echo cancellation is unavailable on this device, so speech takes turns: \(error.localizedDescription)", "Thiết bị âm thanh này không bật được khử vọng nên app sẽ đọc lần lượt: \(error.localizedDescription)")
            return false
        }
        guard wanted else {
            voiceTrack.disconnect()
            return false
        }
        // Không hạ tiếng app khác (video, cuộc gọi) nhiều hơn mức tối thiểu.
        input.voiceProcessingOtherAudioDuckingConfiguration = .init(enableAdvancedDucking: false, duckingLevel: .min)
        voiceTrack.connect()
        return true
    }

    // MARK: - Lịch sử và dịch

    /// Dịch câu gõ tay, tự đoán ngôn ngữ từ chữ.
    func submitTyped(_ raw: String) {
        let text = raw.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !text.isEmpty else { return }
        let lang: Lang
        switch mode {
        case .foreign: lang = foreign
        case .vi: lang = .vi
        case .auto:
            let detector = NLLanguageRecognizer()
            detector.languageConstraints = [NLLanguage(foreign == Lang(code: "zh") ? "zh-Hans" : foreign.code), .vietnamese]
            detector.processString(text)
            lang = detector.dominantLanguage == .vietnamese ? .vi : foreign
        }
        addEntry(entry(text, lang))
    }

    private func other(_ lang: Lang) -> Lang { lang == .vi ? foreign : .vi }

    private func entry(_ text: String, _ lang: Lang) -> Entry { Entry(lang: lang, target: other(lang), text: text) }

    func clear() {
        entries.removeAll()
    }

    private func addEntry(_ entry: Entry) {
        entries.append(entry)
        // Video dài sinh rất nhiều câu, chỉ giữ phần gần nhất.
        if entries.count > 300 { entries.removeFirst(entries.count - 300) }
        translate(entry.id, speak: readsAloud)
    }

    private func translate(_ id: UUID, speak: Bool) {
        guard let entry = entries.first(where: { $0.id == id }) else { return }
        let text = entry.text
        let lang = entry.lang, target = entry.target, time = savesTranscripts ? entry.time : nil
        Task {
            do {
                // Chưa cài model trên máy thì mới nhờ tới gói dịch của Apple.
                let translated = await ai.waitUntilReady()
                    ? try await ai.translate(text, from: lang, to: target, saving: time)
                    : try await hub.translate(text, from: lang)
                update(id, lang: lang, text: text) { $0.translation = translated }
                if speak, readsAloud { say(translated, in: target, entry: id) }
            } catch {
                update(id, lang: lang, text: text) { $0.error = tr("Could not translate: \(error.localizedDescription)", "Không dịch được: \(error.localizedDescription)") }
            }
        }
    }

    /// Chỉ ghi kết quả nếu entry chưa bị đổi ngôn ngữ trong lúc chờ dịch.
    private func update(_ id: UUID, lang: Lang, text: String, change: (inout Entry) -> Void) {
        guard let index = entries.firstIndex(where: { $0.id == id }),
              entries[index].lang == lang, entries[index].text == text else { return }
        change(&entries[index])
    }

    func reportTranslationSetupError(_ message: String) {
        errorMessage = tr("Offline translation is not ready: \(message). Download the languages in System Settings → General → Language & Region → Translation Languages.", "Chưa sẵn sàng dịch offline: \(message). Tải gói ngôn ngữ ở System Settings → General → Language & Region → Translation Languages.")
    }

    // MARK: - Đọc bản dịch

    func say(_ text: String, in lang: Lang, entry: UUID? = nil) {
        // Tạo giọng ngay từ lúc xếp hàng để hết câu trước là đọc được liền.
        voiceQueue.append((text, lang, voiceStream(text, lang), Date(), entry))
        // Tụt lại quá xa thì bỏ câu cũ như phiên dịch cabin thật; chữ vẫn còn trong lịch sử.
        if isRunning, source == .system, voiceQueue.count > 4 { voiceQueue.removeFirst() }
        if voiceTask == nil { voiceTask = Task { await dub() } }
    }

    /// Đọc lần lượt các câu trong hàng đợi. Ở chế độ song song micro vẫn mở.
    private func dub() async {
        while !Task.isCancelled, !voiceQueue.isEmpty {
            let item = voiceQueue.removeFirst()
            let cabin = isRunning && source == .system
            let parallel = isRunning && parallelActive
            let live = parallel || cabin
            isDubbing = live
            updateOriginalGain()
            if !parallel {
                if !live, isRunning { pauseListening() }
                if !soloEngine.isRunning { try? soloEngine.start() }
            }
            let track = parallel ? voiceTrack : soloTrack
            track.setRate(base: cabin ? cabinRate : 1, waited: live ? Date().timeIntervalSince(item.queued) : 0)

            let began = {
                self.echoGuard.began(item.text, lang: item.lang)
                self.speakingID = item.entry
            }
            var played = false
            if let chunks = item.ready {
                played = await track.play(chunks, onStart: began)
            }
            if !played, !Task.isCancelled {
                _ = await track.play(await track.appleVoice(item.text, lang: item.lang), onStart: began)
            }
            if !Task.isCancelled { echoGuard.ended() }
        }
        guard !Task.isCancelled else { return }
        isDubbing = false
        speakingID = nil
        voiceTask = nil
        updateOriginalGain()
        if !(isRunning && source == .system) { soloEngine.pause() }
        if isSpeaking { speakingFinished() }
    }

    /// Tạm ngừng nghe để micro không thu lại chính giọng máy đọc.
    private func pauseListening() {
        guard !isSpeaking else { return }
        isSpeaking = true
        microphone.setPaused(true)
        // Thêm một khoảng lặng để bộ nghe chốt câu đang dở, không nối nó vào câu sau.
        ai.feed(Data(count: 16_000 * 2 * 6 / 10))
    }

    /// nil nếu chọn giọng của macOS hoặc giọng trên máy chưa dùng được.
    private func voiceStream(_ text: String, _ lang: Lang) -> AsyncStream<AVAudioPCMBuffer>? {
        guard let group = voiceGroup(lang), let voice = voices[group], !voice.isEmpty else { return nil }
        return ai.speak(text, voice: voice, lang: lang)
    }

    private func stopDubbing() {
        voiceTask?.cancel()
        voiceTask = nil
        voiceQueue.removeAll()
        voiceTrack.stop()
        soloTrack.stop()
        if isSpeaking { speakingFinished() }
        echoGuard.ended()
        isDubbing = false
        speakingID = nil
        updateOriginalGain()
    }

    private func speakingFinished() {
        isSpeaking = false
        microphone.setPaused(false)
    }
}
