import AVFoundation
import Foundation

/// Cách app đọc bản dịch.
enum VoiceMode: String, CaseIterable, Identifiable {
    case parallel, turn, off

    var id: String { rawValue }
    var title: String {
        switch self {
        case .parallel: return tr("Parallel", "Song song")
        case .turn: return tr("Turn by turn", "Lần lượt")
        case .off: return tr("Off", "Tắt")
        }
    }
}

enum Voices {
    /// Ưu tiên giọng Premium/Enhanced nếu máy đã tải, không thì dùng giọng mặc định của hệ thống.
    static func best(for lang: Lang) -> AVSpeechSynthesisVoice? {
        AVSpeechSynthesisVoice.speechVoices()
            .filter { $0.language == lang.voiceCode && $0.quality != .default }
            .max { $0.quality.rawValue < $1.quality.rawValue }
            ?? AVSpeechSynthesisVoice(language: lang.voiceCode)
    }
}

/// Một đường phát giọng đọc. Ở chế độ song song nó gắn vào chính engine đang thu micro,
/// để bộ khử vọng biết cần loại tiếng nào.
@MainActor
final class VoiceTrack {
    let format = AVAudioFormat(standardFormatWithSampleRate: 48_000, channels: 1)!
    private let engine: AVAudioEngine
    private let node = AVAudioPlayerNode()
    private let pitch = AVAudioUnitTimePitch()
    private let synthesizer = AVSpeechSynthesizer()

    init(engine: AVAudioEngine) {
        self.engine = engine
        engine.attach(node)
        engine.attach(pitch)
    }

    func connect() {
        engine.connect(node, to: pitch, format: format)
        engine.connect(pitch, to: engine.mainMixerNode, format: format)
    }

    func disconnect() {
        engine.disconnectNodeOutput(node)
        engine.disconnectNodeOutput(pitch)
    }

    func stop() { node.stop() }

    /// Câu đã phải chờ càng lâu thì đọc càng nhanh để đuổi kịp người nói (không đổi cao độ).
    func setRate(base: Float, waited: TimeInterval) {
        pitch.rate = min(base + Float(max(waited, 0)) * 0.08, max(base, 1.3))
    }

    /// Phát ngay từng đoạn nhận được, trả về khi đã đọc xong. `false` nếu không có âm thanh nào.
    func play(_ chunks: AsyncStream<AVAudioPCMBuffer>, onStart: () -> Void) async -> Bool {
        var started = false
        for await chunk in chunks {
            guard !Task.isCancelled, engine.isRunning else { return started }
            node.scheduleBuffer(chunk, completionHandler: nil)
            if !started {
                started = true
                onStart()
                node.play()
            }
        }
        guard started, !Task.isCancelled, engine.isRunning,
              let tail = AVAudioPCMBuffer(pcmFormat: format, frameCapacity: 960), let data = tail.floatChannelData else { return started }
        tail.frameLength = 960
        data[0].update(repeating: 0, count: 960)
        await withCheckedContinuation { (continuation: CheckedContinuation<Void, Never>) in
            node.scheduleBuffer(tail, completionCallbackType: .dataPlayedBack) { _ in continuation.resume() }
        }
        return true
    }

    /// Đọc bằng giọng có sẵn của macOS.
    func appleVoice(_ text: String, lang: Lang) async -> AsyncStream<AVAudioPCMBuffer> {
        let buffer = await render(text, lang: lang)
        return AsyncStream { continuation in
            if let buffer { continuation.yield(buffer) }
            continuation.finish()
        }
    }

    /// Tổng hợp cả câu thành một buffer mono 48 kHz.
    private func render(_ text: String, lang: Lang) async -> AVAudioPCMBuffer? {
        let speech = AVSpeechUtterance(string: text)
        speech.voice = Voices.best(for: lang)
        let chunks: [AVAudioPCMBuffer] = await withCheckedContinuation { continuation in
            var collected: [AVAudioPCMBuffer] = []
            var finished = false
            synthesizer.write(speech) { buffer in
                guard !finished else { return }
                if let pcm = buffer as? AVAudioPCMBuffer, pcm.frameLength > 0 {
                    collected.append(pcm)
                } else {
                    // Buffer rỗng báo hết câu.
                    finished = true
                    continuation.resume(returning: collected)
                }
            }
        }
        return convert(chunks)
    }

    private func convert(_ chunks: [AVAudioPCMBuffer]) -> AVAudioPCMBuffer? {
        guard let source = chunks.first?.format, let converter = AVAudioConverter(from: source, to: format) else { return nil }
        let frames = chunks.reduce(0.0) { $0 + Double($1.frameLength) }
        let capacity = AVAudioFrameCount(frames * format.sampleRate / source.sampleRate) + 4096
        guard let output = AVAudioPCMBuffer(pcmFormat: format, frameCapacity: capacity) else { return nil }
        var index = 0
        var error: NSError?
        converter.convert(to: output, error: &error) { _, status in
            guard index < chunks.count else {
                status.pointee = .endOfStream
                return nil
            }
            status.pointee = .haveData
            index += 1
            return chunks[index - 1]
        }
        return error == nil && output.frameLength > 0 ? output : nil
    }
}

/// Lớp chặn thứ hai sau khử vọng: bỏ câu nghe được nếu nó chính là câu máy vừa đọc.
struct EchoGuard {
    private struct Spoken {
        let words: [String]
        let lang: Lang
        let start: Date
        var end: Date?
    }

    private var spoken: [Spoken] = []

    mutating func began(_ text: String, lang: Lang, at date: Date = Date()) {
        spoken.append(Spoken(words: Self.words(text, lang), lang: lang, start: date))
        if spoken.count > 10 { spoken.removeFirst() }
    }

    mutating func ended(at date: Date = Date()) {
        for index in spoken.indices where spoken[index].end == nil { spoken[index].end = date }
    }

    /// Chỉ so với những câu máy đọc trong lúc câu này đang được thu.
    func isEcho(_ text: String, lang: Lang, from start: Date, to end: Date) -> Bool {
        let heard = Self.words(text, lang)
        guard !heard.isEmpty else { return false }
        return spoken.contains { item in
            guard item.lang == lang, item.start <= end, (item.end ?? end).addingTimeInterval(1) >= start else { return false }
            if heard.count < 3 { return heard == item.words }
            let vocabulary = Set(item.words)
            let hits = heard.filter(vocabulary.contains).count
            return Double(hits) / Double(heard.count) >= 0.75
        }
    }

    private static func words(_ text: String, _ lang: Lang) -> [String] {
        // Tiếng viết liền không tách được từ, so theo từng chữ.
        if ["zh", "ja", "th"].contains(lang.code) { return text.filter(\.isLetter).map(String.init) }
        return text.lowercased().components(separatedBy: CharacterSet.alphanumerics.inverted).filter { !$0.isEmpty }
    }
}

/// Khi bật khử vọng, micro trên macOS trả về nhiều kênh; Speech chỉ cần kênh đầu (kênh đã xử lý).
func firstChannel(of buffer: AVAudioPCMBuffer) -> AVAudioPCMBuffer {
    guard buffer.format.channelCount > 1, let input = buffer.floatChannelData,
          let mono = AVAudioFormat(standardFormatWithSampleRate: buffer.format.sampleRate, channels: 1),
          let output = AVAudioPCMBuffer(pcmFormat: mono, frameCapacity: buffer.frameLength),
          let target = output.floatChannelData else { return buffer }
    output.frameLength = buffer.frameLength
    let stride = buffer.stride
    for frame in 0..<Int(buffer.frameLength) { target[0][frame] = input[0][frame * stride] }
    return output
}
