"""Kiểm tra thu tiếng máy và hạ âm lượng trên Windows thật. Cần có thiết bị phát (CI dùng card âm thanh ảo)."""
import subprocess
import sys
import time

import numpy as np

from engine import HERE, Ducker

TONE = """
import numpy as np, sounddevice
t = np.arange(48000 * 40) / 48000
sounddevice.play((0.3 * np.sin(2 * np.pi * 440 * t)).astype("float32"), 48000, blocking=True)
"""


def loudness(excluded_pid):
    """Độ lớn và số mẫu của tiếng thu được trong 4 giây khi bỏ qua một tiến trình."""
    process = subprocess.Popen([str(HERE / "loopback.exe"), str(excluded_pid)], stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    try:
        data, log = process.communicate(timeout=4)
    except subprocess.TimeoutExpired:
        process.kill()
        data, log = process.communicate()
    samples = np.frombuffer(data[:len(data) // 2 * 2], dtype="<i2") / 32768
    print(f"bỏ qua {excluded_pid}: {len(samples)} mẫu, {log.decode(errors='replace').strip()}", flush=True)
    return float(np.sqrt(np.mean(samples ** 2))) if len(samples) else 0.0, len(samples)


bystander = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
player = subprocess.Popen([sys.executable, "-c", TONE])
try:
    time.sleep(4)
    assert player.poll() is None, "Không phát được âm thanh thử"
    heard, length = loudness(bystander.pid)
    own, _ = loudness(player.pid)
    ducker = Ducker()
    ducker.duck(0.2)
    ducked, _ = loudness(bystander.pid)
    ducker.restore()
    restored, _ = loudness(bystander.pid)
    print(f"nghe máy {heard:.4f} | bỏ giọng mình {own:.4f} | hạ nhỏ {ducked:.4f} | trả lại {restored:.4f}")
    assert length > 40_000, "Thu tiếng bị ngắt quãng"
    assert heard > 0.01, "Không thu được tiếng của máy"
    assert own < heard / 50, "Vẫn nghe thấy giọng của chính app"
    assert ducked < heard * 0.4, "Không hạ được âm lượng"
    assert abs(restored - heard) < heard * 0.1, "Không trả lại âm lượng cũ"
    print("OK")
finally:
    player.kill()
    bystander.kill()
