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
struct BabelBoothApp: App {
    @NSApplicationDelegateAdaptor(AppDelegate.self) private var delegate

    var body: some Scene {
        MenuBarExtra("BabelBooth", systemImage: "captions.bubble.fill") {
            StatusMenu(interpreter: delegate.interpreter, overlay: delegate.overlay)
        }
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
