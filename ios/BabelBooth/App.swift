import AVFoundation
import SwiftUI

@main
struct BabelBoothApp: App {
    @StateObject private var booth = Booth()

    var body: some Scene {
        WindowGroup { RootView().environmentObject(booth).environmentObject(booth.archive) }
    }
}

struct RootView: View {
    enum Tab: String { case talk, listen, transcripts, languages }

    @EnvironmentObject private var booth: Booth
    @State private var tab = Tab.talk
    @State private var choosing = false

    var body: some View {
        TabView(selection: $tab) {
            TalkView(choosing: $choosing)
                .tabItem { Label(tr("Talk", "Trò chuyện"), systemImage: "bubble.left.and.bubble.right.fill") }.tag(Tab.talk)
            ListenView(choosing: $choosing)
                .tabItem { Label(tr("Listen", "Nghe"), systemImage: "headphones") }.tag(Tab.listen)
            TranscriptsView()
                .tabItem { Label(tr("Transcripts", "Bản ghi"), systemImage: "clock.arrow.circlepath") }.tag(Tab.transcripts)
        }
        .background(TranslationHost())
        .tint(Theme.ink)
        .foregroundStyle(Theme.ink)
        .preferredColorScheme(.light)
        .sheet(isPresented: $choosing) { LanguagesView().presentationBackground(Theme.paper) }
        .onChange(of: tab) { booth.stop() }
        .alert(tr("Something needs attention", "Có chút trục trặc"), isPresented: Binding(get: { booth.errorMessage != nil }, set: { if !$0 { booth.errorMessage = nil } })) {
            Button("OK") {}
        } message: { Text(booth.errorMessage ?? "") }
        #if DEBUG
        .task { showForScreenshots() }
        #endif
    }

    #if DEBUG
    /// `-screen talk|listen|transcripts|languages` mở sẵn một màn với dữ liệu mẫu.
    private func showForScreenshots() {
        guard let screen = UserDefaults.standard.string(forKey: "screen").flatMap(Tab.init) else { return }
        booth.archive.fillForScreenshots()
        tab = screen == .languages ? .talk : screen
        Task {
            try? await Task.sleep(for: .milliseconds(300))
            choosing = screen == .languages
            booth.fillForScreenshots(screen == .listen ? .listen : screen == .talk ? .talk : nil)
        }
    }
    #endif
}

/// Cặp tiếng đang dịch, bấm vào để đổi.
struct LanguageButton: View {
    let lang: Lang
    var fill = Theme.sand
    let action: () -> Void

    var body: some View {
        Button(action: action) {
            HStack(spacing: 7) {
                Flag(lang: lang, size: 22)
                Text(lang.label).font(Theme.font(14, .semibold)).lineLimit(1).fixedSize()
            }
            .padding(.leading, 8)
            .padding(.trailing, 13)
            .frame(height: 44)
            .surface(fill)
            .contentShape(Capsule())
        }
        .buttonStyle(.plain)
    }
}

/// Mở bảng chế độ micro của iOS. Chỉ người dùng mới bật được Voice Isolation, và chỉ trong lúc micro đang mở.
struct NoiseButton: View {
    @Environment(\.scenePhase) private var phase
    @State private var isolated = false

    var body: some View {
        Button { AVCaptureDevice.showSystemUserInterface(.microphoneModes) } label: {
            Label(isolated ? tr("Isolating voice", "Đang tách giọng") : tr("Isolate voice", "Tách giọng"), systemImage: isolated ? "checkmark" : "waveform.and.mic")
                .frame(minHeight: 44)
        }
        .buttonStyle(PillButton())
        .accessibilityHint(tr("Choose Voice Isolation to remove the noise around you", "Chọn Voice Isolation (Tách giọng nói) để bỏ tiếng ồn xung quanh"))
        .onAppear(perform: refresh)
        .onChange(of: phase) { refresh() }
    }

    private func refresh() { isolated = AVCaptureDevice.preferredMicrophoneMode == .voiceIsolation }
}

// MARK: - Trò chuyện

