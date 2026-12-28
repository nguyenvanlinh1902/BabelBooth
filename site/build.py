"""Dựng trang web vào site/dist: python3 site/build.py. Không cần cài gì.

Danh sách tiếng lấy từ core/languages.json, quyền riêng tư từ docs/privacy.md, nên sửa hai file đó là trang tự đổi.
VERSION: bản mới nhất, ví dụ v0.10.0. SITE_URL: địa chỉ trang, GitHub tự đưa vào (có domain riêng thì tự đổi theo).
"""
import html, json, os, pathlib, re, shutil

HERE = pathlib.Path(__file__).parent
ROOT = HERE.parent
OUT = HERE / "dist"
REPO = "https://github.com/nguyenvanlinh1902/BabelBooth"
VERSION = os.environ.get("VERSION", "")
SITE = os.environ.get("SITE_URL", "").rstrip("/")
EXPERIMENTAL = {"el", "lv", "sl", "lt"}
FONTS = ('<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Be+Vietnam+Pro:wght@400;500;600;700&family=Bricolage+Grotesque:opsz,wght@12..96,400..800&display=swap">'
         if os.environ.get("DRAFT") else "")  # bản xem thử; bản thật tự chứa phông
TEXT = json.loads((HERE / "text.json").read_text(encoding="utf-8"))


def markdown(text):
    """Đủ cho docs/privacy.md: đoạn văn, gạch đầu dòng, chữ đậm, link."""
    def inline(s):
        s = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", html.escape(s, quote=False))
        return re.sub(r"\[(.+?)\]\((https://[^)\"]+)\)", r'<a href="\2">\1</a>', s)
    blocks = []
    for block in re.split(r"\n\s*\n", text.strip()):
        if block.startswith("- "):
            blocks.append("<ul>" + "".join(f"<li>{inline(line[2:])}</li>" for line in block.splitlines()) + "</ul>")
        else:
            blocks.append(f"<p>{inline(block)}</p>")
    return "\n".join(blocks)


def head(t, lang, title, up, path):
    other = "en/" + path if lang == "vi" else path
    links = "" if not SITE else (
        f'<link rel="canonical" href="{SITE}/{"en/" if lang == "en" else ""}{path}">'
        f'<link rel="alternate" hreflang="vi" href="{SITE}/{path}"><link rel="alternate" hreflang="en" href="{SITE}/en/{path}">'
        f'<meta property="og:image" content="{SITE}/static/share.png"><meta name="twitter:card" content="summary_large_image">')
    return f"""<!doctype html>
<html lang="{lang}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title}</title>
<meta name="description" content="{t['description']}">
<meta property="og:title" content="{title}"><meta property="og:description" content="{t['description']}">
<meta name="theme-color" content="#0c1c33">
{links}
<link rel="icon" href="{up}static/icon.png"><link rel="apple-touch-icon" href="{up}static/icon.png">
{FONTS}<link rel="stylesheet" href="{up}style.css">
</head>
""", up + other


def footer(t):
    return f"""<footer><span>BabelBooth {VERSION}</span><a href="privacy.html">{t['privacy']}</a><a href="{REPO}#licence">{t['licences']}</a><a href="{REPO}/issues">{t['feedback']}</a><a href="{REPO}">GitHub</a></footer>"""


