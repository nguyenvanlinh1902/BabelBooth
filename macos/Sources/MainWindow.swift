import AppKit
import AVFoundation
import SwiftUI

enum Page: String, CaseIterable, Identifiable {
    case live, transcripts, languages, settings

    var id: String { rawValue }
    var title: String {
        switch self {
        case .live: return tr("Live", "Trực tiếp")
        case .transcripts: return tr("Transcripts", "Bản ghi")
        case .languages: return tr("Languages", "Ngôn ngữ")
        case .settings: return tr("Settings", "Cài đặt")
        }
    }
    var symbol: String {
        switch self {
        case .live: return "waveform"
        case .transcripts: return "clock.arrow.circlepath"
        case .languages: return "globe"
        case .settings: return "slider.horizontal.3"
        }
    }
}

struct MainView: View {
    @EnvironmentObject private var interpreter: Interpreter
    @EnvironmentObject private var overlay: OverlayController

    var body: some View {
        HStack(spacing: 0) {
            sidebar
            Rectangle().fill(Theme.line).frame(width: 1)
            Group {
                switch overlay.page {
                case .live: LiveView()
                case .transcripts: TranscriptsView(interpreter: interpreter, ai: interpreter.ai)
                case .languages: LanguagesView(interpreter: interpreter, ai: interpreter.ai)
                case .settings: SettingsView(ai: interpreter.ai)
                }
            }
            .frame(maxWidth: .infinity, maxHeight: .infinity, alignment: .top)
        }
        .background(Theme.paper)
        .foregroundStyle(Theme.ink)
        .tint(Theme.ink)
        .font(Theme.font(14))
        .environment(\.colorScheme, .light)
        .ignoresSafeArea()
    }

    private var sidebar: some View {
        VStack(alignment: .leading, spacing: 4) {
            Text("BabelBooth").font(Theme.font(19, .bold)).padding(.horizontal, 12).padding(.bottom, 14)
            ForEach(Page.allCases) { page in
                Button { overlay.page = page } label: {
                    HStack(spacing: 10) {
                        Image(systemName: page.symbol).frame(width: 20).accessibilityHidden(true)
                        Text(page.title)
                        Spacer()
                        if page == .live, interpreter.isRunning {
                            Circle().fill(Theme.coral).frame(width: 8, height: 8).accessibilityLabel(tr("Listening", "Đang nghe"))
                        }
                    }
                    .font(Theme.font(14, overlay.page == page ? .semibold : .medium))
                    .padding(.horizontal, 12)
                    .frame(height: 38)
                    .background(overlay.page == page ? Theme.sky : .clear, in: Capsule())
                    .contentShape(Capsule())
                }
                .buttonStyle(.plain)
                .accessibilityAddTraits(overlay.page == page ? .isSelected : [])
            }
            Spacer()
        }
        .padding(.top, 48)  // chừa chỗ cho ba nút của cửa sổ
        .padding(.horizontal, 12)
        .frame(width: 190)
        .background(Theme.sand.opacity(0.6))
    }
}

/// Tiêu đề lớn của một trang.
struct PageTitle: View {
    let text: String
    init(_ text: String) { self.text = text }
    var body: some View { Text(text).font(Theme.font(28, .bold)).accessibilityAddTraits(.isHeader) }
}

// MARK: - Trực tiếp

struct LiveView: View {
    @EnvironmentObject private var interpreter: Interpreter
    @State private var typed = ""

    /// Câu đang được đọc; không đọc gì thì câu mới nhất.
    private var active: UUID? { interpreter.speakingID ?? interpreter.entries.last?.id }

    var body: some View {
        VStack(spacing: 0) {
            header
            if interpreter.entries.isEmpty { empty } else { lyrics }
            dock
        }
    }

    private var header: some View {
        HStack(spacing: 10) {
            LanguageMenu(ai: interpreter.ai) { lang in
                HStack(spacing: 8) {
                    Flag(lang: interpreter.foreign, size: 20)
                    Text(lang)
                    Image(systemName: "chevron.down").font(.system(size: 9, weight: .bold))
                }
            }
            .buttonStyle(PillButton())
            PillPicker(title: tr("Listen to", "Nguồn nghe"), options: Source.allCases.map { ($0, $0.short) }, selection: $interpreter.source)
            Spacer(minLength: 0)
            Button { interpreter.readsAloud.toggle() } label: {
                Label(interpreter.readsAloud ? tr("Reads aloud", "Đọc to") : tr("Text only", "Chỉ hiện chữ"),
                      systemImage: interpreter.readsAloud ? "speaker.wave.2.fill" : "speaker.slash.fill")
            }
            .buttonStyle(PillButton())
            .help(tr("Read translations aloud, or only show the text", "Đọc bản dịch thành tiếng, hoặc chỉ hiện chữ"))
            .accessibilityValue(interpreter.readsAloud ? tr("On", "Bật") : tr("Off", "Tắt"))
            Button { interpreter.clear() } label: { Image(systemName: "eraser") }
                .buttonStyle(RoundButton(size: 32))
                .disabled(interpreter.entries.isEmpty)
                .opacity(interpreter.entries.isEmpty ? 0.4 : 1)
                .help(tr("Clear the screen (transcripts are kept)", "Dọn màn hình (bản ghi vẫn còn)"))
                .accessibilityLabel(tr("Clear the screen", "Dọn màn hình"))
        }
        .padding(.horizontal, 28)
        .padding(.top, 20)
        .padding(.bottom, 12)
    }