/// Máy đặt giữa hai người: nửa trên quay về phía người đối diện.
struct TalkView: View {
    @EnvironmentObject private var booth: Booth
    @Binding var choosing: Bool

    private var isOn: Bool { booth.activity == .talk }
    private var last: Entry? { booth.entries.last }

    var body: some View {
        VStack(spacing: 0) {
            half(for: booth.foreign).rotationEffect(.degrees(180)).background { Theme.sky.ignoresSafeArea(edges: .top) }
            half(for: .vi).background(Theme.paper)
        }
        .overlay { middle }
    }

    private var middle: some View {
        HStack {
            LanguageButton(lang: booth.foreign, fill: Theme.sky) { choosing = true }
                .accessibilityHint(tr("Choose another language", "Chọn tiếng khác"))
            Spacer()
            LanguageButton(lang: .vi) {}.allowsHitTesting(false).accessibilityRemoveTraits(.isButton)
        }
        .padding(.horizontal, 12)
        .overlay {
            ListenButton(isRunning: isOn, symbol: "mic.fill", size: 84) { booth.toggle(.talk) }
                .padding(7)
                .background(Theme.paper, in: Circle())
        }
    }

    /// Cùng một câu, mỗi bên đọc bằng tiếng của mình.
    private func half(for lang: Lang) -> some View {
        VStack(alignment: .leading, spacing: 10) {
            if let last {
                let mine = last.lang == lang ? last.text : last.translation ?? last.error ?? "…"
                let other = last.lang == lang ? last.translation ?? "" : last.text
                Text(mine).font(Theme.font(40, .bold)).minimumScaleFactor(0.45)
                Text(other).font(Theme.font(16)).foregroundStyle(Theme.ink.opacity(0.7)).lineLimit(3)
                if let read = last.lang == lang ? last.text : last.translation {
                    Button { booth.say(read, in: lang) } label: { Image(systemName: "speaker.wave.2.fill") }
                        .buttonStyle(RoundButton(size: 44))
                        .accessibilityLabel(tr("Read again", "Đọc lại"))
                }
            } else {
                Text(greeting(lang)).font(Theme.font(34, .bold)).minimumScaleFactor(0.5)
            }
            Spacer(minLength: 0)
            HStack {
                // Người đối diện không đọc được tiếng Việt nên chỉ thấy lời đang nói.
                Text(lang == .vi ? status : booth.partial).font(Theme.font(15)).foregroundStyle(Theme.ink.opacity(0.7)).lineLimit(1).truncationMode(.head)
                Spacer(minLength: 8)
                if isOn, lang == .vi { NoiseButton().fixedSize() }
            }
        }
        .frame(maxWidth: .infinity, maxHeight: .infinity, alignment: .topLeading)
        .padding(.horizontal, 22)
        .padding(.top, 62)  // chừa chỗ cho nút mic
        .padding(.bottom, 16)
    }

    private var status: String {
        if !booth.partial.isEmpty { return booth.partial }
        if booth.isReading { return tr("Speaking…", "Đang đọc…") }
        return isOn ? tr("Listening…", "Đang nghe…") : ""
    }

    private func greeting(_ lang: Lang) -> String {
        if lang == .vi { return "Bấm mic rồi hai bên cứ nói." }
        // Lời mời ngắn cho người đối diện; tiếng nào chưa có thì để tiếng Anh.
        return ["th": "พูดได้เลย", "ja": "話してください", "ko": "말씀하세요", "zh": "请说话", "ru": "Говорите", "fr": "Parlez", "de": "Sprechen Sie",
                "es": "Hable", "it": "Parli pure", "pt": "Pode falar"][lang.code] ?? "Please speak"
    }
}

// MARK: - Nghe

struct ListenView: View {
    @EnvironmentObject private var booth: Booth
    @Binding var choosing: Bool

    private var isOn: Bool { booth.activity == .listen }

