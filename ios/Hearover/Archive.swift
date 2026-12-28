import Foundation

/// Các cuộc nói chuyện đã lưu: mỗi buổi là một file .jsonl trên máy, cùng định dạng với bản Mac và Windows.
@MainActor
final class Archive: ObservableObject {
    struct Line: Codable, Hashable {
        let start, end: Double
        let lang, text, target, translation: String
    }
    struct Session: Identifiable, Hashable {
        let url: URL
        let lines: [Line]
        var id: URL { url }
        var date: Date { Date(timeIntervalSince1970: lines[0].start) }
        var foreign: Lang { Lang(code: lines.lazy.map { $0.lang == "vi" ? $0.target : $0.lang }.first { $0 != "vi" } ?? "en") }
        /// Câu tiếng Việt cuối cùng.
        var preview: String { lines.last.map { $0.lang == "vi" ? $0.text : $0.translation } ?? "" }
    }

    @Published private(set) var sessions: [Session] = []
    private let folder: URL
    private var current: (url: URL, last: Double)?

    init(folder: URL = .documentsDirectory.appending(path: "transcripts")) {
        self.folder = folder
        try? FileManager.default.createDirectory(at: folder, withIntermediateDirectories: true)
        let files = (try? FileManager.default.contentsOfDirectory(at: folder, includingPropertiesForKeys: nil)) ?? []
        sessions = files.compactMap(Self.read).sorted { $0.date > $1.date }
    }

    func add(_ line: Line) {
        // Im lặng quá 20 phút thì tính là buổi khác.
        if current == nil || line.start - current!.last > 20 * 60 || !sessions.contains(where: { $0.url == current!.url }) {
            let format = DateFormatter()
            format.locale = Locale(identifier: "en_US_POSIX")
            format.dateFormat = "yyyy-MM-dd_HH-mm-ss"
            current = (folder.appending(path: format.string(from: Date(timeIntervalSince1970: line.start)) + ".jsonl"), line.end)
        }
        current!.last = line.end
        let url = current!.url
        let lines = (sessions.first { $0.url == url }?.lines ?? []) + [line]
        let text = lines.compactMap { try? JSONEncoder().encode($0) }.map { String(decoding: $0, as: UTF8.self) }.joined(separator: "\n") + "\n"
        try? text.write(to: url, atomically: true, encoding: .utf8)
        sessions.removeAll { $0.url == url }
        sessions.insert(Session(url: url, lines: lines), at: 0)
    }

    func delete(_ session: Session) {
        try? FileManager.default.removeItem(at: session.url)
        sessions.removeAll { $0.url == session.url }
    }

    /// Tìm được cả khi gõ không dấu.
    func sessions(matching query: String) -> [Session] {
        let query = query.trimmingCharacters(in: .whitespaces)
        return query.isEmpty ? sessions : sessions.filter { session in
            session.lines.contains { "\($0.text)\n\($0.translation)".range(of: query, options: [.caseInsensitive, .diacriticInsensitive]) != nil }
        }
    }

    static func text(_ session: Session) -> String {
        session.lines.map { "[\(clock($0.start))] \($0.text)\n\($0.translation)" }.joined(separator: "\n\n") + "\n"
    }

    static func clock(_ time: Double) -> String {
        Date(timeIntervalSince1970: time).formatted(.dateTime.hour(.twoDigits(amPM: .omitted)).minute(.twoDigits).second(.twoDigits))
    }

    private static func read(_ url: URL) -> Session? {
        guard let text = try? String(contentsOf: url, encoding: .utf8) else { return nil }
        let lines = text.split(separator: "\n").compactMap { try? JSONDecoder().decode(Line.self, from: Data($0.utf8)) }
        return lines.isEmpty ? nil : Session(url: url, lines: lines)
    }

    #if DEBUG
    func fillForScreenshots() {
        let day = Calendar.current.startOfDay(for: Date()).timeIntervalSince1970
        func session(_ at: Double, _ lang: String, _ lines: [(String, String, String)]) -> Session {
            Session(url: folder.appending(path: "\(at)"), lines: lines.enumerated().map { index, line in
                Line(start: day + at + Double(index) * 6, end: day + at + Double(index) * 6 + 3, lang: line.0, text: line.1, target: line.0 == "vi" ? lang : "vi", translation: line.2)
            })
        }
        sessions = [
            session(51_600, "th", [("th", "ห้องน้ำอยู่ที่ไหน", "Nhà vệ sinh ở đâu?"), ("vi", "Rẽ trái và đi thẳng.", "เลี้ยวซ้ายแล้วตรงไป")]),
            session(36_300, "en", [("en", "Please take off your shoes before going inside.", "Mời mọi người cởi giày trước khi vào bên trong.")]),
            session(-15_600, "ja", [("vi", "Cho tôi hai phần mì nóng nhé.", "温かい麺を二つください。")]),
        ]
    }
    #endif
}