    private var empty: some View {
        VStack(alignment: .leading, spacing: 10) {
            Text(interpreter.source == .system
                ? tr("Play a video.\nIt will be spoken in Vietnamese.", "Mở video lên.\nApp sẽ đọc bằng tiếng Việt.")
                : tr("Just start talking.\nBoth sides are understood.", "Cứ nói đi.\nApp hiểu cả hai bên."))
                .font(Theme.font(34, .bold))
            Text(interpreter.source == .system
                ? tr("Works with YouTube, Zoom and any app that plays sound. Vietnamese is spoken back in \(interpreter.foreign.label).", "Dùng được với YouTube, Zoom và mọi app có tiếng. Gặp tiếng Việt thì app đọc lại bằng \(interpreter.foreign.label.lowercasedFirst).")
                : tr("Speak \(interpreter.foreign.label) or Vietnamese. The language is detected for you.", "Nói \(interpreter.foreign.label.lowercasedFirst) hoặc tiếng Việt, app tự nhận ra."))
                .font(Theme.font(15))
                .foregroundStyle(Theme.inkSoft)
        }
        .frame(maxWidth: .infinity, maxHeight: .infinity, alignment: .leading)
        .padding(.horizontal, 28)
    }

    private var lyrics: some View {
        ScrollViewReader { proxy in
            ScrollView {
                LazyVStack(alignment: .leading, spacing: 20) {
                    ForEach(interpreter.entries) { Line(entry: $0, isActive: $0.id == active).id($0.id) }
                }
                .padding(.horizontal, 28)
                .padding(.vertical, 16)
            }
            .onAppear { proxy.scrollTo(active, anchor: .bottom) }
            .onChange(of: active) { withAnimation(.easeOut(duration: 0.25)) { proxy.scrollTo(active, anchor: .bottom) } }
            .onChange(of: interpreter.entries.last?.translation) { withAnimation(.easeOut(duration: 0.25)) { proxy.scrollTo(active, anchor: .bottom) } }
        }
    }

    private var dock: some View {
        VStack(spacing: 14) {
            if let message = interpreter.errorMessage {
                Text(message).foregroundStyle(Theme.coral).textSelection(.enabled).frame(maxWidth: .infinity, alignment: .leading)
            }
            HStack(spacing: 18) {
                VStack(alignment: .leading, spacing: 8) {
                    Waveform(meter: interpreter.meter, isActive: interpreter.isRunning)
                    Text(interpreter.partial.isEmpty ? statusText : interpreter.partial)
                        .foregroundStyle(interpreter.partial.isEmpty ? Theme.inkSoft : Theme.ink)
                        .lineLimit(1)
                        .truncationMode(interpreter.partial.isEmpty ? .tail : .head)
                        .help(statusText)
                }
                .frame(maxWidth: .infinity, alignment: .leading)
                ListenButton(isRunning: interpreter.isRunning, symbol: interpreter.source == .system ? "play.fill" : "mic.fill") { interpreter.toggle() }
                    .keyboardShortcut("l", modifiers: .command)
                    .help(interpreter.isRunning ? tr("Stop (⌘L)", "Dừng (⌘L)") : tr("Start (⌘L)", "Bắt đầu (⌘L)"))
            }
            Rectangle().fill(Theme.line).frame(height: 1)
            TextField("", text: $typed, prompt: Text(tr("Or type a sentence and press Enter", "Hoặc gõ câu cần dịch rồi bấm Enter")).foregroundStyle(Theme.inkSoft))
                .textFieldStyle(.plain)
                .accessibilityLabel(tr("Sentence to translate", "Câu cần dịch"))
                .onSubmit {
                    interpreter.submitTyped(typed)
                    typed = ""
                }
        }
        .padding(18)
        .surface(Theme.sand, in: RoundedRectangle(cornerRadius: 24, style: .continuous))
        .padding([.horizontal, .bottom], 20)
        .padding(.top, 8)
    }

