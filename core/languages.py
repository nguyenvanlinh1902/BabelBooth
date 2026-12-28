"""Các tiếng nước ngoài app dịch được với tiếng Việt, cùng việc cài và gỡ gói của từng tiếng.

Danh mục nằm ở languages.json (cấu trúc: languages.schema.json, cách thêm tiếng: docs/languages.md).
Tiếng Anh có sẵn từ lúc cài. Các tiếng khác dịch bắc cầu qua tiếng Anh: gói của Firefox lo cả tiếng đó ↔ Anh
lẫn Anh ↔ Việt. Chỉ dùng thư viện chuẩn ở đầu file, vì app Windows cũng đọc danh mục này.
"""
import hashlib
import json
import os
import queue
import re
import shutil
import tarfile
import threading
from pathlib import Path

CATALOG = json.loads(Path(__file__).with_name("languages.json").read_text(encoding="utf-8"))
LANGUAGES, COMPONENTS = CATALOG["languages"], CATALOG["components"]
BUILT_IN = ["vi", "vi-speech", "en-speech", "noise"]  # gói mọi cặp tiếng đều cần, tải ngay lúc cài
VOICE_GROUPS = {"phonon": "en", "supertonic": "other"}


def root():
    return Path(os.environ["HF_HOME"]) / "languages"


def speech(code):
    """Cách nghe một tiếng. Tiếng Việt không nằm trong danh mục vì luôn là một đầu của cặp dịch."""
    return LANGUAGES[code]["speech"] if code in LANGUAGES else {"engine": "zipformer"}


def has_spaces(code):
    return LANGUAGES.get(code, {}).get("spaces", True)


def voice_group(code):
    """Nhóm giọng đọc được tiếng này, None nếu app không có giọng."""
    if code == "vi":
        return "vi"
    voice = LANGUAGES[code]["voice"]
    return VOICE_GROUPS[voice["engine"]] if voice else None


def related(a, b):
    """Whisper bản nhỏ hay lẫn các tiếng cùng nhóm, nên không coi nhau là "tiếng thứ ba"."""
    return a == b or any(a in family and b in family for family in CATALOG["families"].values())


def components(code):
    language = LANGUAGES[code]
    parts = (language["translation"], language["speech"], language["voice"])
    return [part["component"] for part in parts if part and "component" in part]


def missing(code):
    return [name for name in components(code) if not (root() / name).exists()]


def fetch_built_in():
    if names := [name for name in BUILT_IN if not (root() / name).exists()]:
        fetch(names)


def installed():
    return [code for code in LANGUAGES if not missing(code)]


class Cancelled(Exception):
    pass


def fetch(names, on_progress=lambda done: None, cancelled=lambda: False):
    """Tải các gói. Thư mục chỉ mang tên thật khi đã đủ và đúng sha256."""
    import ssl
    import urllib.request

    import certifi

    context = ssl.create_default_context(cafile=certifi.where())
    total, done = sum(file["size"] for name in names for file in COMPONENTS[name]["files"]), 0
    root().mkdir(parents=True, exist_ok=True)
    # File nén và bản đã giải nén cùng tồn tại một lúc.
    if shutil.disk_usage(root()).free < total * 3:
        raise OSError(f"not enough disk space, {total * 3 >> 20} MB needed")
    for name in names:
        partial = root() / f"partial-{name}"
        shutil.rmtree(partial, ignore_errors=True)
        partial.mkdir()
        try:
            for file in COMPONENTS[name]["files"]:
                path, digest = partial / file.get("path", file["url"].rsplit("/", 1)[1]), hashlib.sha256()
                path.parent.mkdir(exist_ok=True)
                request = urllib.request.Request(file["url"], headers={"User-Agent": "BabelBooth"})
                with urllib.request.urlopen(request, timeout=30, context=context) as source, open(path, "wb") as target:
                    while block := source.read(1 << 18):
                        if cancelled():
                            raise Cancelled
                        target.write(block)
                        digest.update(block)
                        done += len(block)
                        on_progress(done / total)
                if digest.hexdigest() != file["sha256"]:
                    raise OSError(f"{path.name}: sha256 mismatch")
                if path.name.endswith(".tar.xz"):
                    with tarfile.open(path) as archive:
                        archive.extractall(partial, filter="data")
                    path.unlink()
            partial.rename(root() / name)
        finally:
            shutil.rmtree(partial, ignore_errors=True)


