"""Mở từng trang của bản Windows với dữ liệu giả, bấm thử và chụp ảnh. Không cần model hay loa.

Chạy: python -X utf8 tests/test_windows_ui.py [thư mục lưu ảnh]
"""
import json
import os
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
os.environ["LOCALAPPDATA"] = tempfile.mkdtemp()
sys.path[:0] = [str(ROOT / "windows"), str(ROOT / "core")]

import engine  # noqa: E402


class FakeHelper:
    def __init__(self, on_event):
        self.sent = []

    def send(self, handler=None, **request):
        self.sent.append(request)

    def close(self):
        pass


engine.Helper = FakeHelper
engine.SystemAudio.start = engine.SystemAudio.stop = lambda self: None

import app as windows_app  # noqa: E402
from PySide6.QtCore import QEventLoop, Qt, QTimer  # noqa: E402
from PySide6.QtWidgets import QAbstractButton, QApplication, QMessageBox  # noqa: E402

OUT = Path(sys.argv[1]) if len(sys.argv) > 1 else None
qt = QApplication([])
engine.INTERFACE = "vi"
windows_app.Settings()["interface"] = "vi"
app = windows_app.App()
sent = app.engine.helper.sent


def pump(ms=80):
    loop = QEventLoop()
    QTimer.singleShot(ms, loop.quit)
    loop.exec()


def shot(widget, name):
    pump()
    if OUT:
        OUT.mkdir(parents=True, exist_ok=True)
        widget.grab().save(str(OUT / f"{name}.png"))


def click(page, text):
    button = next(b for b in page.findChildren(QAbstractButton) if b.text() == text and b.isVisibleTo(page))
    button.click()
    pump()


def language(code, installed, size, voice="other", removable=True):
    return dict(code=code, installed=installed, size=size, voice=voice, removable=removable, experimental=False)


catalogue = [
    language("en", True, 0, "en", False), language("vi", True, 0, "vi", False), language("ja", True, 451e6), language("th", True, 168e6, None), language("ru", False, 44e6),
    language("ko", False, 66e6), language("fr", False, 46e6), language("zh", False, 66e6, None), language("de", False, 45e6),
]
voices = [dict(id="Trúc Ly", label="Trúc Ly (nữ, Bắc)", lang="vi"), dict(id="Easton", label="Easton (nam, Mỹ)", lang="en")]
window = app.window

# Mới cài: chọn hai tiếng, tải một lần, xong là tự nghe.
fresh = [{**item, "installed": False} for item in catalogue]
app.engine.event("ready", {"languages": fresh, "voices": voices})
assert sent[-1] == dict(op="pair", codes=("en", "es"))
app.engine.event("packages", {"pair": ["en", "es"], "size": 860e6})
pump()
assert window.isVisible() and window.whole.currentWidget() is window.setup and not app.engine.running
app.engine.choose(home="es")
assert sent[-1] == dict(op="pair", codes=("es", "en")), "Chọn trùng thì đổi chỗ"
app.engine.event("packages", {"pair": ["vi", "en"], "size": 990e6})
shot(window, "setup")
click(window.setup, "Tải rồi dùng luôn (990 MB)")
assert sent[-1] == dict(op="install", code="vi+en")
app.engine.event("packages", {"install": "vi+en", "progress": 0.42})
shot(window, "setup-downloading")
assert "42%" in window.setup.progress.text() and not window.setup.home.isEnabled()
app.engine.event("packages", {"install": "vi+en", "done": True})
assert sent[-1] == dict(op="pair", codes=("vi", "en"))
app.engine.event("packages", {"languages": catalogue})
app.engine.event("packages", {"pair": ["vi", "en"], "size": 0})
pump()
assert app.engine.running and sent[-1] == dict(op="listen", on=True) and window.whole.currentIndex() == 0
assert (app.settings["home"], app.settings["foreign"]) == ("vi", "en")
app.engine.stop()
app.expand()
shot(window, "empty")