    private var statusText: String {
        if interpreter.isSpeaking { return tr("Speaking the translation…", "Đang đọc bản dịch…") }
        return interpreter.isRunning ? interpreter.status : tr("Off. Press the button to start.", "Đang tắt. Bấm nút để bật.")
    }
}

/// Một câu: bản dịch chữ to, câu gốc chữ nhỏ. Lời dịch cho người đối diện nằm trên nền xanh trời.
private struct Line: View {
    @EnvironmentObject private var interpreter: Interpreter
    let entry: Entry
    let isActive: Bool
    @State private var hovering = false

    var body: some View {
        VStack(alignment: .leading, spacing: 5) {
            if let translation = entry.translation {
                Text(translation).font(Theme.font(isActive ? 30 : 19, isActive ? .bold : .semibold))
            } else if let error = entry.error {
                Text(error).foregroundStyle(Theme.coral)
            } else {
                Text("…").font(Theme.font(30, .bold)).accessibilityLabel(tr("Translating", "Đang dịch"))
            }
            Text(entry.text).font(Theme.font(isActive ? 15 : 13)).foregroundStyle(entry.lang == .vi ? Theme.ink.opacity(0.75) : Theme.inkSoft)
        }
        .textSelection(.enabled)
        .foregroundStyle(isActive || entry.lang == .vi ? Theme.ink : Theme.inkSoft)
        .frame(maxWidth: .infinity, alignment: .leading)
        .padding(entry.lang == .vi ? 16 : 0)
        .background(entry.lang == .vi ? Theme.sky.opacity(isActive ? 1 : 0.4) : .clear, in: RoundedRectangle(cornerRadius: 20, style: .continuous))
        .overlay(alignment: .topTrailing) {
            if hovering, let translation = entry.translation {
                HStack(spacing: 6) {
                    Button { interpreter.say(translation, in: entry.target) } label: { Image(systemName: "speaker.wave.2.fill") }
                        .help(tr("Speak the translation", "Đọc bản dịch")).accessibilityLabel(tr("Speak the translation", "Đọc bản dịch"))
                    Button {
                        NSPasteboard.general.clearContents()
                        NSPasteboard.general.setString(translation, forType: .string)
                    } label: { Image(systemName: "doc.on.doc") }
                        .help(tr("Copy the translation", "Copy bản dịch")).accessibilityLabel(tr("Copy the translation", "Copy bản dịch"))
                }
                .buttonStyle(RoundButton(size: 30))
                .padding(entry.lang == .vi ? 10 : 0)
            }
        }
        .contentShape(Rectangle())
        .onHover { hovering = $0 }
    }
}

// MARK: - Cài đặt

