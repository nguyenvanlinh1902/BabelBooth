"""BabelBooth cho Windows: khung phụ đề song ngữ nổi ở góc trên màn hình, cửa sổ chính và biểu tượng ở khay hệ thống."""
import json
import sys

from PySide6.QtCore import QObject, QPoint, Qt, QTimer, Signal
from PySide6.QtGui import QAction, QActionGroup, QColor, QFont, QFontMetrics, QIcon, QPainter, QPixmap
from PySide6.QtWidgets import QApplication, QFrame, QHBoxLayout, QLabel, QMenu, QSystemTrayIcon, QToolButton, QVBoxLayout, QWidget

import engine
import languages
from engine import DATA, DEFAULT_VOICES, Engine, language_name, short_name, tr
from pages import CORAL, SKY, Switch, Window, experimental

WIDTH, MARGIN = 420, 12
STYLE = """
#card { background: rgba(16, 35, 62, 242); border: 1px solid rgba(255,255,255,36); border-radius: 22px; }
* { font-family: "Segoe UI Variable Text", "Segoe UI"; }
QLabel { color: white; background: transparent; }
#title { font-size: 14px; font-weight: 600; color: white; padding: 2px 6px; }
#title::menu-indicator { image: none; }
#status { font-size: 14px; color: rgba(255,255,255,180); }
QToolButton { color: rgba(255,255,255,180); background: transparent; border: none; font-size: 14px; border-radius: 6px; }
QToolButton:hover { background: rgba(255,255,255,30); }
"""


class Settings(dict):
    path = DATA / "settings.json"

    def __init__(self):
        DATA.mkdir(parents=True, exist_ok=True)
        try:
            super().__init__(json.loads(self.path.read_text(encoding="utf-8")))
        except (OSError, ValueError):
            super().__init__()

    def __setitem__(self, key, value):
        super().__setitem__(key, value)
        self.path.write_text(json.dumps(self, ensure_ascii=False), encoding="utf-8")


class Bridge(QObject):
    """Đưa sự kiện từ các luồng nền về luồng giao diện."""

    event = Signal(str, object)


