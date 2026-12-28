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
            ai.setLanguages(mode.langs(home, foreign))
        }
    }
    /// Tiếng của người dùng, và tiếng đang dịch qua lại với nó.
    @Published private(set) var home = Lang(code: UserDefaults.standard.string(forKey: "home") ?? "en")
    @Published private(set) var foreign = Lang(code: UserDefaults.standard.string(forKey: "foreign") ?? "en")
    /// Cặp tiếng đang chọn mà còn thiếu gói, cần tải trước khi dùng.
    struct Setup: Equatable {
        var home, foreign: Lang
        /// Số byte phải tải.
        var size: Int64
        var key: String { "\(home.code)+\(foreign.code)" }
    }
    @Published private(set) var setup: Setup?
    /// Đã có một cặp dùng được, nên bỏ dở việc tải cũng không sao.
    @Published private(set) var hasPair = false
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
    private static let defaultVoices = ["vi": "Trúc Ly", "en": "Easton", "other": "M3", "zh": "Melo", "th": "MakHam"]
    private static let voiceKeys = ["vi": "vietnameseVoice", "en": "englishVoice", "other": "foreignVoice", "zh": "chineseVoice", "th": "thaiVoice"]
    /// Theo nhóm giọng, xem `LocalAI.Preset`.
    @Published var voices = defaultVoices.reduce(into: [String: String]()) {
        $0[$1.key] = UserDefaults.standard.string(forKey: voiceKeys[$1.key]!) ?? $1.value
    } {
        didSet { for (group, key) in Self.voiceKeys { UserDefaults.standard.set(voices[group], forKey: key) } }
    }

    let ai = LocalAI()
    let meter = Meter()

    private let engine = AVAudioEngine()
    private lazy var microphone = MicrophoneFeed { [weak self] data in
        MainActor.assumeIsolated { self?.hear(data) }
    }
    private let systemAudio = SystemAudio()
    private var session = 0
    /// Người dùng đã bật dịch trong lúc còn thiếu gói.
    private var startsWhenReady = false
    private var isListening = false
    private let soloEngine = AVAudioEngine()
    private let voiceTrack: VoiceTrack
    /// Dùng khi không nghe song song: engine riêng, không đụng tới micro.
    private let soloTrack: VoiceTrack
    private var voiceQueue: [(text: String, lang: Lang, ready: AsyncStream<AVAudioPCMBuffer>?, queued: Date, entry: UUID?)] = []
    /// Đọc nhanh làm mất ngữ điệu, nên chỉ nhích hơn bình thường một chút rồi tăng dần khi bị trễ.
    private let cabinRate: Float = 1.05
    private var voiceTask: Task<Void, Never>?
    private var echoGuard = EchoGuard()
    private var parallelActive = false
    private var observers: [NSObjectProtocol] = []

    init() {
        voiceTrack = VoiceTrack(engine: engine)
        soloTrack = VoiceTrack(engine: soloEngine)
        soloTrack.connect()
        ai.start(helper: Bundle.main.url(forResource: "ai_helper", withExtension: "py"))
        ai.onPair = { [weak self] in self?.pairChanged($0, $1, missing: $2) }
        ai.onInstalled = { [weak self] in
            // Tải đủ cặp đang đợi thì dùng luôn.
            guard let self, let setup = self.setup, setup.key == $0 else { return }
            self.ai.setPair(setup.home, setup.foreign)
        }
        Task {
            guard await ai.waitUntilReady() else { return }
            replaceMissingVoices()
            let (home, foreign) = usualPair()
            ai.setPair(home, foreign)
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

    // MARK: - Cặp tiếng

    /// Cặp đã lưu. Mới cài thì tiếng của người dùng là tiếng của máy.
    private func usualPair() -> (Lang, Lang) {
        let saved = UserDefaults.standard
        let codes = ai.choices.map(\.lang.code)
        // Tới bản 0.10 tiếng Việt luôn là một đầu của cặp nên không được lưu lại.
        let upgraded = saved.string(forKey: "foreign") != nil || ai.choices.contains { $0.lang == .vi && $0.isInstalled }
        let system = Locale.preferredLanguages.compactMap { Locale.Language(identifier: $0).languageCode?.identifier }.first { codes.contains($0) }
        let home = saved.string(forKey: "home") ?? (upgraded ? "vi" : system ?? "en")
        let foreign = saved.string(forKey: "foreign") ?? (home == "en" ? "es" : "en")
        return (Lang(code: home), Lang(code: foreign == home ? (home == "en" ? "es" : "en") : foreign))
    }

    /// Đổi một hoặc cả hai tiếng. Chọn trùng nhau thì hai tiếng đổi chỗ. Thiếu gói thì `setup` hiện ra để tải.
    func choose(home newHome: Lang? = nil, foreign newForeign: Lang? = nil) {
        errorMessage = nil
        let (oldHome, oldForeign) = setup.map { ($0.home, $0.foreign) } ?? (home, foreign)
        var pair = (newHome ?? oldHome, newForeign ?? oldForeign)
        if pair.0 == pair.1 { pair = (oldForeign, oldHome) }
        guard pair != (oldHome, oldForeign) else { return }
        ai.setPair(pair.0, pair.1)
    }

    func downloadSetup() {
        if let setup { ai.install(setup.key) }
    }

    /// Bỏ cặp chưa tải, quay về cặp đang dùng được.
    func cancelSetup() {
        guard let setup else { return }
        if ai.installing[setup.key] != nil { ai.cancelInstall(setup.key) }
        if hasPair { ai.setPair(home, foreign) }
    }

    private func pairChanged(_ home: Lang, _ foreign: Lang, missing: Int64) {
        guard missing == 0 else {
            setup = Setup(home: home, foreign: foreign, size: missing)
            if isRunning, !hasPair { waitForSetup() }
            return
        }
        setup = nil
        hasPair = true
        self.home = home
        self.foreign = foreign
        UserDefaults.standard.set(home.code, forKey: "home")
        UserDefaults.standard.set(foreign.code, forKey: "foreign")
        ai.setLanguages(mode.langs(home, foreign))
        if isRunning { listen() } else if startsWhenReady { start() }
        startsWhenReady = false
    }

    /// Nhóm giọng trên máy đọc được tiếng này, nil nếu chỉ có giọng của macOS.
    func voiceGroup(_ lang: Lang) -> String? {
        ai.choices.first { $0.lang == lang }?.voiceGroup
    }

    func previewVoice(_ lang: Lang) {
        let sample = "Hello! Nice to meet you. How are you today?"
        guard lang != .en else { return say(sample, in: lang) }
        Task { if let text = try? await ai.translate(sample, from: .en, to: lang) { say(text, in: lang) } }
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
                errorMessage = tr("The translation engine did not start. Reinstall the app, or see \(LocalAI.log.path)", "Bộ dịch không khởi động được. Cài lại app, hoặc xem \(LocalAI.log.path)")
                return
            }
            guard isRunning, session == self.session else { return }
            // Chưa có cặp nào dùng được thì `pairChanged` sẽ gọi khi tải xong.
            if hasPair { listen() } else if setup != nil { waitForSetup() }
        }
    }

    private func listen() {
        guard !isListening else { return }  // đổi cặp tiếng khi đang nghe
        isListening = true
        ai.onListen = { [weak self] in self?.handle($0) }
        ai.listen(true)
    }

    private func waitForSetup() {
        isRunning = false
        startsWhenReady = true
    }

    func stop() {
        guard isRunning else { return }
        isRunning = false
        isListening = false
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
            if mode.langs(home, foreign).contains(lang) {
                status = tr("Translating \(lang.name) → \(other(lang).name)…", "Đang dịch \(lang.name) → \(other(lang).name)…")
            } else if lang == foreign || lang == home {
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
            errorMessage = tr("\(error.localizedDescription). Turn on Hearover in System Settings → Privacy & Security → Screen & System Audio Recording, then try again.", "\(error.localizedDescription). Kiểm tra System Settings → Privacy & Security → Screen & System Audio Recording, bật Hearover rồi thử lại.")
            return
        }
        DispatchQueue.main.asyncAfter(deadline: .now() + 20) { [weak self] in
            guard let self, self.isRunning, session == self.session, !self.systemAudio.hasHeardAnything else { return }
            self.status = tr("Nothing heard yet. If a video is playing, turn on Hearover in System Settings → Privacy & Security → Screen & System Audio Recording.", "Chưa nghe thấy gì. Nếu video đang phát, bật Hearover trong System Settings → Privacy & Security → Screen & System Audio Recording.")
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
            errorMessage = tr("No microphone access. Turn on Hearover in System Settings → Privacy & Security → Microphone.", "Chưa cấp quyền micro. Mở System Settings → Privacy & Security → Microphone và bật Hearover.")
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
            status = tr("Listening. Speak \(foreign.label) or \(home.label).", "Đang nghe. Bạn nói \(foreign.label.lowercasedFirst) hoặc \(home.label.lowercasedFirst).")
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
        case .home: lang = home
        case .auto:
            let detector = NLLanguageRecognizer()
            let known = [home, foreign].map { ($0, NLLanguage($0.code == "zh" ? "zh-Hans" : $0.code)) }
            detector.languageConstraints = known.map(\.1)
            detector.processString(text)
            lang = known.first { $0.1 == detector.dominantLanguage }?.0 ?? foreign
        }
        addEntry(entry(text, lang))
    }

    private func other(_ lang: Lang) -> Lang { lang == home ? foreign : home }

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
                let translated = try await ai.translate(text, from: lang, to: target, saving: time)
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
