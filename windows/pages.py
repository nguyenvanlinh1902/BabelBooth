"""Cửa sổ chính: Trực tiếp, Bản ghi, Ngôn ngữ và Cài đặt."""
import datetime
import json
import unicodedata
from pathlib import Path

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, QTimer
from PySide6.QtGui import QColor, QFontMetrics, QPainter, QPolygonF
from PySide6.QtWidgets import (
    QAbstractButton, QButtonGroup, QFileDialog, QFrame, QHBoxLayout, QLabel, QLineEdit, QMenu, QMessageBox,
    QProgressBar, QPushButton, QScrollArea, QStackedWidget, QToolButton, QVBoxLayout, QWidget,
)

import engine
import languages
from engine import DEFAULT_VOICES, language_name, short_name, tr

PAPER, SAND, LINE, INK, SOFT, SKY, CORAL = "#FAF8F4", "#F2EFE7", "#E3DED2", "#10233E", "#5B6778", "#8DCBF8", "#D9402B"
STYLE = f"""
QWidget {{ color: {INK}; font-family: "Segoe UI Variable Text", "Segoe UI"; font-size: 14px; }}
#window, #page, QScrollArea, QScrollArea > QWidget > QWidget {{ background: {PAPER}; border: none; }}
#sidebar {{ background: #F5F2EC; border-right: 1px solid {LINE}; }}
QLabel {{ background: transparent; }}
#brand {{ font-size: 19px; font-weight: 700; padding: 0 0 14px 12px; }}
#h1 {{ font-size: 28px; font-weight: 700; }}
#h2 {{ font-size: 16px; font-weight: 700; padding-top: 8px; }}
#hero {{ font-size: 34px; font-weight: 700; }}
#name {{ font-size: 15px; font-weight: 600; }}
#soft {{ color: {SOFT}; }}
#error {{ color: {CORAL}; }}
#nav {{ text-align: left; border: none; border-radius: 19px; padding: 0 14px; min-height: 38px; background: transparent; font-weight: 500; }}
#nav:hover {{ background: {SAND}; }}
#nav:checked {{ background: {SKY}; font-weight: 600; }}
#pill {{ background: {SAND}; border: 1px solid {LINE}; border-radius: 16px; padding: 0 14px; min-height: 30px; font-weight: 600; font-size: 13px; }}
#pill:hover {{ background: {LINE}; }}
#pill:disabled {{ color: #A9ADB3; }}
#pill::menu-indicator {{ image: none; width: 0; }}
#pill[filled="true"] {{ background: {INK}; color: {PAPER}; border-color: {INK}; }}
#group {{ background: {SAND}; border: 1px solid {LINE}; border-radius: 17px; }}
#choice {{ background: transparent; border: none; border-radius: 14px; min-height: 28px; padding: 0 13px; font-size: 13px; }}
#choice:checked {{ background: {SKY}; font-weight: 600; }}
#nav:focus, #pill:focus, #choice:focus {{ outline: none; border: 2px solid {INK}; }}
#badge {{ background: white; border: 1px solid {LINE}; border-radius: 18px; font-size: 12px; font-weight: 700; }}
QLineEdit {{ background: {SAND}; border: 1px solid {LINE}; border-radius: 19px; padding: 0 14px; min-height: 36px; selection-background-color: {SKY}; selection-color: {INK}; }}
QLineEdit:focus {{ border: 1px solid {INK}; }}
#card {{ background: {SAND}; border-radius: 20px; }}
#card[current="true"] {{ background: {SKY}; }}
#dock {{ background: {SAND}; border: 1px solid {LINE}; border-radius: 24px; }}
QProgressBar {{ background: {LINE}; border: none; border-radius: 3px; max-height: 6px; }}
QProgressBar::chunk {{ background: {INK}; border-radius: 3px; }}
#rule {{ background: {LINE}; border: none; }}
QMenu {{ background: white; border: 1px solid {LINE}; padding: 6px; }}
QMenu::item {{ padding: 7px 26px; border-radius: 8px; }}
QMenu::item:selected {{ background: {SKY}; }}
QScrollBar:vertical {{ background: transparent; width: 10px; }}
QScrollBar::handle:vertical {{ background: #CFC9BB; border-radius: 5px; min-height: 40px; }}
QScrollBar::add-line, QScrollBar::sub-line, QScrollBar::add-page, QScrollBar::sub-page {{ background: none; height: 0; }}
"""


