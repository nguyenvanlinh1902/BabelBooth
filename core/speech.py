"""Hai model nghe (Anh, Việt) với hai cách chạy: GPU của Apple (MLX, nén 4-bit) và CPU (ONNX int8, dùng cho Windows)."""
import platform
import sys
from dataclasses import dataclass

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
        if current and current[-1].text.strip() in {".", "?", "!"} and token.text.startswith(" "):
            sentences.append(Sentence(current))
            current = []
        current.append(token)
    return sentences + ([Sentence(current)] if current else [])


class MLXSpeech:
    # sure: model nghe đúng tiếng của nó thường đạt mức này. floor: dưới mức này là nhạc hoặc tiếng ồn.
    sure, floor = 0.93, 0.75
    MODELS = {
        "en": ("mlx-community/parakeet-tdt-0.6b-v3", "ed2b7e8c15f9aaa0b5772e2efb986255eaef7e15"),
        "vi": ("mlx-community/parakeet-ctc-0.6b-Vietnamese", "74846fceeacd979f478660b7bbe0a7d995a09b89"),
    }

    def __init__(self):
        import mlx.core as mx
        import mlx.nn as nn
        from huggingface_hub import snapshot_download
        from parakeet_mlx import from_pretrained
        from parakeet_mlx.audio import get_logmel

        self.mx, self.get_logmel = mx, get_logmel
        # Mỗi lần nghe có độ dài khác nhau nên bộ đệm GPU mặc định sẽ phình tới nhiều GB.
        mx.set_cache_limit(64 * 1024 * 1024)
        self.models = {}
        for code, (repo, revision) in self.MODELS.items():
            model = from_pretrained(snapshot_download(repo, revision=revision))
            nn.quantize(
                model, group_size=64, bits=4,
                class_predicate=lambda _, layer: isinstance(layer, nn.Linear) and layer.weight.shape[-1] % 64 == 0,
            )
            mx.eval(model.parameters())
            mx.clear_cache()
            self.models[code] = model

    def transcribe(self, code, samples):
        model = self.models[code]
        mel = self.get_logmel(self.mx.array(samples), model.preprocessor_config)
        return [
            Sentence([Token(t.text, t.start, t.end, t.confidence) for t in s.tokens])
            for s in model.generate(mel)[0].sentences
        ]

    def close(self):
        self.models.clear()
        self.mx.clear_cache()


class ONNXSpeech:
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

    def __init__(self):
        import onnx_asr
        import onnxruntime
        from huggingface_hub import snapshot_download

        options = onnxruntime.SessionOptions()
        options.intra_op_num_threads = 4
        options.enable_cpu_mem_arena = False  # chậm hơn chút nhưng không giữ RAM
        self.models = {}
        for code, (repo, revision, kind, files) in self.MODELS.items():
            path = snapshot_download(repo, revision=revision, allow_patterns=files)
            self.models[code] = onnx_asr.load_model(
                kind, path, quantization="int8", sess_options=options, providers=["CPUExecutionProvider"]
            ).with_timestamps()

    def transcribe(self, code, samples):
        import math

        result = self.models[code].recognize(samples, sample_rate=16_000)
        starts = list(result.timestamps or [])
        # Model chỉ cho mốc bắt đầu; coi mỗi token dài tối đa 0,3 giây để còn thấy chỗ ngắt.
        ends = [min(n, s + 0.3) for s, n in zip(starts, starts[1:] + [len(samples) / 16_000])]
        return split_sentences([
            Token(text, start, end, math.exp(logprob))
            for text, start, end, logprob in zip(result.tokens or [], starts, ends, result.logprobs or [])
        ])

    def close(self):
        self.models.clear()


def load_speech():
    return MLXSpeech() if IS_APPLE else ONNXSpeech()
