"""Các model nghe. Parakeet (Anh và châu Âu; Việt) có hai cách chạy: GPU của Apple (MLX, nén 4-bit) và CPU (ONNX int8,
dùng cho Windows). SenseVoice (Trung, Nhật, Hàn) và Zipformer (Thái) chạy trên CPU ở cả hai nền tảng."""
import gc
import json
import math
import platform
import sys
from dataclasses import dataclass
from pathlib import Path

import languages

IS_APPLE = sys.platform == "darwin" and platform.machine() == "arm64"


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


def load_sherpa(code):
    import sherpa_onnx

    speech = languages.speech(code)
    folder = languages.root() / speech["component"]
    if speech["engine"] == "zipformer":
        return sherpa_onnx.OfflineRecognizer.from_transducer(
            encoder=f"{folder}/encoder.onnx", decoder=f"{folder}/decoder.onnx", joiner=f"{folder}/joiner.onnx",
            tokens=f"{folder}/tokens.txt", num_threads=4,
        )
    return sherpa_onnx.OfflineRecognizer.from_sense_voice(
        model=f"{folder}/model.int8.onnx", tokens=f"{folder}/tokens.txt", num_threads=4, language=code, use_itn=True
    )


class Speech:
    """Giữ các model đang nằm trong RAM, theo mã tiếng. `parakeet_*` do từng nền tảng lo."""

    def __init__(self):
        self.models = {}

    def load(self, code):
        if code not in self.models:
            if languages.speech(code)["engine"] == "parakeet":
                self.models[code] = self.load_parakeet("vi" if code == "vi" else "en")
            else:
                self.models[code] = load_sherpa(code)

    def unload(self, code):
        if self.models.pop(code, None):
            gc.collect()

    def close(self):
        for code in list(self.models):
            self.unload(code)

    def transcribe(self, code, samples):
        self.load(code)
        model = self.models[code]
        if languages.speech(code)["engine"] == "parakeet":
            return self.run_parakeet(model, samples)
        stream = model.create_stream()
        stream.accept_waveform(16_000, samples)
        model.decode_stream(stream)
        result = stream.result
        if sum(c.isalnum() for c in result.text) < 2:
            return []  # tiếng ồn hay bị nghe thành một chữ lẻ
        # SenseVoice không cho biết độ chắc chắn.
        chances = [math.exp(p) for p in result.ys_log_probs] or [1.0] * len(result.tokens)
        starts = list(result.timestamps)
        return split_sentences([
            Token(*token) for token in zip(result.tokens, starts, token_ends(starts, len(samples) / 16_000), chances)
        ])


def token_ends(starts, length):
    """Model chỉ cho mốc bắt đầu; coi mỗi token dài tối đa 0,3 giây để còn thấy chỗ ngắt."""
    return [min(n, s + 0.3) for s, n in zip(starts, [*starts[1:], length])]


