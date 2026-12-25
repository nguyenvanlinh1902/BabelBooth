import Foundation

/// Chữ trên giao diện: tiếng Việt nếu máy dùng tiếng Việt hoặc người dùng chọn, còn lại là tiếng Anh.
func tr(_ english: String, _ vietnamese: String) -> String {
    let chosen = UserDefaults.standard.string(forKey: "interface") ?? ""
    let code = chosen.isEmpty ? Locale.preferredLanguages.first ?? "en" : chosen
    return code.hasPrefix("vi") ? vietnamese : english
}

extension String {
    /// "Tiếng Nga" → "tiếng Nga" khi nằm giữa câu.
    var lowercasedFirst: String { prefix(1).lowercased() + dropFirst() }
}

/// Tiếng Việt hoặc một tiếng nước ngoài, theo mã ISO 639-1.
struct Lang: Hashable {
    let code: String

    static let vi = Lang(code: "vi"), en = Lang(code: "en")

    /// Mã, hệ chữ và nước phổ biến nhất, ví dụ ["zh", "Hans", "CN"].
    private var parts: [String] { language.maximalIdentifier.components(separatedBy: "-") }
    var voiceCode: String { "\(code)-\(parts.last ?? "")" }
    /// Tiếng viết liền, không có khoảng trắng giữa các từ.
    var isSpaceless: Bool { !["Hans", "Hant", "Jpan", "Thai", "Laoo", "Khmr", "Mymr"].allSatisfy { !parts.contains($0) } }
    var language: Locale.Language { Locale.Language(identifier: code) }
    var label: String {
        let name = Locale(identifier: tr("en", "vi")).localizedString(forLanguageCode: code) ?? code
        return name.prefix(1).uppercased() + name.dropFirst()
    }
    /// "Nga" thay cho "Tiếng Nga", để ghép thành "Nga ⇄ Việt".
    var name: String { label.replacingOccurrences(of: "Tiếng ", with: "") }
    var short: String { code.uppercased() }
}

/// App nghe từ đâu.
enum Source: String, CaseIterable, Identifiable {
    /// Dịch cabin: tiếng từ YouTube, Zoom… được đọc đè bằng tiếng còn lại.
    case system
    case microphone

    var id: String { rawValue }
    var title: String { self == .system ? tr("YouTube / system audio", "YouTube / tiếng của máy") : tr("Microphone", "Micro") }
    var short: String { self == .system ? tr("This Mac's sound", "Tiếng của máy") : tr("Microphone", "Micro") }
}

/// Chiều dịch: tự nhận diện hoặc ép một chiều.
enum Mode: String, CaseIterable, Identifiable {
    case auto
    /// Tiếng nước ngoài → Việt. Giữ tên "en" đã lưu trong cài đặt của bản cũ.
    case foreign = "en"
    case vi

    var id: String { rawValue }
    func title(_ foreign: Lang) -> String {
        switch self {
        case .auto: return tr("Automatic", "Tự động")
        case .foreign: return "\(foreign.name) → \(Lang.vi.name)"
        case .vi: return "\(Lang.vi.name) → \(foreign.name)"
        }
    }
    func langs(_ foreign: Lang) -> [Lang] {
        switch self {
        case .auto: return [foreign, .vi]
        case .foreign: return [foreign]
        case .vi: return [.vi]
        }
    }
}

/// Một câu đã nghe được cùng bản dịch của nó.
struct Entry: Identifiable {
    let id = UUID()
    var lang: Lang
    /// Tiếng của bản dịch.
    let target: Lang
    var text: String
    /// Lúc bắt đầu và kết thúc câu nói; nil nếu là câu gõ tay.
    var time: ClosedRange<Double>?
    var translation: String?
    var error: String?
}
