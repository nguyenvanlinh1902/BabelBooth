"""Kiểm tra cả chuỗi nghe → dịch → đọc bằng file WAV 16 kHz mono, không cần loa hay giao diện. Dùng trong CI.

python selftest.py en.wav vi.wav ru.wav ja.wav   (tên file là mã tiếng; tiếng đầu phải là tiếng Anh)
"""
import json
import sys
import time
import wave
from pathlib import Path

import numpy as np

from engine import DATA, Engine

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
DATA.mkdir(parents=True, exist_ok=True)
spoken, entries, translations, errors, ready, installed = [], {}, {}, [], [], []
setups = []
partials, answers = [], {}


def notify(kind, value):
    if kind not in {"install", "partial"} or "error" in value:
        print(f"{kind}: {value}" if kind not in {"voices", "languages"} else f"{kind}: {len(value)}", flush=True)
    if kind == "partial":
        partials.append(value)
    elif kind == "sessions":
        answers[kind] = value
    elif kind == "entry":
        entries[value[0]] = value
    elif kind == "translation":
        translations[value[0]] = value[1]
    elif kind == "pair":
        ready.append(value[1])
    elif kind == "setup":
        setups.append(value)
    elif kind == "languages":
        installed[:] = [item["code"] for item in value if item["installed"]]
    elif kind == "install" and "error" in value:
        errors.append(value)
    elif kind == "error":
        errors.append(value)


opened = []
engine = Engine(notify, {"home": "vi"}, output=lambda samples: spoken.append(np.abs(samples).max()))
engine.open_audio = lambda: opened.append(True)
engine.start()
deadline = time.time() + 240
# Như người dùng mới: app báo thiếu gói, bấm tải, xong là tự nghe.
while not setups and not errors and time.time() < deadline:
    time.sleep(0.1)
if setups:
    engine.package("install", "vi+en")
while not opened and not errors and time.time() < deadline:
    time.sleep(0.1)
assert opened, f"Không khởi động được: {errors}"


def print_memory(moment):
    if sys.platform == "win32":
        import psutil

        helper = psutil.Process(engine.helper.process.pid)
        memory = sum(p.memory_full_info().uss for p in [helper, *helper.children(recursive=True)])
        print(f"RAM của bộ AI sau {moment}: {memory >> 20} MB", flush=True)


def choose(code):
    engine.package("install", code)
    deadline = time.time() + 240
    while code not in installed and not errors and time.time() < deadline:
        time.sleep(0.1)
    engine.choose(foreign=code)
    while code not in ready and not errors and time.time() < deadline:
        time.sleep(0.1)
    assert code in ready, f"Không đổi được sang {code}: {errors}"


def play(path):
    with wave.open(path) as source:
        assert (source.getframerate(), source.getnchannels(), source.getsampwidth()) == (16_000, 1, 2)
        data = source.readframes(source.getnframes()) + bytes(32_000)
    for start in range(0, len(data), 6_400):
        engine.feed(data[start:start + 6_400])
        time.sleep(0.2)
    time.sleep(8)
    print_memory(path)


codes = [Path(path).stem for path in sys.argv[1:]]
for code, path in zip(codes, sys.argv[1:]):
    if code not in {"en", "vi"}:
        choose(code)
    play(path)
for code in ("zh", "th"):  # hai tiếng có giọng riêng
    choose(code)
    before = len(spoken)
    play(sys.argv[1 + codes.index("vi")])
    assert len(spoken) > before and max(spoken[before:]) > 0.05, f"Không đọc được {code}"
time.sleep(5)
engine.ask("sessions", op="sessions", query="huong dan", home="vi")
deadline = time.time() + 10
while "sessions" not in answers and time.time() < deadline:
    time.sleep(0.1)
saved = json.loads(answers["sessions"])
assert saved and saved[0]["count"] == len(entries), f"Bản ghi thiếu câu: {saved}"
assert partials, "Không hiện chữ đang nói dở"
engine.package("remove", "ja")
deadline = time.time() + 20
while "ja" in installed and time.time() < deadline:
    time.sleep(0.1)
assert "ja" not in installed and "ru" in installed, f"Gỡ tiếng Nhật không được: {installed}"
engine.close()
heard = {entry[1] for entry in entries.values()}
assert heard == set(codes), f"Chỉ nghe được {heard}"
assert any("\u0e00" <= c <= "\u0e7f" for c in list(translations.values())[-1]), "Không dịch sang tiếng Thái"
assert len(translations) == len(entries), "Có câu chưa được dịch"
assert spoken and max(spoken) > 0.05, "Không có tiếng đọc"
print(f"OK: {len(entries)} câu, {len(spoken)} đoạn âm thanh")
