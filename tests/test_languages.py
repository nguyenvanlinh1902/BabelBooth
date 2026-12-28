"""python tests/test_languages.py   (cần jsonschema)"""
import io
import json
import os
import sys
import tarfile
import tempfile
import time
from hashlib import sha256
from pathlib import Path

import jsonschema

CORE = Path(__file__).resolve().parent.parent / "core"
sys.path.insert(0, str(CORE))
import languages

jsonschema.validate(languages.CATALOG, json.loads((CORE / "languages.schema.json").read_text(encoding="utf-8")))
used = {name for code in languages.LANGUAGES for name in languages.components(code)} | set(languages.BUILT_IN) | {"parakeet-mlx"}  # chỉ máy Mac tải
assert used == set(languages.COMPONENTS), f"Gói thiếu hoặc thừa: {used ^ set(languages.COMPONENTS)}"

# Cài và gỡ với gói giả, "mạng" là một hàm trả về file nén nhỏ.
buffer = io.BytesIO()
with tarfile.open(fileobj=buffer, mode="w:xz") as archive:
    member = tarfile.TarInfo("to-en/model")
    member.size = 5
    archive.addfile(member, io.BytesIO(b"model"))
PACK = buffer.getvalue()
for name, component in languages.COMPONENTS.items():
    component["files"] = [{"url": f"https://x/{name}.tar.xz", "size": len(PACK), "sha256": sha256(PACK).hexdigest()}]
import urllib.request

slow = 0
fail = False


class Response(io.BytesIO):
    def read(self, _):
        time.sleep(slow)
        return super().read(40)


def urlopen(*_, **__):
    if fail:
        raise OSError("offline")
    return Response(PACK)


urllib.request.urlopen = urlopen
events = []


def wait(check):
    deadline = time.time() + 10
    while not any(check(event) for event in events):
        assert time.time() < deadline, events[-3:]
        time.sleep(0.01)


with tempfile.TemporaryDirectory() as home:
    os.environ["HF_HOME"] = home
    store = languages.Store(lambda **event: events.append(event))
    folders = lambda: {path.name for path in languages.root().iterdir()}
    assert languages.installed() == ["en"] and not store.use("ru")
    for code in ("ru", "fr", "ja", "th"):
        store.install(code)
    wait(lambda e: e.get("install") == "th" and e.get("done"))
    assert languages.installed() == ["en", "ja", "th", "ru", "fr"]
    assert store.use("ru")
    store.remove("ru")
    store.remove("en")
    assert {"en", "ru"} <= set(languages.installed()), "Gỡ mất tiếng đang dùng hoặc tiếng Anh"
    store.remove("fr")
    assert folders() == {"ru", "ja", "th", "thai", "sensevoice", "supertonic"}, "Phải giữ gói dùng chung"
    store.remove("ja")
    assert folders() == {"ru", "th", "thai", "supertonic"}, "Phải xoá gói không còn ai dùng"

    events.clear()
    slow = 0.05
    store.install("de")
    wait(lambda e: e.get("install") == "de" and "progress" in e)
    store.cancel("de")
    wait(lambda e: e.get("cancelled"))
    slow, fail = 0, True
    store.install("de")
    wait(lambda e: e.get("error") == "offline")
    assert folders() == {"ru", "th", "thai", "supertonic"}, "Còn sót file tải dở"
    events.clear()
    fail = False
    languages.COMPONENTS["de"]["files"][0]["sha256"] = "0" * 64
    store.install("de")
    wait(lambda e: "sha256" in e.get("error", ""))
    assert "de" not in languages.installed()
print("OK")
