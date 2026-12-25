"""Các tiếng nước ngoài app dịch được với tiếng Việt, và việc tải gói của từng tiếng khi người dùng chọn.

Tiếng Anh có sẵn từ lúc cài. Các tiếng khác dịch bắc cầu qua tiếng Anh: gói của Firefox lo tiếng đó ↔ Anh,
envit5 lo Anh ↔ Việt. Chỉ dùng thư viện chuẩn ở đầu file, vì app Windows cũng đọc bảng này.
"""
import hashlib
import os
import re
import shutil
import tarfile
from pathlib import Path

NAMES = {
    "en": ("English", "Tiếng Anh"),
    "zh": ("Chinese", "Tiếng Trung"),
    "ko": ("Korean", "Tiếng Hàn"),
    "ja": ("Japanese", "Tiếng Nhật"),
    "th": ("Thai", "Tiếng Thái"),
    "ru": ("Russian", "Tiếng Nga"),
    "fr": ("French", "Tiếng Pháp"),
    "de": ("German", "Tiếng Đức"),
    "es": ("Spanish", "Tiếng Tây Ban Nha"),
    "it": ("Italian", "Tiếng Ý"),
    "pt": ("Portuguese", "Tiếng Bồ Đào Nha"),
    "nl": ("Dutch", "Tiếng Hà Lan"),
    "pl": ("Polish", "Tiếng Ba Lan"),
    "cs": ("Czech", "Tiếng Séc"),
    "sk": ("Slovak", "Tiếng Slovak"),
    "hu": ("Hungarian", "Tiếng Hungary"),
    "ro": ("Romanian", "Tiếng Romania"),
    "bg": ("Bulgarian", "Tiếng Bulgaria"),
    "uk": ("Ukrainian", "Tiếng Ukraina"),
    "hr": ("Croatian", "Tiếng Croatia"),
    "sv": ("Swedish", "Tiếng Thụy Điển"),
    "da": ("Danish", "Tiếng Đan Mạch"),
    "fi": ("Finnish", "Tiếng Phần Lan"),
    "et": ("Estonian", "Tiếng Estonia"),
    "sl": ("Slovenian", "Tiếng Slovenia"),
    "el": ("Greek", "Tiếng Hy Lạp"),
    "lv": ("Latvian", "Tiếng Latvia"),
    "lt": ("Lithuanian", "Tiếng Litva"),
}
# Model nghe hoặc giọng đọc còn sai nhiều, báo trước cho người dùng.
EXPERIMENTAL = {"sl", "el", "lv", "lt"}
SENSEVOICE = {"zh", "ko", "ja"}
# Parakeet nghe tiếng Anh cũng nghe được các tiếng châu Âu; còn lại có model nghe riêng.
RECOGNISERS = {**dict.fromkeys(SENSEVOICE, "sensevoice"), "th": "thai", "vi": "vi"}
NO_VOICE = {"zh", "th"}  # Supertonic chưa đọc được: macOS dùng giọng của hệ thống, Windows chỉ hiện chữ
SPACELESS = {"zh", "ja", "th"}
# Whisper bản nhỏ hay lẫn các tiếng cùng nhóm, nên không coi nhau là "tiếng thứ ba".
RELATIVES = [
    set("ru uk be pl cs sk sl hr bs sr bg mk lt lv".split()),
    set("es pt gl ca it ro".split()),
    set("sv da no nn de nl fi et".split()),
]

