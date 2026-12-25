"""BabelBooth cho Windows: khung phụ đề song ngữ nổi ở góc trên màn hình và biểu tượng ở khay hệ thống."""
import json
import sys

from PySide6.QtCore import QObject, QPoint, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QAction, QActionGroup, QColor, QIcon, QPainter, QPixmap
from PySide6.QtWidgets import (
    QAbstractButton, QApplication, QFrame, QHBoxLayout, QLabel, QMenu, QSystemTrayIcon, QToolButton, QVBoxLayout, QWidget,
)

import engine
from engine import DATA, Engine, tr

WIDTH, MARGIN = 420, 12
GREEN = QColor(51, 199, 89)
STYLE = """
#card { background: rgba(20, 22, 27, 235); border: 1px solid rgba(255,255,255,36); border-radius: 14px; }
QLabel { color: white; background: transparent; }
#title { font-size: 13px; font-weight: 600; }
#status { font-size: 13px; color: rgba(255,255,255,170); }
QToolButton { color: rgba(255,255,255,170); background: transparent; border: none; font-size: 14px; border-radius: 6px; }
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


class Switch(QAbstractButton):
    def __init__(self):
        super().__init__()
        self.setCheckable(True)
        self.setFixedSize(QSize(42, 24))
        self.setCursor(Qt.PointingHandCursor)
        self.setAccessibleName(tr("Turn translation on or off", "Bật hoặc tắt dịch"))

    def paintEvent(self, _):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setPen(Qt.NoPen)
        painter.setBrush(GREEN if self.isChecked() else QColor(255, 255, 255, 56))
        painter.drawRoundedRect(self.rect(), 12, 12)
        painter.setBrush(Qt.white)
        painter.drawEllipse(20 if self.isChecked() else 2, 2, 20, 20)


class Bridge(QObject):
    """Đưa sự kiện từ các luồng nền về luồng giao diện."""

    event = Signal(str, object)


class Overlay(QWidget):
    def __init__(self, settings):
        super().__init__(None, Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool | Qt.WindowDoesNotAcceptFocus)
        self.settings = settings
        self.entries = []
        self.speaking = None
        self.message = ""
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
        self.switch = Switch()
        self.title = QLabel(objectName="title")
        self.corner = self.button("⇤", tr("Switch corner", "Chuyển góc"), self.flip)
        bar.addWidget(self.switch)
        bar.addWidget(self.title)
        bar.addStretch()
        bar.addWidget(self.corner)
        bar.addWidget(self.button("✕", tr("Hide (reopen from the system tray)", "Ẩn (mở lại từ khay hệ thống)"), self.hide))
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

    def render_captions(self):
        running = self.switch.isChecked()
        self.title.setText(tr("Translating", "Đang dịch") if running else tr("English ⇄ Vietnamese", "Dịch Anh ⇄ Việt"))
        self.captions.setVisible(running or bool(self.message))
        start = next((i for i, e in enumerate(self.entries) if e["id"] == self.speaking), len(self.entries) - 1)
        visible = self.entries[max(start, 0):][:2]
        if self.message and not (running and visible):
            self.captions.setText(escape(self.message))
        else:
            self.captions.setText("".join(self.caption(e, i == 0) for i, e in enumerate(visible)))
        QTimer.singleShot(0, self.place)

    @staticmethod
    def caption(entry, active):
        translated = entry["translation"] or "…"
        vietnamese, english = (entry["text"], translated) if entry["lang"] == "vi" else (translated, entry["text"])
        white, blue = ("#ffffff", "#9eccff") if active else ("#7d7f84", "#57697d")
        return (
            f'<p style="margin:0 0 10px 0"><span style="font-size:17px;font-weight:600;color:{white}">{escape(vietnamese)}</span>'
            f'<br><span style="font-size:13px;color:{blue}">{escape(english)}</span></p>'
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
        self.overlay = Overlay(self.settings)
        self.bridge = Bridge()
        self.bridge.event.connect(self.handle)
        self.engine = Engine(self.bridge.event.emit, self.settings)
        self.overlay.switch.clicked.connect(self.toggle)
        self.voice_menus, self.voices = {}, []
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
        painter.setBrush(GREEN)
        painter.drawRoundedRect(4, 10, 56, 44, 12, 12)
        painter.setBrush(Qt.white)
        painter.drawRoundedRect(14, 24, 36, 6, 3, 3)
        painter.drawRoundedRect(14, 36, 24, 6, 3, 3)
        painter.end()
        return QIcon(pixmap)

    def build_menu(self):
        menu = QMenu()
        menu.addAction(tr("Show bilingual captions", "Hiện phụ đề song ngữ"), self.overlay.show)
        directions = {
            tr("Automatic", "Tự động"): ["en", "vi"],
            tr("English → Vietnamese", "Anh → Việt"): ["en"],
            tr("Vietnamese → English", "Việt → Anh"): ["vi"],
        }
        self.choices(menu.addMenu(tr("Direction", "Chiều dịch")), directions, self.settings.get("languages", ["en", "vi"]), self.set_direction)
        levels = {f"{n}%": n / 100 for n in (10, 20, 35, 50, 100)}
        self.choices(menu.addMenu(tr("Original volume while speaking", "Tiếng gốc khi đang dịch")), levels, self.engine.duck_level, self.set_original)
        self.voice_menus = {"vi": menu.addMenu(tr("Vietnamese voice", "Giọng Việt")), "en": menu.addMenu(tr("English voice", "Giọng Anh"))}
        languages = {tr("System", "Theo máy"): "", "English": "en", "Tiếng Việt": "vi"}
        self.choices(menu.addMenu("Language / Ngôn ngữ"), languages, engine.INTERFACE, self.set_interface)
        self.fill_voices()
        menu.addSeparator()
        menu.addAction(tr("Quit", "Thoát"), QApplication.quit)
        return menu

    @staticmethod
    def choices(menu, options, current, action):
        menu.clear()
        group = QActionGroup(menu)
        for label, value in options.items():
            item = QAction(label, menu, checkable=True, checked=value == current)
            item.triggered.connect(lambda _=False, v=value: action(v))
            group.addAction(item)
            menu.addAction(item)

    def set_direction(self, codes):
        self.settings["languages"] = codes
        self.engine.helper.send(op="languages", codes=codes)

    def set_interface(self, code):
        self.settings["interface"] = engine.INTERFACE = code
        old, self.menu = self.menu, self.build_menu()
        self.tray.setContextMenu(self.menu)
        old.deleteLater()
        self.overlay.render_captions()

    def fill_voices(self):
        for lang, default in (("vi", "Trúc Ly"), ("en", "Easton")):
            options = {v["label"]: v["id"] for v in self.voices if v["lang"] == lang}
            current = self.settings.get(f"voice_{lang}", default)
            if options and current not in options.values():  # giọng của bản cũ không còn
                current = self.settings[f"voice_{lang}"] = default
            self.choices(self.voice_menus[lang], options, current, lambda v, code=lang: self.set_voice(code, v))

    def set_original(self, level):
        self.settings["original"] = self.engine.duck_level = level

    def set_voice(self, lang, voice):
        self.settings[f"voice_{lang}"] = voice
        self.engine.say({"vi": "Xin chào, bạn thấy giọng này thế nào?", "en": "Hello, how do you like this voice?"}[lang], lang)

    def toggle(self):
        self.engine.start() if self.overlay.switch.isChecked() else self.engine.stop()

    def handle(self, kind, value):
        overlay = self.overlay
        if kind in {"status", "error"}:
            overlay.message = value
        elif kind == "running":
            overlay.switch.setChecked(value)
            overlay.message = ""
            if value:
                overlay.entries.clear()
        elif kind == "entry":
            overlay.entries = overlay.entries[-50:] + [dict(id=value[0], lang=value[1], text=value[2], translation="")]
        elif kind == "translation":
            for entry in overlay.entries:
                if entry["id"] == value[0]:
                    entry["translation"] = value[1]
        elif kind == "speaking":
            overlay.speaking = value
        elif kind == "voices":
            self.voices = value
            self.fill_voices()
        overlay.render_captions()


def main():
    application = QApplication(sys.argv)
    application.setQuitOnLastWindowClosed(False)
    app = App()
    application.aboutToQuit.connect(app.engine.close)
    sys.exit(application.exec())


if __name__ == "__main__":
    main()
