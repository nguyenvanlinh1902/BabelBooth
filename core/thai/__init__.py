"""Chữ Thái → ký hiệu phát âm cho giọng MakHam.

normalizer, kokoro, fallback và _th2ipa lấy từ FastThaiG2P (github.com/awslabs/FastThaiG2P, commit e739b07, Apache-2.0, xem LICENSE;
_th2ipa vốn của TLTK, Đại học Chulalongkorn, BSD), chỉ bỏ phần cần thư viện pythainlp.
Phần tách từ dưới đây viết riêng cho app để khỏi kèm pythainlp nặng 65 MB. Từ điển nằm trong gói "makham".
"""
import json
import re

import languages

from .kokoro import ipa_to_kokoro
from .normalizer import normalize

# Chỗ không được cắt: trước nguyên âm và dấu đi sau, sau nguyên âm đứng trước.
AFTER = set("ะัาำิีึืฺุูๅ็่้๊๋์ํ๎ๆ")
BEFORE = set("เแโใไ")
OTHER = re.compile(r"[^\u0e00-\u0e7f]+")
REPEAT = "ๆ"


class Reader:
    def __init__(self):
        folder = languages.folder("makham")
        self.sounds = json.loads((folder / "ipa.json").read_text(encoding="utf-8"))
        self.words = {word for word in (folder / "dict.txt").read_text(encoding="utf-8").split("\n") if word}
        self.longest = max(map(len, self.words))

    def split(self, text):
        """Tách từ sao cho ít chữ nằm ngoài từ điển nhất, rồi tới ít từ nhất."""
        best = [None] * (len(text) + 1)   # best[i]: (số chữ lạ, số từ, chỗ bắt đầu của từ cuối) khi tách text[:i]
        best[0] = (0, 0, 0)
        for start in range(len(text)):
            if best[start] is None:
                continue
            strange, count, _ = best[start]
            if run := OTHER.match(text, start):
                ends = [(run.end(), 0)]
            else:
                ends = [(end, 0) for end in range(start + 1, min(len(text), start + self.longest) + 1)
                        if text[start:end] in self.words and self.can_cut(text, end)]
                end = start + 1
                while not self.can_cut(text, end):
                    end += 1
                ends.append((end, end - start))
            for end, unknown in ends:
                option = (strange + unknown, count + 1, start)
                if best[end] is None or option[:2] <= best[end][:2]:
                    best[end] = option
        words, end = [], len(text)
        while end:
            start = best[end][2]
            words.append((text[start:end], best[end][0] > best[start][0]))
            end = start
        merged = []  # các mẩu lạ liền nhau là một từ
        for word, unknown in reversed(words):
            if unknown and merged and merged[-1][1]:
                merged[-1] = (merged[-1][0] + word, True)
            else:
                merged.append((word, unknown))
        return [word for word, _ in merged]

    @staticmethod
    def can_cut(text, at):
        return at >= len(text) or (text[at] not in AFTER and text[at - 1] not in BEFORE)

    def repeat(self, text):
        """ๆ nghĩa là đọc lại từ ngay trước."""
        parts = re.split(rf"\s*{REPEAT}", text)
        for i in range(len(parts) - 1):
            parts[i] += (self.split(parts[i].rstrip()) or [""])[-1]
        return "".join(parts)

    def sound(self, word):
        if word in self.sounds:
            return self.sounds[word]
        from .fallback import fallback_g2p  # nạp mất hơn một giây, nên chỉ nạp khi gặp từ lạ

        return fallback_g2p(word)

    def read(self, text):
        words = self.split(normalize(self.repeat(text)))
        return ipa_to_kokoro(" ".join(self.sound(word) for word in words if word.strip()))
