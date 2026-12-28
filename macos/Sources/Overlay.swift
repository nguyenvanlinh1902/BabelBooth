import AppKit
import SwiftUI

/// Khung nổi ở góc trên màn hình: công tắc bật/tắt và phụ đề song ngữ.
/// Kéo thả thì tự bám vào góc trên trái hoặc phải gần nhất, kể cả sang màn hình khác.
@MainActor
final class OverlayController: ObservableObject {
    enum Corner: String { case left, right }

    @Published var isVisible = UserDefaults.standard.object(forKey: "overlayVisible") as? Bool ?? true {
        didSet {
            UserDefaults.standard.set(isVisible, forKey: "overlayVisible")
            isVisible ? panel?.orderFrontRegardless() : panel?.orderOut(nil)
        }
    }
    @Published var corner = Corner(rawValue: UserDefaults.standard.string(forKey: "overlayCorner") ?? "") ?? .right {
        didSet {
            UserDefaults.standard.set(corner.rawValue, forKey: "overlayCorner")
            place(animated: true)
        }
    }

    /// Cửa sổ lớn (lịch sử, cài đặt) chỉ hiện khi bấm phóng to.
    @Published private(set) var isExpanded = false
    /// Trang đang mở trong cửa sổ lớn.
    @Published var page = Page.live
    /// Cỡ chữ của phụ đề nổi so với bình thường.
    @Published var textScale = UserDefaults.standard.object(forKey: "captionScale") as? Double ?? 1 {
        didSet { UserDefaults.standard.set(textScale, forKey: "captionScale") }
    }

    static let width: CGFloat = 420
    private let margin: CGFloat = 12
    private var panel: NSPanel?
    private var mainWindow: NSWindow?
    private weak var interpreter: Interpreter?
    private var size = CGSize(width: OverlayController.width, height: 48)
    private var placing = false
    private var snap: DispatchWorkItem?
    private var observers: [NSObjectProtocol] = []

    func show(interpreter: Interpreter) {
        guard panel == nil else { return }
        self.interpreter = interpreter
        let panel = NSPanel(
            contentRect: CGRect(origin: .zero, size: size),
            styleMask: [.borderless, .nonactivatingPanel], backing: .buffered, defer: false
        )
        panel.level = .statusBar
        // Hiện ở mọi Space và cả khi YouTube phóng to toàn màn hình.
        panel.collectionBehavior = [.canJoinAllSpaces, .fullScreenAuxiliary, .stationary]
        panel.isOpaque = false
        panel.backgroundColor = .clear
        panel.hasShadow = true
        panel.hidesOnDeactivate = false
        panel.isMovableByWindowBackground = true
        panel.isReleasedWhenClosed = false

        let host = FirstClickHostingView(rootView: OverlayView(resize: { [weak self] in self?.resize($0) })
            .environmentObject(interpreter)
            .environmentObject(self))
        host.sizingOptions = []
        panel.contentView = host
        self.panel = panel
        place(animated: false)
        if isVisible { panel.orderFrontRegardless() }

        observers.append(NotificationCenter.default.addObserver(forName: NSWindow.didMoveNotification, object: panel, queue: .main) { [weak self] _ in
            MainActor.assumeIsolated { self?.moved() }
        })
        observers.append(NotificationCenter.default.addObserver(forName: NSApplication.didChangeScreenParametersNotification, object: nil, queue: .main) { [weak self] _ in
            MainActor.assumeIsolated { self?.place(animated: false) }
        })
    }

    func toggleExpanded() {
        isExpanded ? mainWindow?.close() : expand()
    }

