import AppKit
import Combine
import SwiftUI

@MainActor
final class AppDelegate: NSObject, NSApplicationDelegate {
    let interpreter = Interpreter()
    let overlay = OverlayController()
    private var setup: AnyCancellable?

    func applicationDidFinishLaunching(_ notification: Notification) {
        overlay.show(interpreter: interpreter)
        // Lần đầu mở app, hoặc chọn tiếng chưa tải: hiện cửa sổ để tải.
        setup = interpreter.$setup.map { $0 != nil }.removeDuplicates().filter { $0 }.sink { [weak self] _ in
            DispatchQueue.main.async { self?.overlay.expand() }
        }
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
