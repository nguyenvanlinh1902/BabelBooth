import SwiftUI

/// Lần đầu mở app, hoặc vừa chọn tiếng chưa tải: chọn hai tiếng rồi tải một lần.
struct SetupView: View {
    @ObservedObject var interpreter: Interpreter
    @ObservedObject var ai: LocalAI
    let setup: Interpreter.Setup

    private var progress: Double? { ai.installing[setup.key] }
    private var size: String { ByteCountFormatter.string(fromByteCount: setup.size, countStyle: .file) }

    var body: some View {
        VStack(alignment: .leading, spacing: 26) {
            VStack(alignment: .leading, spacing: 10) {
                Text(interpreter.hasPair ? tr("One more download.", "Cần tải thêm một chút.") : tr("Hear any video\nin your language.", "Mở video nào cũng nghe được\nbằng tiếng của bạn."))
                    .font(Theme.font(38, .bold))
                    .fixedSize(horizontal: false, vertical: true)
                    .accessibilityAddTraits(.isHeader)
                Text(tr("Download once. After that everything works offline, and no sound leaves this Mac.", "Chỉ tải một lần. Sau đó dùng không cần mạng, và tiếng không rời khỏi máy này."))
                    .font(Theme.font(15)).foregroundStyle(Theme.inkSoft)
            }
            VStack(spacing: 0) {
                row(tr("My language", "Tiếng của tôi"), setup.home) { interpreter.choose(home: $0) }
                Rectangle().fill(Theme.line).frame(height: 1)
                row(tr("Translate with", "Dịch với"), setup.foreign) { interpreter.choose(foreign: $0) }
            }
            .padding(.horizontal, 20)
            .background(Theme.sand, in: RoundedRectangle(cornerRadius: 24, style: .continuous))
            .disabled(progress != nil)
            if let error = ai.installError { Text(error).foregroundStyle(Theme.coral).textSelection(.enabled) }
            if let progress {
                VStack(alignment: .leading, spacing: 10) {
                    DownloadBar(progress: progress)
                    HStack {
                        Text(tr("Downloading \(size) · \(Int(progress * 100))%", "Đang tải \(size) · \(Int(progress * 100))%")).monospacedDigit()
                        Spacer()
                        Button(tr("Cancel", "Huỷ")) { interpreter.cancelSetup() }.buttonStyle(PillButton())
                    }
                }
            } else {
                HStack(spacing: 10) {
                    Button(tr("Download and start (\(size))", "Tải rồi dùng luôn (\(size))")) { interpreter.downloadSetup() }
                        .buttonStyle(PillButton(filled: true))
                        .keyboardShortcut(.defaultAction)
                    if interpreter.hasPair { Button(tr("Not now", "Để sau")) { interpreter.cancelSetup() }.buttonStyle(PillButton()) }
                }
            }
        }
        .frame(maxWidth: 540)
        .padding(28)
        .frame(maxWidth: .infinity, maxHeight: .infinity)
    }

    private func row(_ title: String, _ lang: Lang, choose: @escaping (Lang) -> Void) -> some View {
        HStack {
            Text(title).font(Theme.font(15, .semibold))
            Spacer()
            LangPicker(title: title, lang: lang, choices: ai.choices, choose: choose)
        }
        .frame(minHeight: 62)
    }
}

/// Một tiếng kèm cờ, bấm vào để đổi.
struct LangPicker: View {
    let title: String
    let lang: Lang
    let choices: [LocalAI.Choice]
    let choose: (Lang) -> Void

    var body: some View {
        HStack(spacing: 10) {
            Flag(lang: lang, size: 28)
            Picker(title, selection: Binding(get: { lang }, set: choose)) {
                ForEach(choices.sorted { $0.label.localizedCompare($1.label) == .orderedAscending }) { Text($0.label).tag($0.lang) }
            }
            .labelsHidden()
            .fixedSize()
        }
    }
}

struct DownloadBar: View {
    let progress: Double

    var body: some View {
        GeometryReader { area in
            Capsule().fill(Theme.line)
            Capsule().fill(Theme.ink).frame(width: max(6, area.size.width * progress))
        }
        .frame(height: 6)
        .accessibilityElement()
        .accessibilityLabel(tr("Download progress", "Tiến độ tải"))
        .accessibilityValue("\(Int(progress * 100))%")
    }
}
