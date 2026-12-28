"""Các model nghe. Tiếng Anh lúc yên tĩnh dùng Parakeet 110M cho nhẹ, lúc ồn mới gọi Parakeet 600M. Bản 600M cũng nghe
các tiếng châu Âu, có hai cách chạy: GPU của Apple (MLX, nén 4-bit) và CPU (ONNX int8, dùng cho Windows).
Mọi model khác chạy trên CPU ở cả hai nền tảng: Zipformer (Việt, Thái), SenseVoice (Trung, Nhật, Hàn)."""
import gc
import json
import math
from dataclasses import dataclass

import languages
from languages import IS_APPLE
from punctuate import Punctuator


@dataclass
class Token:
    text: str
    start: float
    end: float
    confidence: float


@dataclass
class Sentence:
    tokens: list

    @property
    def text(self):
        return "".join(t.text for t in self.tokens)

    @property
    def start(self):
        return self.tokens[0].start

    @property
    def end(self):
        return self.tokens[-1].end


def split_sentences(tokens):
    sentences, current = [], []
    for token in tokens:
        # Dấu chấm giữa số ("3.5") không kèm khoảng trắng ở token sau nên không bị cắt nhầm.
        ending = current[-1].text.strip() if current else ""
        if ending in {"。", "？", "！"} or ending in {".", "?", "!"} and token.text.startswith(" "):
            sentences.append(Sentence(current))
            current = []
        current.append(token)
    return sentences + ([Sentence(current)] if current else [])


def session_options():
    import onnxruntime

    options = onnxruntime.SessionOptions()
    options.intra_op_num_threads = 4
    options.enable_cpu_mem_arena = False  # chậm hơn chút nhưng không giữ RAM
    return options


def stretch(sentences, sure, usual):
    """Model nhỏ tự tin thấp hơn Parakeet 600M: `usual` của nó thì chắc ngang `sure`. Kéo giãn quanh mốc đó để so được
    với nhau. Tính chung cả đoạn vì từng chữ lẻ dao động nhiều."""
    tokens = [token for sentence in sentences for token in sentence.tokens]
    if tokens:
        chance = sure + (sum(token.confidence for token in tokens) / len(tokens) - usual) * 3
        for token in tokens:
            token.confidence = min(1.0, max(0.0, chance))
    return sentences


def run_onnx(model, samples):
    result = model.recognize(samples, sample_rate=16_000)
    starts = list(result.timestamps or [])
    chances = [math.exp(p) for p in result.logprobs or []]
    return split_sentences([
        Token(*token) for token in zip(result.tokens or [], starts, token_ends(starts, len(samples) / 16_000), chances)
    ])


class English:
    """Parakeet 110M. Tiếng Anh thường đạt trên 0,82, tiếng Việt bị nghe thành tiếng Anh thì dưới 0,75."""

    def __init__(self):
        import onnx_asr

        self.model = onnx_asr.load_model(
            "nemo-conformer-tdt", languages.folder("en-speech"), quantization="int8", sess_options=session_options(),
            providers=["CPUExecutionProvider"],
        ).with_timestamps()

    def hear(self, samples, sure):
        return stretch(run_onnx(self.model, samples), sure, 0.82)


