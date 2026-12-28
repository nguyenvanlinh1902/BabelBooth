"""Phần không giao diện của Hearover cho Windows: thu tiếng máy, gọi lõi AI, phát giọng dịch và hạ tiếng gốc."""
import base64
import collections
import json
import os
import queue
import struct
import subprocess
import sys
import threading
import time
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
CORE = HERE.parent / "core" / "ai_helper.py"
sys.path.insert(0, str(CORE.parent))

import languages  # noqa: E402

DATA = Path(os.environ.get("LOCALAPPDATA", Path.home() / ".hearover")) / "Hearover"
OLD_DATA = DATA.with_name("BabelBooth")  # tên app tới bản 0.10
if OLD_DATA.exists() and not DATA.exists():
    try:
        OLD_DATA.rename(DATA)
    except OSError:
        pass  # bản cũ còn đang chạy: bắt đầu lại từ đầu, lần sau không tự chuyển nữa
INTERFACE = ""  # "en", "vi" hoặc rỗng là theo máy


def system_language():
    """Mã tiếng của Windows, hoặc "en" nếu app chưa có tiếng đó."""
    code = "en"
    if sys.platform == "win32":
        import ctypes
        import locale

        code = locale.windows_locale.get(ctypes.windll.kernel32.GetUserDefaultUILanguage(), "en")[:2]
    return code if code in languages.LANGUAGES else "en"


def tr(english, vietnamese):
    """Chữ trên giao diện, theo ngôn ngữ người dùng chọn hoặc ngôn ngữ của máy."""
    return vietnamese if (INTERFACE or system_language()) == "vi" else english


def language_name(code):
    name = languages.LANGUAGES.get(code, {}).get("name", {"en": code, "vi": code})
    return tr(name["en"], name["vi"])


def short_name(code):
    """"Nga" thay cho "Tiếng Nga", để ghép thành "Nga ⇄ Việt"."""
    return language_name(code).replace("Tiếng ", "")


DEFAULT_VOICES = {"vi": "Trúc Ly", "en": "Easton", "other": "M3", "zh": "Melo", "th": "MakHam"}
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
MAX_WAITING = 3  # tụt lại quá xa thì bỏ câu cũ, như phiên dịch cabin thật


