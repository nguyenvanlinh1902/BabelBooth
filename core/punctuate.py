"""Thêm dấu câu và chữ hoa cho chữ tiếng Việt mà bộ nghe viết ra trơn tuột.

Model nhỏ (3 MB) tự train, chạy bằng numpy. iPhone dùng cùng file model: ios/BabelBooth/Punctuator.swift.
"""
import json
from pathlib import Path

import numpy as np

MODEL = Path(__file__).with_name("vi_punctuation.bin")
MARKS = ["", ",", ".", "?"]
# "hòa" và "hoà" là một: đưa dấu về cùng một chỗ trước khi tra từ.
TONES = {plain[0] + marked: toned + plain[1]
         for plain, toned_first, marked_last in (("oa", "òóỏõọ", "àáảãạ"), ("oe", "òóỏõọ", "èéẻẽẹ"), ("uy", "ùúủũụ", "ỳýỷỹỵ"))
         for toned, marked in zip(toned_first, marked_last)}


class Punctuator:
    def __init__(self, path=MODEL):
        raw = Path(path).read_bytes()
        end = raw.index(b"\n")
        header = json.loads(raw[:end])
        body = raw[end + 1:]
        self.words = {word: i + 1 for i, word in enumerate(header["words"])}
        self.weights = {}
        for name, (shape, offset, quantised) in header["weights"].items():
            size = int(np.prod(shape))
            if quantised:  # mỗi hàng một hệ số, rồi tới các số int8
                scale = np.frombuffer(body, "<f4", shape[0], offset)
                values = np.frombuffer(body, np.int8, size, offset + 4 * shape[0]).reshape(shape)
                # Bảng từ giữ nguyên int8, chỉ đổi những hàng cần dùng.
                self.weights[name] = (values, scale) if name == "e.weight" else values * scale[:, None]
            else:
                self.weights[name] = np.frombuffer(body, "<f4", size, offset).reshape(shape)

    def word_id(self, word):
        word = word.lower()
        word = word[:-2] + TONES.get(word[-2:], word[-2:])
        known = self.words.get(word)
        if known:
            return known
        code = 2166136261
        for byte in word.encode():
            code = (code ^ byte) * 16777619 & 0xFFFFFFFF
        return 16001 + code % 512

    def linear(self, name, x):
        return x @ self.weights[name + ".weight"].T + self.weights[name + ".bias"]

    def norm(self, name, x):
        x = x - x.mean(-1, keepdims=True)
        return x / np.sqrt((x * x).mean(-1, keepdims=True) + 1e-5) * self.weights[name + ".weight"] + self.weights[name + ".bias"]

    def scores(self, words):
        table, scale = self.weights["e.weight"]
        ids = [self.word_id(word) for word in words]
        h = self.linear("i", table[ids] * scale[ids][:, None])
        for i, step in enumerate((1, 2, 4, 1, 2, 4)):
            x = np.pad(self.norm(f"b.{i}.n", h), ((2 * step, 2 * step), (0, 0)))
            kernel = self.weights[f"b.{i}.d.weight"]
            x = sum(x[k * step:k * step + len(h)] * kernel[:, k, 0] for k in range(5)) + self.weights[f"b.{i}.d.bias"]
            value, gate = np.split(self.linear(f"b.{i}.a", x), 2, -1)
            h = h + self.linear(f"b.{i}.b", value / (1 + np.exp(-gate)))
        return self.linear("o", self.norm("n", h))

    def __call__(self, words):
        """Mỗi từ được trả lại với chữ hoa và dấu câu đi sau nó."""
        if not words:
            return []
        scores = self.scores(words)
        written = []
        for i, (word, mark, case) in enumerate(zip(words, scores[:, :4].argmax(-1), scores[:, 4:].argmax(-1))):
            word = word.lower()
            begins = i == 0 or written[-1][-1] in ".?"
            if case == 2:
                word = word.upper()
            elif case == 1 or begins:
                word = word[:1].upper() + word[1:]
            written.append(word + MARKS[mark])
        return written
