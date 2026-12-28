import AppKit
import SwiftUI

/// Xem lại, tìm, xuất và xoá phụ đề của các buổi trước.
struct TranscriptsView: View {
    @ObservedObject var interpreter: Interpreter
    @ObservedObject var ai: LocalAI
    @State private var query = ""
    @State private var sessions: [LocalAI.Session] = []
    @State private var selected: LocalAI.Session.ID?
    @State private var blocks: [String] = []
    @State private var deleting: [LocalAI.Session] = []
    @State private var error: String?

    private var session: LocalAI.Session? { sessions.first { $0.id == selected } }

    var body: some View {
        VStack(alignment: .leading, spacing: 14) {
            HStack {
                PageTitle(tr("Transcripts", "Bản ghi"))
                Spacer()
                Button(tr("Delete all…", "Xoá hết…")) { Task { deleting = await ai.sessions(matching: "", home: interpreter.home) } }
                    .buttonStyle(PillButton())
                    .disabled(sessions.isEmpty)
                    .opacity(sessions.isEmpty ? 0.4 : 1)
            }
            SearchField(prompt: tr("Search transcripts", "Tìm trong bản ghi"), text: $query)
            if !interpreter.savesTranscripts {
                Text(tr("Saving is off. Turn it on in Settings.", "Đang tắt tự lưu. Bật lại trong Cài đặt.")).foregroundStyle(Theme.inkSoft)
            }
            if sessions.isEmpty {
                Text(query.isEmpty ? tr("Nothing saved yet. Conversations appear here by themselves.", "Chưa có gì. App dịch câu nào thì tự lưu câu đó vào đây.") : tr("No match", "Không thấy"))
                    .foregroundStyle(Theme.inkSoft)
                    .frame(maxWidth: .infinity, maxHeight: .infinity)
            } else {
                list
            }
        }
        .padding([.horizontal, .top], 28)
        .task(id: "\(query)|\(ai.state)|\(interpreter.entries.last?.translation ?? "")") { await reload() }
        .task(id: "\(selected ?? "")|\(session?.count ?? 0)") { await open() }
        .confirmationDialog(
            deleting.count == 1 ? tr("Delete this session?", "Xoá buổi này?") : tr("Delete all \(deleting.count) sessions?", "Xoá cả \(deleting.count) buổi?"),
            isPresented: Binding(get: { !deleting.isEmpty }, set: { if !$0 { deleting = [] } })
        ) {
            Button(tr("Delete", "Xoá"), role: .destructive) {
                let chosen = deleting
                Task {
                    await ai.delete(chosen)
                    await reload()
                }
            }
        } message: {
            Text(tr("This cannot be undone.", "Xoá rồi không lấy lại được."))
        }
    }

    private var days: [(day: Date, sessions: [LocalAI.Session])] {
        Dictionary(grouping: sessions) { Calendar.current.startOfDay(for: $0.date) }.sorted { $0.key > $1.key }.map { ($0.key, $0.value) }
    }

    private var list: some View {
        ScrollView {
            LazyVStack(alignment: .leading, spacing: 0) {
                ForEach(days, id: \.day) { day, sessions in
                    Text(name(of: day)).font(Theme.font(16, .bold)).padding(.top, 10).padding(.bottom, 6).accessibilityAddTraits(.isHeader)
                    ForEach(sessions) { session in
                        Rectangle().fill(Theme.line).frame(height: 1)
                        row(session)
                        if session.id == selected { detail(session) }
                    }
                }
            }
            .padding(.bottom, 24)
        }
    }

    private func name(of day: Date) -> String {
        if Calendar.current.isDateInToday(day) { return tr("Today", "Hôm nay") }
        if Calendar.current.isDateInYesterday(day) { return tr("Yesterday", "Hôm qua") }
        return day.formatted(.dateTime.weekday(.wide).day().month(.wide).year().locale(Locale(identifier: tr("en", "vi"))))
    }

    /// Tiếng của người đối diện trong buổi, để hiện cờ và cặp tiếng.
    private func foreign(_ session: LocalAI.Session) -> Lang { Lang(code: session.langs.first { $0 != interpreter.home.code } ?? interpreter.foreign.code) }