    var body: some View {
        VStack(spacing: 0) {
            HStack {
                LanguageButton(lang: booth.foreign) { choosing = true }
                Image(systemName: "arrow.right").font(.system(size: 13, weight: .bold)).accessibilityLabel(tr("into", "sang"))
                Text(Lang.vi.label).font(Theme.font(14, .semibold))
                Spacer()
                Button { booth.readsAloud.toggle() } label: {
                    Label(booth.readsAloud ? tr("Aloud", "Đọc to") : tr("Text only", "Chỉ chữ"), systemImage: booth.readsAloud ? "speaker.wave.2.fill" : "speaker.slash.fill")
                        .frame(minHeight: 42)
                }
                .buttonStyle(PillButton())
            }
            .padding(.horizontal, 16)
            .padding(.vertical, 8)
            if booth.entries.isEmpty {
                Text(tr("Listen to a guide, a class or a meeting in Vietnamese.", "Nghe thuyết minh, lớp học, cuộc họp bằng tiếng Việt."))
                    .font(Theme.font(34, .bold))
                    .frame(maxWidth: .infinity, maxHeight: .infinity, alignment: .leading)
                    .padding(.horizontal, 20)
            } else {
                lyrics
            }
            if isOn { NoiseButton().frame(maxWidth: .infinity, alignment: .trailing).padding(.horizontal, 16) }
            dock
        }
        .background(Theme.paper)
    }

    private var lyrics: some View {
        ScrollViewReader { proxy in
            ScrollView {
                VStack(alignment: .leading, spacing: 22) {
                    ForEach(booth.entries) { entry in
                        let isLast = entry.id == booth.entries.last?.id
                        VStack(alignment: .leading, spacing: 6) {
                            Text(entry.translation ?? entry.error ?? "…").font(Theme.font(isLast ? 34 : 20, isLast ? .bold : .semibold))
                            Text(entry.text).font(Theme.font(isLast ? 16 : 14)).foregroundStyle(Theme.inkSoft)
                        }
                        .foregroundStyle(isLast ? Theme.ink : Theme.inkSoft)
                        .id(entry.id)
                    }
                }
                .frame(maxWidth: .infinity, alignment: .leading)
                .padding(20)
            }
            .defaultScrollAnchor(.bottom)
            .onChange(of: booth.entries.last?.translation) { withAnimation { proxy.scrollTo(booth.entries.last?.id, anchor: .bottom) } }
        }
    }

    private var dock: some View {
        HStack(spacing: 16) {
            VStack(alignment: .leading, spacing: 8) {
                WaveBars(levels: booth.levels, isActive: isOn)
                Text(booth.partial.isEmpty ? (isOn ? tr("Listening…", "Đang nghe…") : tr("Press to start", "Bấm nút để nghe")) : booth.partial)
                    .font(Theme.font(15)).lineLimit(1).truncationMode(.head)
                    .foregroundStyle(booth.partial.isEmpty ? Theme.inkSoft : Theme.ink)
            }
            ListenButton(isRunning: isOn, symbol: "play.fill", size: 64) { booth.toggle(.listen) }
        }
        .padding(18)
        .surface(Theme.sand, in: RoundedRectangle(cornerRadius: 28, style: .continuous))
        .padding(12)
    }
}

// MARK: - Bản ghi

struct TranscriptsView: View {
    @EnvironmentObject private var archive: Archive
    @State private var query = ""
    @State private var opened: URL?
    @State private var deleting: Archive.Session?