def levels(pcm):
    """Độ to từ 0 tới 1 của mỗi 0,1 giây PCM int16 mono 16 kHz, để vẽ sóng."""
    samples = np.frombuffer(pcm[: len(pcm) // 2 * 2], "<i2").astype(np.float64)
    power = [np.mean(samples[i:i + 1_600] ** 2) for i in range(0, len(samples), 1_600)]
    # -40 dB trở xuống coi như im lặng.
    return [float(np.clip(1 + np.log10(max(p, 1) / 1.07e9) / 4, 0, 1)) for p in power]


class Helper:
    """Tiến trình AI. Giao thức mô tả ở đầu core/ai_helper.py."""

    def __init__(self, on_event):
        self.on_event = on_event
        self.pending = {}
        self.next_id = 0
        self.lock = threading.Lock()
        environment = {**os.environ, "HF_HOME": str(DATA / "models"), "HF_HUB_OFFLINE": "1", "PYTHONUTF8": "1"}
        self.process = subprocess.Popen(
            [sys.executable.replace("pythonw.exe", "python.exe"), "-I", "-B", "-X", "utf8", str(CORE)],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=open(DATA / "helper.log", "w"),
            env=environment, creationflags=NO_WINDOW,
        )
        threading.Thread(target=self.read, daemon=True).start()

    def send(self, handler=None, **request):
        with self.lock:
            self.next_id += 1
            request["id"] = self.next_id
            if handler:
                self.pending[self.next_id] = handler
            try:
                self.process.stdin.write(json.dumps(request).encode() + b"\n")
                self.process.stdin.flush()
            except OSError:
                self.pending.pop(self.next_id, None)

    def read(self):
        stream = self.process.stdout
        while len(header := stream.read(8)) == 8:
            request_id, size = struct.unpack("<ii", header)
            body = stream.read(size)
            if request_id == -1:
                self.on_event("ready", json.loads(body))
            elif request_id == -2:
                self.on_event("listen", json.loads(body))
            elif request_id == -3:
                self.on_event("packages", json.loads(body))
            elif handler := self.pending.get(request_id):
                if not body:
                    self.pending.pop(request_id, None)
                handler(body)
        self.on_event("closed", None)

    def close(self):
        try:
            self.process.stdin.close()
            self.process.wait(3)
        except (OSError, subprocess.TimeoutExpired):
            self.process.kill()


class Ducker:
    """Hạ âm lượng các app khác. Windows nhớ âm lượng từng app nên phải ghi lại để luôn trả về như cũ."""

    def __init__(self):
        self.file = DATA / "volumes.json"
        self.saved = {}
        self.lock = threading.Lock()
        try:
            # Lần trước app tắt đột ngột khi đang hạ tiếng.
            self.saved = json.loads(self.file.read_text())
            self.restore()
        except (OSError, ValueError):
            pass

    @staticmethod
    def sessions():
        import comtypes
        from pycaw.pycaw import AudioUtilities

        comtypes.CoInitialize()
        try:
            return [s for s in AudioUtilities.GetAllSessions() if s.Process and s.ProcessId != os.getpid()]
        except comtypes.COMError:  # máy không có loa, hoặc vừa rút tai nghe
            return []

    def duck(self, level):
        if sys.platform != "win32":
            return
        with self.lock:
            for session in self.sessions():
                if session.InstanceIdentifier not in self.saved:
                    volume = session.SimpleAudioVolume.GetMasterVolume()
                    self.saved[session.InstanceIdentifier] = volume
                    self.file.write_text(json.dumps(self.saved))
                    session.SimpleAudioVolume.SetMasterVolume(volume * level, None)

    def restore(self):
        if sys.platform != "win32":
            return
        with self.lock:
            for session in self.sessions():
                if (volume := self.saved.pop(session.InstanceIdentifier, None)) is not None:
                    session.SimpleAudioVolume.SetMasterVolume(volume, None)
            # App đang ở thiết bị khác thì vẫn nhớ, lần sau trả tiếp.
            if self.saved:
                self.file.write_text(json.dumps(self.saved))
            else:
                self.file.unlink(missing_ok=True)


class SystemAudio:
    """Đọc tiếng của máy từ loopback.exe. Máy im lặng thì tự thêm khoảng lặng để lõi chốt được câu."""

    def __init__(self, on_samples, on_error):
        self.on_samples, self.on_error = on_samples, on_error
        self.process = None

    def start(self):
        if self.process:  # đổi cặp tiếng khi đang nghe
            return
        self.process = process = subprocess.Popen(
            [str(HERE / "loopback.exe"), str(os.getpid())],
            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, creationflags=NO_WINDOW,
        )
        chunks = queue.Queue()

        def read():
            while data := process.stdout.read(6_400):
                chunks.put(data)
            chunks.put(None)

        def forward():
            while self.process is process:
                try:
                    data = chunks.get(timeout=0.3)
                except queue.Empty:
                    data = bytes(9_600)
                if data is None:
                    if self.process is process:
                        self.on_error(process.stderr.read().decode(errors="replace").replace("ready", "").strip())
                    return
                self.on_samples(data)

        threading.Thread(target=read, daemon=True).start()
        threading.Thread(target=forward, daemon=True).start()

    def stop(self):
        process, self.process = self.process, None
        if process:
            process.kill()


class Speaker:
    """Phát lần lượt các câu; giọng của câu sau được tạo sẵn trong lúc câu trước đang đọc."""

    def __init__(self, on_start, on_idle, output=None):
        self.on_start, self.on_idle = on_start, on_idle
        self.output = output  # hàm nhận mẫu 48 kHz; None thì phát ra loa
        self.waiting = collections.deque()
        self.changed = threading.Condition()
        self.generation = 0
        threading.Thread(target=self.run, daemon=True).start()

    def add(self, entry_id):
        """Trả về hàm nhận từng đoạn âm thanh của câu này; b"" là hết câu."""
        chunks = queue.Queue()
        with self.changed:
            self.waiting.append((entry_id, chunks))
            while len(self.waiting) > MAX_WAITING:
                self.waiting.popleft()
            self.changed.notify()
        return chunks.put

    def stop(self):
        with self.changed:
            self.waiting.clear()
            self.generation += 1

    def run(self):
        stream = None
        while True:
            with self.changed:
                while not self.waiting:
                    self.changed.wait()
                entry_id, chunks = self.waiting.popleft()
                generation = self.generation
            started = False
            while True:
                try:
                    data = chunks.get(timeout=20)
                except queue.Empty:
                    break
                if not data or generation != self.generation:
                    break
                if not started:
                    started = True
                    self.on_start(entry_id)
                samples = np.frombuffer(data, dtype="<f4")
                if self.output:
                    self.output(samples)
                    continue
                import sounddevice

                try:
                    if stream is None:
                        stream = sounddevice.OutputStream(samplerate=48_000, channels=1, dtype="float32")
                        stream.start()
                    # Ghi từng mẩu nhỏ để bấm tắt là im ngay.
                    for start in range(0, len(samples), 4_800):
                        if generation != self.generation:
                            break
                        stream.write(samples[start:start + 4_800].reshape(-1, 1))
                except sounddevice.PortAudioError:
                    # Vừa đổi tai nghe/loa: mở lại với thiết bị mới ở câu sau.
                    stream = None
                    sounddevice._terminate()
                    sounddevice._initialize()
                    break
            with self.changed:
                idle = not self.waiting
            if idle:
                self.on_idle()


class Engine:
    """notify(kind, value): status, entry, translation, partial, level, speaking, running, voices, pair, setup, languages,
    install, sessions, transcript, exported, deleted, error."""

    def __init__(self, notify, settings, output=None):
        self.notify, self.settings = notify, settings
        self.running = self.ready = self.closing = False
        # Tiếng của người dùng, và tiếng đang dịch qua lại với nó.
        self.home, self.foreign = settings.get("home", "en"), settings.get("foreign", "en")
        self.setup = None  # cặp đang chọn mà còn thiếu gói: {"pair": (home, foreign), "size": số byte phải tải}
        self.has_pair = False
        self.starts_when_ready = False  # người dùng đã bật dịch trong lúc còn thiếu gói
        self.entry = 0
        self.duck_level = settings.get("original", 0.2)
        self.ducker = Ducker()
        self.audio = SystemAudio(self.feed, self.audio_failed)
        self.speaker = Speaker(self.speaking, self.idle, output)
        self.helper = Helper(self.event)

    def feed(self, data):
        if self.running:
            self.helper.send(op="audio", pcm=base64.b64encode(data).decode())
            self.notify("level", levels(data))

    def start(self):
        if self.running:
            return
        if self.setup and not self.has_pair:
            self.starts_when_ready = True
            return
        self.running = True
        self.notify("running", True)
        self.notify("status", tr("Getting ready, a few seconds…", "Đang chuẩn bị, đợi vài giây…"))
        if self.has_pair:
            self.listen()

    def wanted(self):
        """Các tiếng cần dịch, theo chiều dịch đã chọn."""
        # "vi" là tên chiều dịch của bản cũ, nghĩa là tiếng của người dùng → tiếng kia.
        return {"foreign": [self.foreign], "vi": [self.home]}.get(self.settings.get("direction"), [self.foreign, self.home])

    def send_wanted(self):
        self.helper.send(op="languages", codes=self.wanted())

    def usual_pair(self, installed):
        """Cặp đã lưu. Mới cài thì tiếng của người dùng là tiếng của máy."""
        # Tới bản 0.10 tiếng Việt luôn là một đầu của cặp nên không được lưu lại.
        upgraded = "foreign" in self.settings or "vi" in installed
        home = self.settings.get("home") or ("vi" if upgraded else system_language())
        other = "es" if home == "en" else "en"
        foreign = self.settings.get("foreign", other)
        return home, other if foreign == home else foreign

    def choose(self, home=None, foreign=None):
        """Đổi một hoặc cả hai tiếng. Chọn trùng nhau thì hai tiếng đổi chỗ. Thiếu gói thì `setup` hiện ra để tải."""
        old = self.setup["pair"] if self.setup else (self.home, self.foreign)
        pair = home or old[0], foreign or old[1]
        if pair[0] == pair[1]:
            pair = old[1], old[0]
        if pair != old:
            self.helper.send(op="pair", codes=pair)

    def cancel_setup(self):
        """Bỏ cặp chưa tải, quay về cặp đang dùng được."""
        self.package("cancel", "+".join(self.setup["pair"]))
        if self.has_pair:
            self.helper.send(op="pair", codes=(self.home, self.foreign))

    def package(self, op, code):
        """op: install, cancel hoặc remove. `code` là một tiếng, hoặc cả cặp "vi+en" thì kèm luôn những gói cặp nào cũng cần."""
        self.helper.send(op=op, code=code)

    def packages_changed(self, value):
        if "languages" in value:
            self.notify("languages", value["languages"])
        elif "install" in value:
            self.notify("install", value)
            # Tải đủ cặp đang đợi thì dùng luôn.
            if "done" in value and self.setup and value["install"] == "+".join(self.setup["pair"]):
                self.helper.send(op="pair", codes=self.setup["pair"])
        elif value["size"]:
            self.setup = {"pair": tuple(value["pair"]), "size": value["size"]}
            if self.running and not self.has_pair:
                self.running, self.starts_when_ready = False, True
                self.notify("running", False)
            self.notify("setup", self.setup)
        else:
            was_listening = self.running and self.has_pair
            self.setup, self.has_pair = None, True
            self.home, self.foreign = self.settings["home"], self.settings["foreign"] = value["pair"]
            self.notify("pair", (self.home, self.foreign))
            if self.running and not was_listening:
                self.listen()
            elif not self.running and self.starts_when_ready:
                self.start()
            else:
                self.send_wanted()
            self.starts_when_ready = False

    def listen(self):
        self.send_wanted()
        self.helper.send(op="listen", on=True)

    def stop(self):
        if not self.running:
            return
        self.running = False
        self.audio.stop()
        self.helper.send(op="listen", on=False)
        self.speaker.stop()
        self.ducker.restore()
        self.notify("speaking", None)
        self.notify("running", False)

    def close(self):
        self.closing = True
        self.stop()
        self.ducker.restore()
        self.helper.close()

    def audio_failed(self, message):
        self.stop()
        self.notify("error", tr("Could not capture system audio. Windows 10 version 2004 or later is required.", "Không lấy được âm thanh của máy. Cần Windows 10 bản 2004 trở lên.") + f" {message}")

    def event(self, kind, value):
        if kind == "ready":
            self.ready = True
            self.notify("languages", value["languages"])
            self.notify("voices", value["voices"])
            pair = self.usual_pair([item["code"] for item in value["languages"] if item["installed"]])
            self.helper.send(op="pair", codes=pair)
        elif kind == "closed" and not self.closing:
            self.running = False
            self.audio.stop()
            self.ducker.restore()
            self.notify("running", False)
            self.notify("error", tr("The AI engine stopped. Reopen the app, or see", "Bộ AI đã dừng. Mở lại app, hoặc xem") + f" {DATA / 'helper.log'}")
        elif kind == "packages":
            self.packages_changed(value)
        elif kind == "listen" and self.running:
            self.heard(value)

    def heard(self, value):
        if "listening" in value:
            self.open_audio()
            self.notify("status", tr("Ready. Play a video and it is translated automatically.", "Đã sẵn sàng. Mở video là app tự dịch."))
        elif "error" in value:
            self.stop()
            self.notify("error", tr("Listening failed:", "Bộ nghe gặp lỗi:") + f" {value['error']}")
        elif "language" in value:
            code = value["language"]
            if code in self.wanted():
                pair = f"{short_name(code)} → {short_name(self.other(code))}…"
                self.notify("status", tr("Translating ", "Đang dịch ") + pair)
            else:
                self.notify("status", tr(f"Hearing {language_name(code)}, left as is.", f"Nghe như tiếng {short_name(code)} nên để nguyên."))
        elif "text" in value:
            self.notify("partial", "")
            self.translate(value["text"], value["lang"], value["start"], value["end"])
        elif "partial" in value:
            self.notify("partial", value["partial"])

    def other(self, code):
        return self.foreign if code == self.home else self.home

    def open_audio(self):
        self.audio.start()

    def ask(self, kind, /, **request):
        """Hỏi lõi về các bản ghi; kết quả về qua notify(kind, chữ)."""
        self.helper.send(lambda body: body and self.notify(kind, body.decode()), **request)

    def translate(self, text, source, start, end):
        self.entry += 1
        entry, target = self.entry, self.other(source)
        self.notify("entry", (entry, source, text))

        def translated(body):
            if body and self.running:
                result = body.decode()
                self.notify("translation", (entry, result))
                self.say(result, target, entry)

        time_range = dict(start=start, end=end) if self.settings.get("save", True) else {}
        self.helper.send(translated, op="translate", text=text, source=source, target=target, **time_range)

    def say(self, text, lang, entry=None):
        group = languages.voice_group(lang)
        if not group or (entry and not self.settings.get("aloud", True)):
            return  # chỉ hiện chữ
        voice = self.settings.get(f"voice_{group}", DEFAULT_VOICES[group])
        self.helper.send(self.speaker.add(entry), op="speak", text=text, voice=voice, lang=lang)

    def preview(self, lang):
        """Đọc thử giọng vừa chọn."""
        sample = "Hello! Nice to meet you. How are you today?"
        if lang == "en":
            return self.say(sample, lang)
        self.helper.send(lambda body: body and self.say(body.decode(), lang), op="translate", text=sample, source="en", target=lang)

    def speaking(self, entry):
        if self.running:
            self.ducker.duck(self.duck_level)
        self.notify("speaking", entry)

    def idle(self):
        self.ducker.restore()
        self.notify("speaking", None)
