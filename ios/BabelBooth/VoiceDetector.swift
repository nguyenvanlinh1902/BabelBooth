import AVFoundation
import SoundAnalysis

/// Phân biệt tiếng người với còi xe, máy nổ, nhạc… bằng bộ nhận âm thanh có sẵn của Apple, chạy ngay trên máy.
/// Gọi từ một luồng duy nhất (luồng thu âm).
final class VoiceDetector: NSObject, SNResultsObserving, @unchecked Sendable {
    /// Còi xe và tiếng đường chỉ lên tới khoảng 0,2; có người nói thì hầu hết trên 0,3 dù rất ồn.
    static let threshold = 0.33
    /// Khả năng đang có người nói, tính trên khoảng nửa giây gần nhất. nil nếu máy không chạy được bộ nhận.
    private(set) var confidence: Double?
    private var analyzer: SNAudioStreamAnalyzer?
    private var position: AVAudioFramePosition = 0

    init(format: AVAudioFormat) {
        super.init()
        guard let request = try? SNClassifySoundRequest(classifierIdentifier: .version1) else { return }
        request.windowDuration = CMTime(seconds: 0.5, preferredTimescale: 1_000)
        request.overlapFactor = 0.6
        let analyzer = SNAudioStreamAnalyzer(format: format)
        guard (try? analyzer.add(request, withObserver: self)) != nil else { return }
        self.analyzer = analyzer
        confidence = 0
    }

    func append(_ buffer: AVAudioPCMBuffer) {
        analyzer?.analyze(buffer, atAudioFramePosition: position)
        position += AVAudioFramePosition(buffer.frameLength)
    }

    func request(_ request: SNRequest, didProduce result: SNResult) {
        guard let result = result as? SNClassificationResult else { return }
        confidence = result.classification(forIdentifier: "speech")?.confidence ?? 0
    }

    func request(_ request: SNRequest, didFailWithError error: Error) { confidence = nil }
}
