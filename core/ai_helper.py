"""Tiến trình phụ của Hearover, dùng chung cho macOS và Windows: nghe, dịch và đọc giữa hai tiếng bất kỳ trong
languages.json, đều offline. Lần đầu chạy chưa có model nào; app tải đúng những gói cặp tiếng đó cần.

stdin : mỗi dòng một JSON
        {"id": int, "op": "speak", "text": str, "voice": str, "lang": mã}
        {"id": int, "op": "translate", "text": str, "source": mã, "target": mã}
            Thêm "start", "end" (lấy từ phần nghe) thì câu được lưu vào bản ghi của buổi, xem transcripts.py.
        {"id": int, "op": "sessions", "query": str, "home": mã}            các buổi đã lưu
        {"id": int, "op": "export", "name": str, "kind": str}  nội dung một buổi
        {"id": int, "op": "delete", "names": [str]}
        {"op": "pair", "codes": [tiếng của người dùng, tiếng kia]}   phải gửi trước khi nghe
        {"op": "install" | "cancel" | "remove", "code": mã}   cài, huỷ cài hoặc gỡ gói của một tiếng.
            Cài và huỷ nhận được cả cặp "vi+en", gồm luôn những gói mọi cặp đều cần.
        {"op": "listen", "on": bool}
        {"op": "languages", "codes": [mã]}   chỉ dịch các tiếng này của cặp
        {"op": "audio", "pcm": base64 của mẫu int16 mono 16 kHz}
stdout: các khung [int32 id][int32 số byte][dữ liệu], little-endian. Số byte = 0: hết yêu cầu.
        id = -1: JSON báo sẵn sàng kèm danh sách giọng và danh sách tiếng.
        id = -2: JSON từ phần nghe: {"listening": true}, {"text": câu, "lang": mã, "start": giây, "end": giây},
                 {"partial": chữ đang nói dở, "lang": mã}, {"language": mã} hoặc {"error": str}.
        id = -3: JSON về gói ngôn ngữ: {"pair": [mã, mã], "size": số byte còn phải tải}: 0 là đã đổi cặp;
                 {"install": mã, "progress": 0…1 | "done": true | "cancelled": true | "error": str};
                 {"languages": […]}: danh sách mới sau mỗi lần cài hoặc gỡ, như trong id = -1.
        speak: mẫu float32 mono 48 kHz. translate, export: chữ UTF-8. sessions: JSON. Lỗi thì không có khung dữ liệu.
Tự thoát khi app đóng stdin.
"""
import base64
import gc
import json
import os
import queue
import struct
import sys
import threading
import time
from pathlib import Path

# Thư viện có thể print ra stdout, nên giữ stdout thật cho giao thức và đẩy phần còn lại sang stderr.
out = os.fdopen(os.dup(1), "wb", buffering=0)
os.dup2(2, 1)


# ONNX Runtime và Hugging Face mặc định gửi thống kê sử dụng; phải tắt trước khi nạp chúng.
os.environ["ORT_DISABLE_TELEMETRY"] = "1"
os.environ["HF_HUB_DISABLE_TELEMETRY"] = "1"

lock = threading.Lock()
# Chạy với -I nên thư mục chứa script không tự có trong sys.path.
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import languages  # noqa: E402
import transcripts  # noqa: E402

IDLE_UNLOAD = 120  # không đọc một tiếng chừng này giây thì trả RAM của giọng đó
# Tên giọng: (file trong phonon/voices, nhãn trong menu)
ENGLISH_SPEAKERS = {
    "Easton": ("LMDIYE0Oa377Qh6Z", "Easton — Male · US"), "Micah": ("40QrMVgAxFiUnP9f", "Micah — Male · US"),
    "Harper": ("4SZHfMpw-p46Ywgs", "Harper — Female · US"), "Zoey": ("NbpkqMVS3CJeq2j8", "Zoey — Female · US"),
    "Marlowe": ("Bla6SbVMczYnOhfK", "Marlowe — Female · US"), "Maeve": ("6PWnV0Nq4wu7RVBT", "Maeve — Female · UK"),
    "Spencer": ("JOW0vchyswkQUMDS", "Spencer — Male · UK"), "Edwin": ("zUCxzrOrugTSis03", "Edwin — Male · UK"),
}
DEFAULT_ENGLISH_SPEAKER = "Easton"
# Giọng Supertonic đọc mọi tiếng không có giọng riêng: (số thứ tự trong model, nhãn). M3 và F4 nói nhanh nhất nên ít bị tụt lại sau video.
FOREIGN_SPEAKERS = {
    "M3": (7, "Male 3 — Fast"), "F4": (3, "Female 4 — Fast"),
    "F1": (0, "Female 1"), "F2": (1, "Female 2"), "F3": (2, "Female 3"), "F5": (4, "Female 5"),
    "M1": (5, "Male 1"), "M2": (6, "Male 2"), "M4": (8, "Male 4"), "M5": (9, "Male 5"),
}
DEFAULT_FOREIGN_SPEAKER = "M3"


