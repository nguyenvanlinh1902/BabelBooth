"""Nghe liên tục hai thứ tiếng, nhả ra từng vế câu ngay khi nghe xong như phiên dịch cabin."""
import gc
import queue
import re
import sys
import time
import types

import numpy as np

import languages
import noise
import which
from speech import Sentence, load_speech

RATE = 16_000
FRAME = 512

STEP = 0.4            # nghe lại sau mỗi chừng này giây âm thanh mới
PAUSE = 0.35          # im lặng chừng này thì coi như hết câu
MAX_SENTENCE = 7.0    # vế dài hơn thì buộc phải cắt
CLAUSE_COMMA = 2.5    # vế trước dấu phẩy dài từ chừng này là dịch luôn
CLAUSE_WORD = 3.0     # tương tự, khi cắt trước từ nối
SETTLED = 0.5         # phải nghe thêm chừng này sau chỗ cắt để chắc là model không đổi ý
JOINERS = {
    "en": {"and", "but", "because", "so", "or", "which", "while", "when", "where", "if", "although", "then", "before", "after"},
    "vi": {"và", "nhưng", "vì", "nên", "hoặc", "mà", "thì", "khi", "nếu", "rồi", "để", "sau", "trước", "tuy"},
    "fr": {"et", "mais", "parce", "car", "donc", "ou", "qui", "quand", "si", "puis", "alors", "avant", "après", "comme"},
    "de": {"und", "aber", "weil", "denn", "oder", "wenn", "dass", "dann", "obwohl", "bevor", "nachdem", "während", "sondern"},
    "es": {"y", "pero", "porque", "así", "o", "que", "cuando", "si", "aunque", "entonces", "antes", "después", "mientras"},
    "it": {"e", "ma", "perché", "quindi", "o", "che", "quando", "se", "anche", "poi", "prima", "dopo", "mentre"},
    "pt": {"e", "mas", "porque", "então", "ou", "que", "quando", "se", "embora", "depois", "antes", "enquanto"},
    "nl": {"en", "maar", "omdat", "want", "dus", "of", "die", "als", "wanneer", "dan", "voordat", "nadat", "terwijl"},
    "ru": {"и", "но", "потому", "поэтому", "или", "который", "когда", "если", "хотя", "затем", "чтобы", "пока"},
}
STICKY = 0.04         # ưu tiên tiếng đang nói để không nhảy qua lại
SHORT = 2.0           # ngắn hơn chừng này mà model tiếng kia chưa chắc thì chưa đổi tiếng
IDLE_UNLOAD = 60      # tắt dịch chừng này giây thì trả RAM của model nghe
REST = 30             # chừng này giây không ai nói tiếng kia thì trả RAM của model tiếng đó
SUSPECT = 0.1         # khả năng là tiếng kia từ mức này thì nạp lại model tiếng đó để so
KNOWN_AFTER = 3.0     # nghe chừng này giây thì coi như đã biết chắc là tiếng gì
FOREIGN_EVERY = 15.0  # lâu lâu kiểm xem có phải một thứ tiếng thứ ba không


def load_models():
    # faster_whisper chỉ cần av (FFmpeg, kèm x264 theo GPL) để đọc file âm thanh, còn app đưa thẳng mẫu âm thanh vào.
    sys.modules.setdefault("av", types.ModuleType("av"))
    from faster_whisper import WhisperModel
    from faster_whisper.vad import get_vad_model

    language = WhisperModel(str(languages.folder("whisper-tiny")), device="cpu", compute_type="int8", cpu_threads=2)
    return load_speech(), language, get_vad_model()


