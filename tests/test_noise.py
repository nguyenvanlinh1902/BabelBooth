"""Bộ lọc ồn: chỉ bật khi ồn, và chỗ bật tắt không lặp hay mất tiếng. Dùng model giả nên không phải tải gì."""
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "core"))
import noise

RATE = noise.RATE
noise.Cleaner.load = lambda self: None


class Delayed:
    """Trả lại đúng những gì nhận, trễ như model thật."""

    def reset(self):
        self.held = np.zeros(0, dtype=np.float32)

    def run(self, samples, _):
        self.held = np.concatenate([self.held, samples])
        out, self.held = self.held[:-noise.DELAY], self.held[-noise.DELAY:]
        return type("Audio", (), {"samples": out})


def voice(framed):
    """Coi tiếng to hơn 0,2 là tiếng người."""
    return (np.abs(framed.reshape(-1, noise.FRAME)).max(axis=1) > 0.2).astype(float)


def play(background):
    """Cứ 1 giây nói lại 1 giây nghỉ; `background` là độ to của nền theo từng giây."""
    cleaner = noise.Cleaner(voice)
    cleaner.denoiser = Delayed()
    seconds = np.arange(len(background) * RATE) // RATE
    sound = np.where(seconds % 2 == 0, 0.3, np.array(background)[seconds])
    sound = (sound * np.sign(np.sin(np.arange(len(sound)) * 0.3 + 0.1)) * (1 - np.arange(len(sound)) * 1e-7)).astype(np.float32)
    out, active = [], []
    for start in range(0, len(sound), 3_200):
        out.append(cleaner(sound[start:start + 3_200]))
        active.append(cleaner.active)
    return sound, np.concatenate(out), active


sound, out, active = play([0.0005] * 20)
assert not any(active) and np.array_equal(sound, out)

sound, out, active = play([0.1] * 20)
assert active[-1] and np.array_equal(sound[:len(out)], out) and len(sound) - len(out) == noise.DELAY

sound, out, active = play([0.1] * 12 + [0.0005] * 24)
assert any(active) and not active[-1] and np.array_equal(sound, out)
print("OK")