def send(request_id, payload=b""):
    data = memoryview(struct.pack("<ii", request_id, len(payload)) + payload)
    with lock:
        while data:
            data = data[out.write(data):]


def log(error):
    print(f"helper: {error!r}", file=sys.stderr, flush=True)


def load_english_voice():
    import ptts

    folder = languages.folder("phonon")
    tts = ptts.TTS(str(folder), lang="en", quant="q8")
    for name, (file, _) in ENGLISH_SPEAKERS.items():
        tts.add_voice(name, str(folder / "voices" / f"{file}.safetensors"))
    return tts


def load_foreign_voice():
    import sherpa_onnx

    path = languages.folder("supertonic")
    supertonic = sherpa_onnx.OfflineTtsSupertonicModelConfig(
        duration_predictor=f"{path}/duration_predictor.int8.onnx", text_encoder=f"{path}/text_encoder.int8.onnx",
        vector_estimator=f"{path}/vector_estimator.int8.onnx", vocoder=f"{path}/vocoder.int8.onnx",
        tts_json=f"{path}/tts.json", unicode_indexer=f"{path}/unicode_indexer.bin", voice_style=f"{path}/voice.bin",
    )
    model = sherpa_onnx.OfflineTtsModelConfig(supertonic=supertonic, num_threads=4)
    return sherpa_onnx.OfflineTts(sherpa_onnx.OfflineTtsConfig(model=model))


def load_vietnamese_voice():
    import onnxruntime
    from vieneu import Vieneu
    from vieneu._v3_turbo_engine.onnx_runtime_lite import OnnxV3LiteEngine

    default_options = onnxruntime.SessionOptions

    class LeanOptions(default_options):
        """Đọc thẳng trọng số từ file, không chép thêm bản riêng vào RAM. Chậm hơn chút."""

        def __init__(self):
            super().__init__()
            self.enable_cpu_mem_arena = False
            self.add_session_config_entry("session.disable_prepacking", "1")

    folder, codec = map(languages.folder, languages.ENGINE_COMPONENTS["vieneu"])
    # Vieneu không cho truyền SessionOptions hay chỗ để bộ giải mã nên phải thay tạm lúc nạp.
    # Thay bằng một lớp, vì luồng nghe có thể đang nạp thư viện khác cần tới nó.
    onnxruntime.SessionOptions = LeanOptions
    OnnxV3LiteEngine._fetch = staticmethod(lambda *_: codec)
    try:
        return Vieneu(backend="onnx", backbone_repo=str(folder), onnx_dir=str(folder))
    finally:
        onnxruntime.SessionOptions = default_options


def vietnamese_voices():
    """Đọc từ file đi kèm thư viện, để có danh sách mà không phải nạp model."""
    from importlib.util import find_spec

    file = Path(find_spec("vieneu").submodule_search_locations[0]) / "assets" / "voices_v3_turbo.json"
    presets = json.loads(file.read_text(encoding="utf-8"))["presets"]
    return {name: " — ".join([name, " · ".join(voice["description"].split(" · ")[:2])]) for name, voice in presets.items()}


class VietnameseSpeaker:
    tts = None

    def warm_up(self):
        """Lần đọc đầu chậm hơn, nên làm nóng trước."""
        self.tts = load_vietnamese_voice()
        self.tts.infer("Xin chào.", voice=next(iter(vietnamese_voices())))

    def speak(self, request):
        self.tts = self.tts or load_vietnamese_voice()
        return self.tts.infer_stream(request["text"], voice=request["voice"])

    def unload(self):
        self.tts = None
        gc.collect()


