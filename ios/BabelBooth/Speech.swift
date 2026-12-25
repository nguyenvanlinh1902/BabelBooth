import AVFoundation
import Speech

/// Một lần nói, từ lúc có tiếng tới lúc ngừng. Nghe bằng mọi tiếng đang chờ rồi giữ tiếng khớp nhất.
/// Tiếng trong `local` do `Ears` nghe trên máy, tiếng trong `apple` do bộ nghe của iOS.
@MainActor
final class Utterance {
    struct Guess { var text = "", confidence = 0.0, isFinal = false }

    let start = Date()
    private(set) var guesses: [Lang: Guess] = [:]
    private(set) var error: Error?
    var onChange: (() -> Void)?
    private let local: [Lang]
    private var requests: [SFSpeechAudioBufferRecognitionRequest] = []
    private var tasks: [SFSpeechRecognitionTask] = []
    private var converter: AVAudioConverter?
    private var samples: [Float] = []
    private var previewed = 0
    private var preview: Task<Void, Never>?

    init(apple: [Lang: SFSpeechRecognizer], local: [Lang]) {
        self.local = local
        for (lang, recognizer) in apple {
            let request = SFSpeechAudioBufferRecognitionRequest()
            request.shouldReportPartialResults = true
            request.addsPunctuation = true
            request.requiresOnDeviceRecognition = recognizer.supportsOnDeviceRecognition
            requests.append(request)
            guesses[lang] = Guess()
            tasks.append(recognizer.recognitionTask(with: request) { [weak self] result, error in
                let text = result?.bestTranscription.formattedString
                let isFinal = result?.isFinal ?? false || error != nil
                Task { @MainActor in
                    guard let self else { return }
                    if let text, !text.isEmpty { self.guesses[lang]?.text = text }
                    if isFinal { self.guesses[lang]?.isFinal = true }
                    if let error { self.error = error }
                    self.onChange?()
                }
            })
        }
    }

    func append(_ buffer: AVAudioPCMBuffer) {
        requests.forEach { $0.append(buffer) }
        guard !local.isEmpty else { return }
        resample(buffer)
        // Bộ nghe trên máy cần cả đoạn, nên cứ thêm 0,8 giây thì nghe lại từ đầu để hiện chữ dần.
        guard preview == nil, samples.count - previewed > Int(Ears.rate * 0.8) else { return }
        previewed = samples.count
        preview = Task {
            await listen()
            preview = nil
            onChange?()
        }
    }

    private func listen() async {
        let samples = samples
        for lang in local {
            let heard = await Ears.shared.hear(samples, as: lang)
            guard !Task.isCancelled else { return }
            guesses[lang] = Guess(text: heard.text, confidence: heard.confidence)
        }
    }

    /// Hết câu: nghe lại cả đoạn, và đợi bộ nghe của iOS chốt nhưng không quá vài giây.
    func finish() async -> (Lang, String)? {
        requests.forEach { $0.endAudio() }
        await preview?.value
        await listen()
        // Đã chắc là tiếng Việt thì không cần đợi tiếng kia.
        for _ in 0..<30 where !isSureVietnamese && !guesses.allSatisfy({ local.contains($0.key) || $0.value.isFinal }) { try? await Task.sleep(for: .milliseconds(100)) }
        let best = best
        cancel()
        return best
    }

    func cancel() {
        tasks.forEach { $0.cancel() }
        preview?.cancel()
        onChange = nil
    }

    private var isSureVietnamese: Bool { guesses[.vi].map { $0.confidence > Ears.sureVietnamese } ?? false }

    /// Bộ nghe của mỗi tiếng luôn cố viết ra gì đó, kể cả khi nghe nhầm tiếng, nên lấy độ tự tin của bộ tiếng Việt để phân xử.
    var best: (Lang, String)? {
        let lang = isSureVietnamese ? Lang.vi : guesses.keys.first { $0 != .vi }
        return lang.flatMap { lang in guesses[lang].flatMap { $0.text.isEmpty ? nil : (lang, $0.text) } }
    }

    private func resample(_ buffer: AVAudioPCMBuffer) {
        guard let format = AVAudioFormat(standardFormatWithSampleRate: Ears.rate, channels: 1) else { return }
        if converter == nil { converter = AVAudioConverter(from: buffer.format, to: format) }
        let capacity = AVAudioFrameCount(Double(buffer.frameLength) * Ears.rate / buffer.format.sampleRate) + 64
        guard let converter, let output = AVAudioPCMBuffer(pcmFormat: format, frameCapacity: capacity) else { return }
        var given = false
        converter.convert(to: output, error: nil) { _, status in
            status.pointee = given ? .noDataNow : .haveData
            defer { given = true }
            return given ? nil : buffer
        }
        if let data = output.floatChannelData { samples += UnsafeBufferPointer(start: data[0], count: Int(output.frameLength)) }
    }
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
