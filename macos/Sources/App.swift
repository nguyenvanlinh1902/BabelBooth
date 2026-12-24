import AppKit
import SwiftUI
import Translation

@MainActor
final class AppDelegate: NSObject, NSApplicationDelegate {
    let interpreter = Interpreter()
    let overlay = OverlayController()

    func applicationDidFinishLaunching(_ notification: Notification) {
        overlay.show(interpreter: interpreter)
        // Mở app là chạy luôn, không phải bấm gì.
        if interpreter.source == .system { interpreter.start() }
    }

    /// Mở lại app khi nó đang chạy thì hiện lại khung nhỏ.
    func applicationShouldHandleReopen(_ sender: NSApplication, hasVisibleWindows: Bool) -> Bool {
        overlay.isVisible = true
        return false
    }

    /// Đóng cửa sổ lớn thì khung nhỏ vẫn chạy.
    func applicationShouldTerminateAfterLastWindowClosed(_ sender: NSApplication) -> Bool { false }
}

@main
struct TATVApp: App {
    @NSApplicationDelegateAdaptor(AppDelegate.self) private var delegate

    var body: some Scene {
        MenuBarExtra("TA-TV", systemImage: "captions.bubble.fill") {
            StatusMenu(interpreter: delegate.interpreter, overlay: delegate.overlay)
        }
    }
}

struct ContentView: View {
    @EnvironmentObject private var interpreter: Interpreter
    @State private var typed = ""

    var body: some View {
        VStack(spacing: 0) {
            header
            VoicePicker(ai: interpreter.ai)
            Divider()
            history
            Divider()
            footer
        }
    }

    private var header: some View {
        VStack(spacing: 10) {
            HStack(spacing: 12) {
                Picker("Nguồn", selection: $interpreter.source) {
                    ForEach(Source.allCases) { Text($0.title).tag($0) }
                }
                .pickerStyle(.segmented)
                .labelsHidden()

                Button {
                    interpreter.clear()
                } label: {
                    Image(systemName: "trash")
                }
                .help("Xoá lịch sử")
                .disabled(interpreter.entries.isEmpty)
            }
            HStack(spacing: 12) {
                Picker("Chiều dịch", selection: $interpreter.mode) {
                    ForEach(Mode.allCases) { Text($0.title).tag($0) }
                }
                .pickerStyle(.segmented)
                .labelsHidden()
                if interpreter.source == .microphone {
                    Picker("Giọng", selection: $interpreter.voiceMode) {
                        ForEach(VoiceMode.allCases) { Text($0.title).tag($0) }
                    }
                    .fixedSize()
                    .help("Song song: vừa nghe vừa đọc bản dịch. Lần lượt: đọc xong mới nghe tiếp.")
                }
            }
            if interpreter.source == .system {
                HStack(spacing: 8) {
                    Text("Tiếng gốc khi đang dịch")
                    Slider(value: $interpreter.originalVolume, in: 0...1)
                    Text("\(Int(interpreter.originalVolume * 100))%").monospacedDigit().frame(width: 40, alignment: .trailing)
                }
            }
        }
        .padding(12)
    }

    private var history: some View {
        ScrollViewReader { proxy in
            ScrollView {
                LazyVStack(spacing: 10) {
                    if interpreter.entries.isEmpty {
                        Text(interpreter.source == .system
                            ? "Mở YouTube xem video như bình thường.\nVideo tiếng Anh được đọc bằng tiếng Việt, video tiếng Việt được đọc bằng tiếng Anh."
                            : "Bấm micro rồi nói tiếng Anh hoặc tiếng Việt.\nApp tự nhận ngôn ngữ và dịch sang ngôn ngữ còn lại.")
                            .multilineTextAlignment(.center)
                            .foregroundStyle(.secondary)
                            .padding(.top, 80)
                    }
                    ForEach(interpreter.entries) { entry in
                        EntryCard(entry: entry).id(entry.id)
                    }
                }
                .padding(12)
            }
            .onChange(of: interpreter.entries.count) {
                if let last = interpreter.entries.last {
                    withAnimation { proxy.scrollTo(last.id, anchor: .bottom) }
                }
            }
        }
    }

    private var footer: some View {
        VStack(spacing: 10) {
            if let message = interpreter.errorMessage {
                Text(message)
                    .font(.callout)
                    .foregroundStyle(.red)
                    .frame(maxWidth: .infinity, alignment: .leading)
                    .textSelection(.enabled)
            }

            Text(statusText)
                .font(.callout)
                .foregroundStyle(.secondary)
                .frame(maxWidth: .infinity, alignment: .leading)

            HStack(spacing: 12) {
                Button {
                    interpreter.toggle()
                } label: {
                    Image(systemName: interpreter.isRunning ? "stop.fill" : (interpreter.source == .system ? "play.fill" : "mic.fill"))
                        .font(.system(size: 22, weight: .semibold))
                        .foregroundStyle(.white)
                        .frame(width: 52, height: 52)
                        .background(interpreter.isRunning ? Color.red : Color.accentColor, in: Circle())
                }
                .buttonStyle(.plain)
                .keyboardShortcut("l", modifiers: [.command])
                .help(interpreter.isRunning ? "Dừng (⌘L)" : "Bắt đầu (⌘L)")

                TextField("Hoặc gõ câu cần dịch rồi Enter…", text: $typed)
                    .textFieldStyle(.roundedBorder)
                    .onSubmit {
                        interpreter.submitTyped(typed)
                        typed = ""
                    }
            }
        }
        .padding(12)
    }

