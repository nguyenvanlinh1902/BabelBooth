"""Tiến trình phụ của BabelBooth, dùng chung cho macOS và Windows: nghe, dịch và đọc giữa tiếng Việt và một
tiếng nước ngoài, đều offline. Mặc định là tiếng Anh; các tiếng khác (languages.py) được cài thêm trong app.

stdin : mỗi dòng một JSON
        {"id": int, "op": "speak", "text": str, "voice": str, "lang": mã}
        {"id": int, "op": "translate", "text": str, "source": mã, "target": mã}   một trong hai là "vi".
            Thêm "start", "end" (lấy từ phần nghe) thì câu được lưu vào bản ghi của buổi, xem transcripts.py.
        {"id": int, "op": "sessions", "query": str}            các buổi đã lưu
        {"id": int, "op": "export", "name": str, "kind": str}  nội dung một buổi
        {"id": int, "op": "delete", "names": [str]}
        {"op": "foreign", "code": mã}   đổi sang một tiếng nước ngoài đã cài
        {"op": "install" | "cancel" | "remove", "code": mã}   cài, huỷ cài hoặc gỡ gói của một tiếng
        {"op": "listen", "on": bool}
        {"op": "languages", "codes": ["en", "vi"]}   chỉ dịch các tiếng này
        {"op": "audio", "pcm": base64 của mẫu int16 mono 16 kHz}
stdout: các khung [int32 id][int32 số byte][dữ liệu], little-endian. Số byte = 0: hết yêu cầu.
        id = -1: JSON báo sẵn sàng kèm danh sách giọng và danh sách tiếng nước ngoài.
        id = -2: JSON từ phần nghe: {"listening": true}, {"text": câu, "lang": mã, "start": giây, "end": giây},
                 {"partial": chữ đang nói dở, "lang": mã}, {"language": mã} hoặc {"error": str}.
        id = -3: JSON về gói ngôn ngữ: {"foreign": mã, "ready": bool}: đã đổi tiếng, hoặc tiếng đó chưa cài;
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
import re
import struct
import sys
import threading
import unicodedata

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

TRANSLATOR = ("luigi000/envit5-translation-ct2-int8", "f68ae0e2639dacde555fe91a36b74d662848d681")
IDLE_UNLOAD = 120  # không đọc tiếng nước ngoài chừng này giây thì trả RAM của giọng đó
TOKENIZER = "VietAI/envit5-translation"
ENGLISH_VOICE = ("gradium/phonon-31m-en", "a924866d9e6e2ad91fc3c797d3ef28587f021026")
ENGLISH_SPEAKER_FILES = ("gradium/phonon-voices", "6eb682034a8b7ddf8b0cc14664975b93f1bcb403")
# Tên giọng: (file trong ENGLISH_SPEAKER_FILES, nhãn trong menu)
ENGLISH_SPEAKERS = {
    "Easton": ("LMDIYE0Oa377Qh6Z", "Easton — Male · US"), "Micah": ("40QrMVgAxFiUnP9f", "Micah — Male · US"),
    "Harper": ("4SZHfMpw-p46Ywgs", "Harper — Female · US"), "Zoey": ("NbpkqMVS3CJeq2j8", "Zoey — Female · US"),
    "Marlowe": ("Bla6SbVMczYnOhfK", "Marlowe — Female · US"), "Maeve": ("6PWnV0Nq4wu7RVBT", "Maeve — Female · UK"),
    "Spencer": ("JOW0vchyswkQUMDS", "Spencer — Male · UK"), "Edwin": ("zUCxzrOrugTSis03", "Edwin — Male · UK"),
}
DEFAULT_ENGLISH_SPEAKER = "Easton"
# Giọng Supertonic đọc mọi tiếng nước ngoài trừ tiếng Anh: (số thứ tự trong model, nhãn). M3 và F4 nói nhanh nhất nên ít bị tụt lại sau video.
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


def load_translator():
    import ctranslate2
    from huggingface_hub import hf_hub_download, snapshot_download
    from tokenizers import Tokenizer

    repo, revision = TRANSLATOR
    model = ctranslate2.Translator(
        snapshot_download(repo, revision=revision), device="cpu", compute_type="int8", intra_threads=4
    )
    tokenizer = Tokenizer.from_file(hf_hub_download(TOKENIZER, "tokenizer.json"))

    def translate(text, source):
        # Luôn dịch từng câu: đưa nhiều câu một lượt thì model hay bỏ sót câu sau.
        parts = [part.strip() for part in re.split(r"(?<=[.!?…])\s+|\n+", text) if part.strip()]
        lines = translate_parts(parts, source)
        for i, part in enumerate(parts):
            # Thỉnh thoảng model chép nguyên câu gốc; bỏ dấu chấm cuối thì nó dịch.
            if " " in part and lines[i] == part and part.endswith("."):
                lines[i] = translate_parts([part[:-1]], source)[0]
        return " ".join(keep_ending(part, line) for part, line in zip(parts, lines))

    def translate_parts(parts, source):
        batch = [tokenizer.encode(f"{source}: {part}").tokens for part in parts]
        results = model.translate_batch(batch, beam_size=2, max_decoding_length=256, repetition_penalty=1.1)
        # Ghép thẳng từ token: đổi qua id của tokenizer sẽ làm hỏng vài chữ có dấu.
        decoded = (
            unicodedata.normalize("NFC", "".join(r.hypotheses[0]).replace("▁", " ").replace("<unk>", ""))
            for r in results
        )
        # Model luôn mở đầu bằng "en:" hoặc "vi:", đôi khi ghi sai mã.
        return [re.sub(r"^\s*(en|vi)\s*:\s*(-\s+)?", "", line).strip() for line in decoded]

    return translate


def keep_ending(source, translated):
    """Giữ dấu cuối của câu gốc, vì giọng đọc lên xuống theo dấu câu.

    Model hay đổi dấu phẩy giữa câu thành dấu chấm, làm giọng hạ xuống như đã hết ý.
    """
    if translated and source[-1] in ",?!":
        return translated.rstrip(" .,;:?!…") + source[-1]
    return translated


def load_english_voice():
    import ptts
    from huggingface_hub import snapshot_download

    repo, revision = ENGLISH_VOICE
    # Đưa đường dẫn trên máy cho ptts để nó không tự tìm model trên mạng.
    model = snapshot_download(repo, revision=revision, allow_patterns=["*.json", "tokenizer.model", "model.q8.gguf", "default-voice.safetensors"])
    repo, revision = ENGLISH_SPEAKER_FILES
    files = {name: f"voices/{file}.safetensors" for name, (file, _) in ENGLISH_SPEAKERS.items()}
    folder = snapshot_download(repo, revision=revision, allow_patterns=list(files.values()))
    tts = ptts.TTS(model, lang="en", quant="q8")
    for name, file in files.items():
        tts.add_voice(name, f"{folder}/{file}")
    return tts


def load_foreign_voice():
    import sherpa_onnx

    path = languages.root() / "supertonic"
    supertonic = sherpa_onnx.OfflineTtsSupertonicModelConfig(
        duration_predictor=f"{path}/duration_predictor.int8.onnx", text_encoder=f"{path}/text_encoder.int8.onnx",
        vector_estimator=f"{path}/vector_estimator.int8.onnx", vocoder=f"{path}/vocoder.int8.onnx",
        tts_json=f"{path}/tts.json", unicode_indexer=f"{path}/unicode_indexer.bin", voice_style=f"{path}/voice.bin",
    )
    model = sherpa_onnx.OfflineTtsModelConfig(supertonic=supertonic, num_threads=4)
    return sherpa_onnx.OfflineTts(sherpa_onnx.OfflineTtsConfig(model=model))


def load_vietnamese_voice():
    import onnxruntime
    from speech import IS_APPLE
    from vieneu import Vieneu

    default_options = onnxruntime.SessionOptions

    def lean_options():
        """Đọc thẳng trọng số từ file, không chép thêm bản riêng vào RAM. Chậm hơn chút."""
        options = default_options()
        options.enable_cpu_mem_arena = False
        options.add_session_config_entry("session.disable_prepacking", "1")
        return options

    # Vieneu không cho truyền SessionOptions nên phải thay tạm lúc nạp.
    onnxruntime.SessionOptions = lean_options
    try:
        # Tác giả báo bản int8 có thể méo tiếng trên CPU Intel/AMD đời cũ, nên chỉ dùng cho chip Apple.
        return Vieneu(precision="int8") if IS_APPLE else Vieneu()
    finally:
        onnxruntime.SessionOptions = default_options


class VietnameseSpeaker:
    def __init__(self):
        self.tts = load_vietnamese_voice()

    def speak(self, request):
        return self.tts.infer_stream(request["text"], voice=request["voice"])

    def unload(self):
        """Luôn giữ sẵn vì đây là chiều dịch chính."""


class EnglishSpeaker:
    """Chỉ nạp khi có câu tiếng Việt đầu tiên cần đọc sang tiếng Anh."""

    tts = None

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


class ForeignSpeaker:
    """Mọi tiếng nước ngoài trừ tiếng Anh."""

    tts = None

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
        samples = np.asarray(audio.samples, dtype=np.float32)
        # Model chèn tới hơn 1 giây im lặng quanh mỗi câu, để nguyên thì bản dịch tụt lại dần.
        loud = np.flatnonzero(np.abs(samples) > 0.01)
        if loud.size:
            margin = audio.sample_rate // 20
            samples = samples[max(0, loud[0] - margin):loud[-1] + 2 * margin]
        yield soxr.resample(samples, audio.sample_rate, 48_000)

    def unload(self):
        self.tts = None
        gc.collect()


def speak_loop(speaker, requests):
    import numpy as np

    while True:
        try:
            request = requests.get(timeout=IDLE_UNLOAD)
        except queue.Empty:
            speaker.unload()
            continue
        try:
            for chunk in speaker.speak(request):
                samples = np.asarray(chunk, dtype="<f4").reshape(-1)
                if samples.size:
                    send(request["id"], samples.tobytes())
        except Exception as error:
            log(error)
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
    english_vietnamese = load_translator()
    english_vietnamese("Hello.", "en")
    bridge = languages.EnglishBridge()

    def translate(text, source, target):
        if source not in {"en", "vi"}:
            text, source = bridge.to_english(text, source), "en"
        text = english_vietnamese(text, source)
        return text if target in {"en", "vi"} else bridge.from_english(text, target)

    vietnamese = VietnameseSpeaker()
    voices = [{"label": label.replace("⭐", "").strip(), "id": name, "lang": "vi"} for label, name in vietnamese.tts.list_preset_voices()]
    voices += [{"label": label, "id": name, "lang": "en"} for name, (_, label) in ENGLISH_SPEAKERS.items()]
    voices += [{"label": label, "id": name, "lang": "other"} for name, (_, label) in FOREIGN_SPEAKERS.items()]
    store = languages.Store(lambda **event: send(-3, json.dumps(event).encode()))
    # Lần đọc đầu chậm hơn, làm nóng trước khi báo sẵn sàng.
    vietnamese.tts.infer("Xin chào.", voice=voices[0]["id"])
    send(-1, json.dumps({"voices": voices, "languages": store.state()}).encode())

    # Đọc ở luồng riêng để câu mới vẫn được dịch trong lúc đang tạo giọng.
    speakers = {"vi": vietnamese, "en": EnglishSpeaker(), "other": ForeignSpeaker()}
    speak_requests = {code: queue.Queue() for code in speakers}
    for code, speaker in speakers.items():
        threading.Thread(target=speak_loop, args=(speaker, speak_requests[code]), daemon=True).start()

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
            speak_requests[languages.voice_group(request["lang"])].put(request)
            continue
        if request["op"] == "foreign":
            ready = store.use(request["code"])
            if ready:
                listen_requests.put((request["code"],))
            store.notify(foreign=request["code"], ready=ready)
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
                reply = json.dumps(transcripts.sessions(request["query"]))
            elif request["op"] == "export":
                reply = transcripts.export(request["name"], request["kind"])
            elif request["op"] == "delete":
                transcripts.delete(request["names"])
                reply = "ok"
            else:
                reply = translate(request["text"], request["source"], request["target"])
            if reply:
                send(request["id"], reply.encode())
            if request["op"] == "translate" and reply and "start" in request:
                recorder.add(request["start"], request["end"], request["source"], request["text"], request["target"], reply)
        except Exception as error:
            log(error)
        send(request["id"])


if __name__ == "__main__":
    if sys.argv[1:] == ["--download"]:
        import cabin
        import noise

        speech, _, _ = cabin.load_models()
        for code in ("en", "vi"):
            speech.load(code)
            speech.unload(code)
        if not (languages.root() / noise.COMPONENT).exists():
            languages.fetch([noise.COMPONENT])
        load_translator()
        load_english_voice()
        load_vietnamese_voice().infer("Xin chào.")
    else:
        main()
