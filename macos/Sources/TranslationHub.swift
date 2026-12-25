import Foundation
import Translation

/// Cầu nối giữa view model và TranslationSession, chỉ cho Anh ↔ Việt.
/// Trên macOS 15, session chỉ lấy được qua `.translationTask` của SwiftUI, nên view giữ session
/// và phục vụ các yêu cầu dịch được đẩy vào hàng đợi ở đây.
final class TranslationHub: @unchecked Sendable {
    struct Job {
        let text: String
        let reply: (Result<String, Error>) -> Void
    }

    private var streams: [Lang: AsyncStream<Job>] = [:]
    private var continuations: [Lang: AsyncStream<Job>.Continuation] = [:]

    init() {
        for lang in [Lang.en, .vi] {
            let (stream, continuation) = AsyncStream<Job>.makeStream()
            streams[lang] = stream
            continuations[lang] = continuation
        }
    }

    /// Dịch `text` từ `source` sang ngôn ngữ còn lại.
    func translate(_ text: String, from source: Lang) async throws -> String {
        try await withCheckedThrowingContinuation { continuation in
            guard let jobs = continuations[source] else { return continuation.resume(throwing: LocalAI.TranslationFailed()) }
            jobs.yield(Job(text: text) { continuation.resume(with: $0) })
        }
    }

    /// Chạy suốt vòng đời của view: tải model nếu thiếu rồi xử lý lần lượt từng yêu cầu.
    func serve(_ source: Lang, session: TranslationSession, onPrepareError: @escaping (String) -> Void) async {
        do {
            try await session.prepareTranslation()
        } catch {
            onPrepareError(error.localizedDescription)
        }
        guard let stream = streams[source] else { return }
        for await job in stream {
            do {
                let response = try await session.translate(job.text)
                job.reply(.success(response.targetText))
            } catch {
                job.reply(.failure(error))
            }
        }
    }
}