class Cabin:
    """`on_text(câu, mã, bắt đầu, kết thúc)` khi có câu mới (giờ thực, giây), `on_language(mã)` khi ngôn ngữ đang nghe đổi,
    `on_partial(chữ, mã)` với phần đang nói dở; chữ rỗng là không còn gì dở."""

    def __init__(self, pair, on_text, on_language, on_partial=lambda text, code: None):
        self.speech, self.language_model, self.vad = load_models()
        self.on_text, self.on_language, self.on_partial = on_text, on_language, on_partial
        self.clean_noise = noise.Cleaner(self.vad)
        self.partial = ""
        self.last_used = {}   # lần cuối mỗi tiếng nhả ra một câu, hoặc được nạp
        self.set_pair(pair)

    def set_pair(self, pair):
        self.home, self.foreign = self.pair = pair  # tiếng của người dùng, và tiếng kia
        self.wanted = set(pair)
        self.speech.set_pair(*pair)
        self.reset()

    def reset(self):
        self.buffer = np.zeros(0, dtype=np.float32)
        self.fresh = 0
        self.language = None      # tiếng của câu gần nhất
        self.reported = None
        self.compared = False     # đã so hai model cho câu này chưa
        self.is_other = False     # đang nghe một thứ tiếng thứ ba
        self.since_foreign = FOREIGN_EVERY
        self.last_word = ""
        self.clean_noise.reset()
        self.show([])

    def feed(self, samples):
        samples = self.clean_noise(samples)
        self.speech.noisy = self.clean_noise.active
        self.buffer = np.concatenate([self.buffer, samples])
        self.fresh += len(samples)
        if self.fresh >= STEP * RATE:
            self.since_foreign += self.fresh / RATE
            self.fresh = 0
            self.step()

    def drop(self, seconds):
        self.buffer = self.buffer[max(0, int(seconds * RATE)):]

    def end_sentence(self, length):
        """Hết câu: câu sau có thể do người khác nói tiếng khác, nên phải so lại từ đầu."""
        self.drop(length - 0.3)
        self.compared = False
        self.last_word = ""
        self.show([])

    def transcribe(self, code):
        sentences = self.speech.transcribe(code, self.buffer)
        # Tính theo token để câu ngắn không nặng ngang câu dài.
        tokens = [t.confidence for s in sentences for t in s.tokens]
        return sentences, float(np.mean(tokens)) if tokens else 0.0

    def main_language(self):
        return self.language or (self.home if self.wanted == {self.home} else self.foreign)

    def listen(self):
        """Trả về (tiếng đang nghe, các câu, độ chắc). Cách biết là tiếng nào tuỳ cặp, vì mỗi loại model nhầm một kiểu."""
        current = self.main_language()
        other = self.foreign if current == self.home else self.home
        return getattr(self, f"listen_by_{self.speech.way}")(current, other)

    def listen_by_confidence(self, current, other):
        """Model tiếng đang nghe chạy trước. Chỉ khi nó không chắc mới cho model tiếng kia nghe để so,
        và model tiếng kia chỉ nằm trong RAM khi gần đây có người nói tiếng đó."""
        sentences, confidence = self.transcribe(current)
        now = time.monotonic()
        if other in self.speech.models:
            if now - self.last_used.get(other, 0) > REST:
                self.speech.unload(other)
            elif self.compared and confidence >= self.speech.sure:
                return current, sentences, confidence
        if other not in self.speech.models:
            if confidence >= self.speech.sure or not self.suspect(other, current):
                return current, sentences, confidence
            self.last_used[other] = now
        other_sentences, other_confidence = self.transcribe(other)
        self.compared = True
        if other_confidence > confidence + (STICKY if self.language else 0):
            if self.language and other_confidence < self.speech.sure and len(self.buffer) < SHORT * RATE:
                return current, [], 0.0  # chưa đủ để biết đã đổi tiếng: đợi nghe thêm, hết câu thì bỏ
            return other, other_sentences, other_confidence
        return current, sentences, confidence

    def listen_by_text(self, current, other):
        """Hai tiếng châu Âu chung một model, và nó tự viết đúng tiếng đang nói: nhìn chữ là biết."""
        sentences, confidence = self.transcribe(current)
        text = "".join(s.text for s in sentences)
        chance = which.share(text, current, other, heard=lambda: 1 - self.share(other, current))
        # Đang nói tiếng này thì phải khác hẳn mới tính là đã đổi tiếng.
        return other if chance < (0.35 if self.language else 0.5) else current, sentences, confidence

    def listen_by_tag(self, current, other):
        """SenseVoice tự nhận ra Anh, Trung, Nhật, Hàn. Tiếng Anh thì để model riêng nghe lại cho đúng hơn."""
        asian = current if current != "en" else other
        sentences, code = self.speech.run_sherpa(self.speech.load(asian), self.buffer)
        language = {"yue": "zh"}.get(code, code)
        if language not in self.pair:
            language = current
        now = time.monotonic()
        if language == "en":
            self.last_used["en"] = now
            return "en", *self.transcribe("en")
        if "en" in self.speech.models and now - self.last_used.get("en", 0) > REST:
            self.speech.unload("en")
        return language, sentences, 1.0 if sentences else 0.0

    def listen_by_sound(self, current, other):
        """Các model còn lại không tự biết mình nghe nhầm tiếng, nên chọn tiếng bằng Whisper rồi mới nghe.
        Whisper bản nhỏ hay nghe tiếng Việt thành tiếng châu Á, nên chỉ cần hơi giống tiếng Việt đã tính là tiếng Việt."""
        now = time.monotonic()
        if not self.compared:
            first, second, threshold = self.home, self.foreign, 0.5
            if "vi" in self.pair:
                first, second = "vi", self.foreign if self.home == "vi" else self.home
                threshold = languages.speech(second).get("vietnamese_threshold", 0.25)
            heard = first if self.share(first, second) > threshold else second
            if heard != current:
                current, other = other, current
                self.last_used[current] = now
            self.compared = len(self.buffer) >= KNOWN_AFTER * RATE
        elif other in self.speech.models and now - self.last_used.get(other, 0) > REST:
            self.speech.unload(other)
        return current, *self.transcribe(current)

    def share(self, other, current):
        """Khả năng là `other` khi chỉ xét hai tiếng. Tiếng hay bị lẫn với tiếng khác cùng nhóm thì tính cả nhóm."""
        chances = self.language_model.detect_language(self.buffer[-RATE * 8:])[2]
        first, second = (sum(p for c, p in chances if languages.related(c, code)) for code in (other, current))
        return first / max(first + second, 1e-9)

    def suspect(self, other, current):
        return self.share(other, current) > SUSPECT

    def step(self):
        frames = len(self.buffer) // FRAME
        voiced = np.flatnonzero(self.vad(self.buffer[: frames * FRAME]) > 0.5) * FRAME / RATE
        length = len(self.buffer) / RATE
        if voiced.size == 0:
            self.end_sentence(length)
            return
        if voiced[0] > 0.6:
            self.drop(voiced[0] - 0.3)
            voiced = voiced - (voiced[0] - 0.3)
            length = len(self.buffer) / RATE
        silence = length - voiced[-1]
        if self.is_other_language(length):
            self.drop(length - 2.0)
            return
        if length - silence < 0.8 and silence <= PAUSE:
            return  # mới nói vài âm, chưa đủ để đoán

        language, sentences, confidence = self.listen()
        if not sentences or confidence < self.speech.floor:
            if silence > PAUSE or length > MAX_SENTENCE:
                self.end_sentence(length)
            return
        self.language = language
        if language != self.reported:
            self.reported = language
            self.on_language(language)
        if silence > PAUSE:
            self.emit(sentences)
            self.end_sentence(length)
            return
        # Câu cuối có thể còn đang nói dở, các câu trước nó thì chắc chắn đã xong.
        tokens = sentences[-1].tokens
        if len(sentences) > 1:
            self.emit(sentences[:-1])
            self.drop((sentences[-2].end + sentences[-1].start) / 2)
            self.compared = False
        else:
            i = self.clause_end(tokens)
            if i is None and length > MAX_SENTENCE:
                i = self.longest_gap(tokens)
            if i is not None:
                self.cut(tokens, i)
                tokens = tokens[i:]
        self.show(tokens)

    def show(self, tokens):
        """Báo phần đang nói dở để hiện chữ ngay, không đợi hết vế."""
        text = self.clean("".join(t.text for t in tokens)) if self.language in self.wanted else ""
        text = text.rstrip(".。")  # model hay tự chấm câu dù người nói chưa dứt
        if text != self.partial:
            self.partial = text
            self.on_partial(text, self.language)

    def is_other_language(self, length):
        """Tiếng thứ ba thì để nguyên, không dịch bậy."""
        if self.since_foreign >= (2.0 if self.is_other else FOREIGN_EVERY) and length >= 2.0:
            self.since_foreign = 0.0
            code, probability, _ = self.language_model.detect_language(self.buffer[-RATE * 8:])
            known = any(languages.related(code, one) for one in self.pair)
            self.is_other = not known and probability > 0.75
            if self.is_other and self.reported != code:
                self.reported = code
                self.on_language(code)
        return self.is_other

    def starts_word(self, token):
        return (token.text.startswith(" ") or not languages.has_spaces(self.language)) and any(c.isalnum() for c in token.text)

    def clause_end(self, tokens):
        """Dịch luôn vế đã nói xong, không đợi hết câu. Trả về chỗ cắt, None nếu chưa có."""
        joiners = JOINERS.get(self.language, ())
        for i in range(len(tokens) - 1, 0, -1):
            if not self.starts_word(tokens[i]) or tokens[-1].end - tokens[i].start < SETTLED:
                continue
            words = "".join(t.text for t in tokens[:i]).split()
            if not words:
                continue  # đôi khi model mở đầu bằng token trống
            spoken = tokens[i - 1].end - tokens[0].start
            comma = tokens[i - 1].text.strip() in {",", ";", ":", "、", "，", "；", "："}
            if comma and spoken >= CLAUSE_COMMA:
                return i
            before = words[-1].strip(",.;:?!").lower()
            # Đừng để vế trước kết thúc bằng "but", "nhưng"…
            if spoken >= CLAUSE_WORD and self.word(tokens, i) in joiners and before not in joiners:
                return i
        return None

    @staticmethod
    def word(tokens, i):
        text = tokens[i].text
        for token in tokens[i + 1:]:
            if token.text.startswith(" "):
                break
            text += token.text
        return text.strip(" ,.;:?!").lower()

    def cut(self, tokens, i):
        self.emit([Sentence(tokens[:i])])
        self.last_word = "".join(t.text for t in tokens[:i]).split()[-1].strip(",.;:?!").lower()
        # Mốc kết thúc của model hay sớm hơn thật, cắt sát từ sau để từ trước không bị nghe lại.
        self.drop(max(tokens[i - 1].end, tokens[i].start - 0.04))

    def longest_gap(self, tokens):
        """Người nói không nghỉ: cắt ở chỗ ngắt dài nhất giữa hai từ."""
        starts = [
            i for i in range(len(tokens) // 3, len(tokens))
            if self.starts_word(tokens[i]) and any(t.text.strip() for t in tokens[:i])
        ]
        if not starts:
            return None
        return max(
            starts, key=lambda i: (round(tokens[i].start - tokens[i - 1].end, 2), tokens[i].start - tokens[i - 1].start)
        )

    def clean(self, text):
        text = languages.tidy(re.sub(r"\s+([,.;:?!])", r"\1", text).strip())
        # Từ ngay trước chỗ cắt đôi khi bị nghe lại ở đầu vế sau.
        first, _, rest = text.partition(" ")
        if self.last_word and rest and first.strip(",.;:?!").lower() == self.last_word:
            text = rest
        return text[:1].upper() + text[1:]

    def emit(self, sentences):
        text = self.clean(" ".join(s.text.strip() for s in sentences))
        self.last_word = ""
        self.last_used[self.language] = time.monotonic()
        if self.language in self.wanted and any(c.isalnum() for c in text):
            begin = time.time() - len(self.buffer) / RATE
            self.on_text(text, self.language, begin + sentences[0].start, begin + sentences[-1].end)


def run(requests, on_ready, on_text, on_language, on_partial):
    """Vòng lặp của luồng nghe. requests nhận mảng float32, "start", "stop", tập mã ngôn ngữ cần dịch
    hoặc bộ (tiếng của người dùng, tiếng kia) để đổi cặp."""
    cabin = None
    active = False
    wanted, pair = set(), None
    while True:
        try:
            item = requests.get(timeout=None if active or cabin is None else IDLE_UNLOAD)
        except queue.Empty:
            cabin.speech.close()
            cabin = None
            gc.collect()
            continue
        if isinstance(item, set):
            wanted = item
            if cabin:
                cabin.wanted = wanted
            continue
        if isinstance(item, tuple):
            pair, wanted = item, set(item)
            if cabin:
                cabin.set_pair(pair)
            continue
        if isinstance(item, str):
            active = item == "start" and pair is not None
            if active:
                if cabin is None:
                    cabin = Cabin(pair, on_text, on_language, on_partial)
                    # Lần chạy đầu của Metal chậm, làm nóng trước.
                    cabin.buffer = np.zeros(RATE, dtype=np.float32)
                    cabin.wanted = wanted
                    cabin.transcribe(cabin.main_language())
                cabin.wanted = wanted
                cabin.reset()
                on_ready()
            continue
        if not active:
            continue
        # Gộp những gì đang chờ để không bị trễ dồn.
        chunks = [item]
        while True:
            try:
                following = requests.get_nowait()
            except queue.Empty:
                break
            if isinstance(following, set):
                cabin.wanted = wanted = following
            elif isinstance(following, tuple):
                pair, wanted = following, set(following)
                cabin.set_pair(pair)
                chunks = []
            elif isinstance(following, str):
                active = following == "start"
                cabin.reset()
                chunks = []
            else:
                chunks.append(following)
        if active and chunks:
            cabin.feed(np.concatenate(chunks))