def home(lang):
    t = TEXT[lang]
    up = "" if lang == "vi" else "../"
    top, switch = head(t, lang, t["title"], up, "")
    demo = json.loads((HERE / "demo.json").read_text(encoding="utf-8"))
    track = lambda name: f'<div class="track {name}">' + "".join(f'<i style="--h:{h}"></i>' for h in demo[name]) + "</div>"
    captions = json.dumps({"length": demo["length"], "lines": demo["lines"]}, ensure_ascii=False)
    catalogue = json.loads((ROOT / "core/languages.json").read_text(encoding="utf-8"))["languages"]
    words = "".join(f'<li{" class=new" if code in EXPERIMENTAL else ""}>{entry["name"][lang].removeprefix("Tiếng ")}</li>'
                    for code, entry in sorted(catalogue.items(), key=lambda item: item[0] in EXPERIMENTAL))
    download = f"{REPO}/releases/download/{VERSION}/BabelBooth-windows.zip" if VERSION else f"{REPO}/releases"
    asks = "".join(f"<details><summary>{q}</summary><p>{a}</p></details>" for q, a in t["asks"])
    return top + f"""<body>
<header class="hero">
  <nav><a class="brand" href="./"><img src="{up}static/icon.png" alt="" width="38" height="38">BabelBooth</a>
    <a class="extra" href="#phone">iPhone</a><a class="extra" href="#languages">{t['nav_languages']}</a><a class="extra" href="#get">{t['nav_get']}</a><a href="{switch or './'}" hreflang="{t['other_code']}" lang="{t['other_code']}">{t['other']}</a></nav>
  <div class="pitch"><h1>{''.join(f'<span>{line}</span> ' for line in t['h1'])}</h1>
    <div><p>{t['lead']}</p><div class="go"><button class="button main try">{t['try']}</button><a class="button line" href="#get">{t['cta']}</a></div></div></div>
  <div class="stage" data-scene="0">
    <div class="scene">{(HERE / 'scene.svg').read_text(encoding='utf-8')}
      <button class="play" aria-label="{t['play']}" data-play="{t['play']}" data-pause="{t['pause']}"><svg class="start" viewBox="0 0 20 20"><path d="M4 1.5v17l15-8.5z"/></svg><svg class="stop" viewBox="0 0 20 20"><path d="M3 2h5v16H3zM12 2h5v16h-5z"/></svg></button>
      <div class="caption"><button class="switch" role="switch" aria-checked="true">BabelBooth</button><p class="big" lang="vi">{demo['lines'][0]['vi']}</p><p class="small" lang="en">{demo['lines'][0]['en']}</p></div></div>
    <div class="tracks">{track('en')}{track('vi')}<div class="head"></div></div>
    <p class="names"><b>{t['track_en']}</b><b>{t['track_vi']}</b><span>{t['made']}</span></p>
    <audio src="{up}static/orig.mp3" preload="auto" muted></audio><audio src="{up}static/booth.mp3" preload="auto"></audio>
  </div>
</header>
<main>
<section class="use"><div><h2>{t['work'][0]}</h2><p>{t['work'][1]}</p></div><img class="window" src="{up}static/desktop.webp" width="940" height="680" alt="{t['work'][2]}"></section>
<section class="use flip" id="phone"><div class="text"><h2>{t['phone'][0]}</h2><p>{t['phone'][1]}</p><p><strong>{t['phone'][2]}</strong></p></div>
  <div class="pair"><img src="{up}static/talk-{lang}.webp" width="640" height="1391" alt="{t['phone'][3]}"><img src="{up}static/listen-{lang}.webp" width="640" height="1391" alt="{t['phone'][4]}"></div></section>
<section class="tongues" id="languages"><h2>{t['languages_title'].format(len(catalogue))}</h2><ul>{words}</ul><p>{t['languages']}</p></section>
<section class="get" id="get"><h2>{t['get_title']}</h2><div class="free">
  <div><h3>Windows</h3><p>{t['windows']}</p><a class="button main" href="{download}">{t['windows_button']}</a><p class="soft">{t['windows_note'].format(VERSION)}</p></div>
  <div><h3>Mac</h3><p>{t['mac']}</p><details><summary>{t['mac_how']}</summary><pre>git clone {REPO}.git
cd BabelBooth
./macos/setup-ai.sh
./macos/build.sh
open macos/build/BabelBooth.app</pre></details></div>
  <div><h3>iPhone</h3><p>{t['iphone']}</p></div></div></section>
<section class="ask"><h2>{t['ask_title']}</h2><div>{asks}</div></section>
</main>
{footer(t)}
<script type="application/json" id="demo">{captions}</script>
<script src="{up}demo.js"></script>
</body>
</html>
"""


def privacy(lang):
    t = TEXT[lang]
    up = "" if lang == "vi" else "../"
    source = (ROOT / "docs/privacy.md").read_text(encoding="utf-8")
    english, vietnamese = re.search(r"## English\n(.+)## Tiếng Việt\n(.+)", source, re.S).groups()
    top, switch = head(t, lang, f"{t['privacy']} · BabelBooth", up, "privacy.html")
    return top + f"""<body><main class="page"><nav><a class="brand" href="./"><img src="{up}static/icon.png" alt="" width="34" height="34">BabelBooth</a><a href="{switch}" lang="{t['other_code']}">{t['other']}</a></nav>
<h1>{t['privacy']}</h1>
{markdown(vietnamese if lang == 'vi' else english)}</main>
{footer(t)}</body></html>
"""


shutil.rmtree(OUT, ignore_errors=True)
shutil.copytree(HERE / "static", OUT / "static")
for name in ("style.css", "demo.js"):
    shutil.copy(HERE / name, OUT)
for lang, folder in (("vi", OUT), ("en", OUT / "en")):
    folder.mkdir(exist_ok=True)
    (folder / "index.html").write_text(home(lang), encoding="utf-8")
    (folder / "privacy.html").write_text(privacy(lang), encoding="utf-8")
for page in OUT.rglob("*.html"):
    text = page.read_text(encoding="utf-8")
    for link in re.findall(r'(?:src|href)="(?!https?:|#)([^"#]+)"', text):
        target = page.parent / link
        assert (target / "index.html" if target.is_dir() else target).exists(), f"{page}: {link}"
    for name in re.findall(r'href="#([^"]+)"', text):
        assert f'id="{name}"' in text, f"{page}: #{name}"
print("site/dist", VERSION or "(no version)", SITE)
