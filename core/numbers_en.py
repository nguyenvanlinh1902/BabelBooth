"""Đổi số thành chữ tiếng Anh. Giọng Kokoro bỏ qua mọi chữ số nên nếu không đổi thì "25%" sẽ mất hẳn."""
import re

ONES = (
    "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen "
    "seventeen eighteen nineteen"
).split()
TENS = "_ _ twenty thirty forty fifty sixty seventy eighty ninety".split()
SCALES = [(10**12, "trillion"), (10**9, "billion"), (10**6, "million"), (1000, "thousand"), (100, "hundred")]
ORDINALS = {
    "one": "first", "two": "second", "three": "third", "five": "fifth", "eight": "eighth", "nine": "ninth",
    "twelve": "twelfth",
}
CURRENCIES = {"$": ("dollar", "dollars"), "€": ("euro", "euros"), "£": ("pound", "pounds"), "₫": ("dong", "dong")}
NUMBER = r"\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?"


def cardinal(n):
    if n < 20:
        return ONES[n]
    if n < 100:
        return TENS[n // 10] + (f"-{ONES[n % 10]}" if n % 10 else "")
    size, name = next(s for s in SCALES if n >= s[0])
    return f"{cardinal(n // size)} {name}" + (f" {cardinal(n % size)}" if n % size else "")


def digits(text):
    return " ".join(ONES[int(d)] for d in text)


def number(text):
    whole, _, fraction = text.replace(",", "").partition(".")
    # Số điện thoại, mã có số 0 đứng đầu hoặc số quá dài thì đọc từng chữ số.
    spoken = digits(whole) if len(whole) > 15 or (len(whole) > 1 and whole[0] == "0") else cardinal(int(whole))
    return spoken + (f" point {digits(fraction)}" if fraction else "")


def year(text):
    n = int(text)
    if n % 1000 < 10:
        return cardinal(n)
    if n % 100 == 0:
        return f"{cardinal(n // 100)} hundred"
    return f"{cardinal(n // 100)} " + (f"oh {ONES[n % 100]}" if n % 100 < 10 else cardinal(n % 100))


def ordinal(text):
    head, dash, last = re.match(r"(.*?)([- ]?)(\w+)$", cardinal(int(text.replace(",", "")))).groups()
    last = ORDINALS.get(last) or (last[:-1] + "ieth" if last.endswith("y") else last + "th")
    return head + dash + last


def money(match):
    symbol, amount, scale = match.groups()
    one, many = CURRENCIES[symbol]
    whole, _, cents = amount.partition(".")
    if not scale and symbol != "₫" and len(cents) == 2:
        spoken = f"{number(whole)} {one if whole == '1' else many}"
        return spoken + (f" and {cardinal(int(cents))} {'cent' if cents == '01' else 'cents'}" if cents != "00" else "")
    return f"{number(amount)}{scale or ''} {one if amount == '1' and not scale else many}"


def clock(match):
    hour, minute = int(match[1]), int(match[2])
    if minute == 0:
        return f"{cardinal(hour)} o'clock" if not match[3] else f"{cardinal(hour)}{match[3]}"
    return f"{cardinal(hour)} {'oh ' if minute < 10 else ''}{cardinal(minute)}{match[3] or ''}"


def plural_year(match):
    spoken = year(match[1])
    return spoken[:-1] + "ies" if spoken.endswith("y") else spoken + "s"


def spell_numbers(text):
    if not re.search(r"\d", text):
        return text
    text = re.sub(rf"([$€£₫])\s?({NUMBER})(\s(?:thousand|million|billion|trillion))?", money, text)
    text = re.sub(r"\b([01]?\d|2[0-3]):([0-5]\d)(\s?[ap]\.?m\b)?", clock, text, flags=re.I)
    text = re.sub(r"(?<=\d)\s?%", " percent", text)
    text = re.sub(r"(?<=\d)\s?[-–]\s?(?=\d)", " to ", text)
    text = re.sub(r"\b((?:1[1-9]|20)\d0)s\b", plural_year, text)
    text = re.sub(r"\b(\d[\d,]*)(?:st|nd|rd|th)\b", lambda m: ordinal(m[1]), text)
    text = re.sub(r"(?<![\d.,$])\b((?:1[1-9]|20)\d\d)\b(?![.,]?\d)(?! percent)", lambda m: year(m[1]), text)
    text = re.sub(r"(?<![\w.])[-−](?=\d)", "minus ", text)
    # Số dính với chữ ("GPT4", "3D") cần khoảng trắng để không ghép thành một từ lạ.
    text = re.sub(rf"([A-Za-z]-?)?({NUMBER})([A-Za-z])?", lambda m: " ".join(filter(None, [(m[1] or "").rstrip("-"), number(m[2]), m[3]])), text)
    return text
