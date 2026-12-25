"""python tests/test_punctuate.py"""
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "core"))
from punctuate import Punctuator

punctuate = Punctuator()
# Cùng một từ viết hai kiểu dấu phải ra cùng một mã, từ lạ vẫn phải có mã.
assert punctuate.word_id("hòa") == punctuate.word_id("hoà") <= 16_000
assert 16_001 <= punctuate.word_id("xyzzyq") <= 16_512
assert punctuate([]) == []

CASES = [
    "Anh có khỏe không?",
    "Hôm nay trời đẹp quá.",
    "Nhà vệ sinh ở đâu?",
    "Tôi sống ở Hà Nội.",
    "Cái này bao nhiêu tiền?",
    "Nếu trời mưa thì tôi ở nhà.",
]
wrong = []
for sentence in CASES:
    words = re.sub(r"[,.?]", "", sentence).lower().split()
    written = " ".join(punctuate(words))
    assert re.sub(r"[,.?]", "", written).lower().split() == words, "Không được đổi chữ"
    if written != sentence:
        wrong.append((sentence, written))
assert not wrong, wrong
print("OK")