def label(text="", name="", wrap=False, selectable=False):
    widget = QLabel(text, objectName=name, wordWrap=wrap, textFormat=Qt.PlainText, indent=0)
    if selectable:
        widget.setTextInteractionFlags(Qt.TextSelectableByMouse)
    return widget


def pill(text, action=None, filled=False):
    button = QPushButton(text, objectName="pill", cursor=Qt.PointingHandCursor, autoDefault=False)
    button.setProperty("filled", filled)
    if action:
        # Bấm xong trang có thể được dựng lại, nên đợi nút xử lý xong cú bấm đã.
        button.clicked.connect(lambda: QTimer.singleShot(0, action))
    return button


def rule():
    line = QFrame(objectName="rule")
    line.setFixedHeight(1)
    return line


def badge(code):
    widget = QLabel(code.upper(), objectName="badge", alignment=Qt.AlignCenter)
    widget.setFixedSize(36, 36)
    return widget


def row(*items, margins=(0, 0, 0, 0), spacing=10):
    """Xếp ngang; None là khoảng giãn."""
    layout = QHBoxLayout()
    layout.setContentsMargins(*margins)
    layout.setSpacing(spacing)
    for item in items:
        layout.addStretch() if item is None else layout.addWidget(item)
    return layout


def column(*items, spacing=2):
    layout = QVBoxLayout()
    layout.setSpacing(spacing)
    for item in items:
        layout.addWidget(item)
    return layout


def experimental(item):
    return tr(" (experimental)", " (thử nghiệm)") if item["experimental"] else ""


def plain(text):
    """Bỏ dấu và hoa thường để tìm được cả khi gõ không dấu."""
    folded = unicodedata.normalize("NFD", text.casefold().replace("đ", "d"))
    return "".join(c for c in folded if not unicodedata.combining(c))


class Switch(QAbstractButton):
    def __init__(self, name, on=INK, off="#C9CCD0"):
        super().__init__()
        self.on, self.off = QColor(on), QColor(*off) if isinstance(off, tuple) else QColor(off)
        self.setCheckable(True)
        self.setFixedSize(QSize(42, 24))
        self.setCursor(Qt.PointingHandCursor)
        self.setAccessibleName(name)

    def paintEvent(self, _):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setPen(QColor(SKY) if self.hasFocus() else Qt.NoPen)
        painter.setBrush(self.on if self.isChecked() else self.off)
        painter.drawRoundedRect(QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5), 11.5, 11.5)
        painter.setPen(Qt.NoPen)
        painter.setBrush(Qt.white)
        painter.drawEllipse(20 if self.isChecked() else 2, 2, 20, 20)


class ListenButton(QAbstractButton):
    """Nút tròn lớn: đang tắt là hình phát, đang nghe là ô vuông dừng."""

    def __init__(self):
        super().__init__()
        self.setCheckable(True)
        self.setFixedSize(60, 60)
        self.setCursor(Qt.PointingHandCursor)
        self.setAccessibleName(tr("Turn translation on or off", "Bật hoặc tắt dịch"))

    def paintEvent(self, _):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor(CORAL if self.isChecked() else INK))
        painter.drawEllipse(self.rect())
        painter.setBrush(Qt.white)
        if self.isChecked():
            painter.drawRoundedRect(21, 21, 18, 18, 3, 3)
        else:
            painter.drawPolygon(QPolygonF([QPointF(24, 19), QPointF(24, 41), QPointF(42, 30)]))


class Waveform(QWidget):
    COUNT = 36

    def __init__(self):
        super().__init__()
        self.bars, self.active = [0.0] * self.COUNT, False
        self.setFixedHeight(34)

    def push(self, levels):
        self.bars = (self.bars + levels)[-self.COUNT:]
        self.update()

    def paintEvent(self, _):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor(CORAL if self.active else "#D3CDBF"))
        step = self.width() / self.COUNT
        for i, level in enumerate(self.bars):
            height = 4 + (self.height() - 4) * level
            painter.drawRoundedRect(QRectF(step * i, (self.height() - height) / 2, 4, height), 2, 2)


class Choices(QFrame):
    """Chọn một trong vài lựa chọn."""

    def __init__(self, options, current, action):
        super().__init__(objectName="group")
        layout = row(margins=(3, 3, 3, 3), spacing=2)
        self.setLayout(layout)
        self.group = QButtonGroup(self)
        for text, value in options:
            button = QPushButton(text, objectName="choice", checkable=True, checked=value == current, cursor=Qt.PointingHandCursor)
            button.clicked.connect(lambda _=False, v=value: QTimer.singleShot(0, lambda: action(v)))
            self.group.addButton(button)
            layout.addWidget(button)


