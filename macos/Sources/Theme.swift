import SwiftUI

/// Màu của app, dùng chung cho Mac và iPhone.
enum Theme {
    static let paper = Color(hex: 0xFAF8F4)
    static let sand = Color(hex: 0xF2EFE7)
    static let line = Color(hex: 0xE3DED2)
    static let ink = Color(hex: 0x10233E)
    static let inkSoft = Color(hex: 0x5B6778)
    /// Người đối diện, và những gì đang được chọn.
    static let sky = Color(hex: 0x8DCBF8)
    /// Chỉ dùng cho nút nghe và trạng thái đang nghe.
    static let coral = Color(hex: 0xD9402B)

    static func font(_ size: CGFloat, _ weight: Font.Weight = .regular) -> Font { .system(size: size, weight: weight, design: .rounded) }
}

extension Color {
    init(hex: UInt32) {
        self.init(red: Double(hex >> 16 & 255) / 255, green: Double(hex >> 8 & 255) / 255, blue: Double(hex & 255) / 255)
    }
}

/// Cờ tròn của nước nói tiếng này nhiều nhất.
struct Flag: View {
    let lang: Lang
    var size: CGFloat = 28

    private var emoji: String {
        let region = lang.voiceCode.suffix(2).unicodeScalars.compactMap { Unicode.Scalar(127_397 + $0.value) }
        return String(String.UnicodeScalarView(region))
    }

    var body: some View {
        Text(emoji)
            .font(.system(size: size * 1.55))
            .fixedSize()
            .frame(width: size, height: size)
            .clipShape(Circle())
            .overlay(Circle().strokeBorder(Theme.ink.opacity(0.12)))
            .accessibilityHidden(true)
    }
}

extension View {
    /// Nền có viền mảnh, dùng cho nút, ô tìm và thẻ.
    func surface(_ fill: Color, border: Color = Theme.line, in shape: some InsettableShape = Capsule()) -> some View {
        background { shape.fill(border).overlay(shape.inset(by: 1).fill(fill)) }
    }
}

/// Nút viên thuốc: `filled` cho việc chính, còn lại là nền cát.
struct PillButton: ButtonStyle {
    var filled = false

    func makeBody(configuration: Configuration) -> some View {
        configuration.label
            .font(Theme.font(13, .semibold))
            .foregroundStyle(filled ? Theme.paper : Theme.ink)
            .padding(.horizontal, 14)
            .frame(minHeight: 32)
            .surface(filled ? Theme.ink : Theme.sand, border: filled ? Theme.ink : Theme.line)
            .opacity(configuration.isPressed ? 0.7 : 1)
            .contentShape(Capsule())
    }
}

/// Nút tròn chỉ có biểu tượng.
struct RoundButton: ButtonStyle {
    var size: CGFloat = 34

    func makeBody(configuration: Configuration) -> some View {
        configuration.label
            .font(.system(size: size * 0.4, weight: .semibold))
            .foregroundStyle(Theme.ink)
            .frame(width: size, height: size)
            .surface(Theme.sand, in: Circle())
            .opacity(configuration.isPressed ? 0.7 : 1)
            .contentShape(Circle())
    }
}

/// Nút nghe / dừng lớn.
struct ListenButton: View {
    let isRunning: Bool
    let symbol: String
    var size: CGFloat = 60
    let action: () -> Void

    var body: some View {
        Button(action: action) {
            Image(systemName: isRunning ? "stop.fill" : symbol)
                .font(.system(size: size * 0.36, weight: .bold))
                .foregroundStyle(.white)
                .frame(width: size, height: size)
                .background(isRunning ? Theme.coral : Theme.ink, in: Circle())
                .contentShape(Circle())
        }
        .buttonStyle(.plain)
        .accessibilityLabel(isRunning ? tr("Stop", "Dừng") : tr("Start", "Bắt đầu"))
    }
}

/// Chọn một trong vài lựa chọn, cái đang chọn nền xanh trời.
struct PillPicker<Value: Hashable>: View {
    let title: String
    let options: [(Value, String)]
    @Binding var selection: Value

    var body: some View {
        HStack(spacing: 2) {
            ForEach(options, id: \.0) { value, label in
                Button { selection = value } label: {
                    Text(label)
                        .font(Theme.font(13, selection == value ? .semibold : .regular))
                        .foregroundStyle(Theme.ink)
                        .lineLimit(1)
                        .fixedSize()
                        .padding(.horizontal, 13)
                        .frame(height: 28)
                        .background(selection == value ? Theme.sky : .clear, in: Capsule())
                        .contentShape(Capsule())
                }
                .buttonStyle(.plain)
                .accessibilityAddTraits(selection == value ? .isSelected : [])
            }
        }
        .padding(2)
        .surface(Theme.sand)
        .accessibilityElement(children: .contain)
        .accessibilityLabel(title)
    }
}

struct SearchField: View {
    let prompt: String
    @Binding var text: String

    var body: some View {
        HStack(spacing: 8) {
            Image(systemName: "magnifyingglass").foregroundStyle(Theme.inkSoft).accessibilityHidden(true)
            TextField("", text: $text, prompt: Text(prompt).foregroundStyle(Theme.inkSoft))
                .textFieldStyle(.plain)
                .foregroundStyle(Theme.ink)
                .accessibilityLabel(prompt)
            if !text.isEmpty {
                Button { text = "" } label: { Image(systemName: "xmark.circle.fill").foregroundStyle(Theme.inkSoft) }
                    .buttonStyle(.plain)
                    .accessibilityLabel(tr("Clear search", "Xoá chữ đang tìm"))
            }
        }
        .font(Theme.font(14))
        .padding(.horizontal, 14)
        .frame(height: 38)
        .surface(Theme.sand)
    }
}

/// Độ to của tiếng đang nghe, để vẽ sóng.
@MainActor
final class Meter: ObservableObject {
    nonisolated static let count = 36
    @Published private(set) var bars = [Double](repeating: 0, count: count)

    /// PCM int16 mono 16 kHz; mỗi vạch là 0,1 giây.
    func push(_ pcm: Data) {
        let new: [Double] = pcm.withUnsafeBytes { raw in
            let samples = raw.bindMemory(to: Int16.self)
            return stride(from: 0, to: samples.count, by: 1_600).map { start in
                let part = samples[start..<min(start + 1_600, samples.count)]
                let power = part.reduce(0.0) { $0 + Double($1) * Double($1) } / Double(part.count)
                // -40 dB trở xuống coi như im lặng.
                return max(0, min(1, 1 + log10(max(power, 1) / 1.07e9) / 4))
            }
        }
        bars = Array((bars + new).suffix(Self.count))
    }

    func reset() { bars = Array(repeating: 0, count: Self.count) }
}

struct Waveform: View {
    @ObservedObject var meter: Meter
    let isActive: Bool

    var body: some View { WaveBars(levels: meter.bars, isActive: isActive) }
}

struct WaveBars: View {
    let levels: [Double]
    let isActive: Bool
    private let height: CGFloat = 34

    var body: some View {
        HStack(spacing: 0) {
            ForEach(Array(levels.enumerated()), id: \.offset) { _, level in
                Capsule()
                    .fill(isActive ? Theme.coral : Theme.line)
                    .frame(width: 4, height: 4 + (height - 4) * level)
                    .frame(maxWidth: .infinity)
            }
        }
        .frame(height: height)
        .animation(.linear(duration: 0.1), value: levels)
        .accessibilityHidden(true)
    }
}