class Overlay(QWidget):
    def __init__(self, settings, expand):
        super().__init__(None, Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool | Qt.WindowDoesNotAcceptFocus)
        self.settings = settings
        self.entries = []
        self.speaking = None
        self.message = ""
        self.partial = ""  # phần đang nói dở
        self.home, self.foreign = settings.get("home", "en"), settings.get("foreign", "en")
        self.drag = None
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setFixedWidth(WIDTH)
        self.setStyleSheet(STYLE)

        card = QFrame(objectName="card")
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSizeConstraint(QVBoxLayout.SetFixedSize)
        outer.addWidget(card)
        card.setFixedWidth(WIDTH)
        layout = QVBoxLayout(card)
        layout.setContentsMargins(12, 10, 10, 10)
        layout.setSpacing(10)

        bar = QHBoxLayout()
        self.switch = Switch(tr("Turn translation on or off", "Bật hoặc tắt dịch"), CORAL, (255, 255, 255, 56))
        self.title = QToolButton(objectName="title", popupMode=QToolButton.InstantPopup)
        self.title.setToolTip(tr("Choose the languages", "Chọn tiếng cần dịch"))
        self.corner = self.button("⇤", tr("Switch corner", "Chuyển góc"), self.flip)
        bar.addWidget(self.switch)
        bar.addWidget(self.title)
        bar.addStretch()
        self.buttons = [
            self.corner, self.button("⤢", tr("Open the full window", "Mở cửa sổ đầy đủ"), expand),
            self.button("✕", tr("Hide (reopen from the system tray)", "Ẩn (mở lại từ khay hệ thống)"), self.hide),
        ]
        for button in self.buttons:
            policy = button.sizePolicy()
            policy.setRetainSizeWhenHidden(True)
            button.setSizePolicy(policy)
            bar.addWidget(button)
        layout.addLayout(bar)

        self.captions = QLabel(objectName="status", wordWrap=True, textFormat=Qt.RichText)
        self.captions.setFixedWidth(WIDTH - 32)
        layout.addWidget(self.captions)
        self.render_captions()

    def button(self, text, tip, action):
        button = QToolButton(text=text, toolTip=tip)
        button.setAccessibleName(tip)
        button.setFixedSize(26, 26)
        button.clicked.connect(action)
        return button

    def show_buttons(self):
        """Đang chạy thì nhường chỗ cho phụ đề, rê chuột vào mới hiện nút."""
        for button in self.buttons:
            button.setVisible(self.underMouse() or not self.switch.isChecked())

    def enterEvent(self, _):
        self.show_buttons()

    def leaveEvent(self, _):
        self.show_buttons()

    def render_captions(self):
        running = self.switch.isChecked()
        self.show_buttons()
        self.title.setText(f"{short_name(self.foreign)} ⇄ {short_name(self.home)} ▾")
        self.captions.setVisible(running or bool(self.message))
        start = next((i for i, e in enumerate(self.entries) if e["id"] == self.speaking), len(self.entries) - 1)
        visible = self.entries[max(start, 0):][:2]
        if self.message and not (running and (visible or self.partial)):
            self.captions.setText(escape(self.message))
        else:
            self.captions.setText("".join(self.caption(e, i == 0) for i, e in enumerate(visible)) + self.live_line())
        QTimer.singleShot(0, self.place)

    def live_line(self):
        """Luôn chừa đúng một dòng để khung không nhảy lên xuống theo lời nói."""
        font = QFont(self.captions.font())
        size = self.size_of(14)
        font.setPixelSize(size)
        text = QFontMetrics(font).elidedText(self.partial, Qt.ElideLeft, WIDTH - 60)
        return f'<p style="margin:0"><span style="font-size:{size}px;color:#aab3c0">{escape(text) or "&nbsp;"}</span></p>'

    def size_of(self, pixels):
        return round(pixels * self.settings.get("scale", 1.0))

    def caption(self, entry, active):
        translated = entry["translation"] or "…"
        mine, foreign = (entry["text"], translated) if entry["lang"] == self.home else (translated, entry["text"])
        white, blue = ("#ffffff", SKY) if active else ("#838d9c", "#4f7399")
        return (
            f'<p style="margin:0 0 10px 0"><span style="font-size:{self.size_of(20)}px;font-weight:700;color:{white}">{escape(mine)}</span>'
            f'<br><span style="font-size:{self.size_of(14)}px;color:{blue}">{escape(foreign)}</span></p>'
        )

    def place(self):
        if self.drag:
            return
        area = (self.screen() or QApplication.primaryScreen()).availableGeometry()
        left = self.settings.get("corner", "right") == "left"
        self.corner.setText("⇥" if left else "⇤")
        self.move(area.left() + MARGIN if left else area.right() - WIDTH - MARGIN, area.top() + MARGIN)

    def flip(self):
        self.settings["corner"] = "right" if self.settings.get("corner") == "left" else "left"
        self.place()

    def mousePressEvent(self, event):
        self.drag = event.globalPosition().toPoint() - self.pos()

    def mouseMoveEvent(self, event):
        if self.drag:
            self.move(event.globalPosition().toPoint() - self.drag)

    def mouseReleaseEvent(self, _):
        self.drag = None
        center = self.geometry().center()
        screen = QApplication.screenAt(center) or QApplication.primaryScreen()
        self.setScreen(screen)
        self.settings["corner"] = "left" if center.x() < screen.availableGeometry().center().x() else "right"
        area = screen.availableGeometry()
        self.move(QPoint(area.left() + MARGIN, area.top() + MARGIN))
        self.place()


def escape(text):
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