class MLXSpeech(Speech):
    # sure: model nghe đúng tiếng của nó thường đạt mức này. floor: dưới mức này là nhạc hoặc tiếng ồn.
    sure, floor = 0.93, 0.75
    MODELS = {
        "en": ("mlx-community/parakeet-tdt-0.6b-v3", "ed2b7e8c15f9aaa0b5772e2efb986255eaef7e15"),
        "vi": ("mlx-community/parakeet-ctc-0.6b-Vietnamese", "74846fceeacd979f478660b7bbe0a7d995a09b89"),
    }

    def __init__(self):
        import mlx.core as mx
        from parakeet_mlx.audio import get_logmel

        super().__init__()
        self.mx, self.get_logmel = mx, get_logmel
        # Mỗi lần nghe có độ dài khác nhau nên bộ đệm GPU mặc định sẽ phình tới nhiều GB.
        mx.set_cache_limit(64 * 1024 * 1024)

    def load_parakeet(self, code):
        """Lần đầu nén model rồi lưu lại, các lần sau nạp thẳng bản nén: nhanh hơn và không tốn RAM cho bản gốc."""
        from huggingface_hub import constants, snapshot_download
        from parakeet_mlx import from_pretrained
        from parakeet_mlx.utils import from_config

        repo, revision = self.MODELS[code]
        saved = Path(constants.HF_HOME) / "compressed" / f"{code}-{revision[:8]}-v1.safetensors"
        # Có bản nén rồi thì không cần tải trọng số gốc.
        folder = Path(snapshot_download(repo, revision=revision, allow_patterns=["config.json"] if saved.exists() else None))
        if saved.exists():
            model = from_config(json.loads((folder / "config.json").read_text(encoding="utf-8")))
            self.compress(model, code)
            model.load_weights(str(saved))
            self.mx.eval(model.parameters())
        else:
            model = from_pretrained(str(folder))
            self.compress(model, code)
            self.mx.eval(model.parameters())
            saved.parent.mkdir(exist_ok=True)
            partial = saved.with_name("partial-" + saved.name)
            model.save_weights(str(partial))
            partial.replace(saved)
            # Bản gốc nặng gấp 7 lần và từ giờ không dùng tới nữa.
            weights = folder / "model.safetensors"
            weights.resolve().unlink(missing_ok=True)
            weights.unlink(missing_ok=True)
        self.mx.clear_cache()
        return model

    @staticmethod
    def compress(model, code):
        import mlx.nn as nn

        # Tích chập 1×1 chính là một lớp Linear, đổi sang để nén được. Tiếng Việt nén 4-bit thì nghe kém đi một chút.
        bits = {"en": 4, "vi": 8}[code]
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
                    setattr(module, name, nn.QuantizedLinear.from_linear(linear, group_size=64, bits=bits))
        nn.quantize(
            model, group_size=64, bits=4,
            class_predicate=lambda _, layer: isinstance(layer, nn.Linear) and layer.weight.shape[-1] % 64 == 0,
        )

    def unload(self, code):
        super().unload(code)
        self.mx.clear_cache()

    def run_parakeet(self, model, samples):
        mel = self.get_logmel(self.mx.array(samples), model.preprocessor_config)
        return [
            Sentence([Token(t.text, t.start, t.end, t.confidence) for t in s.tokens])
            for s in model.generate(mel)[0].sentences
        ]


class ONNXSpeech(Speech):
    sure, floor = 0.80, 0.65
    MODELS = {
        "en": (
            "istupakov/parakeet-tdt-0.6b-v3-onnx", "14bad591109f9512ad41f964d38c55b3c5d4a67e", "nemo-conformer-tdt",
            ["encoder-model.int8.onnx", "decoder_joint-model.int8.onnx", "vocab.txt", "config.json"],
        ),
        "vi": (
            "OpenVoiceOS-Model-Exports/nvidia-parakeet-ctc-0.6b-vietnamese-onnx",
            "ed9f55ba980eb1c9eeba02a5733eba7cba02f6e7", "nemo-conformer-ctc",
            ["model.int8.onnx", "vocab.txt", "config.json"],
        ),
    }

    def load_parakeet(self, code):
        import onnx_asr
        import onnxruntime
        from huggingface_hub import snapshot_download

        options = onnxruntime.SessionOptions()
        options.intra_op_num_threads = 4
        options.enable_cpu_mem_arena = False  # chậm hơn chút nhưng không giữ RAM
        repo, revision, kind, files = self.MODELS[code]
        path = snapshot_download(repo, revision=revision, allow_patterns=files)
        return onnx_asr.load_model(
            kind, path, quantization="int8", sess_options=options, providers=["CPUExecutionProvider"]
        ).with_timestamps()

    def run_parakeet(self, model, samples):
        result = model.recognize(samples, sample_rate=16_000)
        starts = list(result.timestamps or [])
        chances = [math.exp(p) for p in result.logprobs or []]
        return split_sentences([
            Token(*token) for token in zip(result.tokens or [], starts, token_ends(starts, len(samples) / 16_000), chances)
        ])


def load_speech():
    return MLXSpeech() if IS_APPLE else ONNXSpeech()
