"""Nội dung App Store không vượt giới hạn của Apple."""
import pathlib, re

LIMITS = {"Name": 30, "Subtitle": 30, "Promotional Text": 170, "Description": 4000, "What to Test": 4000, "Review Notes": 4000}
text = (pathlib.Path(__file__).parents[1] / "docs/app-store/listing.md").read_text(encoding="utf-8").split("## Các mục chọn")[0]
fields = re.findall(r"^### (.+)\n((?:(?!^##).*\n?)*)", text, re.M)
assert len(fields) == 13, len(fields)
for name, value in fields:
    value = value.strip()
    size, limit = (len(value.encode()), 100) if name == "Keywords" else (len(value), LIMITS[name])
    print(f"{name}: {size}/{limit}")
    assert 0 < size <= limit, value
