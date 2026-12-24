import AVFoundation
import CoreAudio
import Foundation

/// Lấy tiếng mọi app khác đang phát (YouTube, Zoom…), phát lại nhỏ hơn làm nền và gửi bản 16 kHz đi nhận dạng.
/// Dùng process tap của Core Audio nên không cần micro hay cài driver âm thanh ảo.
final class SystemAudio: @unchecked Sendable {
    struct Failure: LocalizedError {
        let step: String
        let status: OSStatus
        var errorDescription: String? { tr("\(step) (code \(status))", "\(step) (mã \(status))") }
    }

    /// Nhận mẫu int16 mono 16 kHz trên main thread.
    var onSamples: ((Data) -> Void)?
    /// Thiết bị phát đổi (cắm tai nghe…), cần mở lại.
    var onDeviceChange: (() -> Void)?

    private let lock = NSLock()
    private var targetGain: Float = 1
    private var heard = false

    private var tap = AudioObjectID(kAudioObjectUnknown)
    private var aggregate = AudioObjectID(kAudioObjectUnknown)
    private var ioProc: AudioDeviceIOProcID?
    private var deviceListener: AudioObjectPropertyListenerBlock?
    private let queue = DispatchQueue(label: "babelbooth.system-audio")
    /// Mọi thao tác mở/đóng thiết bị chạy lần lượt ở đây.
    private let control = DispatchQueue(label: "babelbooth.system-audio.control")
    private var converter: AVAudioConverter?
    private var pending = Data()

    private static let speechFormat = AVAudioFormat(commonFormat: .pcmFormatInt16, sampleRate: 16_000, channels: 1, interleaved: true)!

    /// Âm lượng tiếng gốc, 0...1. Chuyển mượt trong khoảng 0,1 giây.
    func setGain(_ gain: Float) {
        lock.lock(); targetGain = gain; lock.unlock()
    }

    /// Đã từng nhận được âm thanh khác 0 chưa. Không có quyền thì macOS chỉ trả về im lặng.
    var hasHeardAnything: Bool {
        lock.lock(); defer { lock.unlock() }
        return heard
    }

    /// Core Audio đứng đợi tới khi người dùng trả lời hộp thoại xin quyền, nên không được chạy trên main thread.
    func start() async throws {
        try await withCheckedThrowingContinuation { (continuation: CheckedContinuation<Void, Error>) in
            control.async {
                self.close()
                do {
                    try self.open()
                    continuation.resume()
                } catch {
                    self.close()
                    continuation.resume(throwing: error)
                }
            }
        }
    }

    func stop() { control.async { self.close() } }

    private func open() throws {
        // Phải loại chính app này ra, nếu không giọng dịch sẽ bị nghe và dịch lại mãi.
        let own = try ownProcessObject()
        let description = CATapDescription(stereoGlobalTapButExcludeProcesses: [own])
        description.uuid = UUID()
        description.isPrivate = true
        description.muteBehavior = .mutedWhenTapped
        try check(AudioHardwareCreateProcessTap(description, &tap), tr("Could not capture system audio", "Không lấy được âm thanh của máy"))

        var output = AudioObjectID(kAudioObjectUnknown)
        try read(AudioObjectID(kAudioObjectSystemObject), kAudioHardwarePropertyDefaultOutputDevice, &output, tr("No speaker found", "Không tìm thấy loa"))
        var uidRef: Unmanaged<CFString>?
        try read(output, kAudioDevicePropertyDeviceUID, &uidRef, tr("Could not read the output device", "Không đọc được thiết bị loa"))
        guard let uid = uidRef?.takeRetainedValue() as String? else { throw Failure(step: tr("Could not read the output device", tr("Could not read the output device", "Không đọc được thiết bị loa")), status: -1) }

        let config: [String: Any] = [
            kAudioAggregateDeviceNameKey: "BabelBooth",
            kAudioAggregateDeviceUIDKey: UUID().uuidString,
            kAudioAggregateDeviceMainSubDeviceKey: uid,
            kAudioAggregateDeviceIsPrivateKey: true,
            kAudioAggregateDeviceIsStackedKey: false,
            kAudioAggregateDeviceTapAutoStartKey: true,
            kAudioAggregateDeviceSubDeviceListKey: [[kAudioSubDeviceUIDKey: uid]],
            kAudioAggregateDeviceTapListKey: [[
                kAudioSubTapUIDKey: description.uuid.uuidString,
                kAudioSubTapDriftCompensationKey: true,
            ]],
        ]
        try check(AudioHardwareCreateAggregateDevice(config as CFDictionary, &aggregate), tr("Could not create the audio path", "Không tạo được đường âm thanh"))

        var rate = Float64(0)
        try read(aggregate, kAudioDevicePropertyNominalSampleRate, &rate, tr("Could not read the sample rate", "Không đọc được tần số lấy mẫu"))
        guard let source = AVAudioFormat(standardFormatWithSampleRate: rate, channels: 1),
              let converter = AVAudioConverter(from: source, to: Self.speechFormat) else {
            throw Failure(step: tr("Unsupported audio format", "Định dạng âm thanh không hỗ trợ"), status: -1)
        }
        self.converter = converter

        let ramp = Float(1 / (rate * 0.1))
        var gain: Float = 1
        try check(AudioDeviceCreateIOProcIDWithBlock(&ioProc, aggregate, nil) { [weak self] _, input, _, output, _ in
            guard let self else { return }
            let inputs = UnsafeMutableAudioBufferListPointer(UnsafeMutablePointer(mutating: input))
            let outputs = UnsafeMutableAudioBufferListPointer(output)
            // Tai nghe có micro cũng góp một luồng vào; luồng của tap luôn nằm cuối.
            guard let last = inputs.last, let samples = last.mData?.assumingMemoryBound(to: Float.self) else { return }
            let channels = Int(last.mNumberChannels)
            guard channels > 0 else { return }
            let frames = Int(last.mDataByteSize) / MemoryLayout<Float>.size / channels

            self.lock.lock()
            let target = self.targetGain
            self.lock.unlock()

            guard let mono = AVAudioPCMBuffer(pcmFormat: source, frameCapacity: AVAudioFrameCount(frames)),
                  let monoData = mono.floatChannelData?[0] else { return }
            mono.frameLength = AVAudioFrameCount(frames)
            var peak: Float = 0
            for frame in 0..<frames {
                let left = samples[frame * channels]
                let right = channels > 1 ? samples[frame * channels + 1] : left
                monoData[frame] = (left + right) / 2
                peak = max(peak, abs(left), abs(right))

                gain += max(-ramp, min(ramp, target - gain))
                var channel = 0
                for buffer in outputs {
                    let count = Int(buffer.mNumberChannels)
                    if let data = buffer.mData?.assumingMemoryBound(to: Float.self),
                       (frame + 1) * count * MemoryLayout<Float>.size <= Int(buffer.mDataByteSize) {
                        for index in 0..<count {
                            let value = channel + index == 0 ? left : (channel + index == 1 ? right : 0)
                            data[frame * count + index] = value * gain
                        }
                    }
                    channel += count
                }
            }
            if peak > 0 {
                self.lock.lock(); self.heard = true; self.lock.unlock()
            }
            self.queue.async { self.forward(mono) }
        }, tr("Could not read system audio", "Không đọc được âm thanh của máy"))
        try check(AudioDeviceStart(aggregate, ioProc), tr("Could not start the audio path", "Không bật được đường âm thanh"))

        let listener: AudioObjectPropertyListenerBlock = { [weak self] _, _ in self?.onDeviceChange?() }
        var address = Self.address(kAudioHardwarePropertyDefaultOutputDevice)
        AudioObjectAddPropertyListenerBlock(AudioObjectID(kAudioObjectSystemObject), &address, .main, listener)
        deviceListener = listener
    }