    func expand(_ page: Page? = nil) {
        if let page { self.page = page }
        guard let interpreter else { return }
        if mainWindow == nil {
            let window = NSWindow(
                contentRect: CGRect(x: 0, y: 0, width: 940, height: 680),
                styleMask: [.titled, .closable, .miniaturizable, .resizable, .fullSizeContentView], backing: .buffered, defer: false
            )
            window.title = "BabelBooth"
            window.titleVisibility = .hidden
            window.titlebarAppearsTransparent = true
            window.isMovableByWindowBackground = true
            window.appearance = NSAppearance(named: .aqua)
            window.isReleasedWhenClosed = false
            // Mở từ Space khác hay từ app toàn màn hình thì hiện ngay tại đó.
            window.collectionBehavior = [.moveToActiveSpace, .fullScreenAuxiliary]
            window.contentView = NSHostingView(rootView: MainView()
                .environmentObject(interpreter)
                .environmentObject(self)
                .frame(minWidth: 780, minHeight: 540))
            window.center()
            window.setFrameAutosaveName("window")
            observers.append(NotificationCenter.default.addObserver(forName: NSWindow.willCloseNotification, object: window, queue: .main) { [weak self] _ in
                MainActor.assumeIsolated { self?.isExpanded = false }
            })
            mainWindow = window
        }
        isExpanded = true
        mainWindow?.makeKeyAndOrderFront(nil)
        NSApp.activate()
    }

    private func resize(_ new: CGSize) {
        guard new.height > 0, new != size else { return }
        size = new
        place(animated: false)
    }

    private func place(animated: Bool) {
        guard let panel, let area = (panel.screen ?? NSScreen.main)?.visibleFrame else { return }
        let x = corner == .left ? area.minX + margin : area.maxX - size.width - margin
        let frame = CGRect(x: x, y: area.maxY - size.height - margin, width: size.width, height: size.height)
        placing = true
        panel.setFrame(frame, display: true, animate: animated)
        placing = false
        panel.invalidateShadow()
    }

    private func moved() {
        guard !placing else { return }
        snap?.cancel()
        let work = DispatchWorkItem { [weak self] in
            guard let self, let panel = self.panel else { return }
            // Còn đang giữ chuột thì đợi thả ra.
            guard NSEvent.pressedMouseButtons == 0 else { return self.moved() }
            guard let area = panel.screen?.visibleFrame else { return }
            self.corner = panel.frame.midX < area.midX ? .left : .right
        }
        snap = work
        DispatchQueue.main.asyncAfter(deadline: .now() + 0.15, execute: work)
    }
}

/// Bấm công tắc ăn ngay lần đầu, dù người dùng đang ở app khác.
private final class FirstClickHostingView<Content: View>: NSHostingView<Content> {
    override func acceptsFirstMouse(for event: NSEvent?) -> Bool { true }
}

/// Công tắc của macOS chuyển xám khi cửa sổ không được chọn, mà khung này thì luôn như vậy.
struct VividSwitch: ToggleStyle {
    var on = Theme.coral, off = Color.white.opacity(0.22)

    func makeBody(configuration: Configuration) -> some View {
        Button { configuration.isOn.toggle() } label: {
            Capsule()
                .fill(configuration.isOn ? on : off)
                .frame(width: 42, height: 24)
                .overlay(alignment: configuration.isOn ? .trailing : .leading) {
                    Circle().fill(.white).padding(2).shadow(radius: 1)
                }
                .animation(.easeOut(duration: 0.15), value: configuration.isOn)
                .contentShape(Capsule())
        }
        .buttonStyle(.plain)
        .accessibilityRepresentation { Toggle(isOn: configuration.$isOn) { configuration.label } }
    }
}

struct OverlayView: View {
    @EnvironmentObject private var interpreter: Interpreter
    @EnvironmentObject private var overlay: OverlayController
    let resize: (CGSize) -> Void
    @State private var hovering = false

    var body: some View {
        VStack(alignment: .leading, spacing: 0) {
            bar
            if interpreter.isRunning || interpreter.errorMessage != nil {
                Rectangle().fill(.white.opacity(0.12)).frame(height: 1)
                captions
                    .padding(.horizontal, 16)
                    .padding(.vertical, 12)
            }
        }
        .frame(width: OverlayController.width, alignment: .leading)
        .background(Theme.ink.opacity(0.95))
        .clipShape(RoundedRectangle(cornerRadius: 22, style: .continuous))
        .overlay(RoundedRectangle(cornerRadius: 22, style: .continuous).strokeBorder(.white.opacity(0.14)))
        .environment(\.colorScheme, .dark)
        .fixedSize(horizontal: false, vertical: true)
        .onHover { hovering = $0 }
        .onGeometryChange(for: CGSize.self) { $0.size } action: { resize($0) }
        .frame(maxWidth: .infinity, maxHeight: .infinity, alignment: .top)
    }