struct SettingsView: View {
    @EnvironmentObject private var interpreter: Interpreter
    @EnvironmentObject private var overlay: OverlayController
    @ObservedObject var ai: LocalAI

    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 26) {
                PageTitle(tr("Settings", "Cài đặt"))
                group(tr("Voices", "Giọng đọc")) {
                    if ai.state == .ready {
                        voice(.vi)
                        divider
                        voice(interpreter.foreign)
                        divider
                    } else {
                        Text(note).foregroundStyle(Theme.inkSoft).padding(.vertical, 12)
                        divider
                    }
                    row(tr("Read translations aloud", "Đọc bản dịch thành tiếng")) { toggle($interpreter.readsAloud) }
                    divider
                    row(tr("Original sound while speaking", "Tiếng gốc trong lúc đọc")) {
                        Slider(value: $interpreter.originalVolume, in: 0...1).frame(width: 170)
                        Text("\(Int(interpreter.originalVolume * 100))%").monospacedDigit().frame(width: 42, alignment: .trailing)
                    }
                }
                group(tr("Translation", "Dịch")) {
                    row(tr("Direction", "Chiều dịch")) {
                        PillPicker(title: tr("Direction", "Chiều dịch"), options: Mode.allCases.map { ($0, $0.title(interpreter.foreign)) }, selection: $interpreter.mode)
                    }
                    divider
                    row(tr("With the microphone", "Khi dùng micro"), tr("Parallel keeps listening while speaking.", "Song song: vừa đọc vừa nghe tiếp.")) {
                        PillPicker(title: tr("With the microphone", "Khi dùng micro"), options: VoiceMode.allCases.map { ($0, $0.title) }, selection: $interpreter.voiceMode)
                    }
                    divider
                    row(tr("Isolate voice", "Tách giọng khỏi tiếng ồn"), tr("In parallel mode with the microphone on, choose Voice Isolation.", "Khi đang mở micro ở chế độ song song, chọn Voice Isolation.")) {
                        Button(tr("Choose…", "Chọn…")) { AVCaptureDevice.showSystemUserInterface(.microphoneModes) }
                            .buttonStyle(PillButton())
                            .disabled(!interpreter.canIsolateVoice)
                            .opacity(interpreter.canIsolateVoice ? 1 : 0.45)
                    }
                    divider
                    row(tr("Save transcripts", "Tự lưu bản ghi"), tr("Kept on this computer only.", "Chỉ nằm trên máy này.")) { toggle($interpreter.savesTranscripts) }
                }
                group(tr("Floating captions", "Phụ đề nổi")) {
                    row(tr("Show over other apps", "Hiện trên các app khác")) { toggle($overlay.isVisible) }
                    divider
                    row(tr("Position", "Vị trí")) {
                        PillPicker(title: tr("Position", "Vị trí"), options: [(OverlayController.Corner.left, tr("Top left", "Góc trái")), (.right, tr("Top right", "Góc phải"))], selection: $overlay.corner)
                    }
                    divider
                    row(tr("Text size", "Cỡ chữ")) {
                        PillPicker(title: tr("Text size", "Cỡ chữ"), options: [(1.0, tr("Normal", "Vừa")), (1.25, tr("Large", "Lớn")), (1.5, tr("Largest", "Rất lớn"))], selection: $overlay.textScale)
                    }
                }
                group("App") {
                    row("Language / Ngôn ngữ") {
                        PillPicker(title: "Language / Ngôn ngữ", options: [("", tr("System", "Theo máy")), ("en", "English"), ("vi", "Tiếng Việt")], selection: $interpreter.interface)
                    }
                }
            }
            .frame(maxWidth: 680, alignment: .leading)
            .padding(28)
            .frame(maxWidth: .infinity, alignment: .leading)
        }
    }

    private var divider: some View { Rectangle().fill(Theme.line).frame(height: 1) }

    private func group(_ title: String, @ViewBuilder content: () -> some View) -> some View {
        VStack(alignment: .leading, spacing: 4) {
            Text(title).font(Theme.font(16, .bold)).accessibilityAddTraits(.isHeader)
            VStack(alignment: .leading, spacing: 0) { content() }
        }
    }

    private func row(_ title: String, _ detail: String? = nil, @ViewBuilder control: () -> some View) -> some View {
        HStack(spacing: 10) {
            VStack(alignment: .leading, spacing: 2) {
                Text(title)
                if let detail { Text(detail).font(Theme.font(12)).foregroundStyle(Theme.inkSoft) }
            }
            Spacer()
            control()
        }
        .frame(minHeight: 50)
        .accessibilityElement(children: .contain)
        .accessibilityLabel(title)
    }

    private func toggle(_ value: Binding<Bool>) -> some View {
        Toggle("", isOn: value).toggleStyle(VividSwitch(on: Theme.ink, off: Theme.ink.opacity(0.2))).labelsHidden()
    }

    private func voice(_ lang: Lang) -> some View {
        let group = interpreter.voiceGroup(lang)
        return row(lang.label) {
            Picker(lang.label, selection: Binding(get: { group.flatMap { interpreter.voices[$0] } ?? "" }, set: { voice in group.map { interpreter.voices[$0] = voice } })) {
                ForEach(ai.presets.filter { $0.group == group }) { Text($0.label).tag($0.id) }
                Divider()
                Text(tr("macOS voice", "Giọng của macOS")).tag("")
            }
            .labelsHidden()
            .fixedSize()
            Button { interpreter.previewVoice(lang) } label: { Image(systemName: "speaker.wave.2.fill") }
                .buttonStyle(RoundButton(size: 30))
                .help(tr("Preview this voice", "Nghe thử giọng này"))
                .accessibilityLabel(tr("Preview this voice", "Nghe thử giọng này"))
                .disabled(interpreter.isSpeaking || interpreter.isDubbing)
        }
    }

    private var note: String {
        switch ai.state {
        case .loading: return tr("Loading translation and voices…", "Đang nạp bộ dịch và giọng đọc…")
        case .failed: return tr("The on-device models failed, using macOS translation and voices. Run ./setup-ai.sh again if needed.", "Bộ dịch trên máy bị lỗi, đang dùng dịch và giọng của macOS. Chạy lại ./setup-ai.sh nếu cần.")
        default: return tr("Using macOS translation and voices. Run ./setup-ai.sh to install the free on-device models.", "Đang dùng dịch và giọng của macOS. Chạy ./setup-ai.sh để cài bản chạy trên máy (miễn phí).")
        }
    }
}