class Vietnamese:
    """Zipformer nghe ra chữ trơn, model dấu câu viết lại cho đủ dấu và chữ hoa."""

    def __init__(self):
        import onnx_asr

        self.model = onnx_asr.load_model(
            "kaldi-rnnt", languages.folder("vi-speech"), sess_options=session_options(), providers=["CPUExecutionProvider"]
        ).with_timestamps()
        self.punctuate = Punctuator()

    def hear(self, samples, sure):
        result = self.model.recognize(samples, sample_rate=16_000)
        starts = list(result.timestamps or [])
        words = []
        for text, start, end, chance in zip(
            result.tokens or [], starts, token_ends(starts, len(samples) / 16_000), map(math.exp, result.logprobs or [])
        ):
            if text.startswith(" ") or not words:
                words.append([text.strip(), start, end, [chance]])
            else:
                word = words[-1]
                word[0] += text
                word[2] = end
                word[3].append(chance)
        words = [word for word in words if word[0]]
        if sum(len(word[0]) for word in words) < 2:
            return []  # tiếng ồn hay bị nghe thành một chữ lẻ
        # Đúng tiếng Việt thì model này thường tự tin trên 0,80, tiếng khác bị nghe thành tiếng Việt thì dưới 0,75.
        chances = [chance for word in words for chance in word[3]]
        chance = sum(chances) / len(chances)
        tokens = []
        for written, (_, start, end, _) in zip(self.punctuate([word[0] for word in words]), words):
            mark = written[-1] if written[-1] in ",.?" else ""
            tokens.append(Token(" " + written.removesuffix(mark), start, end, chance))
            if mark:
                tokens.append(Token(mark, end, end, chance))
        return stretch(split_sentences(tokens), sure, 0.76)


def load_sherpa(code, language):
    import sherpa_onnx

    speech = languages.speech(code)
    folder = languages.folder(speech["component"])
    if speech["engine"] == "zipformer":
        return sherpa_onnx.OfflineRecognizer.from_transducer(
            encoder=f"{folder}/encoder.onnx", decoder=f"{folder}/decoder.onnx", joiner=f"{folder}/joiner.onnx",
            tokens=f"{folder}/tokens.txt", num_threads=4,
        )
    return sherpa_onnx.OfflineRecognizer.from_sense_voice(
        model=f"{folder}/model.int8.onnx", tokens=f"{folder}/tokens.txt", num_threads=4, language=language, use_itn=True
    )


SENSEVOICE = {"en", "zh", "ja", "ko"}  # các tiếng SenseVoice tự nhận ra được


def way_to_tell(first, second):
    """Cách biết đang nghe tiếng nào trong hai tiếng, xem `Cabin.listen`."""
    engines = [languages.speech(code)["engine"] for code in (first, second)]
    if engines == ["parakeet", "parakeet"]:
        return "text"
    if "sensevoice" in engines and {first, second} <= SENSEVOICE:
        return "tag"
    if "vi" in (first, second) and "parakeet" in engines:
        return "confidence"
    return "sound"


class Speech:
    """Giữ các model đang nằm trong RAM. Thường mỗi tiếng một model, theo mã tiếng; cặp nào chung được model thì chỉ nạp một.
    `parakeet_*` do từng nền tảng lo."""

    def __init__(self):
        self.models = {}
        self.noisy = False  # Cabin báo. Parakeet 110M nghe kém hẳn khi ồn
        self.way = "confidence"

    def set_pair(self, first, second):
        self.close()
        self.way = way_to_tell(first, second)

    def key(self, code):
        engine = languages.speech(code)["engine"]
        shared = {"text": "parakeet", "tag": "sensevoice"}.get(self.way)
        return engine if engine == shared else code

    def load(self, code):
        key = self.key(code)
        if key == "en" and key in self.models and isinstance(self.models[key], English) == self.noisy:
            self.unload(key)
        if key not in self.models:
            if key == "vi":
                self.models[key] = Vietnamese()
            elif key == "en" and not self.noisy:
                self.models[key] = English()
            elif languages.speech(code)["engine"] == "parakeet":
                self.models[key] = self.load_parakeet()
            else:
                self.models[key] = load_sherpa(code, "auto" if key == "sensevoice" else code)
        return self.models[key]

    def unload(self, key):
        if self.models.pop(key, None):
            gc.collect()

    def close(self):
        for key in list(self.models):
            self.unload(key)

    def transcribe(self, code, samples):
        model = self.load(code)
        if isinstance(model, (English, Vietnamese)):
            return model.hear(samples, self.sure)
        if languages.speech(code)["engine"] == "parakeet":
            return self.run_parakeet(model, samples)
        return self.run_sherpa(model, samples)[0]

    def run_sherpa(self, model, samples):
        """Các câu, và mã tiếng nếu model tự nhận ra."""
        stream = model.create_stream()
        stream.accept_waveform(16_000, samples)
        model.decode_stream(stream)
        result = stream.result
        if sum(c.isalnum() for c in result.text) < 2:
            return [], ""  # tiếng ồn hay bị nghe thành một chữ lẻ
        # SenseVoice không cho biết độ chắc chắn.
        chances = [math.exp(p) for p in result.ys_log_probs] or [1.0] * len(result.tokens)
        starts = list(result.timestamps)
        return split_sentences([
            Token(*token) for token in zip(result.tokens, starts, token_ends(starts, len(samples) / 16_000), chances)
        ]), result.lang.strip("<|>")