class Scroll(QScrollArea):
    def __init__(self):
        super().__init__(widgetResizable=True, frameShape=QFrame.NoFrame)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)

    def fill(self, *items):
        """Thay toàn bộ nội dung, giữ chỗ đang cuộn. Mỗi thứ là widget hoặc layout."""
        position = self.verticalScrollBar().value()
        content = QWidget()
        layout = QVBoxLayout(content)
        layout.setContentsMargins(0, 0, 12, 24)
        layout.setSpacing(8)
        for item in items:
            layout.addWidget(item) if isinstance(item, QWidget) else layout.addLayout(item)
        layout.addStretch()
        self.setWidget(content)
        QTimer.singleShot(0, lambda: self.verticalScrollBar().setValue(position))


class Line(QFrame):
    """Một câu: bản dịch chữ to, câu gốc chữ nhỏ. Lời dịch cho người đối diện nằm trên nền xanh trời."""

    def __init__(self, entry, home):
        super().__init__()
        self.mine = entry["lang"] == home
        self.translation, self.original = label(wrap=True, selectable=True), label(entry["text"], wrap=True, selectable=True)
        layout = column(self.translation, self.original, spacing=4)
        layout.setContentsMargins(*((16, 14, 16, 14) if self.mine else (0, 0, 0, 0)))
        self.setLayout(layout)
        self.state = None

    def show_state(self, text, active):
        if (text, active) == self.state:
            return
        self.state = text, active
        self.translation.setText(text or "…")
        color = INK if active or self.mine else SOFT
        self.translation.setStyleSheet(f"color:{color}; font-size:{30 if active else 19}px; font-weight:{700 if active else 600}")
        self.original.setStyleSheet(f"color:{'#33465F' if self.mine else SOFT}; font-size:{15 if active else 13}px")
        if self.mine:
            self.setStyleSheet(f"Line {{ background: {SKY if active else '#CFE8FA'}; border-radius: 20px; }}")


class LivePage(QWidget):
    def __init__(self, app):
        super().__init__(objectName="page")
        self.app = app
        self.lines = {}
        self.title = QToolButton(objectName="pill", popupMode=QToolButton.InstantPopup, cursor=Qt.PointingHandCursor)
        self.title.setAccessibleName(tr("Choose the languages", "Chọn tiếng cần dịch"))
        self.aloud = pill("", lambda: app.set("aloud", not app.settings.get("aloud", True)))
        self.aloud.setToolTip(tr("Read translations aloud, or only show the text", "Đọc bản dịch thành tiếng, hoặc chỉ hiện chữ"))
        self.clear = pill(tr("Clear", "Dọn"), app.clear)
        self.clear.setToolTip(tr("Clear the screen (transcripts are kept)", "Dọn màn hình (bản ghi vẫn còn)"))

        self.hero, self.hint = label(name="hero", wrap=True), label(name="soft", wrap=True)
        empty = QWidget()
        centred = QVBoxLayout(empty)
        centred.setContentsMargins(0, 0, 0, 0)
        centred.addStretch()
        centred.addWidget(self.hero)
        centred.addWidget(self.hint)
        centred.addStretch()
        self.scroll = Scroll()
        self.scroll.fill()
        self.scroll.widget().layout().setSpacing(20)
        bar = self.scroll.verticalScrollBar()
        bar.rangeChanged.connect(lambda _, bottom: bar.setValue(bottom))
        self.middle = QStackedWidget()
        self.middle.addWidget(empty)
        self.middle.addWidget(self.scroll)

        self.wave, self.status, self.button = Waveform(), label(), ListenButton()
        self.button.clicked.connect(app.toggle)
        dock = QFrame(objectName="dock")
        inside = QHBoxLayout(dock)
        inside.setContentsMargins(20, 16, 18, 16)
        inside.setSpacing(18)
        inside.addLayout(column(self.wave, self.status, spacing=8), 1)
        inside.addWidget(self.button)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(28, 20, 20, 20)
        layout.setSpacing(14)
        layout.addLayout(row(self.title, None, self.aloud, self.clear))
        layout.addWidget(self.middle, 1)
        layout.addWidget(dock)

    def refresh(self):
        overlay, running = self.app.overlay, self.app.engine.running
        home, foreign = language_name(self.app.engine.home), language_name(self.app.engine.foreign)
        lower = lambda name: name[:1].lower() + name[1:]
        self.title.setText(f"{short_name(self.app.engine.foreign)} ⇄ {short_name(self.app.engine.home)}  ▾")
        self.title.setMenu(self.app.foreign_menu)
        self.aloud.setText(tr("Reads aloud", "Đọc to") if self.app.settings.get("aloud", True) else tr("Text only", "Chỉ hiện chữ"))
        self.clear.setEnabled(bool(overlay.entries))
        self.hero.setText(tr(f"Play a video.\nHear it in {home}.", f"Mở video lên.\nApp sẽ đọc bằng {lower(home)}."))
        self.hint.setText(tr(f"Works with YouTube, Zoom and any app that plays sound. {home} is spoken back in {foreign}.",
                             f"Dùng được với YouTube, Zoom và mọi app có tiếng. Gặp {lower(home)} thì app đọc lại bằng {lower(foreign)}."))
        self.middle.setCurrentIndex(1 if overlay.entries else 0)
        self.button.setChecked(running)
        self.wave.active = running
        self.wave.update()

        text = overlay.partial or overlay.message or ("" if running else tr("Off. Press the button to start.", "Đang tắt. Bấm nút để bật."))
        self.status.setToolTip(overlay.message)
        self.status.setText(QFontMetrics(self.status.font()).elidedText(text, Qt.ElideLeft if overlay.partial else Qt.ElideRight, max(200, self.wave.width())))
        self.status.setStyleSheet(f"color: {INK if overlay.partial else SOFT}")

        ids = {entry["id"] for entry in overlay.entries}
        for gone in self.lines.keys() - ids:
            self.lines.pop(gone).deleteLater()
        active = overlay.speaking or (overlay.entries[-1]["id"] if overlay.entries else None)
        layout = self.scroll.widget().layout()
        for entry in overlay.entries:
            if entry["id"] not in self.lines:
                line = self.lines[entry["id"]] = Line(entry, self.app.engine.home)
                layout.insertWidget(layout.count() - 1, line)
            self.lines[entry["id"]].show_state(entry["translation"], entry["id"] == active)


