import Foundation

/// Một trong hai ngôn ngữ app hỗ trợ.
enum Lang: String, CaseIterable, Hashable {
    case en, vi

    var other: Lang { self == .en ? .vi : .en }
    var voiceCode: String { self == .en ? "en-US" : "vi-VN" }
    var language: Locale.Language { Locale.Language(identifier: rawValue) }
    var label: String { self == .en ? "English" : "Tiếng Việt" }
    var short: String { self == .en ? "EN" : "VI" }
}

/// App nghe từ đâu.
enum Source: String, CaseIterable, Identifiable {
    /// Dịch cabin: tiếng từ YouTube, Zoom… được đọc đè bằng tiếng còn lại.
    case system
    case microphone

    var id: String { rawValue }
    var title: String { self == .system ? "YouTube / tiếng của máy" : "Micro" }
}

/// Ngôn ngữ đang được nói: tự nhận diện hoặc ép một chiều.
enum Mode: String, CaseIterable, Identifiable {
    case auto, en, vi

    var id: String { rawValue }
    var title: String {
        switch self {
        case .auto: return "Tự động"
        case .en: return "Anh → Việt"
        case .vi: return "Việt → Anh"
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
