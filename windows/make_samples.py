"""Tạo en.wav, vi.wav, ru.wav, ja.wav cho selftest bằng chính các giọng đọc của app."""
import os
import sys
from pathlib import Path

DATA = Path(os.environ["LOCALAPPDATA"]) / "BabelBooth"
os.environ["HF_HOME"] = str(DATA / "models")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "core"))

import numpy as np
import soundfile
import soxr

import languages
from ai_helper import EnglishSpeaker, ForeignSpeaker, VietnameseSpeaker

for code in ("ru", "ja"):
    languages.download(code, lambda done: None, cancelled=lambda: False)
foreign = ForeignSpeaker()
for name, speaker, voice, text in (
    ("en", EnglishSpeaker(), "Easton", "I think we should move the meeting to Friday because everyone is busy today."),
    ("vi", VietnameseSpeaker(), "Trúc Ly", "Hôm nay mình sẽ hướng dẫn các bạn cách nấu phở bò tại nhà."),
    ("ru", foreign, "M3", "Здравствуйте, скажите, пожалуйста, как доехать до вокзала?"),
    ("ja", foreign, "F4", "すみません、駅までの行き方を教えてください。"),
):
    samples = np.concatenate(list(speaker.speak({"text": text, "voice": voice, "lang": name})))
    soundfile.write(f"{name}.wav", soxr.resample(samples, 48_000, 16_000), 16_000, subtype="PCM_16")