class TranscriptsPage(QWidget):
    """Xem lại, tìm, xuất và xoá phụ đề của các buổi trước."""

    def __init__(self, app):
        super().__init__(objectName="page")
        self.core, self.settings = app.engine, app.settings
        self.items, self.opened, self.text, self.target = [], None, "", None
        self.search = QLineEdit(clearButtonEnabled=True, placeholderText=tr("Search transcripts", "Tìm trong bản ghi"))
        self.search.textChanged.connect(self.refresh)
        self.clear = pill(tr("Delete all…", "Xoá hết…"), lambda: self.delete([s["name"] for s in self.items]))
        self.scroll = Scroll()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(28, 24, 16, 0)
        layout.setSpacing(14)
        layout.addLayout(row(label(tr("Transcripts", "Bản ghi"), "h1"), None, self.clear))
        layout.addWidget(self.search)
        layout.addWidget(self.scroll, 1)
        self.build()

    def refresh(self):
        self.core.ask("sessions", op="sessions", query=self.search.text(), home=self.core.home)

    def sessions(self, body):
        self.items = json.loads(body)
        self.build()

    def build(self):
        # "Xoá hết" chỉ được xoá những gì đang thấy, nên tắt đi khi đang lọc.
        self.clear.setEnabled(bool(self.items) and not self.search.text().strip())
        shown, day = [], None
        if not self.settings.get("save", True):
            shown.append(label(tr("Saving is off. Turn it on in Settings.", "Đang tắt tự lưu. Bật lại trong Cài đặt."), "soft"))
        if not self.items:
            text = tr("No match", "Không thấy") if self.search.text().strip() else tr(
                "Nothing saved yet. Conversations appear here by themselves.", "Chưa có gì. App dịch câu nào thì tự lưu câu đó vào đây.")
            shown.append(label(text, "soft", wrap=True))
        for session in self.items:
            when = datetime.datetime.fromtimestamp(session["start"])
            if when.date() != day:
                day = when.date()
                shown.append(label(self.day_name(day), "h2"))
            shown += [rule(), self.row(session, when)]
            if session["name"] == self.opened:
                shown.append(self.detail())
        self.scroll.fill(*shown)

    @staticmethod
    def day_name(day):
        ago = (datetime.date.today() - day).days
        return {0: tr("Today", "Hôm nay"), 1: tr("Yesterday", "Hôm qua")}.get(ago) or f"{day:%d/%m/%Y}"

    def row(self, session, when):
        foreign = next((code for code in session["langs"] if code != self.core.home), self.core.foreign)
        preview = label(QFontMetrics(self.font()).elidedText(session["preview"], Qt.ElideRight, 380), "soft")
        opened = session["name"] == self.opened
        count = tr(f"{session['count']} line{'' if session['count'] == 1 else 's'}", f"{session['count']} câu")
        line = row(badge(foreign), margins=(0, 6, 0, 6), spacing=14)
        line.addLayout(column(label(" ⇄ ".join(map(short_name, session["langs"])), "name"), preview), 1)
        line.addWidget(label(f"{when:%H:%M} · {count}"))
        line.addWidget(pill(tr("Close", "Đóng") if opened else tr("Open", "Xem"), lambda: self.open(None if opened else session["name"])))
        return line

    def open(self, name):
        self.opened, self.text = name, ""
        self.build()
        if name:
            self.core.ask("transcript", op="export", name=name, kind="txt")

    def transcript(self, body):
        self.text = body
        self.build()

    def detail(self):
        export = pill(tr("Export", "Xuất file") + "  ▾", filled=True)
        menu = QMenu(export)
        for text, kind, suffix in (
            (tr("Bilingual subtitles (.srt)", "Phụ đề song ngữ (.srt)"), "srt", "srt"),
            (tr("Translation only (.srt)", "Chỉ bản dịch (.srt)"), "srt-translation", "srt"),
            (tr("Text (.txt)", "Văn bản (.txt)"), "txt", "txt"),
        ):
            menu.addAction(text, lambda k=kind, s=suffix: self.export(k, s))
        export.setMenu(menu)
        card = QFrame(objectName="card")
        layout = QVBoxLayout(card)
        layout.setContentsMargins(18, 16, 18, 18)
        layout.setSpacing(14)
        layout.addLayout(row(export, pill(tr("Delete", "Xoá"), lambda: self.delete([self.opened])), None))
        layout.addWidget(label(self.text.strip() or "…", wrap=True, selectable=True))
        return card

    def export(self, kind, suffix):
        start = str(Path.home() / f"BabelBooth {self.opened[:-3]}.{suffix}")
        self.target, _ = QFileDialog.getSaveFileName(self, tr("Export", "Xuất"), start, f"*.{suffix}")
        if self.target:
            self.core.ask("exported", op="export", name=self.opened, kind=kind)

    def exported(self, body):
        try:
            # Có BOM để các trình phát video cũ trên Windows nhận đúng tiếng Việt.
            Path(self.target).write_text(body, encoding="utf-8-sig")
        except OSError as error:
            QMessageBox.warning(self, "BabelBooth", str(error))

    def delete(self, names):
        question = tr(f"Delete {len(names)} session(s)? This cannot be undone.", f"Xoá {len(names)} buổi? Xoá rồi không lấy lại được.")
        if QMessageBox.question(self, "BabelBooth", question) == QMessageBox.Yes:
            self.core.ask("deleted", op="delete", names=names)

    def deleted(self, _):
        self.refresh()


