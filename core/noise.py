"""Lọc còi xe, tiếng đường, tiếng đám đông trước khi nghe. Chỉ lọc khi thật sự ồn: tiếng đã sạch mà lọc thêm thì
nghe kém đi một chút, lại tốn CPU."""
import collections
import sys
import threading

import numpy as np

import languages

RATE = 16_000
FRAME = 512
COMPONENT = "noise"
WINDOW = 10 * RATE // FRAME   # đo độ ồn trên chừng này khung gần nhất
DELAY = 640                   # model trả âm thanh trễ chừng này mẫu
CONTEXT = 1.2                 # số giây đưa cho bộ nhận tiếng người, để nó có ngữ cảnh
QUIET = -50                   # dB, nền nhỏ hơn mức này coi như yên tĩnh
NOISY, CLEAR = 12, 18         # tiếng người to hơn nền dưới mức đầu thì bắt đầu lọc, trên mức sau thì thôi


def decibels(energies):
    return 10 * np.log10(np.mean(energies) + 1e-12)


class Cleaner:
    """Gọi với từng đoạn âm thanh, trả về đoạn để nghe. Model chưa tải xong thì trả lại nguyên vẹn."""

    def __init__(self, vad):
        self.vad = vad
        self.denoiser = self.loader = None
        self.reset()

    def reset(self):
        self.recent = np.zeros(0, dtype=np.float32)
        self.unmeasured = 0
        self.frames = collections.deque(maxlen=WINDOW)  # (độ lớn, khả năng là tiếng người)
        self.active = False
        self.denoiser = self.loader = None  # dừng nghe thì trả RAM

    def load(self):
        try:
            if not (languages.root() / COMPONENT).exists():
                languages.fetch([COMPONENT])
            import sherpa_onnx

            model = sherpa_onnx.OfflineSpeechDenoiserModelConfig(num_threads=1)
            model.dpdfnet.model = str(languages.root() / COMPONENT / "dpdfnet8.onnx")
            denoiser = sherpa_onnx.OnlineSpeechDenoiser(sherpa_onnx.OnlineSpeechDenoiserConfig(model=model))
            if self.loader is threading.current_thread():  # chưa bị reset trong lúc nạp
                self.denoiser = denoiser
        except Exception as error:  # không có mạng: vẫn nghe được, chỉ là không lọc, lần sau thử lại
            print(f"noise: {error}", file=sys.stderr, flush=True)

    def __call__(self, samples):
        before = self.recent
        active = self.active
        self.measure(samples)
        if self.active and not self.denoiser:
            # Đa số lúc nghe là yên tĩnh, nên tới khi ồn mới nạp model.
            self.active = False
            if not self.loader:
                self.loader = threading.Thread(target=self.load, daemon=True)
                self.loader.start()
            return samples
        if self.active and not active:
            # Cho model nghe trước một đoạn đã qua, rồi bỏ phần đã đưa ra, để chỗ nối không bị lặp hay mất tiếng.
            self.denoiser.reset()
            self.run(before)
            return self.run(samples)[min(DELAY, len(before)):]
        if active and not self.active:
            return np.concatenate([before[-DELAY:], samples])
        return self.run(samples) if self.active else samples

    def run(self, samples):
        return np.asarray(self.denoiser.run(samples, RATE).samples, dtype=np.float32)

    def measure(self, samples):
        self.recent = np.concatenate([self.recent, samples])[-int(CONTEXT * RATE):]
        self.unmeasured += len(samples)
        if self.unmeasured < 0.4 * RATE:
            return
        count = min(self.unmeasured, len(self.recent)) // FRAME
        self.unmeasured = 0
        framed = self.recent[len(self.recent) % FRAME:]
        energies = np.mean(framed.reshape(-1, FRAME) ** 2, axis=1)
        self.frames.extend(zip(energies[-count:], self.vad(framed)[-count:]))
        noise = [energy for energy, voice in self.frames if voice < 0.1]
        speech = [energy for energy, voice in self.frames if voice > 0.5]
        if len(noise) < 8:
            return  # nói liền không nghỉ, chưa biết nền ra sao
        background = decibels(noise)
        gap = decibels(speech) - background if len(speech) >= 8 else 0
        self.active = background > QUIET and gap < (CLEAR if self.active else NOISY)
