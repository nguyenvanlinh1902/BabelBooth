"""Tạo en.wav và vi.wav cho selftest bằng chính hai giọng đọc của app."""
import os
import sys
from pathlib import Path

DATA = Path(os.environ["LOCALAPPDATA"]) / "BabelBooth"
os.environ["HF_HOME"] = str(DATA / "models")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "core"))

import numpy as np
import soundfile
import soxr

from ai_helper import EnglishSpeaker, VietnameseSpeaker

for name, speaker, voice, text in (
    ("en", EnglishSpeaker(), "af_heart", "I think we should move the meeting to Friday because everyone is busy today."),
    ("vi", VietnameseSpeaker(), "Trúc Ly", "Hôm nay mình sẽ hướng dẫn các bạn cách nấu phở bò tại nhà."),
):
    samples = np.concatenate(list(speaker.speak({"text": text, "voice": voice})))
    soundfile.write(f"{name}.wav", soxr.resample(samples, 48_000, 16_000), 16_000, subtype="PCM_16")
