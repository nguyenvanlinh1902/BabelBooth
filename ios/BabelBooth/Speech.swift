import AVFoundation
import NaturalLanguage
import Speech

/// Một lần nói, từ lúc có tiếng tới lúc ngừng. Nghe bằng mọi tiếng đang chờ rồi giữ tiếng khớp nhất.
@MainActor
final class Utterance {
    struct Guess { var text = "", confidence = 0.0, isFinal = false }

    let start = Date()
    private(set) var guesses: [Lang: Guess] = [:]
    private var requests: [Lang: SFSpeechAudioBufferRecognitionRequest] = [:]
    private var tasks: [SFSpeechRecognitionTask] = []
    private(set) var error: Error?
    var onChange: (() -> Void)?

    init(recognizers: [Lang: SFSpeechRecognizer]) {
        for (lang, recognizer) in recognizers {
            let request = SFSpeechAudioBufferRecognitionRequest()
            request.shouldReportPartialResults = true
            request.addsPunctuation = true
            request.requiresOnDeviceRecognition = recognizer.supportsOnDeviceRecognition
            requests[lang] = request
            guesses[lang] = Guess()
            tasks.append(recognizer.recognitionTask(with: request) { [weak self] result, error in
                let text = result?.bestTranscription.formattedString
                let segments = result?.bestTranscription.segments.map { Double($0.confidence) } ?? []
                let isFinal = result?.isFinal ?? false || error != nil
                Task { @MainActor in
                    guard let self else { return }
                    if let text, !text.isEmpty { self.guesses[lang]?.text = text }
                    if !segments.isEmpty { self.guesses[lang]?.confidence = segments.reduce(0, +) / Double(segments.count) }
                    if isFinal { self.guesses[lang]?.isFinal = true }
                    if let error { self.error = error }
                    self.onChange?()
                }
            })
        }
    }

    func append(_ buffer: AVAudioPCMBuffer) { requests.values.forEach { $0.append(buffer) } }

    /// Hết câu: đợi các bộ nghe chốt, nhưng không quá vài giây.
    func finish() async -> (Lang, String)? {
        requests.values.forEach { $0.endAudio() }
        for _ in 0..<30 where !guesses.values.allSatisfy(\.isFinal) { try? await Task.sleep(for: .milliseconds(100)) }
        cancel()
        return best
    }

    func cancel() {
        tasks.forEach { $0.cancel() }
        onChange = nil
    }

    var best: (Lang, String)? { Self.pick(guesses) }

    /// Bộ nghe của mỗi tiếng luôn cố viết ra gì đó, kể cả khi nghe nhầm tiếng. Câu đúng thường vừa được bộ nghe
    /// tin hơn, vừa đọc lên giống tiếng của nó.
    nonisolated static func pick(_ guesses: [Lang: Guess]) -> (Lang, String)? {
        let heard = guesses.filter { !$0.value.text.isEmpty }
        guard heard.count > 1 else { return heard.first.map { ($0.key, $0.value.text) } }
        func score(_ lang: Lang, _ guess: Guess) -> Double {
            let detector = NLLanguageRecognizer()
            detector.languageConstraints = heard.keys.map(\.natural)
            detector.processString(guess.text)
            let fits = detector.languageHypotheses(withMaximum: heard.count)[lang.natural] ?? 0
            // Độ tin là 0 khi bộ nghe chưa chốt.
            return max(guess.confidence, 0.05) * (0.2 + fits)
        }
        return heard.max { score($0.key, $0.value) < score($1.key, $1.value) }.map { ($0.key, $0.value.text) }
    }
}

extension Lang {
    var natural: NLLanguage { NLLanguage(code == "zh" ? "zh-Hans" : code) }
}

/// Mở micro, chia tiếng nói thành từng lần nói theo khoảng lặng.
final class Microphone: @unchecked Sendable {
    private let engine = AVAudioEngine()
    /// Gọi trên main: đoạn âm thanh, độ to (0–1) và có người đang nói không.
    var onBuffer: (@MainActor (AVAudioPCMBuffer, Double, Bool) -> Void)?

