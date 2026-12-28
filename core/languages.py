"""Các tiếng app dịch qua lại được, cùng việc cài và gỡ gói của từng tiếng. Hai tiếng bất kỳ đều ghép được thành cặp.

Danh mục nằm ở languages.json (cấu trúc: languages.schema.json, cách thêm tiếng: docs/languages.md).
Mọi tiếng dịch bắc cầu qua tiếng Anh, nên mỗi tiếng chỉ cần một gói dịch hai chiều với tiếng Anh.
Chỉ dùng thư viện chuẩn ở đầu file, vì app Windows cũng đọc danh mục này.
"""
import hashlib
import json
import os
import platform
import queue
import re
import shutil
import sys
import tarfile
import threading
import time
import unicodedata
from pathlib import Path

CATALOG = json.loads(Path(__file__).with_name("languages.json").read_text(encoding="utf-8"))
LANGUAGES, COMPONENTS = CATALOG["languages"], CATALOG["components"]
RETRY_AFTER = [1, 4, 10]  # giây; máy chủ bận hoặc mạng chập chờn thì thử lại
BASE = ["whisper-tiny", "noise"]  # cặp tiếng nào cũng cần
IS_APPLE = sys.platform == "darwin" and platform.machine() == "arm64"
# Gói mà mọi tiếng dùng chung một loại model đều cần. Tác giả VieNeu báo bản int8 có thể méo tiếng trên CPU Intel/AMD đời cũ.
ENGINE_COMPONENTS = {
    "parakeet": ["parakeet-mlx" if IS_APPLE else "parakeet-onnx"], "phonon": ["phonon"],
    "melo": ["melo"], "makham": ["makham"],
    "vieneu": ["vieneu-int8" if IS_APPLE else "vieneu-fp32", "vieneu-codec"],
}
VOICE_GROUPS = {"phonon": "en", "vieneu": "vi", "supertonic": "other", "melo": "zh", "makham": "th"}


def root():
    return Path(os.environ["HF_HOME"]) / "languages"


def folder(name):
    return root() / name


def speech(code):
    """Cách nghe một tiếng."""
    return LANGUAGES[code]["speech"]


def has_spaces(code):
    return LANGUAGES.get(code, {}).get("spaces", True)


def voice_group(code):
    """Nhóm giọng đọc được tiếng này, None nếu app không có giọng."""
    voice = LANGUAGES[code]["voice"]
    return VOICE_GROUPS[voice["engine"]] if voice else None


def related(a, b):
    """Whisper bản nhỏ hay lẫn các tiếng cùng nhóm, nên không coi nhau là "tiếng thứ ba"."""
    return a == b or any(a in family and b in family for family in CATALOG["families"].values())


def components(key):
    """Các gói `key` cần. `key` là mã một tiếng, hoặc cả cặp như "vi+en" thì kèm luôn những gói dùng chung."""
    names = list(BASE) if "+" in key else []
    for code in key.split("+"):
        language = LANGUAGES[code]
        for part in (language["translation"], language["speech"], language["voice"]):
            if part:
                names += [part["component"]] if "component" in part else []
                names += ENGINE_COMPONENTS.get(part["engine"], [])
    return list(dict.fromkeys(names))


def missing(key):
    return [name for name in components(key) if not folder(name).exists()]


def installed():
    return [code for code in LANGUAGES if not missing(code)]


def download_size(key):
    return sum(file["size"] for name in missing(key) for file in COMPONENTS[name]["files"])


def file_path(file):
    return file.get("path", file["url"].rsplit("/", 1)[1])


def adopt():
    """Tới bản 0.10 vài model nằm trong bộ đệm của Hugging Face. Nối sang chỗ mới, không tải lại và không tốn thêm chỗ."""
    hub = Path(os.environ["HF_HOME"]) / "hub"
    if not hub.exists():
        return
    for name, component in COMPONENTS.items():
        if folder(name).exists():
            continue
        found = []
        for file in component["files"]:
            match = re.fullmatch(r"https://huggingface.co/([^/]+)/([^/]+)/resolve/(\w+)/(.+)", file["url"])
            old = match and hub / f"models--{match[1]}--{match[2]}" / "snapshots" / match[3] / match[4]
            if not old or not old.exists() or old.stat().st_size != file["size"]:
                break
            found.append((old.resolve(), file_path(file)))
        else:
            partial = folder(f"partial-{name}")
            shutil.rmtree(partial, ignore_errors=True)
            for old, path in found:
                (partial / path).parent.mkdir(parents=True, exist_ok=True)
                try:
                    os.link(old, partial / path)
                except OSError:
                    shutil.copyfile(old, partial / path)
            partial.rename(folder(name))


class Cancelled(Exception):
    pass