class LanguagesPage(QWidget):
    """Chọn tiếng của người dùng, tiếng cần dịch, tải thêm và gỡ các tiếng."""

    def __init__(self, app):
        super().__init__(objectName="page")
        self.app = app
        self.search = QLineEdit(clearButtonEnabled=True, placeholderText=tr("Search languages", "Tìm ngôn ngữ"))
        self.search.textChanged.connect(self.refresh)
        self.error = label(name="error", wrap=True)
        self.scroll = Scroll()
        self.bars, self.shown = {}, None
        layout = QVBoxLayout(self)
        layout.setContentsMargins(28, 24, 16, 0)
        layout.setSpacing(14)
        layout.addLayout(row(label(tr("Languages", "Ngôn ngữ"), "h1"), None,
                             label(tr("Works offline once downloaded", "Tải xong là dùng không cần mạng"), "soft")))
        self.home = pill("")
        mine = row(margins=(0, 0, 12, 0))
        mine.addLayout(column(label(tr("My language", "Tiếng của tôi"), "name"),
                              label(tr("Everything is translated into this language.", "Mọi thứ được dịch sang tiếng này."), "soft")), 1)
        mine.addWidget(self.home)
        layout.addLayout(mine)
        layout.addWidget(self.search)
        layout.addWidget(self.error)
        layout.addWidget(self.scroll, 1)

    def show_home(self):
        fill_picker(self.home, self.app, self.app.engine.home, lambda code: self.app.choose(home=code))

    def refresh(self):
        app, query = self.app, plain(self.search.text().strip())
        self.error.setText(app.install_error)
        self.error.setVisible(bool(app.install_error))
        # Tiến độ về liên tục; chỉ dựng lại danh sách khi có gì khác ngoài con số.
        state = query, app.languages, set(app.installing), app.engine.home, app.engine.foreign
        if state != self.shown:
            self.shown = state
            self.show_home()
            self.build(query)
        for code, progress in app.installing.items():
            if code in self.bars:
                self.bars[code].setText(tr("Downloading", "Đang tải") + f" · {progress:.0%}")

    def build(self, query):
        self.bars = {}
        matches = [item for item in self.app.languages if query in plain(language_name(item["code"])) and item["code"] != self.app.engine.home]
        installed, available = ([i for i in matches if i["installed"] == state] for state in (True, False))
        shown = []
        if installed:
            shown.append(label(tr("Downloaded", "Đã tải"), "h2"))
        for item in installed:
            card = QFrame(objectName="card")
            card.setProperty("current", item["code"] == self.app.engine.foreign)
            card.setLayout(self.row(item, (16, 12, 16, 12)))
            shown.append(card)
        if available:
            shown.append(label(tr("More languages", "Tải thêm"), "h2"))
        for item in available:
            shown += [self.row(item, (4, 4, 4, 4)), rule()]
        self.scroll.fill(*(shown or [label(tr("No match", "Không thấy") if self.app.languages else tr("Loading…", "Đang nạp…"), "soft")]))

    def row(self, item, margins):
        app, code = self.app, item["code"]
        detail = f"{item['size'] / 1e6:.0f} MB"
        if not item["voice"]:
            detail += tr(" · captions only", " · chỉ hiện chữ")
        info = label(detail, "soft")
        line = row(badge(code), margins=margins, spacing=14)
        line.addLayout(column(label(language_name(code) + experimental(item), "name"), info), 1)
        if code in app.installing:
            self.bars[code] = info
            line.addWidget(pill(tr("Cancel", "Huỷ"), lambda: app.package("cancel", code)))
        elif not item["installed"]:
            line.addWidget(pill(tr("Download", "Tải"), lambda: app.package("install", code)))
        elif code == app.engine.foreign:
            line.addWidget(label("✓ " + tr("In use", "Đang dùng"), "name"))
        else:
            line.addWidget(pill(tr("Use", "Dùng"), lambda: app.choose(foreign=code), filled=True))
            if item["removable"]:
                line.addWidget(pill(tr("Remove", "Gỡ"), lambda: self.remove(item)))
        return line

    def remove(self, item):
        name, size = language_name(item["code"]), f"{item['size'] / 1e6:.0f} MB"
        question = tr(f"Remove {name}? This frees {size}. You can download it again later.", f"Gỡ {name}? Máy trống thêm {size}. Sau này tải lại được.")
        if QMessageBox.question(self, "BabelBooth", question) == QMessageBox.Yes:
            self.app.package("remove", item["code"])