    private func row(_ session: LocalAI.Session) -> some View {
        Button { selected = selected == session.id ? nil : session.id } label: {
            HStack(spacing: 14) {
                Flag(lang: foreign(session), size: 34)
                VStack(alignment: .leading, spacing: 3) {
                    Text(session.langs.map { Lang(code: $0).name }.joined(separator: " ⇄ ")).font(Theme.font(15, .semibold))
                    Text(session.preview).foregroundStyle(Theme.inkSoft).lineLimit(1)
                }
                Spacer()
                Text(summary(session)).font(Theme.font(13)).monospacedDigit()
                Image(systemName: selected == session.id ? "chevron.up" : "chevron.down").font(.system(size: 11, weight: .bold)).accessibilityHidden(true)
            }
            .padding(.vertical, 12)
            .contentShape(Rectangle())
        }
        .buttonStyle(.plain)
        .accessibilityValue(selected == session.id ? tr("Open", "Đang mở") : tr("Closed", "Đang đóng"))
    }

    private func detail(_ session: LocalAI.Session) -> some View {
        VStack(alignment: .leading, spacing: 14) {
            HStack(spacing: 8) {
                Menu {
                    Button(tr("Bilingual subtitles (.srt)", "Phụ đề song ngữ (.srt)")) { save(session, "srt", "srt") }
                    Button(tr("Translation only (.srt)", "Chỉ bản dịch (.srt)")) { save(session, "srt-translation", "srt") }
                    Button(tr("Text (.txt)", "Văn bản (.txt)")) { save(session, "txt", "txt") }
                } label: { Label(tr("Export", "Xuất file"), systemImage: "square.and.arrow.up") }
                    .menuStyle(.button)
                    .menuIndicator(.hidden)
                    .buttonStyle(PillButton(filled: true))
                    .fixedSize()
                Button(tr("Copy all", "Copy hết")) {
                    NSPasteboard.general.clearContents()
                    NSPasteboard.general.setString(blocks.joined(separator: "\n\n"), forType: .string)
                }
                Button { deleting = [session] } label: { Label(tr("Delete", "Xoá"), systemImage: "trash") }
                Spacer()
            }
            .buttonStyle(PillButton())
            if let error { Text(error).foregroundStyle(Theme.coral) }
            LazyVStack(alignment: .leading, spacing: 12) {
                ForEach(Array(blocks.enumerated()), id: \.offset) { _, block in
                    Text(block).textSelection(.enabled).frame(maxWidth: .infinity, alignment: .leading)
                }
            }
        }
        .padding(18)
        .background(Theme.sand, in: RoundedRectangle(cornerRadius: 20, style: .continuous))
        .padding(.bottom, 14)
    }

    private func summary(_ session: LocalAI.Session) -> String {
        "\(session.date.formatted(date: .omitted, time: .shortened)) · " + tr("\(session.count) line\(session.count == 1 ? "" : "s")", "\(session.count) câu")
    }

    private func reload() async {
        // Đang gõ tìm thì đợi ngừng tay.
        try? await Task.sleep(for: .milliseconds(200))
        guard !Task.isCancelled, await ai.waitUntilReady() else { return }
        sessions = await ai.sessions(matching: query, home: interpreter.home)
    }

    private func open() async {
        error = nil
        guard let session, let text = try? await ai.export(session, as: "txt") else { return blocks = [] }
        blocks = text.components(separatedBy: "\n\n").map { $0.trimmingCharacters(in: .newlines) }
    }

    private func save(_ session: LocalAI.Session, _ kind: String, _ type: String) {
        error = nil
        let panel = NSSavePanel()
        panel.nameFieldStringValue = "BabelBooth \(session.name.dropLast(3)).\(type)"
        guard panel.runModal() == .OK, let url = panel.url else { return }
        Task {
            do { try await ai.export(session, as: kind).write(to: url, atomically: true, encoding: .utf8) } catch { self.error = error.localizedDescription }
        }
    }
}
