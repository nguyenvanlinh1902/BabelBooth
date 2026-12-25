import Speech
import SwiftUI
import Translation

/// Chọn tiếng nước ngoài. Bộ dịch offline do iOS tải và giữ, dùng chung với app Dịch của Apple.
struct LanguagesView: View {
    struct Choice: Identifiable {
        let lang: Lang
        let isInstalled: Bool
        /// Nghe được khi không có mạng.
        let hearsOffline: Bool
        var id: String { lang.code }
    }

    @EnvironmentObject private var booth: Booth
    @Environment(\.dismiss) private var dismiss
    @State private var query = ""
    @State private var choices: [Choice] = []
    @State private var download: TranslationSession.Configuration?

    private var matches: [Choice] {
        let query = query.trimmingCharacters(in: .whitespaces)
        return query.isEmpty ? choices : choices.filter { $0.lang.label.range(of: query, options: [.caseInsensitive, .diacriticInsensitive]) != nil }
    }

    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 10) {
                HStack {
                    Text(tr("Languages", "Ngôn ngữ")).font(Theme.font(34, .bold)).accessibilityAddTraits(.isHeader)
                    Spacer()
                    Button { dismiss() } label: { Image(systemName: "xmark") }.buttonStyle(RoundButton(size: 44)).accessibilityLabel(tr("Close", "Đóng"))
                }
                SearchField(prompt: tr("Search languages", "Tìm ngôn ngữ"), text: $query)
                section(tr("Downloaded", "Đã tải"), matches.filter(\.isInstalled))
                section(tr("More languages", "Tải thêm"), matches.filter { !$0.isInstalled })
                Text(tr("Translation works offline once downloaded. To remove a language, open Settings → Apps → Translate.", "Tải xong là dịch không cần mạng. Muốn gỡ thì vào Cài đặt → Ứng dụng → Dịch."))
                    .font(Theme.font(14)).foregroundStyle(Theme.inkSoft).padding(.top, 14)
            }
            .padding(20)
        }
        .foregroundStyle(Theme.ink)
        .task { await reload() }
        .translationTask(download) { session in
            // iOS hiện hộp hỏi tải, tải xong thì hàm này mới trả về.
            try? await session.prepareTranslation()
            await reload()
        }
    }

    @ViewBuilder
    private func section(_ title: String, _ choices: [Choice]) -> some View {
        if !choices.isEmpty {
            Text(title).font(Theme.font(18, .bold)).padding(.top, 14).accessibilityAddTraits(.isHeader)
            ForEach(choices) { row($0) }
        }
    }

    private func row(_ choice: Choice) -> some View {
        let inUse = choice.lang == booth.foreign
        return Button {
            booth.choose(choice.lang)
            choice.isInstalled ? dismiss() : fetch(choice.lang)
        } label: {
            HStack(spacing: 14) {
                Flag(lang: choice.lang, size: 42)
                VStack(alignment: .leading, spacing: 2) {
                    Text(choice.lang.label).font(Theme.font(18, .semibold))
                    Text(choice.hearsOffline ? tr("Fully offline", "Dùng không cần mạng") : tr("Listening needs internet", "Phần nghe cần mạng"))
                        .font(Theme.font(14)).foregroundStyle(Theme.ink.opacity(0.7))
                }
                Spacer()
                Image(systemName: choice.isInstalled ? (inUse ? "checkmark" : "chevron.right") : "arrow.down.to.line").font(.system(size: 16, weight: .bold)).accessibilityHidden(true)
            }
            .padding(.horizontal, 16)
            .frame(minHeight: 70)
            .background(inUse ? Theme.sky : Theme.sand, in: RoundedRectangle(cornerRadius: 22, style: .continuous))
            .contentShape(Rectangle())
        }
        .buttonStyle(.plain)
        .accessibilityAddTraits(inUse ? .isSelected : [])
    }

    private func fetch(_ lang: Lang) {
        let wanted = TranslationSession.Configuration(source: lang.language, target: Lang.vi.language)
        if download == wanted { download?.invalidate() } else { download = wanted }
    }

    /// Những tiếng iOS vừa nghe được vừa dịch được với tiếng Việt.
    private func reload() async {
        let availability = LanguageAvailability()
        let heard = Set(SFSpeechRecognizer.supportedLocales().compactMap { $0.language.languageCode?.identifier })
        var codes: [String] = []
        for language in await availability.supportedLanguages {
            if let code = language.languageCode?.identifier, code != "vi", heard.contains(code), !codes.contains(code) { codes.append(code) }
        }
        var found: [Choice] = []
        for code in codes {
            let lang = Lang(code: code)
            let status = await availability.status(from: lang.language, to: Lang.vi.language)
            guard status != .unsupported else { continue }
            let offline = [lang, .vi].allSatisfy { SFSpeechRecognizer(locale: Locale(identifier: $0.voiceCode))?.supportsOnDeviceRecognition ?? false }
            found.append(Choice(lang: lang, isInstalled: status == .installed, hearsOffline: offline))
        }
        #if DEBUG
        if UserDefaults.standard.string(forKey: "screen") != nil {
            found = ["th", "ja", "en", "ru", "ko", "fr", "zh", "de"].map { Choice(lang: Lang(code: $0), isInstalled: ["th", "ja"].contains($0), hearsOffline: false) }
        }
        #endif
        choices = found.sorted { $0.lang.label.localizedCompare($1.lang.label) == .orderedAscending }
    }
}
