#!/usr/bin/env python3
"""사용법: python3 scripts/render.py drafts/YYYY-MM-DD
폴더의 content.json을 읽어 1080x1350 JPEG 카드(01.jpg, 02.jpg ...)를 만든다."""
import html, json, pathlib, shutil, subprocess, sys, tempfile
from PIL import Image

ROOT = pathlib.Path(__file__).resolve().parent.parent
OUT = pathlib.Path(sys.argv[1]).resolve()
DATA = json.loads((OUT / "content.json").read_text(encoding="utf-8"))
CHROME = shutil.which("google-chrome") or shutil.which("chromium") or "/opt/pw-browsers/chromium"
E = lambda s: html.escape(str(s)).replace("\n", "<br>")

CSS = """
@font-face{font-family:P;font-weight:900;src:url(FONTS/Pretendard-Black.otf)}
@font-face{font-family:P;font-weight:700;src:url(FONTS/Pretendard-Bold.otf)}
@font-face{font-family:P;font-weight:500;src:url(FONTS/Pretendard-Medium.otf)}
*{box-sizing:border-box;margin:0;padding:0}
html,body{width:1080px;height:1350px;overflow:hidden}
body{font-family:P;font-weight:500;word-break:keep-all;background:var(--bg);color:var(--fg)}
.s{position:absolute;inset:0;padding:72px 76px 68px;display:flex;flex-direction:column}
.top{display:flex;justify-content:space-between;font-size:32px;font-weight:700}
h1{font-size:150px;line-height:1.08;font-weight:900;letter-spacing:-.045em;margin-top:88px}
.sub{font-size:44px;line-height:1.42;margin-top:38px;font-weight:700;letter-spacing:-.02em}
.chips{position:absolute;left:0;right:0;bottom:0;height:470px;display:flex}
.chip{flex:1;padding:36px 28px;display:flex;flex-direction:column;justify-content:space-between}
.chip b{font-size:35px;line-height:1.22;font-weight:700;letter-spacing:-.03em}
.chip span{font-size:62px;font-weight:900;letter-spacing:-.05em;white-space:nowrap}
h2{font-size:76px;line-height:1.14;font-weight:900;letter-spacing:-.04em;margin-top:64px}
.num{font-weight:900;letter-spacing:-.045em;line-height:.9;margin-top:auto;white-space:nowrap;margin-left:-.035em}
.num small{font-size:84px;letter-spacing:-.03em;margin-left:22px}
.cap{font-size:36px;font-weight:700;margin-top:26px}
dl{margin-top:auto}
dl div{display:flex;padding:23px 0;border-top:3px solid currentColor;font-size:39px;line-height:1.3}
dt{width:250px;flex:none}dd{font-weight:700;letter-spacing:-.02em}
.src{font-size:28px;margin-top:22px}
.cal{margin-top:auto;margin-bottom:auto}
.cal div{display:flex;align-items:center;padding:32px 0;border-top:3px solid #555}
.cal time{width:310px;flex:none;font-size:72px;font-weight:900;letter-spacing:-.05em;color:var(--ac)}
.cal p{font-size:40px;line-height:1.35;font-weight:700;letter-spacing:-.02em}
""".replace("FONTS", (ROOT / "fonts").as_uri())

def body(c, i, n):
    top = f'<div class="top"><span>{E(DATA["name"])}</span><span>{E(DATA["date"]) if i == 1 else f"{i} / {n}"}</span></div>'
    if c["type"] == "cover":
        chips = "".join(f'<div class="chip" style="background:{x["bg"]};color:{x["fg"]}"><b>{E(x["short"])}</b><span>{E(x["hook"])}</span></div>'
                        for x in DATA["cards"] if x["type"] == "car")
        return f'<div class="s">{top}<h1>{E(c["title"])}</h1><p class="sub">{E(c["sub"])}</p></div><div class="chips">{chips}</div>'
    if c["type"] == "calendar":
        rows = "".join(f"<div><time>{E(a)}</time><p>{E(b)}</p></div>" for a, b in c["rows"])
        return f'<div class="s">{top}<h2>{E(c["title"])}</h2><div class="cal">{rows}</div><p class="src">{E(c["source"])}</p></div>'
    size = min(380, int(1460 / max(len(c["number"]), 3)))
    rows = "".join(f"<div><dt>{E(a)}</dt><dd>{E(b)}</dd></div>" for a, b in c["facts"])
    return (f'<div class="s">{top}<h2>{E(c["title"])}</h2><div class="num" style="font-size:{size}px">{E(c["number"])}<small>{E(c["unit"])}</small></div>'
            f'<p class="cap">{E(c["caption"])}</p><dl>{rows}</dl><p class="src">출처 {E(c["source"])}</p></div>')

cards = DATA["cards"]
with tempfile.TemporaryDirectory() as t:
    for i, c in enumerate(cards, 1):
        page, png = pathlib.Path(t, "p.html"), pathlib.Path(t, "p.png")
        page.write_text(f'<!doctype html><meta charset="utf-8"><style>{CSS}body{{--bg:{c["bg"]};--fg:{c["fg"]};--ac:{c.get("accent", c["fg"])}}}</style>{body(c, i, len(cards))}', encoding="utf-8")
        subprocess.run([CHROME, "--headless", "--no-sandbox", "--hide-scrollbars", "--allow-file-access-from-files",
                        "--window-size=1080,1350", "--virtual-time-budget=2000", f"--screenshot={png}", page.as_uri()],
                       check=True, stderr=subprocess.DEVNULL)
        Image.open(png).convert("RGB").crop((0, 0, 1080, 1350)).save(OUT / f"{i:02d}.jpg", quality=93)
        print(OUT / f"{i:02d}.jpg")