    private var days: [(day: Date, sessions: [Archive.Session])] {
        Dictionary(grouping: archive.sessions(matching: query)) { Calendar.current.startOfDay(for: $0.date) }.sorted { $0.key > $1.key }.map { ($0.key, $0.value) }
    }

    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 0) {
                Text(tr("Transcripts", "Bản ghi")).font(Theme.font(34, .bold)).padding(.bottom, 12).accessibilityAddTraits(.isHeader)
                SearchField(prompt: tr("Search transcripts", "Tìm trong bản ghi"), text: $query)
                if days.isEmpty {
                    Text(archive.sessions.isEmpty ? tr("Nothing saved yet. Conversations appear here by themselves.", "Chưa có gì. Nói chuyện xong là bản ghi tự hiện ở đây.") : tr("No match", "Không thấy"))
                        .foregroundStyle(Theme.inkSoft).padding(.top, 24)
                }
                ForEach(days, id: \.day) { day, sessions in
                    Text(name(of: day)).font(Theme.font(18, .bold)).padding(.top, 24).padding(.bottom, 8).accessibilityAddTraits(.isHeader)
                    ForEach(sessions) { session in
                        Rectangle().fill(Theme.line).frame(height: 1)
                        row(session)
                        if opened == session.id { detail(session) }
                    }
                }
            }
            .padding(20)
        }
        .font(Theme.font(16))
        .background(Theme.paper)
        .confirmationDialog(tr("Delete this conversation? This cannot be undone.", "Xoá cuộc nói chuyện này? Xoá rồi không lấy lại được."), isPresented: Binding(get: { deleting != nil }, set: { if !$0 { deleting = nil } }), titleVisibility: .visible, presenting: deleting) { session in
            Button(tr("Delete", "Xoá"), role: .destructive) { archive.delete(session) }
        }
        #if DEBUG
        .task { if UserDefaults.standard.string(forKey: "screen") != nil { opened = archive.sessions.first?.id } }
        #endif
    }

    private func name(of day: Date) -> String {
        if Calendar.current.isDateInToday(day) { return tr("Today", "Hôm nay") }
        if Calendar.current.isDateInYesterday(day) { return tr("Yesterday", "Hôm qua") }
        return day.formatted(.dateTime.weekday(.wide).day().month(.wide).locale(Locale(identifier: tr("en", "vi"))))
    }

    private func row(_ session: Archive.Session) -> some View {
        Button { withAnimation(.easeOut(duration: 0.2)) { opened = opened == session.id ? nil : session.id } } label: {
            HStack(spacing: 12) {
                Flag(lang: session.foreign, size: 38)
                VStack(alignment: .leading, spacing: 3) {
                    HStack {
                        Text("\(session.foreign.name) ⇄ \(Lang.vi.name)").font(Theme.font(17, .semibold))
                        Spacer()
                        Text("\(Archive.clock(session.lines[0].start).prefix(5)) · " + tr("\(session.lines.count) lines", "\(session.lines.count) câu")).font(Theme.font(14)).monospacedDigit()
                    }
                    Text(session.preview).font(Theme.font(15)).foregroundStyle(Theme.inkSoft).lineLimit(1)
                }
                Image(systemName: opened == session.id ? "chevron.up" : "chevron.down").font(.system(size: 13, weight: .bold)).accessibilityHidden(true)
            }
            .padding(.vertical, 13)
            .contentShape(Rectangle())
        }
        .buttonStyle(.plain)
        .accessibilityValue(opened == session.id ? tr("Open", "Đang mở") : tr("Closed", "Đang đóng"))
    }

    private func detail(_ session: Archive.Session) -> some View {
        VStack(alignment: .leading, spacing: 14) {
            ForEach(Array(session.lines.enumerated()), id: \.offset) { _, line in
                VStack(alignment: .leading, spacing: 2) {
                    Text(line.text).font(Theme.font(17, .semibold))
                    Text(line.translation).foregroundStyle(Theme.inkSoft)
                }
                .textSelection(.enabled)
            }
            HStack(spacing: 10) {
                ShareLink(item: Archive.text(session)) {
                    Label(tr("Share", "Chia sẻ"), systemImage: "square.and.arrow.up").frame(maxWidth: .infinity, minHeight: 44)
                }
                .buttonStyle(PillButton(filled: true))
                Button { deleting = session } label: { Label(tr("Delete", "Xoá"), systemImage: "trash").frame(minHeight: 44) }.buttonStyle(PillButton())
            }
        }
        .padding(16)
        .frame(maxWidth: .infinity, alignment: .leading)
        .surface(Theme.sand, in: RoundedRectangle(cornerRadius: 22, style: .continuous))
        .padding(.bottom, 14)
    }
}