class App:
    def __init__(self):
        self.settings = Settings()
        engine.INTERFACE = self.settings.get("interface", "")
        self.overlay = Overlay(self.settings, self.expand)
        self.bridge = Bridge()
        self.bridge.event.connect(self.handle)
        self.engine = Engine(self.bridge.event.emit, self.settings)
        self.overlay.switch.clicked.connect(self.toggle)
        self.voices = []
        self.languages, self.installing, self.install_error = [], {}, ""  # mã tiếng → phần đã tải
        self.window = Window(self)
        self.tray = QSystemTrayIcon(self.icon())
        self.tray.setToolTip("BabelBooth")
        self.menu = self.build_menu()
        self.tray.setContextMenu(self.menu)
        self.tray.activated.connect(lambda reason: reason == QSystemTrayIcon.Trigger and self.overlay.show())
        self.tray.show()
        self.overlay.show()
        self.engine.start()

    @staticmethod
    def icon():
        pixmap = QPixmap(64, 64)
        pixmap.fill(Qt.transparent)
        painter = QPainter(pixmap)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor(CORAL))
        painter.drawRoundedRect(4, 10, 56, 44, 12, 12)
        painter.setBrush(Qt.white)
        painter.drawRoundedRect(14, 24, 36, 6, 3, 3)
        painter.drawRoundedRect(14, 36, 24, 6, 3, 3)
        painter.end()
        return QIcon(pixmap)

    def build_menu(self):
        menu = QMenu()
        menu.addAction(tr("Open BabelBooth", "Mở BabelBooth"), self.expand)
        menu.addAction(tr("Show floating captions", "Hiện phụ đề nổi"), self.overlay.show)
        names = {
            language_name(item["code"]) + experimental(item): item["code"]
            for item in self.languages if item["installed"] and item["code"] != self.engine.home
        } or {language_name(self.engine.foreign): self.engine.foreign}
        self.foreign_menu = menu.addMenu(tr("Translate with", "Dịch với"))
        self.choices(self.foreign_menu, names, self.engine.foreign, lambda code: self.choose(foreign=code))
        self.foreign_menu.addSeparator()
        self.foreign_menu.addAction(tr("Add or remove languages…", "Thêm hoặc gỡ ngôn ngữ…"), lambda: self.expand(self.window.languages))
        self.overlay.title.setMenu(self.foreign_menu)
        menu.addSeparator()
        menu.addAction(tr("Quit", "Thoát"), QApplication.quit)
        return menu

    def expand(self, page=None):
        self.window.go(page or self.window.live)
        self.window.showNormal()
        self.window.raise_()
        self.window.activateWindow()

    @staticmethod
    def choices(menu, options, current, action):
        menu.clear()
        group = QActionGroup(menu)
        for label, value in options.items():
            item = QAction(label, menu, checkable=True, checked=value == current)
            item.triggered.connect(lambda _=False, v=value: action(v))
            group.addAction(item)
            menu.addAction(item)

    def set(self, key, value):
        self.settings[key] = value
        if key == "aloud" and not value:
            self.engine.speaker.stop()
        self.overlay.place()
        self.overlay.render_captions()
        self.window.refresh()

    def set_direction(self, direction):
        self.set("direction", direction)
        self.engine.send_wanted()

    def clear(self):
        self.overlay.entries.clear()
        self.overlay.render_captions()
        self.window.refresh()

    def choose(self, home=None, foreign=None):
        if self.engine.ready:
            self.overlay.message = ""
            self.engine.choose(home, foreign)

    def package(self, op, code):
        self.install_error = ""
        if op == "install":
            self.installing[code] = 0
        self.engine.package(op, code)
        self.window.refresh()

    def set_interface(self, code):
        self.settings["interface"] = engine.INTERFACE = code
        # Chữ được viết sẵn lúc dựng nên phải dựng lại cả cửa sổ.
        old, self.window = self.window, Window(self)
        self.rebuild_menu()
        self.window.setGeometry(old.geometry())
        self.expand(self.window.settings)
        old.close()
        old.deleteLater()

    def rebuild_menu(self):
        old, self.menu = self.menu, self.build_menu()
        self.tray.setContextMenu(self.menu)
        old.deleteLater()

    def keep_known_voices(self):
        """Giọng đã chọn ở bản cũ có thể không còn, khi đó về giọng mặc định."""
        known = {voice["id"] for voice in self.voices}
        for group, default in DEFAULT_VOICES.items():
            if known and self.settings.get(f"voice_{group}", default) not in known:
                self.settings[f"voice_{group}"] = default

    def set_original(self, level):
        self.engine.duck_level = level
        self.set("original", level)

    def set_voice(self, group, voice):
        self.set(f"voice_{group}", voice)
        pair = self.engine.foreign, self.engine.home
        self.engine.preview(next(code for code in pair if languages.voice_group(code) == group))

    def toggle(self):
        self.engine.stop() if self.engine.running else self.engine.start()

    def handle(self, kind, value):
        overlay = self.overlay
        if kind in {"sessions", "transcript", "exported", "deleted"}:
            return getattr(self.window.transcripts, kind)(value)
        if kind == "level":
            return self.window.live.wave.push(value)
        if kind in {"status", "error"}:
            overlay.message = value
        elif kind == "running":
            overlay.switch.setChecked(value)
            overlay.message = overlay.partial = ""
            if value:
                overlay.entries.clear()
        elif kind == "partial":
            overlay.partial = value
        elif kind == "entry":
            overlay.entries = overlay.entries[-50:] + [dict(id=value[0], lang=value[1], text=value[2], translation="")]
        elif kind == "translation":
            for entry in overlay.entries:
                if entry["id"] == value[0]:
                    entry["translation"] = value[1]
        elif kind == "speaking":
            overlay.speaking = value
        elif kind == "languages":
            self.languages = value
            self.rebuild_menu()
        elif kind == "install":
            self.installing.pop(value["install"], None)
            if "progress" in value:
                self.installing[value["install"]] = value["progress"]
            if "error" in value:
                self.install_error = tr("Download failed: ", "Tải bị lỗi: ") + value["error"]
        elif kind == "setup":
            self.expand()
        elif kind == "pair":
            overlay.home, overlay.foreign = value
            self.window.languages.show_home()
            self.rebuild_menu()
        elif kind == "voices":
            self.voices = value
            self.keep_known_voices()
        overlay.render_captions()
        if self.window.isVisible():
            self.window.refresh()


def main():
    if sys.platform == "win32":
        import ctypes

        # Không có dòng này thì thanh tác vụ hiện biểu tượng của Python.
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("BabelBooth")
    application = QApplication(sys.argv)
    application.setWindowIcon(App.icon())
    application.setQuitOnLastWindowClosed(False)
    app = App()
    application.aboutToQuit.connect(app.engine.close)
    sys.exit(application.exec())


if __name__ == "__main__":
    main()