def fill_picker(button, app, current, action):
    """Biến một nút thành ô chọn tiếng."""
    menu = QMenu(button)
    names = sorted((language_name(item["code"]) + experimental(item), item["code"]) for item in app.languages)
    app.choices(menu, dict(names), current, lambda code: QTimer.singleShot(0, lambda: action(code)))
    if old := button.menu():
        old.deleteLater()
    button.setMenu(menu)
    button.setText(language_name(current) + "  ▾")


class SetupPage(QWidget):
    """Lần đầu mở app, hoặc vừa chọn tiếng chưa tải: chọn hai tiếng rồi tải một lần."""

    def __init__(self, app):
        super().__init__(objectName="page")
        self.app = app
        self.title = label(name="hero", wrap=True)
        self.home, self.foreign = pill(""), pill("")
        card = QFrame(objectName="card")
        inside = QVBoxLayout(card)
        inside.setContentsMargins(20, 12, 20, 12)
        inside.setSpacing(12)
        for text, button in ((tr("My language", "Tiếng của tôi"), self.home), (tr("Translate with", "Dịch với"), self.foreign)):
            button.setAccessibleName(text)
            inside.addLayout(row(label(text, "name"), None, button))
            if button is self.home:
                inside.addWidget(rule())
        self.error = label(name="error", wrap=True)
        self.bar = QProgressBar(textVisible=False)
        self.progress = label()
        self.download, self.cancel = pill("", self.start, filled=True), pill("", app.engine.cancel_setup)
        content = QWidget()
        content.setMaximumWidth(560)
        layout = QVBoxLayout(content)
        layout.setSpacing(18)
        layout.addStretch()
        layout.addWidget(self.title)
        layout.addWidget(label(tr("Download once. After that everything works offline, and no sound leaves this computer.",
                                  "Chỉ tải một lần. Sau đó dùng không cần mạng, và tiếng không rời khỏi máy này."), "soft", wrap=True))
        for item in (card, self.error, self.bar, self.progress):
            layout.addWidget(item)
        layout.addLayout(row(self.download, self.cancel, None))
        layout.addStretch()
        outer = QHBoxLayout(self)
        outer.addStretch(1)
        outer.addWidget(content, 8)
        outer.addStretch(1)
        self.shown = None

    def start(self):
        self.app.package("install", "+".join(self.app.engine.setup["pair"]))

    def refresh(self):
        app, setup = self.app, self.app.engine.setup
        if not setup:
            return
        (home, foreign), size = setup["pair"], f"{setup['size'] / 1e6:.0f} MB"
        if (state := (home, foreign, [item["installed"] for item in app.languages])) != self.shown:
            self.shown = state
            fill_picker(self.home, app, home, lambda code: app.choose(home=code))
            fill_picker(self.foreign, app, foreign, lambda code: app.choose(foreign=code))
        progress = app.installing.get(f"{home}+{foreign}")
        busy, again = progress is not None, app.engine.has_pair
        self.title.setText(tr("One more download.", "Cần tải thêm một chút.") if again else
                           tr("Hear any video\nin your language.", "Mở video nào cũng nghe được\nbằng tiếng của bạn."))
        self.home.setEnabled(not busy)
        self.foreign.setEnabled(not busy)
        self.error.setText(app.install_error)
        self.error.setVisible(bool(app.install_error))
        self.bar.setVisible(busy)
        self.bar.setValue(round((progress or 0) * 100))
        self.progress.setVisible(busy)
        self.progress.setText(tr("Downloading", "Đang tải") + f" {size} · {progress or 0:.0%}")
        self.download.setVisible(not busy)
        self.download.setText(tr("Download and start", "Tải rồi dùng luôn") + f" ({size})")
        self.cancel.setVisible(busy or again)
        self.cancel.setText(tr("Cancel", "Huỷ") if busy else tr("Not now", "Để sau"))


