import SwiftUI

/// Cài và gỡ các tiếng nước ngoài.
struct LanguagesView: View {
    @ObservedObject var interpreter: Interpreter
    @ObservedObject var ai: LocalAI
    @State private var search = ""
    @State private var removing: LocalAI.Choice?

    private var matches: [LocalAI.Choice] {
        // Tìm được cả khi gõ không dấu.
        let query = search.trimmingCharacters(in: .whitespaces)
        return query.isEmpty ? ai.choices : ai.choices.filter {
            $0.label.range(of: query, options: [.caseInsensitive, .diacriticInsensitive]) != nil || $0.lang.code == query.lowercased()
        }
    }

    var body: some View {
        VStack(spacing: 0) {
            TextField(tr("Search", "Tìm tiếng"), text: $search)
                .textFieldStyle(.roundedBorder)
                .padding(12)
            if let error = ai.installError {
                Text(error).font(.callout).foregroundStyle(.red).textSelection(.enabled)
                    .frame(maxWidth: .infinity, alignment: .leading)
                    .padding([.horizontal, .bottom], 12)
            }
            if ai.choices.isEmpty {
                ContentUnavailableView(tr("The on-device models are not ready yet", "Bộ AI trên máy chưa sẵn sàng"), systemImage: "hourglass")
            } else {
                List {
                    section(tr("Installed", "Đã cài"), matches.filter(\.isInstalled))
                    section(tr("Available", "Có thể thêm"), matches.filter { !$0.isInstalled })
                }
            }
            Text(tr("Installed languages work offline.", "Tiếng đã cài dùng được khi không có mạng."))
                .font(.caption).foregroundStyle(.secondary).padding(8)
        }
        .confirmationDialog(
            tr("Remove \(removing?.lang.label ?? "")?", "Gỡ \(removing?.lang.label.lowercasedFirst ?? "")?"),
            isPresented: Binding(get: { removing != nil }, set: { if !$0 { removing = nil } }), presenting: removing
        ) { choice in
            Button(tr("Remove", "Gỡ"), role: .destructive) { ai.remove(choice.lang) }
        } message: { choice in
            Text(tr("Frees \(size(choice)). You can add it again later.", "Trống thêm \(size(choice)). Sau này cài lại được."))
        }
    }

    @ViewBuilder
    private func section(_ title: String, _ choices: [LocalAI.Choice]) -> some View {
        if !choices.isEmpty {
            Section(title) { ForEach(choices) { row($0) } }
        }
    }

    private func row(_ choice: LocalAI.Choice) -> some View {
        HStack(spacing: 10) {
            VStack(alignment: .leading, spacing: 2) {
                Text(choice.label)
                Text(detail(choice)).font(.caption).foregroundStyle(.secondary)
            }
            Spacer()
            if let progress = ai.installing[choice.lang] {
                ProgressView(value: progress).frame(width: 90)
                Text("\(Int(progress * 100))%").font(.caption).monospacedDigit().frame(width: 34, alignment: .trailing)
                Button(tr("Cancel", "Huỷ")) { ai.cancelInstall(choice.lang) }
            } else if !choice.isInstalled {
                Button(tr("Add", "Cài")) { ai.install(choice.lang) }
            } else if choice.lang == interpreter.foreign {
                Label(tr("In use", "Đang dùng"), systemImage: "checkmark").font(.callout).foregroundStyle(.green)
            } else {
                Button(tr("Use", "Dùng")) { interpreter.choose(choice.lang) }
                if choice.isRemovable {
                    Button { removing = choice } label: { Image(systemName: "trash") }
                        .help(tr("Remove", "Gỡ"))
                        .accessibilityLabel(tr("Remove \(choice.lang.label)", "Gỡ \(choice.lang.label)"))
                }
            }
        }
        .padding(.vertical, 3)
    }

    private func size(_ choice: LocalAI.Choice) -> String { ByteCountFormatter.string(fromByteCount: choice.size, countStyle: .file) }

    private func detail(_ choice: LocalAI.Choice) -> String {
        if !choice.isRemovable && choice.isInstalled { return tr("Built in", "Có sẵn") }
        let size = choice.isInstalled ? size(choice) : tr("Download \(size(choice))", "Tải \(size(choice))")
        return choice.voiceGroup == nil ? size + tr(" · macOS voice", " · giọng của macOS") : size
    }
}
