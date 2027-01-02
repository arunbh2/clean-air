#!/usr/bin/env python3
"""Every published page is shareable: canonical link, Open Graph and Twitter card tags with an absolute address,
a 1200 x 630 share image that exists, and the share bar. Reads site/dist (run after site/build.py)."""
import os, re, sys, json
from PIL import Image
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DIST = os.path.join(ROOT, "site", "dist")
BASE = os.environ.get("CLEAN_AIR_BASE_URL") or json.load(open(os.path.join(ROOT, "site", "site.json")))["base_url"]
NEED = ["og:site_name", "og:url", "og:title", "og:description", "og:image", "og:image:alt", "twitter:card", "twitter:image"]  # X reads og:title and og:description when twitter: text tags are absent

def meta(html, key):
    m = re.search(r'<meta (?:property|name)="%s" content="([^"]*)"' % re.escape(key), html)
    return m.group(1) if m else None

def check(dist=DIST, base=BASE):
    errs, n = [], 0
    for dp, _, fs in os.walk(dist):
        for f in fs:
            if not f.endswith(".html") or f == "404.html" or (dp == dist and f.startswith("google")): continue
            rel = os.path.relpath(os.path.join(dp, f), dist).replace(os.sep, "/")
            html = open(os.path.join(dp, f), encoding="utf-8").read()
            if "<meta http-equiv=\"refresh\"" in html: continue
            n += 1
            for k in NEED:
                if not meta(html, k): errs.append(f"{rel}: missing {k}")
            url, img = meta(html, "og:url"), meta(html, "og:image")
            if url and url != base + rel: errs.append(f"{rel}: og:url {url} is not {base + rel}")
            if meta(html, "twitter:card") not in (None, "summary_large_image"): errs.append(f"{rel}: twitter:card is not summary_large_image")
            if img:
                if not img.startswith(base + "share/"): errs.append(f"{rel}: og:image is not an absolute share/ address")
                else:
                    p = os.path.join(dist, img[len(base):])
                    if not os.path.exists(p): errs.append(f"{rel}: share image missing ({img[len(base):]})")
                    elif Image.open(p).size != (1200, 630): errs.append(f"{rel}: share image is not 1200 x 630")
            if 'id="share"' not in html: errs.append(f"{rel}: no share bar")
            if re.search(r'href="https://wa\.me/\?text=[^"]*(localhost|127\.0\.0\.1)', html): errs.append(f"{rel}: share link points at a local address")
    return n, errs

def self_test():
    import tempfile, shutil
    t = tempfile.mkdtemp(); b = "https://example.org/x/"
    try:
        os.makedirs(os.path.join(t, "share"))
        Image.new("RGB", (1200, 630)).save(os.path.join(t, "share", "a.png"))
        good = "".join(f'<meta property="{k}" content="v">' for k in NEED if k not in ("og:url", "og:image"))
        good += f'<meta property="og:url" content="{b}a.html"><meta property="og:image" content="{b}share/a.png"><aside id="share"></aside>'
        good = good.replace('property="twitter:card" content="v"', 'property="twitter:card" content="summary_large_image"')
        open(os.path.join(t, "a.html"), "w").write(good)
        ok = not check(t, b)[1]
        open(os.path.join(t, "a.html"), "w").write(good.replace('<aside id="share"></aside>', "").replace("share/a.png", "share/b.png"))
        bad = len(check(t, b)[1]) >= 2
        return ok and bad
    finally:
        shutil.rmtree(t)

if __name__ == "__main__":
    if "--self-test" in sys.argv:
        r = self_test(); print("share self-test:", "pass" if r else "FAIL"); sys.exit(0 if r else 1)
    n, errs = check()
    for e in errs[:40]: print("ERROR", e)
    print(f"share: {n} pages checked, {len(errs)} errors"); sys.exit(1 if errs else 0)
