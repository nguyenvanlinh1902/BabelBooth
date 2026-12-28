#if DEBUG
import AVFoundation

/// `-selftest <thư mục>`: tải gói nghe rồi cho nghe các file <mã tiếng>.wav đúng như từ micro, in kết quả và thoát. Dùng trong CI.
@MainActor
enum SelfTest {
    static func run() async {
        guard let folder = UserDefaults.standard.string(forKey: "selftest") else { return }
        Packs.shared.fetch(for: .en)
        while let done = Packs.shared.progress["sensevoice"] {
            print("Pack \(Int(done * 100))%")
            try? await Task.sleep(for: .seconds(3))
        }
        var isRight = Ears.canHear(.en) && Ears.canHear(.vi)
        print("Pack ready: \(isRight)")
        for file in (try? FileManager.default.contentsOfDirectory(at: URL(filePath: folder), includingPropertiesForKeys: nil)) ?? [] where file.pathExtension == "wav" {
            let spoken = Lang(code: file.deletingPathExtension().lastPathComponent)
            let start = Date()
            let heard = try? await hear(file, foreign: spoken == .vi ? .en : spoken)
            print("HEARD \(spoken.code) as \(heard?.0.code ?? "-"): \(heard?.1 ?? "") (\(Int(Date().timeIntervalSince(start) * 1000)) ms)")
            if heard?.0 != spoken { isRight = false }
        }
        print(isRight ? "SELFTEST OK" : "SELFTEST FAILED")
        exit(isRight ? 0 : 1)
    }

    static func hear(_ url: URL, foreign: Lang) async throws -> (Lang, String)? {
        let file = try AVAudioFile(forReading: url)
        let utterance = Utterance(apple: [:], local: [foreign, .vi])
        while file.framePosition < file.length, let buffer = AVAudioPCMBuffer(pcmFormat: file.processingFormat, frameCapacity: 4_096) {
            try file.read(into: buffer)
            utterance.append(buffer)
        }
        return await utterance.finish()
    }
}
#endif