def fetch(names, on_progress=lambda done: None, cancelled=lambda: False):
    """Tải các gói. Thư mục chỉ mang tên thật khi đã đủ và đúng sha256."""
    import http.client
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
                path = partial / file_path(file)
                path.parent.mkdir(exist_ok=True)
                request = urllib.request.Request(file["url"], headers={"User-Agent": "Hearover"})
                before = done
                for wait in [*RETRY_AFTER, None]:
                    digest, done = hashlib.sha256(), before
                    try:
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
                        break
                    except (OSError, http.client.HTTPException):
                        if wait is None:
                            raise
                        for _ in range(wait * 10):
                            if cancelled():
                                raise Cancelled
                            time.sleep(0.1)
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
        self.current = ()    # cặp tiếng đang dùng, không cho gỡ
        self.queue = queue.Queue()
        self.waiting = []    # các tiếng đang đợi hoặc đang tải; gói dùng chung của chúng cũng không được gỡ
        self.lock = threading.RLock()
        root().mkdir(parents=True, exist_ok=True)
        for leftover in root().glob("partial-*"):  # lần trước bị tắt giữa chừng
            shutil.rmtree(leftover, ignore_errors=True)
        threading.Thread(target=self.run, daemon=True).start()

    def owned(self, code):
        """Các gói chỉ mình `code` cần, tức là phần xoá đi khi gỡ."""
        used = set(BASE) | {name for other in {*installed(), *self.waiting} if other != code for name in components(other)}
        return [name for name in components(code) if name not in used]

    def state(self):
        """`size`: số byte sẽ tải nếu chưa cài, hoặc sẽ trống ra nếu gỡ."""
        with self.lock:
            ready = installed()
            return [{
                "code": code, "experimental": language.get("experimental", False), "voice": voice_group(code),
                "installed": code in ready, "removable": code in ready and code not in self.current,
                "size": sum(
                    file.stat().st_size for name in self.owned(code) for file in (root() / name).rglob("*") if file.is_file()
                ) if code in ready else download_size(code),
            } for code, language in LANGUAGES.items()]

    def install(self, code):
        """`code` là một tiếng, hoặc cả cặp như "vi+en" lúc mới cài app."""
        with self.lock:
            if all(part in LANGUAGES for part in code.split("+")) and code not in self.waiting:
                self.waiting.append(code)
                self.queue.put(code)

    def cancel(self, code):
        with self.lock:
            if code in self.waiting:
                self.waiting.remove(code)

    def use(self, pair):
        """Đổi cặp tiếng đang dùng. Trả về số byte còn phải tải, 0 là đổi được rồi."""
        with self.lock:
            size = download_size("+".join(pair))
            if not size:
                self.current = tuple(pair)
            return size

    def remove(self, code):
        with self.lock:
            if code not in self.current and code not in self.waiting and not missing(code):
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
    """Dịch mọi tiếng ↔ tiếng Anh. Model gắn với luồng tạo ra nó nên chỉ gọi từ một luồng."""

    def __init__(self):
        self.models = {}

    def model(self, code, direction):
        if (code, direction) not in self.models:
            from fxtranslate import Translator

            # Một cặp có nhiều nhất hai tiếng cần dịch qua tiếng Anh, tiếng khác là của cặp cũ.
            codes = list(dict.fromkeys(c for c, _ in self.models))
            if code not in codes and len(codes) > 1:
                self.models = {key: model for key, model in self.models.items() if key[0] == codes[-1]}

            path = root() / code / direction
            shared = path / "vocab"
            source, target = (shared, shared) if shared.exists() else (path / "srcvocab", path / "trgvocab")
            self.models[code, direction] = Translator(
                (path / "model").read_bytes(), source.read_bytes(), target.read_bytes()
            )
        return self.models[code, direction]

    def run(self, text, code, direction):
        # Model học nhiều từ phụ đề phim nên đôi khi mở đầu bằng gạch thoại.
        return re.sub(r"^\s*-\s+", "", join_bytes(self.model(code, direction).translate_long(text)))

    def to_english(self, text, code):
        if code == "vi":
            return self.by_sentence(text, code, "to-en")
        english = self.run(text, code, "to-en")
        # Tiếng Trung, Nhật không có khoảng trắng giữa hai câu nên bản dịch cũng dính liền.
        return re.sub(r"(?<=[a-z\d][.!?])(?=[A-Z])", " ", english)

    def from_english(self, text, code):
        return self.by_sentence(text, code, "from-en") if code == "vi" else tidy(self.run(text, code, "from-en"))

    def by_sentence(self, text, code, direction):
        """Dịch từng câu và giữ dấu cuối của câu gốc, vì giọng Việt lên xuống theo dấu câu."""
        parts = [part.strip() for part in re.split(r"(?<=[.!?…])\s+|\n+", text) if part.strip()]
        return " ".join(keep_ending(part, unicodedata.normalize("NFC", self.run(part, code, direction))) for part in parts)

    def translate(self, text, source, target):
        english = text if source == "en" else self.to_english(text, source)
        return english if target == "en" else self.from_english(english, target)


def keep_ending(source, translated):
    """Model hay đổi dấu phẩy giữa câu thành dấu chấm, làm giọng hạ xuống như đã hết ý."""
    if translated and source[-1] in ",?!":
        return translated.rstrip(" .,;:?!…") + source[-1]
    return translated
