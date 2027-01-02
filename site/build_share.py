# Share images: one 1200 x 630 PNG per page (Open Graph and Twitter cards), drawn from the page's own title and summary.
# Flat Clean Air tokens, live text (no raster logo, no photo). Executed at the end of site/build.py, after every page exists.
import os, re, textwrap
from PIL import Image, ImageDraw, ImageFont

def _font(names, size):
    for d in ("/usr/share/fonts/truetype/dejavu", "/usr/share/fonts/truetype/liberation", "/usr/share/fonts/dejavu", "/Library/Fonts"):
        for n in names:
            f = os.path.join(d, n)
            if os.path.exists(f):
                return ImageFont.truetype(f, size)
    return ImageFont.load_default(size)

SERIF_B = ("DejaVuSerif-Bold.ttf", "LiberationSerif-Bold.ttf")
SANS = ("DejaVuSans.ttf", "LiberationSans-Regular.ttf")
SANS_B = ("DejaVuSans-Bold.ttf", "LiberationSans-Bold.ttf")
INK, NAVY, RED, PAPER, MUTED, WHITE = "#1A1A1A", "#141F52", "#E3120B", "#F5F4EF", "#595959", "#FFFFFF"
W, H, X = 1200, 630, 80
_site = re.sub(r"^https?://", "", BASE_URL).rstrip("/")

def _wrap(draw, text, font, width, max_lines):
    words, lines, cur = text.split(), [], ""
    for w in words:
        t = (cur + " " + w).strip()
        if draw.textlength(t, font=font) <= width: cur = t
        else:
            if cur: lines.append(cur)
            cur = w
    if cur: lines.append(cur)
    if len(lines) > max_lines:
        lines = lines[:max_lines]
        while lines[-1] and draw.textlength(lines[-1] + "…", font=font) > width:
            lines[-1] = lines[-1].rsplit(" ", 1)[0] if " " in lines[-1] else lines[-1][:-1]
        lines[-1] += "…"
    return lines

def share_card(title, desc, label, out):
    im = Image.new("RGB", (W, H), PAPER); d = ImageDraw.Draw(im)
    d.rectangle([0, 0, W, 96], fill=NAVY)
    d.text((X, 48), "Clean Air", font=_font(SERIF_B, 40), fill=WHITE, anchor="lm")
    d.text((W - X, 48), "Shared air. Unequal protection.", font=_font(SANS, 22), fill=WHITE, anchor="rm")
    y = 146
    d.rectangle([X, y, X + 96, y + 6], fill=RED); y += 26
    if label:
        d.text((X, y), label.upper(), font=_font(SANS_B, 22), fill=MUTED); y += 46
    for size in (66, 58, 50, 44):
        tf = _font(SERIF_B, size); tl = _wrap(d, title, tf, W - 2 * X, 3)
        if not tl[-1].endswith("…") or size == 44: break
    for line in tl:
        d.text((X, y), line, font=tf, fill=INK); y += int(size * 1.18)
    y += 14
    df = _font(SANS, 26)
    room = max(0, (H - 90 - y) // 36)
    for line in (_wrap(d, desc, df, W - 2 * X, min(room, 3)) if desc and room else []):
        d.text((X, y), line, font=df, fill=MUTED); y += 36
    d.line([X, H - 70, W - X, H - 70], fill="#D9D9D9", width=2)
    d.text((X, H - 40), _site, font=_font(SANS, 20), fill=MUTED, anchor="lm")
    d.text((W - X, H - 40), "Every claim traces to a source", font=_font(SANS, 20), fill=MUTED, anchor="rm")
    os.makedirs(os.path.dirname(out), exist_ok=True)
    im.quantize(colors=32, method=Image.Quantize.MEDIANCUT).save(out, optimize=True)

_n = 0
for _p in pages:
    if not _p.endswith(".html") or _p == "404.html": continue
    _m = page_meta.get(_p, {})
    _t = re.sub(r"<[^>]+>", "", _m.get("title") or "Clean Air")
    if _p == "index.html": _t = "Air pollution, livelihoods and unequal protection"
    _lab = (sections.get(_m.get("section"), {}) or {}).get("label", "") if _m.get("section") else ""
    share_card(_t, _m.get("description", ""), _lab, os.path.join(DIST, "share", _p[:-5] + ".png")); _n += 1
print(f"drew {_n} share images")