class Store:
    """Cài lần lượt ở luồng riêng, gỡ ngay ở luồng gọi. `notify` nhận từng sự kiện, xem ai_helper.py."""

    def __init__(self, notify):
        self.notify = notify
        self.current = "en"  # tiếng đang dùng, không cho gỡ
        self.queue = queue.Queue()
        self.waiting = []    # các tiếng đang đợi hoặc đang tải; gói dùng chung của chúng cũng không được gỡ
        self.lock = threading.RLock()
        for leftover in root().glob("partial-*"):  # lần trước bị tắt giữa chừng
            shutil.rmtree(leftover, ignore_errors=True)
        threading.Thread(target=self.run, daemon=True).start()

    def owned(self, code):
        """Các gói chỉ mình `code` cần, tức là phần xoá đi khi gỡ."""
        used = {name for other in {*installed(), *self.waiting} if other != code for name in components(other)}
        return [name for name in components(code) if name not in used]

    def state(self):
        """`size`: số byte sẽ tải nếu chưa cài, hoặc sẽ trống ra nếu gỡ."""
        with self.lock:
            ready = installed()
            return [{
                "code": code, "experimental": language.get("experimental", False), "voice": voice_group(code),
                "installed": code in ready, "removable": code in ready and bool(components(code)),
                "size": sum(
                    file.stat().st_size for name in self.owned(code) for file in (root() / name).rglob("*") if file.is_file()
                ) if code in ready else sum(file["size"] for name in missing(code) for file in COMPONENTS[name]["files"]),
            } for code, language in LANGUAGES.items()]

    def install(self, code):
        with self.lock:
            if code in LANGUAGES and code not in self.waiting:
                self.waiting.append(code)
                self.queue.put(code)

    def cancel(self, code):
        with self.lock:
            if code in self.waiting:
                self.waiting.remove(code)

    def use(self, code):
        """Đổi tiếng đang dùng. Trả về False nếu tiếng đó chưa cài đủ."""
        with self.lock:
            if code not in LANGUAGES or missing(code):
                return False
            self.current = code
            return True

    def remove(self, code):
        with self.lock:
            if code != self.current and code not in self.waiting and not missing(code):
                for name in self.owned(code):
                    # Đổi tên trước để dù bị tắt giữa chừng cũng không còn gói nào thiếu file.
                    trash = root() / f"partial-{name}"
                    (root() / name).rename(trash)
                    shutil.rmtree(trash, ignore_errors=True)
        self.notify(languages=self.state())

    def run(self):
        while True:
            code = self.queue.get()
            reported = -1

            def progress(done):
                nonlocal reported
                if int(done * 100) > reported:
                    reported = int(done * 100)
                    self.notify(install=code, progress=done)

            outcome = {"done": True}
            try:
                fetch(missing(code), progress, cancelled=lambda: code not in self.waiting)
            except Cancelled:
                outcome = {"cancelled": True}
            except Exception as error:
                outcome = {"error": str(error)}
            self.cancel(code)
            self.notify(install=code, **outcome)
            self.notify(languages=self.state())


def tidy(text):
    """Chữ Thái, Trung, Nhật do model nhả ra hay bị tách rời."""
    text = re.sub("\u0e4d([\u0e48-\u0e4b]?)\u0e32", "\\1\u0e33", text)
    return re.sub(r"(?<=[\u3000-\u9fff])\s+(?=[\u3000-\u9fff])", "", text)


def join_bytes(text):
    """Chữ không có trong từ điển được model viết thành từng byte: <0xC6><0xB0>."""
    return re.sub(
        r"(?:<0x[0-9A-F]{2}>)+",
        lambda m: bytes.fromhex(re.sub(r"<0x|>", "", m[0])).decode(errors="ignore"), text,
    )


class EnglishBridge:
    """Dịch tiếng nước ngoài ↔ tiếng Anh. Model gắn với luồng tạo ra nó nên chỉ gọi từ một luồng."""

    def __init__(self):
        self.code, self.models = None, {}

    def model(self, code, direction):
        if code != self.code:
            self.code, self.models = code, {}
        if direction not in self.models:
            from fxtranslate import Translator

            folder = root() / code / direction
            shared = folder / "vocab"
            source, target = (shared, shared) if shared.exists() else (folder / "srcvocab", folder / "trgvocab")
            self.models[direction] = Translator(
                (folder / "model").read_bytes(), source.read_bytes(), target.read_bytes()
            )
        return self.models[direction]

    def run(self, text, code, direction):
        # Model học nhiều từ phụ đề phim nên đôi khi mở đầu bằng gạch thoại.
        return re.sub(r"^\s*-\s+", "", join_bytes(self.model(code, direction).translate_long(text)))

    def to_english(self, text, code):
        english = self.run(text, code, "to-en")
        # Tiếng Trung, Nhật không có khoảng trắng giữa hai câu nên bản dịch cũng dính liền.
        return re.sub(r"(?<=[a-z\d][.!?])(?=[A-Z])", " ", english)

    def from_english(self, text, code):
        return tidy(self.run(text, code, "from-en"))