class SettingsPage(QWidget):
    def __init__(self, app):
        super().__init__(objectName="page")
        self.app = app
        self.scroll = Scroll()
        self.shown = None
        layout = QVBoxLayout(self)
        layout.setContentsMargins(28, 24, 16, 0)
        layout.setSpacing(14)
        layout.addWidget(label(tr("Settings", "Cài đặt"), "h1"))
        layout.addWidget(self.scroll, 1)

    def refresh(self):
        app = self.app
        state = dict(app.settings), app.voices, app.engine.home, app.engine.foreign, app.overlay.isVisible()
        if state != self.shown:
            self.shown = state
            self.build()

    def build(self):
        app, get = self.app, self.app.settings.get
        foreign, home = short_name(app.engine.foreign), short_name(app.engine.home)
        shown = [label(tr("Voices", "Giọng đọc"), "h2")]
        voices = {languages.voice_group(code): code for code in (app.engine.foreign, app.engine.home)}  # hai tiếng có thể chung một giọng
        for group, code in reversed(voices.items()):
            if group:
                shown += [self.voice(code, group), rule()]
        shown += [
            self.row(tr("Read translations aloud", "Đọc bản dịch thành tiếng"), self.switch("aloud")), rule(),
            self.row(tr("Original sound while speaking", "Tiếng gốc trong lúc đọc"), Choices(
                [(f"{n}%", n / 100) for n in (10, 20, 35, 50, 100)], app.engine.duck_level, app.set_original)),
            label(tr("Translation", "Dịch"), "h2"),
            self.row(tr("Direction", "Chiều dịch"), Choices(
                [(tr("Automatic", "Tự động"), "auto"), (f"{foreign} → {home}", "foreign"), (f"{home} → {foreign}", "vi")],
                get("direction", "auto"), app.set_direction)), rule(),
            self.row(tr("Save transcripts", "Tự lưu bản ghi"), self.switch("save"), tr("Kept on this computer only.", "Chỉ nằm trên máy này.")),
            label(tr("Floating captions", "Phụ đề nổi"), "h2"),
            self.row(tr("Show over other apps", "Hiện trên các app khác"), self.visible_switch()), rule(),
            self.row(tr("Position", "Vị trí"), Choices(
                [(tr("Top left", "Góc trái"), "left"), (tr("Top right", "Góc phải"), "right")], get("corner", "right"), lambda v: app.set("corner", v))), rule(),
            self.row(tr("Text size", "Cỡ chữ"), Choices(
                [(tr("Normal", "Vừa"), 1.0), (tr("Large", "Lớn"), 1.25), (tr("Largest", "Rất lớn"), 1.5)], get("scale", 1.0), lambda v: app.set("scale", v))),
            label("App", "h2"),
            self.row("Language / Ngôn ngữ", Choices(
                [(tr("System", "Theo máy"), ""), ("English", "en"), ("Tiếng Việt", "vi")], engine.INTERFACE, app.set_interface)),
        ]
        self.scroll.fill(*shown)

    @staticmethod
    def row(title, control, detail=""):
        line = row(margins=(0, 6, 0, 6))
        line.addLayout(column(label(title), *([label(detail, "soft")] if detail else [])), 1)
        control.setAccessibleName(title)
        line.addWidget(control)
        return line

    def switch(self, key):
        widget = Switch("")
        widget.setChecked(self.app.settings.get(key, True))
        widget.toggled.connect(lambda on: QTimer.singleShot(0, lambda: self.app.set(key, on)))
        return widget

    def visible_switch(self):
        widget = Switch("")
        widget.setChecked(self.app.overlay.isVisible())
        widget.toggled.connect(self.app.overlay.setVisible)
        return widget

    def voice(self, code, group):
        options = {v["id"]: v["label"] for v in self.app.voices if v["lang"] == group}
        current = self.app.settings.get(f"voice_{group}", DEFAULT_VOICES[group])
        box = pill(options.get(current, "…") + "  ▾")
        menu = QMenu(box)
        self.app.choices(menu, {text: voice for voice, text in options.items()}, current, lambda v: QTimer.singleShot(0, lambda: self.app.set_voice(group, v)))
        box.setMenu(menu)
        line = self.row(language_name(code), box)
        line.addWidget(pill(tr("Listen", "Nghe thử"), lambda: self.app.engine.preview(code)))
        return line


