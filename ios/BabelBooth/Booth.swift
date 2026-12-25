import AVFoundation
import Speech
import SwiftUI
import Translation

/// Hai cách dùng: nói chuyện hai chiều, hoặc nghe một người nói tiếng nước ngoài.
enum Activity { case talk, listen }

/// Nghe, dịch rồi đọc.
@MainActor
final class Booth: ObservableObject {
    @Published private(set) var activity: Activity?
    @Published private(set) var entries: [Entry] = []
    @Published private(set) var partial = ""
    @Published private(set) var levels = [Double](repeating: 0, count: Meter.count)
    @Published private(set) var isReading = false
    @Published var errorMessage: String?
    @Published private(set) var foreign = Lang(code: UserDefaults.standard.string(forKey: "foreign") ?? "en")
    @Published var readsAloud = UserDefaults.standard.object(forKey: "readsAloud") as? Bool ?? true {
        didSet {
            UserDefaults.standard.set(readsAloud, forKey: "readsAloud")
            if !readsAloud { reader.stop() }
        }
    }

    let translator = Translator()
    let archive = Archive()
    private let microphone = Microphone()
    private let reader = Reader()
    private var recognizers: [Lang: SFSpeechRecognizer] = [:]
    private var utterance: Utterance?
    private var lastVoice = Date.distantPast
    private var earlier: [AVAudioPCMBuffer] = []
    private var interruption: NSObjectProtocol?

    init() {
        reader.onIdle = { [weak self] in
            self?.isReading = false
            self?.lastVoice = .distantPast
        }
        microphone.onBuffer = { [weak self] in self?.hear($0, $1, voice: $2) }
        interruption = NotificationCenter.default.addObserver(forName: AVAudioSession.interruptionNotification, object: nil, queue: .main) { [weak self] note in
            guard note.userInfo?[AVAudioSessionInterruptionTypeKey] as? UInt == AVAudioSession.InterruptionType.began.rawValue else { return }
            MainActor.assumeIsolated { self?.stop() }  // có cuộc gọi tới
        }
    }

    func choose(_ lang: Lang) {
        guard lang != foreign else { return }
        stop()
        foreign = lang
        UserDefaults.standard.set(lang.code, forKey: "foreign")
    }

    func toggle(_ wanted: Activity) {
        activity == wanted ? stop() : start(wanted)
    }

    func start(_ wanted: Activity) {
        stop()
        errorMessage = nil
        activity = wanted
        Task {
            guard await Self.allowed() else {
                stop()
                errorMessage = tr("BabelBooth needs the microphone and speech recognition. Turn both on in Settings → Apps → BabelBooth.", "BabelBooth cần quyền micro và nhận dạng giọng nói. Bật cả hai trong Cài đặt → Ứng dụng → BabelBooth.")
                return
            }
            guard activity == wanted else { return }
            let langs = wanted == .talk ? [foreign, .vi] : [foreign]
            recognizers = langs.reduce(into: [:]) { $0[$1] = SFSpeechRecognizer(locale: Locale(identifier: $1.voiceCode)) }
            guard recognizers.count == langs.count, recognizers.values.allSatisfy(\.isAvailable) else {
                stop()
                errorMessage = tr("Speech recognition is unavailable. Check the internet connection.", "Chưa nghe được. Kiểm tra lại kết nối mạng.")
                return
            }
            do {
                try microphone.start()
                UIApplication.shared.isIdleTimerDisabled = true
            } catch {
                stop()
                errorMessage = error.localizedDescription
            }
        }
    }

    func stop() {
        guard activity != nil else { return }
        activity = nil
        utterance?.cancel()
        utterance = nil
        earlier.removeAll()
        partial = ""
        levels = Array(repeating: 0, count: Meter.count)
        reader.stop()
        isReading = false
        microphone.stop()
        UIApplication.shared.isIdleTimerDisabled = false
    }

    private static func allowed() async -> Bool {
        guard await AVAudioApplication.requestRecordPermission() else { return false }
        return await withCheckedContinuation { reply in SFSpeechRecognizer.requestAuthorization { reply.resume(returning: $0 == .authorized) } }
    }

    // MARK: - Nghe

    private func hear(_ buffer: AVAudioPCMBuffer, _ level: Double, voice: Bool) {
        guard activity != nil else { return }
        // Khi nói chuyện thì đọc xong mới nghe tiếp, để không dịch lại chính giọng máy.
        if activity == .talk, isReading { return earlier.removeAll() }
        levels = Array((levels + [level]).suffix(Meter.count))
        let now = Date()
        if voice { lastVoice = now }
        if utterance == nil, voice { begin() }
        guard let utterance else {
            // Nhận ra tiếng người chậm chừng nửa giây, nên giữ lại một giây trước đó để không mất từ đầu.
            earlier.append(buffer)
            while earlier.reduce(0, { $0 + Double($1.frameLength) / $1.format.sampleRate }) > 1 { earlier.removeFirst() }
            return
        }
        utterance.append(buffer)
        // Ngừng 0,8 giây là hết câu; nói mãi không ngừng thì cứ 20 giây cắt một lần.
        if now.timeIntervalSince(lastVoice) > 0.8 || now.timeIntervalSince(utterance.start) > 20 { end(utterance) }
    }