class EnglishSpeaker:
    tts = None

    def warm_up(self):
        self.tts = load_english_voice()

    def speak(self, request):
        import numpy as np
        import soxr
        from numbers_en import spell_numbers

        self.tts = self.tts or load_english_voice()
        voice = request["voice"] if request["voice"] in ENGLISH_SPEAKERS else DEFAULT_ENGLISH_SPEAKER
        with self.tts.stream(spell_numbers(request["text"]), voice=voice) as audio:
            resampler = soxr.ResampleStream(audio.sample_rate, 48_000, 1, dtype="float32")
            quiet = []
            for chunk in audio:
                quiet.append(np.asarray(chunk, dtype=np.float32).reshape(-1))
                if np.abs(quiet[-1]).max(initial=0) > 0.01:
                    yield resampler.resample_chunk(np.concatenate(quiet))
                    quiet = []
            # Model để hơn nửa giây im lặng ở cuối mỗi câu, giữ nguyên thì bản dịch tụt lại dần.
            rest = np.concatenate([*quiet, np.zeros(0, dtype=np.float32)])[: audio.sample_rate // 10]
            yield resampler.resample_chunk(rest, last=True)

    def unload(self):
        self.tts = None
        gc.collect()


def trim(samples, rate):
    """Model chèn tới hơn 1 giây im lặng quanh mỗi câu, để nguyên thì bản dịch tụt lại dần."""
    import numpy as np

    loud = np.flatnonzero(np.abs(samples) > 0.01)
    return samples[max(0, loud[0] - rate // 20):loud[-1] + rate // 10] if loud.size else samples


class ForeignSpeaker:
    """Mọi tiếng không có giọng riêng."""

    tts = None

    def warm_up(self):
        self.tts = load_foreign_voice()

    def speak(self, request):
        import numpy as np
        import sherpa_onnx
        import soxr

        self.tts = self.tts or load_foreign_voice()
        config = sherpa_onnx.GenerationConfig()
        config.sid = FOREIGN_SPEAKERS.get(request["voice"], FOREIGN_SPEAKERS[DEFAULT_FOREIGN_SPEAKER])[0]
        config.num_steps = 8
        config.speed = 1.05  # từ 1.25 trở lên model bắt đầu bỏ sót chữ
        config.extra = {"lang": request["lang"]}
        audio = self.tts.generate(request["text"], config)
        samples = trim(np.asarray(audio.samples, dtype=np.float32), audio.sample_rate)
        yield soxr.resample(samples, audio.sample_rate, 48_000)

    def unload(self):
        self.tts = None
        gc.collect()


class ChineseSpeaker:
    """Đọc từng câu một để câu dài cũng có tiếng sớm."""

    tts = None

    def warm_up(self):
        import sherpa_onnx

        path = languages.folder("melo")
        vits = sherpa_onnx.OfflineTtsVitsModelConfig(model=f"{path}/model.onnx", lexicon=f"{path}/lexicon.txt", tokens=f"{path}/tokens.txt")
        self.tts = sherpa_onnx.OfflineTts(sherpa_onnx.OfflineTtsConfig(
            model=sherpa_onnx.OfflineTtsModelConfig(vits=vits, num_threads=4),
            rule_fsts=",".join(f"{path}/{name}.fst" for name in ("date", "phone", "number", "new_heteronym")),
        ))

    def speak(self, request):
        import re

        import numpy as np
        import soxr

        if self.tts is None:
            self.warm_up()
        text = re.sub(r"(\d{1,2})[:：](\d{2})(?!\d)", lambda m: f"{int(m[1])}点" + (f"{m[2]}分" if int(m[2]) else ""), request["text"])
        for part in re.split(r"(?<=[。！？!?；;])", text):
            if part.strip():
                audio = self.tts.generate(part, speed=1.05)
                samples = trim(np.asarray(audio.samples, dtype=np.float32), audio.sample_rate)
                yield soxr.resample(samples, audio.sample_rate, 48_000)

    def unload(self):
        self.tts = None
        gc.collect()


class ThaiSpeaker:
    tts = None

    def warm_up(self):
        import onnxruntime
        from thai import Reader

        path = languages.folder("makham")
        options = onnxruntime.SessionOptions()
        options.intra_op_num_threads = 2
        self.reader = Reader()
        self.symbols = json.loads((path / "config.json").read_text(encoding="utf-8"))["vocab"]
        self.tts = onnxruntime.InferenceSession(str(path / "paradee_thai.onnx"), options, providers=["CPUExecutionProvider"])

    def speak(self, request):
        import numpy as np
        import soxr

        if self.tts is None:
            self.warm_up()
        numbers = [0, *(self.symbols[c] for c in self.reader.read(request["text"]) if c in self.symbols), 0]
        samples = self.tts.run(None, {"input_ids": np.array([numbers], np.int64), "speed": np.array([1], np.float32)})[0]
        yield soxr.resample(trim(samples.reshape(-1).astype(np.float32), 24_000), 24_000, 48_000)

    def unload(self):
        self.tts = self.reader = None
        gc.collect()


class Voice:
    """Một giọng đọc chạy ở luồng riêng. Giọng của tiếng người dùng được giữ sẵn trong RAM, giọng khác để không lâu thì bỏ."""

    def __init__(self, speaker):
        self.speaker, self.keep, self.requests = speaker, False, queue.Queue()
        threading.Thread(target=self.run, daemon=True).start()

    def run(self):
        import numpy as np

        while True:
            try:
                request = self.requests.get(timeout=IDLE_UNLOAD)
            except queue.Empty:
                if not self.keep:
                    self.speaker.unload()
                continue
            try:
                if request is None:
                    if self.speaker.tts is None:
                        self.speaker.warm_up()
                    continue
                for chunk in self.speaker.speak(request):
                    samples = np.asarray(chunk, dtype="<f4").reshape(-1)
                    if samples.size:
                        send(request["id"], samples.tobytes())
            except Exception as error:
                log(error)
            if request:
                send(request["id"])


def listen_loop(requests):
    def event(**fields):
        send(-2, json.dumps(fields).encode())

    try:
        import cabin

        cabin.run(
            requests,
            on_ready=lambda: event(listening=True),
            on_text=lambda text, code, start, end: event(text=text, lang=code, start=start, end=end),
            on_language=lambda code: event(language=code),
            on_partial=lambda text, code: event(partial=text, lang=code),
        )
    except Exception as error:
        log(error)
        event(error=str(error))


def main():
    try:
        languages.adopt()
    except OSError as error:
        log(error)  # cùng lắm là phải tải lại
    bridge = languages.EnglishBridge()
    voices = [{"label": label, "id": name, "lang": "vi"} for name, label in vietnamese_voices().items()]
    voices += [{"label": label, "id": name, "lang": "en"} for name, (_, label) in ENGLISH_SPEAKERS.items()]
    voices += [{"label": label, "id": name, "lang": "other"} for name, (_, label) in FOREIGN_SPEAKERS.items()]
    voices += [{"label": "Melo — Female", "id": "Melo", "lang": "zh"}, {"label": "MakHam — Female", "id": "MakHam", "lang": "th"}]
    store = languages.Store(lambda **event: send(-3, json.dumps(event).encode()))
    # Đọc ở luồng riêng để câu mới vẫn được dịch trong lúc đang tạo giọng.
    speakers = {"vi": Voice(VietnameseSpeaker()), "en": Voice(EnglishSpeaker()), "other": Voice(ForeignSpeaker()),
                "zh": Voice(ChineseSpeaker()), "th": Voice(ThaiSpeaker())}
    send(-1, json.dumps({"voices": voices, "languages": store.state()}).encode())

    # Model nghe nặng nên chỉ nạp khi thực sự bật dịch cabin.
    listen_requests = queue.Queue()
    threading.Thread(target=listen_loop, args=(listen_requests,), daemon=True).start()

    import numpy as np

    recorder = transcripts.Recorder()
    while line := sys.stdin.readline():
        request = json.loads(line)
        if request["op"] == "audio":
            pcm = np.frombuffer(base64.b64decode(request["pcm"]), dtype="<i2")
            listen_requests.put(pcm.astype(np.float32) / 32768)
            continue
        if request["op"] == "languages":
            listen_requests.put(set(request["codes"]))
            continue
        if request["op"] == "listen":
            listen_requests.put("start" if request["on"] else "stop")
            continue
        if request["op"] == "speak":
            speakers[languages.voice_group(request["lang"])].requests.put(request)
            continue
        if request["op"] == "pair":
            size = store.use(request["codes"])
            if not size:
                listen_requests.put(tuple(request["codes"]))
                home = languages.voice_group(request["codes"][0])
                for group, voice in speakers.items():
                    voice.keep = group == home
                if home:
                    speakers[home].requests.put(None)
            store.notify(pair=request["codes"], size=size)
            store.notify(languages=store.state())
            continue
        if request["op"] in {"install", "cancel", "remove"}:
            try:
                getattr(store, request["op"])(request["code"])
            except OSError as error:  # Windows không cho xoá file đang mở
                log(error)
                store.notify(install=request["code"], error=str(error))
            continue
        try:
            if request["op"] == "sessions":
                reply = json.dumps(transcripts.sessions(request["query"], request["home"]))
            elif request["op"] == "export":
                reply = transcripts.export(request["name"], request["kind"])
            elif request["op"] == "delete":
                transcripts.delete(request["names"])
                reply = "ok"
            else:
                reply = bridge.translate(request["text"], request["source"], request["target"])
            if reply:
                send(request["id"], reply.encode())
            if request["op"] == "translate" and reply and "start" in request:
                recorder.add(request["start"], request["end"], request["source"], request["text"], request["target"], reply)
        except Exception as error:
            log(error)
        send(request["id"])


if __name__ == "__main__":
    if sys.argv[1:2] == ["--download"]:  # ai_helper.py --download vi+en
        languages.adopt()
        started = time.time()

        def show(done):
            print(f"\r{done:.0%} · {time.time() - started:.0f} s", end="", file=sys.stderr, flush=True)

        languages.fetch(languages.missing(sys.argv[2]), show)
        print(file=sys.stderr)
    else:
        main()