# Đang dịch: câu gốc hiện ngay, câu của người Việt nằm trên nền xanh.
window.live.button.click()
assert app.engine.running
app.engine.event("listen", {"listening": True})
for source, text, translation in (
    ("en", "This temple was built in the 14th century.", "Ngôi đền này được xây dựng vào thế kỷ thứ 14."),
    ("vi", "Mình chụp ảnh ở đây được không?", "Can we take photos here?"),
    ("en", "Please take off your shoes before going inside.", "Mời mọi người cởi giày trước khi vào bên trong."),
):
    app.engine.event("listen", {"text": text, "lang": source, "start": 1.0, "end": 3.0})
    app.engine.notify("translation", (app.engine.entry, translation))
app.engine.event("listen", {"partial": "The main hall was rebuilt after", "lang": "en"})
app.engine.notify("level", [0, 0.1, 0.5, 0.9, 0.3, 0.7, 1, 0.2, 0.4] * 4)
shot(window, "live")
shot(app.overlay, "overlay")
assert window.live.status.text() == "The main hall was rebuilt after"
assert len(window.live.lines) == 3
app.set("scale", 1.5)
shot(app.overlay, "overlay-large")
app.set("scale", 1.0)

# Tắt đọc thì không xin giọng nữa.
click(window.live, "Đọc to")
app.engine.say("Xin chào", "vi", 9)
assert sent[-1]["op"] != "speak" and app.settings["aloud"] is False
click(window.live, "Chỉ hiện chữ")
app.engine.say("Xin chào", "vi", 9)
assert sent[-1]["op"] == "speak"
click(window.live, "Dọn")
assert not window.live.lines

# Bản ghi
now = time.time()
window.go(window.transcripts)
assert sent[-1]["op"] == "sessions"
app.engine.notify("sessions", json.dumps([
    dict(name="a.jsonl", start=now, end=now + 600, count=32, langs=["th", "vi"], preview="Rẽ trái và đi thẳng."),
    dict(name="b.jsonl", start=now - 86_400, end=now - 86_000, count=18, langs=["en", "vi"], preview="Mời mọi người cởi giày trước khi vào bên trong."),
]))
click(window.transcripts, "Xem")
assert sent[-1] == dict(op="export", name="a.jsonl", kind="txt")
app.engine.notify("transcript", "[00:00:03] ห้องน้ำอยู่ที่ไหน\nNhà vệ sinh ở đâu?\n\n[00:00:09] Rẽ trái và đi thẳng.\nเลี้ยวซ้ายแล้วตรงไป\n")
shot(window, "transcripts")
QMessageBox.question = lambda *_: QMessageBox.Yes
click(window.transcripts, "Xoá")
assert sent[-1] == dict(op="delete", names=["a.jsonl"])
window.transcripts.search.setText("giay")
app.engine.notify("sessions", "[]")
pump()
assert not window.transcripts.clear.isEnabled()

# Ngôn ngữ
window.go(window.languages)
app.package("install", "ko")
app.engine.event("packages", {"install": "ko", "progress": 0.64})
shot(window, "languages")
assert "64%" in window.languages.bars["ko"].text()
window.languages.search.setText("nhat")
pump()
click(window.languages, "Dùng")
assert sent[-1] == dict(op="pair", codes=("vi", "ja"))
app.engine.event("packages", {"pair": ["vi", "ja"], "size": 0})
pump()
assert app.settings["foreign"] == "ja"
app.engine.start()
listens = sum(request["op"] == "listen" for request in sent)
app.engine.event("packages", {"pair": ["vi", "th"], "size": 0})
assert sum(request["op"] == "listen" for request in sent) == listens, "Đổi cặp khi đang dịch không được mở bộ thu lần nữa"
app.engine.stop()
window.languages.search.setText("")
app.engine.event("packages", {"pair": ["vi", "en"], "size": 0})

# Cài đặt
window.go(window.settings)
shot(window, "settings")
click(window.settings, "Góc trái")
assert app.settings["corner"] == "left"
click(window.settings, "English")
assert app.window is not window and app.window.windowTitle() == "BabelBooth"
shot(app.window, "settings-en")
app.window.close()
pump()
app.engine.close()
print("OK")
