"""python tests/test_transcripts.py"""
import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "core"))
import transcripts

with tempfile.TemporaryDirectory() as home:
    os.environ["HF_HOME"] = f"{home}/models"
    assert transcripts.sessions() == []
    recorder = transcripts.Recorder()
    recorder.add(1_700_000_000, 1_700_000_002.5, "en", "Clean water.", "vi", "Nước sạch đấy.")
    recorder.add(1_700_000_002.4, 1_700_000_003, "vi", "Đúng rồi.", "en", "That's right.")
    recorder.add(1_700_003_700, 1_700_003_701, "ru", "Привет", "vi", "Xin chào")
    assert [s["count"] for s in transcripts.sessions()] == [1, 2], "Nghỉ lâu phải sang buổi mới, buổi mới xếp trước"
    first = transcripts.sessions("nuoc sach")[0]
    assert (first["count"], first["preview"], first["langs"]) == (2, "Nước sạch đấy.", ["en", "vi"])
    assert transcripts.sessions("nuoc sach", home="en")[0]["preview"] == "Clean water."
    assert transcripts.sessions("dung roi") and transcripts.sessions("ПРИВЕТ") and not transcripts.sessions("không có")
    assert transcripts.export(first["name"], "srt") == (
        "1\n00:00:00,000 --> 00:00:02,400\nNước sạch đấy.\nClean water.\n\n"
        "2\n00:00:02,400 --> 00:00:03,900\nThat's right.\nĐúng rồi.\n"
    )
    assert "Clean water" not in transcripts.export(first["name"], "srt-translation")
    assert transcripts.export(first["name"], "txt").startswith("[00:00:00] Clean water.\nNước sạch đấy.\n")
    with open(transcripts.locate(first["name"]), "a", encoding="utf-8") as file:
        file.write('{"start": 17')
    assert len(transcripts.read(first["name"])) == 2, "Dòng ghi dở phải được bỏ qua"
    try:
        transcripts.read("../../secret")
        raise SystemExit("Phải chặn đường dẫn lạ")
    except ValueError:
        pass
    transcripts.delete([first["name"]])
    assert len(transcripts.sessions()) == 1
print("OK")