    func start() throws {
        let session = AVAudioSession.sharedInstance()
        // Mặc định đọc ra loa ngoài; cắm hay nối tai nghe thì iOS tự chuyển sang tai nghe.
        try session.setCategory(.playAndRecord, mode: .default, options: [.defaultToSpeaker, .allowBluetooth, .allowBluetoothA2DP])
        try session.setActive(true)
        let input = engine.inputNode
        // Khử tiếng của chính máy khi vừa đọc vừa nghe, và lọc bớt tiếng ồn đều đều. Máy ảo không có, khi đó vẫn nghe bình thường.
        try? input.setVoiceProcessingEnabled(true)
        let format = input.outputFormat(forBus: 0)
        guard format.sampleRate > 0, format.channelCount > 0 else { throw NoMicrophone() }
        var detector: VoiceDetector?  // chỉ dùng trong luồng thu âm
        input.removeTap(onBus: 0)
        input.installTap(onBus: 0, bufferSize: 4_096, format: format) { [weak self] buffer, _ in
            guard let self, let mono = Self.mono(buffer) else { return }
            let level = Self.level(mono)
            if detector == nil { detector = VoiceDetector(format: mono.format) }
            detector?.append(mono)
            let voice = detector?.confidence.map { $0 > VoiceDetector.threshold } ?? (level > 0.25)
            DispatchQueue.main.async { MainActor.assumeIsolated { self.onBuffer?(mono, level, voice) } }
        }
        engine.prepare()
        try engine.start()
    }

    func stop() {
        engine.inputNode.removeTap(onBus: 0)
        engine.stop()
        try? AVAudioSession.sharedInstance().setActive(false, options: .notifyOthersOnDeactivation)
    }

    struct NoMicrophone: LocalizedError {
        var errorDescription: String? { tr("No microphone found.", "Không tìm thấy micro.") }
    }

    /// Khi khử vọng, iOS trả về nhiều kênh nhưng chỉ kênh đầu là tiếng nói.
    private static func mono(_ buffer: AVAudioPCMBuffer) -> AVAudioPCMBuffer? {
        guard let source = buffer.floatChannelData,
              let format = AVAudioFormat(standardFormatWithSampleRate: buffer.format.sampleRate, channels: 1),
              let copy = AVAudioPCMBuffer(pcmFormat: format, frameCapacity: buffer.frameLength), let target = copy.floatChannelData else { return nil }
        copy.frameLength = buffer.frameLength
        target[0].update(from: source[0], count: Int(buffer.frameLength))
        return copy
    }

    /// -40 dB trở xuống coi như im lặng.
    private static func level(_ buffer: AVAudioPCMBuffer) -> Double {
        guard let samples = buffer.floatChannelData?[0], buffer.frameLength > 0 else { return 0 }
        let power = (0..<Int(buffer.frameLength)).reduce(0.0) { $0 + Double(samples[$1] * samples[$1]) } / Double(buffer.frameLength)
        return max(0, min(1, 1 + log10(max(power, 1e-9)) / 4))
    }
}

/// Đọc bản dịch bằng giọng có sẵn của iPhone, không cần mạng.
@MainActor
final class Reader: NSObject, AVSpeechSynthesizerDelegate {
    private let synthesizer = AVSpeechSynthesizer()
    var onIdle: (() -> Void)?
    var isSpeaking: Bool { synthesizer.isSpeaking }

    override init() {
        super.init()
        synthesizer.delegate = self
    }

    static func voice(for lang: Lang) -> AVSpeechSynthesisVoice? {
        AVSpeechSynthesisVoice.speechVoices()
            .filter { $0.language.hasPrefix(lang.code) }
            .max { ($0.quality.rawValue, $0.language == lang.voiceCode ? 1 : 0) < ($1.quality.rawValue, $1.language == lang.voiceCode ? 1 : 0) }
    }

    func say(_ text: String, in lang: Lang) {
        guard let voice = Self.voice(for: lang) else { return }
        let utterance = AVSpeechUtterance(string: text)
        utterance.voice = voice
        synthesizer.speak(utterance)
    }

    func stop() { synthesizer.stopSpeaking(at: .immediate) }

    nonisolated func speechSynthesizer(_ synthesizer: AVSpeechSynthesizer, didFinish utterance: AVSpeechUtterance) { ended() }
    nonisolated func speechSynthesizer(_ synthesizer: AVSpeechSynthesizer, didCancel utterance: AVSpeechUtterance) { ended() }
    private nonisolated func ended() {
        Task { @MainActor in if !self.synthesizer.isSpeaking { self.onIdle?() } }
    }
}