    private var bar: some View {
        HStack(spacing: 10) {
            Toggle(tr("Live translation", "Dịch song ngữ"), isOn: Binding(get: { interpreter.isRunning }, set: { _ in interpreter.toggle() }))
                .toggleStyle(VividSwitch())
            LanguageMenu(ai: interpreter.ai) { Text("\($0) ▾").font(Theme.font(14, .semibold)).foregroundStyle(.white) }.buttonStyle(.plain)
            Spacer()
            if interpreter.isDubbing {
                Image(systemName: "waveform")
                    .foregroundStyle(Theme.sky)
                    .symbolEffect(.variableColor.iterative)
                    .accessibilityLabel(tr("Speaking the translation", "Đang đọc bản dịch"))
            }
            Group {
            iconButton(interpreter.readsAloud ? "speaker.wave.2.fill" : "speaker.slash.fill",
                       interpreter.readsAloud ? tr("Show text only", "Chỉ hiện chữ") : tr("Read aloud", "Đọc to")) { interpreter.readsAloud.toggle() }
            iconButton(overlay.corner == .right ? "arrow.left.to.line" : "arrow.right.to.line",
                       overlay.corner == .right ? tr("Move to the left corner", "Chuyển sang góc trái") : tr("Move to the right corner", "Chuyển sang góc phải")) {
                overlay.corner = overlay.corner == .right ? .left : .right
            }
            iconButton(overlay.isExpanded ? "arrow.down.right.and.arrow.up.left" : "arrow.up.left.and.arrow.down.right",
                       overlay.isExpanded ? tr("Collapse", "Thu gọn") : tr("Open the full window", "Mở cửa sổ đầy đủ")) { overlay.toggleExpanded() }
            iconButton("xmark", tr("Hide (reopen from the menu bar icon)", "Ẩn khung này (mở lại từ biểu tượng trên thanh menu)")) { overlay.isVisible = false }
            }
            // Đang chạy thì nhường chỗ cho phụ đề, rê chuột vào mới hiện nút.
            .opacity(hovering || !interpreter.isRunning ? 1 : 0)
        }
        .padding(.leading, 12)
        .padding(.trailing, 8)
        .frame(height: 46)
    }

    private func iconButton(_ symbol: String, _ help: String, action: @escaping () -> Void) -> some View {
        Button(action: action) {
            Image(systemName: symbol)
                .font(.system(size: 11, weight: .semibold))
                .foregroundStyle(.white.opacity(0.65))
                .frame(width: 26, height: 26)
                .contentShape(Rectangle())
        }
        .buttonStyle(.plain)
        .help(help)
        .accessibilityLabel(help)
    }

    /// Câu đang được đọc và câu kế tiếp; không đọc gì thì câu mới nhất.
    private var visible: [Entry] {
        let entries = interpreter.entries
        guard !entries.isEmpty else { return [] }
        let start = entries.firstIndex { $0.id == interpreter.speakingID } ?? entries.count - 1
        return Array(entries[start...].prefix(2))
    }

    @ViewBuilder
    private var captions: some View {
        if let message = interpreter.errorMessage {
            Text(message).font(Theme.font(13)).foregroundStyle(Color(hex: 0xFFB4A8))
        } else if visible.isEmpty, interpreter.partial.isEmpty {
            Text(interpreter.status)
                .font(Theme.font(14))
                .foregroundStyle(.white.opacity(0.7))
        } else {
            VStack(alignment: .leading, spacing: 12) {
                ForEach(Array(visible.enumerated()), id: \.element.id) { index, entry in
                    caption(entry).opacity(index == 0 ? 1 : 0.45)
                }
                // Luôn chừa đúng một dòng để khung không nhảy lên xuống theo lời nói.
                Text(interpreter.partial.isEmpty ? " " : interpreter.partial)
                    .font(Theme.font(14 * overlay.textScale))
                    .foregroundStyle(.white.opacity(0.6))
                    .lineLimit(1)
                    .truncationMode(.head)
                    .accessibilityHidden(interpreter.partial.isEmpty)
            }
        }
    }