    /// Đóng tap thì macOS tự trả lại tiếng gốc cho các app.
    private func close() {
        if let deviceListener {
            var address = Self.address(kAudioHardwarePropertyDefaultOutputDevice)
            AudioObjectRemovePropertyListenerBlock(AudioObjectID(kAudioObjectSystemObject), &address, .main, deviceListener)
        }
        deviceListener = nil
        if aggregate != kAudioObjectUnknown {
            if let ioProc {
                AudioDeviceStop(aggregate, ioProc)
                AudioDeviceDestroyIOProcID(aggregate, ioProc)
            }
            AudioHardwareDestroyAggregateDevice(aggregate)
        }
        ioProc = nil
        aggregate = AudioObjectID(kAudioObjectUnknown)
        if tap != kAudioObjectUnknown { AudioHardwareDestroyProcessTap(tap) }
        tap = AudioObjectID(kAudioObjectUnknown)
        queue.sync {
            pending.removeAll()
            converter = nil
        }
    }

    private func forward(_ buffer: AVAudioPCMBuffer) {
        guard let converter else { return }
        let capacity = AVAudioFrameCount(Double(buffer.frameLength) * 16_000 / buffer.format.sampleRate) + 64
        guard let output = AVAudioPCMBuffer(pcmFormat: Self.speechFormat, frameCapacity: capacity) else { return }
        var used = false
        converter.convert(to: output, error: nil) { _, status in
            status.pointee = used ? .noDataNow : .haveData
            defer { used = true }
            return used ? nil : buffer
        }
        guard let samples = output.int16ChannelData?[0] else { return }
        pending.append(UnsafeRawBufferPointer(start: samples, count: Int(output.frameLength) * 2).bindMemory(to: UInt8.self))
        guard pending.count >= 8_000 else { return }
        let chunk = pending
        pending.removeAll()
        DispatchQueue.main.async { self.onSamples?(chunk) }
    }

    private func ownProcessObject() throws -> AudioObjectID {
        var pid = ProcessInfo.processInfo.processIdentifier
        var object = AudioObjectID(kAudioObjectUnknown)
        var size = UInt32(MemoryLayout<AudioObjectID>.size)
        var address = Self.address(kAudioHardwarePropertyTranslatePIDToProcessObject)
        let status = AudioObjectGetPropertyData(
            AudioObjectID(kAudioObjectSystemObject), &address, UInt32(MemoryLayout<pid_t>.size), &pid, &size, &object
        )
        try check(status, tr("Could not separate the translated voice from system audio", "Không tách được giọng dịch khỏi âm thanh của máy"))
        guard object != kAudioObjectUnknown else { throw Failure(step: tr("Could not separate the translated voice from system audio", tr("Could not separate the translated voice from system audio", "Không tách được giọng dịch khỏi âm thanh của máy")), status: -1) }
        return object
    }

    private func read<T>(_ object: AudioObjectID, _ selector: AudioObjectPropertySelector, _ value: inout T, _ step: String) throws {
        var address = Self.address(selector)
        var size = UInt32(MemoryLayout<T>.size)
        try check(withUnsafeMutablePointer(to: &value) { AudioObjectGetPropertyData(object, &address, 0, nil, &size, $0) }, step)
    }

    private func check(_ status: OSStatus, _ step: String) throws {
        if status != noErr { throw Failure(step: step, status: status) }
    }

    private static func address(_ selector: AudioObjectPropertySelector) -> AudioObjectPropertyAddress {
        AudioObjectPropertyAddress(mSelector: selector, mScope: kAudioObjectPropertyScopeGlobal, mElement: kAudioObjectPropertyElementMain)
    }
}