    private var statusText: String {
        if interpreter.isSpeaking { return "Đang đọc bản dịch…" }
        return interpreter.isRunning ? interpreter.status : "Đang tắt. Bấm nút để bật."
    }
}

struct AppleTranslationFallback: View {
    @EnvironmentObject private var interpreter: Interpreter
    @ObservedObject var ai: LocalAI
    let hub: TranslationHub
    @State private var enToVi = TranslationSession.Configuration(source: Lang.en.language, target: Lang.vi.language)
    @State private var viToEn = TranslationSession.Configuration(source: Lang.vi.language, target: Lang.en.language)

    var body: some View {
        if ai.state == .missing || ai.state == .failed {
            // Mỗi chiều dịch cần một session riêng, gắn vào một view riêng.
            ZStack {
                Color.clear.translationTask(enToVi) { await serve(.en, $0) }
                Color.clear.translationTask(viToEn) { await serve(.vi, $0) }
            }
        }
    }

    private func serve(_ source: Lang, _ session: TranslationSession) async {
        await hub.serve(source, session: session) { message in
            Task { @MainActor in interpreter.reportTranslationSetupError(message) }
        }
    }
}

/// Chọn giọng đọc cho từng tiếng: giọng chạy trên máy hoặc giọng của macOS.
struct VoicePicker: View {
    @EnvironmentObject private var interpreter: Interpreter
    @ObservedObject var ai: LocalAI

    var body: some View {
        VStack(alignment: .leading, spacing: 8) {
            if ai.state == .ready {
                row("Giọng Việt", .vi, sample: "Trời ơi, thật không vậy? Nhanh đến thế cơ à! Để mình thử lại xem sao.")
                row("Giọng Anh", .en, sample: "Oh wow, are you serious? That was fast! Let me try it again.")
            } else {
                Text(note).font(.caption).foregroundStyle(.secondary)
            }
        }
        .frame(maxWidth: .infinity, alignment: .leading)
        .padding(.horizontal, 12)
        .padding(.bottom, 10)
    }

    private func row(_ title: String, _ lang: Lang, sample: String) -> some View {
        HStack(spacing: 8) {
            Picker(title, selection: Binding(get: { interpreter.voices[lang] ?? "" }, set: { interpreter.voices[lang] = $0 })) {
                ForEach(ai.presets.filter { $0.lang == lang }) { Text($0.label).tag($0.id) }
                Divider()
                Text("Giọng của macOS").tag("")
            }
            .fixedSize()
            Button { interpreter.say(sample, in: lang) } label: { Image(systemName: "speaker.wave.2") }
                .help("Nghe thử giọng này")
                .disabled(interpreter.isSpeaking || interpreter.isDubbing)
        }
    }

    private var note: String {
        switch ai.state {
        case .loading: return "Đang nạp bộ dịch và giọng đọc…"
        case .failed: return "Bộ dịch trên máy bị lỗi, đang dùng dịch và giọng của macOS. Chạy lại ./setup-ai.sh nếu cần."
        default: return "Đang dùng dịch và giọng của macOS. Chạy ./setup-ai.sh để cài bản chạy trên máy (miễn phí)."
        }
    }
}

struct LangBadge: View {
    let lang: Lang

    var body: some View {
        Text(lang.short)
            .font(.caption2.weight(.bold))
            .padding(.horizontal, 5)
            .padding(.vertical, 2)
            .background(lang == .en ? Color.blue.opacity(0.18) : Color.orange.opacity(0.22), in: Capsule())
    }
}

struct EntryCard: View {
    @EnvironmentObject private var interpreter: Interpreter
    let entry: Entry

    var body: some View {
        VStack(alignment: .leading, spacing: 8) {
            HStack(alignment: .firstTextBaseline, spacing: 6) {
                LangBadge(lang: entry.lang)
                Text(entry.text)
                    .foregroundStyle(.secondary)
                    .textSelection(.enabled)
            }

            HStack(alignment: .firstTextBaseline, spacing: 6) {
                LangBadge(lang: entry.lang.other)
                if let translation = entry.translation {
                    Text(translation)
                        .font(.title3)
                        .textSelection(.enabled)
                } else if let error = entry.error {
                    Text(error).foregroundStyle(.red)
                } else {
                    ProgressView().controlSize(.small)
                }
            }

            HStack(spacing: 14) {
                Spacer()
                if let translation = entry.translation {
                    Button {
                        interpreter.say(translation, in: entry.lang.other)
                    } label: {
                        Image(systemName: "speaker.wave.2")
                    }
                    .help("Đọc bản dịch")
                    Button {
                        NSPasteboard.general.clearContents()
                        NSPasteboard.general.setString(translation, forType: .string)
                    } label: {
                        Image(systemName: "doc.on.doc")
                    }
                    .help("Copy bản dịch")
                }
            }
            .buttonStyle(.borderless)
            .font(.caption)
        }
        .padding(12)
        .frame(maxWidth: .infinity, alignment: .leading)
        .background(.quaternary.opacity(0.5), in: RoundedRectangle(cornerRadius: 10))
    }
}
