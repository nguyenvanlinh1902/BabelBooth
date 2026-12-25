"""Tiến trình phụ của BabelBooth, dùng chung cho macOS và Windows: nghe tiếng Anh và tiếng Việt (Parakeet), dịch Anh ↔ Việt (envit5) và đọc
tiếng Việt (VieNeu-TTS), tiếng Anh (Phonon), đều offline.

stdin : mỗi dòng một JSON
        {"id": int, "op": "speak", "text": str, "voice": str, "lang": "en" | "vi"}
        {"id": int, "op": "translate", "text": str, "source": "en" | "vi"}
        {"op": "listen", "on": bool}
        {"op": "languages", "codes": ["en", "vi"]}   chỉ dịch các tiếng này
        {"op": "audio", "pcm": base64 của mẫu int16 mono 16 kHz}
stdout: các khung [int32 id][int32 số byte][dữ liệu], little-endian. Số byte = 0: hết yêu cầu.
        id = -1: JSON báo sẵn sàng kèm danh sách giọng.
        id = -2: JSON từ phần nghe: {"listening": true}, {"text": câu, "lang": mã}, {"language": mã} hoặc {"error": str}.
        speak: mẫu float32 mono 48 kHz. translate: bản dịch UTF-8 (không có khung dữ liệu nếu lỗi).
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

TRANSLATOR = ("luigi000/envit5-translation-ct2-int8", "f68ae0e2639dacde555fe91a36b74d662848d681")
IDLE_UNLOAD = 120  # không đọc tiếng Anh chừng này giây thì trả RAM của giọng Anh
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
        batch = [tokenizer.encode(f"{source}: {part}").tokens for part in parts]
        results = model.translate_batch(batch, beam_size=2, max_decoding_length=256, repetition_penalty=1.1)
        # Ghép thẳng từ token: đổi qua id của tokenizer sẽ làm hỏng vài chữ có dấu.
        decoded = (
            unicodedata.normalize("NFC", "".join(r.hypotheses[0]).replace("▁", " ").replace("<unk>", ""))
            for r in results
        )
        # Model luôn mở đầu bằng "en:" hoặc "vi:", đôi khi ghi sai mã.
        lines = (re.sub(r"^\s*(en|vi)\s*:\s*(-\s+)?", "", line).strip() for line in decoded)
        return " ".join(keep_ending(part, line) for part, line in zip(parts, lines))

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
            on_text=lambda text, code: event(text=text, lang=code),
            on_language=lambda code: event(language=code),
        )
    except Exception as error:
        log(error)
        event(error=str(error))


def main():
    translate = load_translator()
    translate("Hello.", "en")
    vietnamese = VietnameseSpeaker()
    voices = [{"label": label.replace("⭐", "").strip(), "id": name, "lang": "vi"} for label, name in vietnamese.tts.list_preset_voices()]
    voices += [{"label": label, "id": name, "lang": "en"} for name, (_, label) in ENGLISH_SPEAKERS.items()]
    # Lần đọc đầu chậm hơn, làm nóng trước khi báo sẵn sàng.
    vietnamese.tts.infer("Xin chào.", voice=voices[0]["id"])
    send(-1, json.dumps({"voices": voices}).encode())

    # Đọc ở luồng riêng để câu mới vẫn được dịch trong lúc đang tạo giọng.
    speakers = {"vi": vietnamese, "en": EnglishSpeaker()}
    speak_requests = {code: queue.Queue() for code in speakers}
    for code, speaker in speakers.items():
        threading.Thread(target=speak_loop, args=(speaker, speak_requests[code]), daemon=True).start()

    # Model nghe nặng nên chỉ nạp khi thực sự bật dịch cabin.
    listen_requests = queue.Queue()
    threading.Thread(target=listen_loop, args=(listen_requests,), daemon=True).start()

    import numpy as np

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
            speak_requests[request["lang"]].put(request)
            continue
        try:
            send(request["id"], translate(request["text"], request["source"]).encode())
        except Exception as error:
            log(error)
        send(request["id"])


if __name__ == "__main__":
    if sys.argv[1:] == ["--download"]:
        import cabin

        speech, _, _ = cabin.load_models()
        for code in speech.MODELS:
            speech.load(code)
            speech.unload(code)
        load_translator()
        load_english_voice()
        load_vietnamese_voice().infer("Xin chào.")
    else:
        main()