class Window(QWidget):
    def __init__(self, app):
        super().__init__(objectName="window")
        self.setWindowTitle("BabelBooth")
        self.setStyleSheet(STYLE)
        self.resize(940, 680)
        self.setMinimumSize(780, 540)
        self.live, self.transcripts = LivePage(app), TranscriptsPage(app)
        self.languages, self.settings = LanguagesPage(app), SettingsPage(app)
        self.stack = QStackedWidget()
        sidebar = QFrame(objectName="sidebar")
        sidebar.setFixedWidth(190)
        side = QVBoxLayout(sidebar)
        side.setContentsMargins(12, 26, 12, 12)
        side.setSpacing(4)
        side.addWidget(label("BabelBooth", "brand"))
        self.group = QButtonGroup(self)
        for index, (name, page) in enumerate((
            (tr("Live", "Trực tiếp"), self.live), (tr("Transcripts", "Bản ghi"), self.transcripts),
            (tr("Languages", "Ngôn ngữ"), self.languages), (tr("Settings", "Cài đặt"), self.settings),
        )):
            button = QPushButton(name, objectName="nav", checkable=True, checked=index == 0, cursor=Qt.PointingHandCursor)
            button.setFocusPolicy(Qt.TabFocus)
            button.clicked.connect(lambda _=False, p=page: self.go(p))
            self.group.addButton(button, index)
            side.addWidget(button)
            self.stack.addWidget(page)
        side.addStretch()
        main = QWidget()
        layout = QHBoxLayout(main)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(sidebar)
        layout.addWidget(self.stack, 1)
        self.app, self.setup, self.whole = app, SetupPage(app), QStackedWidget()
        self.whole.addWidget(main)
        self.whole.addWidget(self.setup)
        around = QHBoxLayout(self)
        around.setContentsMargins(0, 0, 0, 0)
        around.addWidget(self.whole)

    def go(self, page):
        self.stack.setCurrentWidget(page)
        self.group.button(self.stack.indexOf(page)).setChecked(True)
        page.refresh()
        self.refresh_setup()

    def refresh_setup(self):
        self.whole.setCurrentIndex(1 if self.app.engine.setup else 0)
        self.setup.refresh()

    def refresh(self):
        """Bản ghi tự tải lại khi mở trang, không phải mỗi khi có chữ mới."""
        self.refresh_setup()
        page = self.stack.currentWidget()
        if page is not self.transcripts:
            page.refresh()

    def showEvent(self, event):
        super().showEvent(event)
        self.setFocus()
        self.stack.currentWidget().refresh()
