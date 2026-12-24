import Foundation

/// Chữ trên giao diện: tiếng Việt nếu máy dùng tiếng Việt hoặc người dùng chọn, còn lại là tiếng Anh.
func tr(_ english: String, _ vietnamese: String) -> String {
    let chosen = UserDefaults.standard.string(forKey: "interface") ?? ""
    let code = chosen.isEmpty ? Locale.preferredLanguages.first ?? "en" : chosen
    return code.hasPrefix("vi") ? vietnamese : english
}

/// Một trong hai ngôn ngữ app hỗ trợ.
enum Lang: String, CaseIterable, Hashable {
    case en, vi

    var other: Lang { self == .en ? .vi : .en }
    var voiceCode: String { self == .en ? "en-US" : "vi-VN" }
    var language: Locale.Language { Locale.Language(identifier: rawValue) }
    var label: String { self == .en ? tr("English", "Tiếng Anh") : tr("Vietnamese", "Tiếng Việt") }
    var short: String { self == .en ? "EN" : "VI" }
}

/// App nghe từ đâu.
enum Source: String, CaseIterable, Identifiable {
    /// Dịch cabin: tiếng từ YouTube, Zoom… được đọc đè bằng tiếng còn lại.
    case system
    case microphone

    var id: String { rawValue }
    var title: String { self == .system ? tr("YouTube / system audio", "YouTube / tiếng của máy") : tr("Microphone", "Micro") }
}

/// Ngôn ngữ đang được nói: tự nhận diện hoặc ép một chiều.
enum Mode: String, CaseIterable, Identifiable {
    case auto, en, vi

    var id: String { rawValue }
    var title: String {
        switch self {
        case .auto: return tr("Automatic", "Tự động")
        case .en: return tr("English → Vietnamese", "Anh → Việt")
        case .vi: return tr("Vietnamese → English", "Việt → Anh")
        }
    }
    var langs: [Lang] {
        switch self {
        case .auto: return [.en, .vi]
        case .en: return [.en]
        case .vi: return [.vi]
        }
    }
}

/// Một câu đã nghe được cùng bản dịch của nó.
struct Entry: Identifiable {
    let id = UUID()
    var lang: Lang
    var text: String
    var translation: String?
    var error: String?
}