RELEASE = "https://github.com/nguyenvanlinh1902/BabelBooth/releases/download/languages-1"
SUPERTONIC = "https://huggingface.co/csukuangfj2/sherpa-onnx-supertonic-3-tts-int8-2026-05-11/resolve/cca5a0e6c96e1d2c720986bf7e75fcc81dee3ae4"
SENSEVOICE_URL = "https://huggingface.co/csukuangfj/sherpa-onnx-sense-voice-zh-en-ja-ko-yue-2024-07-17/resolve/2365baeacb507f821a0c8120fcee3d484dba7a07"
# Cỡ file và sha256 của từng gói dịch.
PACKS = {
    "zh": (66458036, "8cc9d95fba8d705645cda880c761f162ca784edd69bc4a4e482229c7cd429a78"),
    "ko": (66107704, "04b595d93accd4ae4b1a6598ced457f96126218e2a1b79fc606f4ebeb8959049"),
    "ja": (65743520, "f862f2683c0648f7c1626f7f2f536ba7ad33c3590b309e3dbfab3a905c850d05"),
    "th": (45605828, "3b1b543bdb82130a35c8962ea4ba0f29f1c736c6f73e9abdca611c5f2a065da0"),
    "ru": (43966884, "048b0f52821d7a1fd85b380145cd2eccc3f0dd7acf02f6b7de496879046c5f81"),
    "fr": (45979876, "dbbdefa28000069324f97257e8fb427cb4656f026c149aa2e02750e26e8008eb"),
    "de": (44774400, "5c65200d66e2432c47deb548a8274381b08efaf0db6a1cd9610abde268b31a5f"),
    "es": (45597856, "b2819f17df14f80cead8a187ec82648aeb24884940eb53212d3167fb33e42c28"),
    "it": (47108992, "a68b0190b26a7dd8ac3f43b5d754d37bd209c15c3ffa318e07ca4498d3325741"),
    "pt": (45625648, "1d0ba8a2b718e6fe5af8f565e15445a8d6bcc6750d44243272d73e76798aed79"),
    "nl": (45684228, "4520597c6305569ce58018ba2a149ece589e553e661322e472f4518874de999a"),
    "pl": (44554204, "7f512f4202d42b4d9ae0e81e9b67813b5276ac4c7e2d7def29b6cfe056fb990e"),
    "cs": (45688192, "59cb4a38a4844b053f35d5d930bea97e6c5613ff17fa33538256b13ffe0a9f0b"),
    "sk": (35587264, "abe78faa1528f3ecd30d02f4af437d677d2fcd63a9c8c46c7c3888172af11c12"),
    "hu": (44942932, "e01fc76db11fc134a8559c0253a6bd8c18e24ff1d93952a2b44a621680ceb398"),
    "ro": (24897060, "33c4374d284ca7bd07eca3f5e77bae1aa27d6c8f02aec9065364b6727dfe4108"),
    "bg": (45321916, "28d95c49d9fcbfca0141dbf9807cea0ed484982f87b1ab0eefda5c4c38686289"),
    "uk": (35363712, "5c9801bf691a6b5391fde7e6d79a499b8ad0f4f93fc87653b0ed181e96ab0f53"),
    "hr": (45279328, "863f4dc9877257b7b55d444c1e9955c8ee6e7bf08c08644f4fce2281eecc0db8"),
    "sv": (25796020, "10461b8bd111fb1b4439db836db5c3ff0fc9d6c0b9be11534450c2d9203e60c3"),
    "da": (25356984, "a60f4a0fbf8208b2bbeb0d902ccc9db64b7bfe7d2023375d3af826195bd2faf1"),
    "fi": (45002012, "52bd3faee30641594651690f0628e40877cb939d900a25ff95d10a0f329e13fb"),
    "et": (45299172, "4f5d4db50d4977df1cd93a7aa3d2eda9aabdfa4f39b4276fecc6023ebf4de9e6"),
    "sl": (46092552, "be3f5ef4ae94696d5d729cfbaaca56523b133936898e765abd6861db2528536b"),
    "el": (25699740, "8359b94f3a7082aea89cb10167764f23a46b281606e7c34f0c632762232652e5"),
    "lv": (36498980, "bf1dee3164c37e7d6ece291a9b6e8fc3b0e4f981d7feb2f44e5cc84d7d3839ee"),
    "lt": (35288112, "e86c9ac4fb427d8c56031640b8274e873cad6063b6438664e0832fcf51955e97"),
}
# Tên thư mục: các file (địa chỉ, cỡ, sha256). File .tar.xz được giải nén.
FOLDERS = {
    **{code: [(f"{RELEASE}/{code}.tar.xz", size, digest)] for code, (size, digest) in PACKS.items()},
    "thai": [(f"{RELEASE}/speech-th.tar.xz", 122144756, "a96c93b91209a540c4828684d518ffc602ad41e90a81fbe4f14d298290104bde")],
    "sensevoice": [
        (f"{SENSEVOICE_URL}/model.int8.onnx", 239233841, "c71f0ce00bec95b07744e116345e33d8cbbe08cef896382cf907bf4b51a2cd51"),
        (f"{SENSEVOICE_URL}/tokens.txt", 315894, "f449eb28dc567533d7fa59be34e2abca8784f771850c78a47fb731a31429a1dc"),
    ],
    "supertonic": [
        (f"{SUPERTONIC}/duration_predictor.int8.onnx", 3700147, "c3eb91414d5ff8a7a239b7fe9e34e7e2bf8a8140d8375ffb14718b1c639325db"),
        (f"{SUPERTONIC}/text_encoder.int8.onnx", 36416150, "c7befd5ea8c3119769e8a6c1486c4edc6a3bc8365c67621c881bbb774b9902ff"),
        (f"{SUPERTONIC}/vector_estimator.int8.onnx", 78400833, "20cd86fa5c6effedfda0e7cffe5b0569ca401c440a0c3a1d72bf39286c0db3fd"),
        (f"{SUPERTONIC}/vocoder.int8.onnx", 25991073, "e923d60f53f95eb1ce235f1dc33ec56d9c057823c96fa6f8acf98f32b0da6152"),
        (f"{SUPERTONIC}/tts.json", 8253, "42078d3aef1cd43ab43021f3c54f47d2d75ceb4e75f627f118890128b06a0d09"),
        (f"{SUPERTONIC}/unicode_indexer.bin", 262144, "8402ca48e5189a8950138580b0fff64db6f072f24ac07cd54ba8b2fbb9883b30"),
        (f"{SUPERTONIC}/voice.bin", 517168, "67d5209b0ee8ce6c74105ffbe12fe6a7628aea3b4ba2fcb308a4a67938a93ce8"),
    ],
}