def token_ends(starts, length):
    """Model chỉ cho mốc bắt đầu; coi mỗi token dài tối đa 0,3 giây để còn thấy chỗ ngắt."""
    return [min(n, s + 0.3) for s, n in zip(starts, [*starts[1:], length])]


class MLXSpeech(Speech):
    # sure: model nghe đúng tiếng của nó thường đạt mức này. floor: dưới mức này là nhạc hoặc tiếng ồn.
    sure, floor = 0.93, 0.75

    def __init__(self):
        import mlx.core as mx
        from parakeet_mlx.audio import get_logmel

        super().__init__()
        self.mx, self.get_logmel = mx, get_logmel
        # Mỗi lần nghe có độ dài khác nhau nên bộ đệm GPU mặc định sẽ phình tới nhiều GB.
        mx.set_cache_limit(64 * 1024 * 1024)

    def load_parakeet(self):
        """Trọng số tải về đã nén sẵn, nên nạp nhanh và không tốn RAM cho bản gốc."""
        from parakeet_mlx.utils import from_config

        folder = languages.folder("parakeet-mlx")
        model = from_config(json.loads((folder / "parakeet-600m-mlx.json").read_text(encoding="utf-8")))
        self.compress(model)
        model.load_weights(str(folder / "parakeet-600m-mlx.safetensors"))
        self.mx.eval(model.parameters())
        self.mx.clear_cache()
        return model

    @staticmethod
    def compress(model):
        import mlx.nn as nn

        # Tích chập 1×1 chính là một lớp Linear, đổi sang để nén được.
        for _, module in list(model.named_modules()):
            for name, conv in list(module.children().items()):
                if not isinstance(conv, nn.Conv1d) or conv.groups != 1:
                    continue
                outputs, width, inputs = conv.weight.shape
                if width == 1 and inputs % 64 == 0:
                    linear = nn.Linear(inputs, outputs, bias="bias" in conv)
                    linear.weight = conv.weight.squeeze(1)
                    if "bias" in conv:
                        linear.bias = conv.bias
                    setattr(module, name, nn.QuantizedLinear.from_linear(linear, group_size=64, bits=4))
        nn.quantize(
            model, group_size=64, bits=4,
            class_predicate=lambda _, layer: isinstance(layer, nn.Linear) and layer.weight.shape[-1] % 64 == 0,
        )

    def unload(self, key):
        super().unload(key)
        self.mx.clear_cache()

    def run_parakeet(self, model, samples):
        mel = self.get_logmel(self.mx.array(samples), model.preprocessor_config)
        return [
            Sentence([Token(t.text, t.start, t.end, t.confidence) for t in s.tokens])
            for s in model.generate(mel)[0].sentences
        ]


class ONNXSpeech(Speech):
    sure, floor = 0.80, 0.65

    def load_parakeet(self):
        import onnx_asr

        return onnx_asr.load_model(
            "nemo-conformer-tdt", languages.folder("parakeet-onnx"), quantization="int8", sess_options=session_options(),
            providers=["CPUExecutionProvider"],
        ).with_timestamps()

    def run_parakeet(self, model, samples):
        return run_onnx(model, samples)


def load_speech():
    return MLXSpeech() if IS_APPLE else ONNXSpeech()
