import SwiftUI

/// Chọn tiếng của người dùng, tiếng cần dịch, tải thêm và gỡ các tiếng.
struct LanguagesView: View {
    @ObservedObject var interpreter: Interpreter
    @ObservedObject var ai: LocalAI
    @State private var search = ""
    @State private var removing: LocalAI.Choice?

    private var matches: [LocalAI.Choice] {
        // Tìm được cả khi gõ không dấu.
        let query = search.trimmingCharacters(in: .whitespaces)
        let others = ai.choices.filter { $0.lang != interpreter.home }
        return query.isEmpty ? others : others.filter {
            $0.label.range(of: query, options: [.caseInsensitive, .diacriticInsensitive]) != nil || $0.lang.code == query.lowercased()
        }
    }

    var body: some View {
        VStack(alignment: .leading, spacing: 14) {
            HStack(alignment: .firstTextBaseline) {
                PageTitle(tr("Languages", "Ngôn ngữ"))
                Spacer()
                Label(tr("Works offline once downloaded", "Tải xong là dùng không cần mạng"), systemImage: "checkmark.circle")
                    .font(Theme.font(13)).foregroundStyle(Theme.inkSoft)
            }
            HStack {
                VStack(alignment: .leading, spacing: 2) {
                    Text(tr("My language", "Tiếng của tôi")).font(Theme.font(15, .semibold))
                    Text(tr("Everything is translated into this language.", "Mọi thứ được dịch sang tiếng này.")).font(Theme.font(12.5)).foregroundStyle(Theme.inkSoft)
                }
                Spacer()
                LangPicker(title: tr("My language", "Tiếng của tôi"), lang: interpreter.home, choices: ai.choices) { interpreter.choose(home: $0) }
            }
            SearchField(prompt: tr("Search languages", "Tìm ngôn ngữ"), text: $search)
            if let error = ai.installError { Text(error).foregroundStyle(Theme.coral).textSelection(.enabled) }
            if ai.choices.isEmpty {
                Text(tr("The on-device models are not ready yet.", "Bộ AI trên máy chưa sẵn sàng."))
                    .foregroundStyle(Theme.inkSoft).frame(maxWidth: .infinity, maxHeight: .infinity)
            } else {
                ScrollView {
                    VStack(alignment: .leading, spacing: 8) {
                        let installed = matches.filter(\.isInstalled), available = matches.filter { !$0.isInstalled }
                        if !installed.isEmpty {
                            title(tr("Downloaded", "Đã tải"))
                            ForEach(installed) { self.installed($0) }
                        }
                        if !available.isEmpty {
                            title(tr("More languages", "Tải thêm")).padding(.top, 14)
                            LazyVStack(spacing: 0) { ForEach(available) { self.available($0) } }
                        }
                        if matches.isEmpty { Text(tr("No match", "Không thấy")).foregroundStyle(Theme.inkSoft) }
                    }
                    .padding(.bottom, 24)
                }
            }
        }
        .padding([.horizontal, .top], 28)
        .confirmationDialog(
            tr("Remove \(removing?.lang.label ?? "")?", "Gỡ \(removing?.lang.label.lowercasedFirst ?? "")?"),
            isPresented: Binding(get: { removing != nil }, set: { if !$0 { removing = nil } }), presenting: removing
        ) { choice in
            Button(tr("Remove", "Gỡ"), role: .destructive) { ai.remove(choice.lang) }
        } message: { choice in
            Text(tr("Frees \(size(choice)). You can add it again later.", "Trống thêm \(size(choice)). Sau này cài lại được."))
        }
    }

    private func title(_ text: String) -> some View { Text(text).font(Theme.font(16, .bold)).accessibilityAddTraits(.isHeader) }

    private func name(_ choice: LocalAI.Choice, flag: CGFloat) -> some View {
        HStack(spacing: 14) {
            Flag(lang: choice.lang, size: flag)
            VStack(alignment: .leading, spacing: 2) {
                Text(choice.label).font(Theme.font(15, .semibold))
                Text(detail(choice)).font(Theme.font(12.5)).foregroundStyle(Theme.ink.opacity(0.7))
            }
            Spacer()
        }
    }

    /// Bấm cả hàng để dùng tiếng này.
    private func installed(_ choice: LocalAI.Choice) -> some View {
        let inUse = choice.lang == interpreter.foreign
        return HStack(spacing: 10) {
            Button { interpreter.choose(foreign: choice.lang) } label: {
                HStack {
                    name(choice, flag: 38)
                    if inUse { Label(tr("In use", "Đang dùng"), systemImage: "checkmark").font(Theme.font(13, .semibold)) }
                }
                .contentShape(Rectangle())
            }
            .buttonStyle(.plain)
            .accessibilityAddTraits(inUse ? .isSelected : [])
            if choice.isRemovable, !inUse {
                Button { removing = choice } label: { Image(systemName: "trash") }
                    .buttonStyle(RoundButton())
                    .help(tr("Remove", "Gỡ"))
                    .accessibilityLabel(tr("Remove \(choice.lang.label)", "Gỡ \(choice.lang.label.lowercasedFirst)"))
            }
        }
        .padding(.horizontal, 16)
        .frame(minHeight: 62)
        .background(inUse ? Theme.sky : Theme.sand, in: RoundedRectangle(cornerRadius: 20, style: .continuous))
    }

    private func available(_ choice: LocalAI.Choice) -> some View {
        VStack(spacing: 8) {
            HStack {
                name(choice, flag: 30)
                if ai.installing[choice.lang.code] == nil {
                    Button { ai.install(choice.lang.code) } label: { Image(systemName: "arrow.down.to.line") }
                        .buttonStyle(RoundButton())
                        .help(tr("Download", "Tải về"))
                        .accessibilityLabel(tr("Download \(choice.lang.label)", "Tải \(choice.lang.label.lowercasedFirst)"))
                } else {
                    Button { ai.cancelInstall(choice.lang.code) } label: { Image(systemName: "xmark") }
                        .buttonStyle(RoundButton())
                        .help(tr("Cancel", "Huỷ"))
                        .accessibilityLabel(tr("Cancel", "Huỷ"))
                }
            }
            if let progress = ai.installing[choice.lang.code] {
                DownloadBar(progress: progress)
            }
        }
        .padding(.vertical, 11)
        .padding(.horizontal, 4)
        .overlay(alignment: .bottom) { Rectangle().fill(Theme.line).frame(height: 1) }
    }

    private func size(_ choice: LocalAI.Choice) -> String { ByteCountFormatter.string(fromByteCount: choice.size, countStyle: .file) }

    private func detail(_ choice: LocalAI.Choice) -> String {
        var text = size(choice)
        if let progress = ai.installing[choice.lang.code] { text = tr("Downloading", "Đang tải") + " · \(text) (\(Int(progress * 100))%)" }
        return choice.voiceGroup == nil ? text + tr(" · macOS voice", " · giọng của macOS") : text
    }
}
