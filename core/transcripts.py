"""Bản ghi các buổi dịch: mỗi buổi là một file .jsonl trên máy, mỗi dòng một câu.

Ghi ngay sau từng câu nên app tắt đột ngột cũng không mất. Mốc thời gian là giờ thực (giây từ 1970).
"""
import json
import os
import re
import time
import unicodedata
from pathlib import Path

NEW_SESSION = 20 * 60  # im lặng lâu hơn chừng này thì tính là buổi khác


def folder():
    return Path(os.environ["HF_HOME"]).parent / "transcripts"


def fold(text):
    """Bỏ dấu và chữ hoa để tìm "nuoc" cũng ra "nước"."""
    text = unicodedata.normalize("NFD", text.lower().replace("đ", "d"))
    return "".join(c for c in text if not unicodedata.combining(c))


class Recorder:
    def __init__(self):
        self.path, self.last = None, 0.0

    def add(self, start, end, lang, text, target, translation):
        if self.path is None or start - self.last > NEW_SESSION:
            folder().mkdir(parents=True, exist_ok=True)
            self.path = folder() / time.strftime("%Y-%m-%d_%H-%M-%S.jsonl", time.localtime(start))
        self.last = end
        line = dict(start=round(start, 2), end=round(end, 2), lang=lang, text=text, target=target, translation=translation)
        with open(self.path, "a", encoding="utf-8") as file:
            file.write(json.dumps(line, ensure_ascii=False) + "\n")


def locate(name):
    if not re.fullmatch(r"[\d_-]+", name):
        raise ValueError(f"bad transcript name: {name}")
    return folder() / f"{name}.jsonl"


def read(name):
    lines = []
    for line in locate(name).read_text(encoding="utf-8").splitlines():
        try:
            lines.append(json.loads(line))
        except ValueError:
            pass  # dòng cuối ghi dở lúc máy tắt đột ngột
    return lines


def sessions(query="", home="vi"):
    """Các buổi, mới nhất trước. Có `query` thì chỉ lấy buổi có câu khớp, kèm câu khớp đầu tiên viết bằng tiếng `home`."""
    query, found = fold(query.strip()), []
    for path in sorted(folder().glob("*.jsonl"), reverse=True):
        lines = read(path.stem)
        match = next((line for line in lines if query in fold(f"{line['text']}\n{line['translation']}")), None)
        if match:
            found.append(dict(
                name=path.stem, start=lines[0]["start"], end=lines[-1]["end"], count=len(lines),
                langs=list(dict.fromkeys(code for line in lines for code in (line["lang"], line["target"]))),
                preview=match["text"] if match["lang"] == home else match["translation"],
            ))
    return found


def delete(names):
    for name in names:
        locate(name).unlink(missing_ok=True)


def clock(seconds, separator):
    milliseconds = round(max(seconds, 0) * 1000)
    minutes, rest = divmod(milliseconds, 60_000)
    text = f"{minutes // 60:02}:{minutes % 60:02}:{rest // 1000:02}"
    return text + (f"{separator}{rest % 1000:03}" if separator else "")


def export(name, kind):
    """kind: "srt" song ngữ, "srt-translation" chỉ bản dịch, "txt" song ngữ kèm mốc thời gian. Tính từ câu đầu tiên."""
    lines = read(name)
    origin, blocks = lines[0]["start"] if lines else 0, []
    for i, line in enumerate(lines):
        start = line["start"] - origin
        if kind == "txt":
            blocks.append(f"[{clock(start, '')}] {line['text']}\n{line['translation']}\n")
            continue
        # Đủ lâu để đọc, nhưng không đè lên câu sau.
        end = max(line["end"] - origin, start + 1.5)
        if i + 1 < len(lines):
            end = max(min(end, lines[i + 1]["start"] - origin), start + 0.1)
        text = line["translation"] if kind == "srt-translation" else f"{line['translation']}\n{line['text']}"
        blocks.append(f"{i + 1}\n{clock(start, ',')} --> {clock(end, ',')}\n{text}\n")
    return "\n".join(blocks)