    private func caption(_ entry: Entry) -> some View {
        let translated = entry.translation ?? entry.error ?? "…"
        let (mine, foreign) = entry.lang == interpreter.home ? (entry.text, translated) : (translated, entry.text)
        return VStack(alignment: .leading, spacing: 3) {
            Text(mine)
                .font(Theme.font(20 * overlay.textScale, .bold))
                .foregroundStyle(.white)
            Text(foreign)
                .font(Theme.font(14 * overlay.textScale))
                .foregroundStyle(Theme.sky)
        }
        .fixedSize(horizontal: false, vertical: true)
    }
}

/// Chọn tiếng cần dịch qua lại với tiếng của người dùng.
struct ForeignPicker: View {
    @ObservedObject var interpreter: Interpreter
    @ObservedObject var ai: LocalAI

    var body: some View {
        Picker(tr("Translate with", "Dịch với"), selection: Binding(get: { interpreter.foreign }, set: { interpreter.choose(foreign: $0) })) {
            if ai.choices.isEmpty { Text(interpreter.foreign.label).tag(interpreter.foreign) }
            ForEach(ai.choices.filter { $0.isInstalled && $0.lang != interpreter.home }) { Text($0.label).tag($0.lang) }
        }
    }
}

/// Cặp tiếng đang dịch trên khung nhỏ, bấm vào để đổi tiếng và chiều dịch.
struct LanguageMenu<Label: View>: View {
    @EnvironmentObject private var interpreter: Interpreter
    @EnvironmentObject private var overlay: OverlayController
    @ObservedObject var ai: LocalAI
    @ViewBuilder let label: (String) -> Label

    var body: some View {
        Menu {
            ForeignPicker(interpreter: interpreter, ai: ai).pickerStyle(.inline)
            Button(tr("Add or remove languages…", "Thêm hoặc gỡ ngôn ngữ…")) { overlay.expand(.languages) }
            Picker(tr("Direction", "Chiều dịch"), selection: $interpreter.mode) {
                ForEach(Mode.allCases) { Text($0.title(interpreter.home, interpreter.foreign)).tag($0) }
            }
            .pickerStyle(.inline)
        } label: {
            label(interpreter.mode == .auto ? "\(interpreter.foreign.name) ⇄ \(interpreter.home.name)" : interpreter.mode.title(interpreter.home, interpreter.foreign))
        }
        .menuStyle(.button)
        .menuIndicator(.hidden)
        .fixedSize()
        .help(tr("Choose the languages", "Chọn tiếng cần dịch"))
    }
}

/// Menu của biểu tượng trên thanh menu.
struct StatusMenu: View {
    @ObservedObject var interpreter: Interpreter
    @ObservedObject var overlay: OverlayController

    var body: some View {
        Toggle(tr("Translate", "Bật dịch"), isOn: Binding(get: { interpreter.isRunning }, set: { _ in interpreter.toggle() }))
        Toggle(tr("Show bilingual captions", "Hiện phụ đề song ngữ"), isOn: $overlay.isVisible)
        Button(tr("Transcripts…", "Bản ghi…")) { overlay.expand(.transcripts) }
        Picker(tr("Listen to", "Nguồn nghe"), selection: $interpreter.source) {
            ForEach(Source.allCases) { Text($0.title).tag($0) }
        }
        ForeignPicker(interpreter: interpreter, ai: interpreter.ai)
        Button(tr("Add or remove languages…", "Thêm hoặc gỡ ngôn ngữ…")) { overlay.expand(.languages) }
        Picker(tr("Direction", "Chiều dịch"), selection: $interpreter.mode) {
            ForEach(Mode.allCases) { Text($0.title(interpreter.home, interpreter.foreign)).tag($0) }
        }
        Picker(tr("Caption position", "Vị trí phụ đề"), selection: $overlay.corner) {
            Text(tr("Top left", "Góc trên trái")).tag(OverlayController.Corner.left)
            Text(tr("Top right", "Góc trên phải")).tag(OverlayController.Corner.right)
        }
        Picker("Language / Ngôn ngữ", selection: $interpreter.interface) {
            Text(tr("System", "Theo máy")).tag("")
            Text("English").tag("en")
            Text("Tiếng Việt").tag("vi")
        }
        Divider()
        Button(tr("Open the full window", "Mở cửa sổ đầy đủ")) { overlay.expand() }
        Button(tr("Quit", "Thoát")) { NSApp.terminate(nil) }
    }
}
