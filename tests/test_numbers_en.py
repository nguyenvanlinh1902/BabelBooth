"""python tests/test_numbers_en.py"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "core"))
from numbers_en import spell_numbers

CASES = {
    "It grew 25% in 2024.": "It grew twenty-five percent in twenty twenty-four.",
    "Call me at 7:30, room 15.": "Call me at seven thirty, room fifteen.",
    "At 7:05 pm or 9:00.": "At seven oh five pm or nine o'clock.",
    "The price is $3.5 million.": "The price is three point five million dollars.",
    "It costs $1 or $3.50, not $20.": "It costs one dollar or three dollars and fifty cents, not twenty dollars.",
    "1,234,567 people": "one million two hundred thirty-four thousand five hundred sixty-seven people",
    "The 21st, 12th and 30th of May": "The twenty-first, twelfth and thirtieth of May",
    "In the 1990s and 2005, 2000, 1900": "In the nineteen nineties and two thousand five, two thousand, nineteen hundred",
    "5-10 minutes": "five to ten minutes",
    "GPT4 and 3D, A4": "GPT four and three D, A four",
    "0912345678": "zero nine one two three four five six seven eight",
    "It is -5 degrees, 3.14": "It is minus five degrees, three point one four",
    "No digits.": "No digits.",
}
wrong = {text: spell_numbers(text) for text, expected in CASES.items() if spell_numbers(text) != expected}
assert not wrong, wrong
print(f"OK: {len(CASES)}")