def root():
    return Path(os.environ["HF_HOME"]) / "languages"


def related(a, b):
    return a == b or any(a in group and b in group for group in RELATIVES)


def folders(code):
    if code == "en":
        return []
    recogniser = RECOGNISERS.get(code)
    return [code, *([recogniser] if recogniser else []), *([] if code in NO_VOICE else ["supertonic"])]


def missing(code):
    return [name for name in folders(code) if not (root() / name).exists()]


def download_size(code):
    return sum(size for name in missing(code) for _, size, _ in FOLDERS[name])


class Cancelled(Exception):
    pass


def download(code, on_progress, cancelled):
    """Tải những gì `code` còn thiếu. Thư mục chỉ mang tên thật khi đã đủ và đúng sha256."""
    import ssl
    import urllib.request

    import certifi

    context = ssl.create_default_context(cafile=certifi.where())
    total, done = download_size(code), 0
    for name in missing(code):
        partial = root() / f"partial-{name}"
        shutil.rmtree(partial, ignore_errors=True)
        partial.mkdir(parents=True)
        for url, _, expected in FOLDERS[name]:
            path, digest = partial / url.rsplit("/", 1)[1], hashlib.sha256()
            request = urllib.request.Request(url, headers={"User-Agent": "BabelBooth"})
            with urllib.request.urlopen(request, timeout=30, context=context) as source, open(path, "wb") as target:
                while block := source.read(1 << 18):
                    if cancelled():
                        raise Cancelled
                    target.write(block)
                    digest.update(block)
                    done += len(block)
                    on_progress(done / total)
            if digest.hexdigest() != expected:
                raise OSError(f"{path.name}: sha256 mismatch")
            if path.name.endswith(".tar.xz"):
                with tarfile.open(path) as archive:
                    archive.extractall(partial, filter="data")
                path.unlink()
        partial.rename(root() / name)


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