    private func begin() {
        let new = Utterance(recognizers: recognizers)
        new.onChange = { [weak self, weak new] in
            guard let self, self.utterance === new else { return }
            self.partial = new?.best?.1 ?? ""
        }
        earlier.forEach(new.append)
        earlier.removeAll()
        utterance = new
    }

    private func end(_ finished: Utterance) {
        utterance = nil
        Task {
            let heard = await finished.finish()
            if utterance == nil { partial = "" }
            guard activity != nil else { return }
            if let (lang, text) = heard {
                await add(text, lang, finished.start)
            } else if let error = finished.error as NSError?, error.domain != "kAFAssistantErrorDomain" {
                errorMessage = error.localizedDescription
            }
        }
    }

    private func add(_ text: String, _ lang: Lang, _ start: Date) async {
        let target = lang == .vi ? foreign : .vi
        let entry = Entry(lang: lang, target: target, text: text, time: start.timeIntervalSince1970...Date().timeIntervalSince1970)
        entries.append(entry)
        if entries.count > 200 { entries.removeFirst(entries.count - 200) }
        do {
            let translation = try await translator.translate(text, from: lang, to: target)
            if let index = entries.firstIndex(where: { $0.id == entry.id }) { entries[index].translation = translation }
            archive.add(.init(start: start.timeIntervalSince1970, end: Date().timeIntervalSince1970, lang: lang.code, text: text, target: target.code, translation: translation))
            if readsAloud, activity != nil { say(translation, in: target) }
        } catch {
            if let index = entries.firstIndex(where: { $0.id == entry.id }) {
                entries[index].error = tr("Could not translate. Open Languages and download this language.", "Chưa dịch được. Mở Ngôn ngữ rồi tải tiếng này về.")
            }
        }
    }

    func say(_ text: String, in lang: Lang) {
        guard Reader.voice(for: lang) != nil else { return }
        isReading = true
        reader.say(text, in: lang)
    }

    func clear() { entries.removeAll() }

    #if DEBUG
    /// Dữ liệu mẫu để chụp màn hình trên máy ảo, vốn không có micro và bộ dịch.
    func fillForScreenshots(_ shown: Activity?) {
        foreign = Lang(code: shown == .listen ? "en" : "th")
        activity = shown
        func line(_ lang: Lang, _ text: String, _ translation: String) -> Entry {
            var entry = Entry(lang: lang, target: lang == .vi ? foreign : .vi, text: text)
            entry.translation = translation
            return entry
        }
        entries = shown == .listen ? [
            line(foreign, "This temple was built in the 14th century.", "Ngôi đền này được xây dựng vào thế kỷ thứ 14."),
            line(foreign, "Please keep quiet when you walk through the main gate.", "Xin giữ yên lặng khi đi qua cổng chính."),
            line(foreign, "Please take off your shoes before going inside.", "Mời mọi người cởi giày trước khi vào bên trong."),
        ] : [line(foreign, "ห้องน้ำอยู่ที่ไหน", "Nhà vệ sinh ở đâu?")]
        partial = shown == .listen ? "The main hall was rebuilt after" : ""
        levels = (0..<Meter.count).map { [0, 0.1, 0.5, 0.9, 0.3, 0.7, 1, 0.2, 0.4][$0 % 9] }
    }
    #endif
}

/// Trên iOS 18, bộ dịch offline của Apple chỉ lấy được qua `.translationTask` của SwiftUI,
/// nên màn hình chính giữ hai chiều dịch và phục vụ các câu được xếp hàng ở đây.
@MainActor
final class Translator: ObservableObject {
    private struct Job {
        let text: String
        let reply: CheckedContinuation<String, Error>
    }
    struct NotReady: Error {}

    private var queues: [Lang: AsyncStream<Job>.Continuation] = [:]

    func translate(_ text: String, from source: Lang, to target: Lang) async throws -> String {
        try await withCheckedThrowingContinuation { reply in
            guard let queue = queues[source], case .enqueued = queue.yield(Job(text: text, reply: reply)) else {
                return reply.resume(throwing: NotReady())
            }
        }
    }

    func serve(_ source: Lang, _ session: TranslationSession) async {
        let (jobs, queue) = AsyncStream<Job>.makeStream()
        queues[source] = queue
        for await job in jobs {
            do {
                job.reply.resume(returning: try await session.translate(job.text).targetText)
            } catch {
                job.reply.resume(throwing: error)
            }
        }
    }
}

struct TranslationHost: View {
    @EnvironmentObject private var booth: Booth

    var body: some View {
        ZStack {
            direction(booth.foreign, .vi)
            direction(.vi, booth.foreign)
        }
        .id(booth.foreign)
        .accessibilityHidden(true)
    }

    private func direction(_ source: Lang, _ target: Lang) -> some View {
        Color.clear.translationTask(source: source.language, target: target.language) { session in
            await booth.translator.serve(source, session)
        }
    }
}
