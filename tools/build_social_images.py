"""Make a branded 1080x1080 image for every English blog post (blog/<slug>/social.jpg).

Navy + copper, post title, MD diamond mark, name + brokerage + site.
Used by the RSS feed (tools/build_feed.py) so Instagram gets a different picture for each post.
Runs during publish (.github/workflows/deploy.yml), before build_feed.py.
"""
import json, re, html, pathlib
from PIL import Image, ImageDraw, ImageFont

ROOT = pathlib.Path(__file__).resolve().parent.parent
FONTS = pathlib.Path(__file__).resolve().parent / "fonts"
NAVY, NAVY_DEEP = (19, 32, 59), (13, 23, 48)
COPPER, COPPER_SOFT = (185, 139, 92), (215, 180, 140)
IVORY = (248, 245, 240)
S = 1080


def font(name, size):
    return ImageFont.truetype(str(FONTS / f"{name}.ttf"), size)


def wrap(draw, text, fnt, width):
    lines, cur = [], ""
    for w in text.split():
        t = (cur + " " + w).strip()
        if draw.textlength(t, font=fnt) <= width:
            cur = t
        else:
            if cur:
                lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines


def diamond(draw, cx, cy, r, w):
    # the MD diamond mark from images/logo.svg (viewBox 100, centre 50)
    k = r / 44
    P = lambda x, y: (cx + (x - 50) * k, cy + (y - 50) * k)
    draw.line([P(50, 6), P(94, 50), P(50, 94), P(6, 50), P(50, 6)], fill=COPPER, width=w, joint="curve")
    for a, b in [((35, 21), (79, 65)), ((21, 35), (65, 79)), ((65, 21), (21, 65)), ((79, 35), (35, 79))]:
        draw.line([P(*a), P(*b)], fill=COPPER, width=max(2, w - 1))


def make(title, tag, out):
    img = Image.new("RGB", (S, S), NAVY)
    d = ImageDraw.Draw(img)
    # subtle darker band at the bottom
    d.rectangle([0, 830, S, S], fill=NAVY_DEEP)
    # copper frame
    d.rectangle([40, 40, S - 41, S - 41], outline=COPPER, width=3)

    diamond(d, S // 2, 150, 46, 5)

    tagf = font("jost-latin-500-normal", 30)
    tag = tag.upper()
    tw = d.textlength(tag, font=tagf) + 6 * len(tag)  # letter spacing
    x = (S - tw) / 2
    for ch in tag:
        d.text((x, 232), ch, font=tagf, fill=COPPER_SOFT)
        x += d.textlength(ch, font=tagf) + 6

    # title: biggest size that fits in 6 lines
    for size in (92, 84, 76, 70, 64, 58, 52):
        tf = font("cormorant-garamond-latin-500-normal", size)
        lines = wrap(d, title, tf, S - 220)
        lh = int(size * 1.12)
        if len(lines) * lh <= 470:
            break
    top = 300 + (470 - len(lines) * lh) // 2
    for i, ln in enumerate(lines):
        w = d.textlength(ln, font=tf)
        d.text(((S - w) / 2, top + i * lh), ln, font=tf, fill=IVORY)

    d.line([(S / 2 - 60, 795), (S / 2 + 60, 795)], fill=COPPER, width=3)

    nf = font("jost-latin-500-normal", 38)
    bf = font("jost-latin-400-normal", 28)
    for text, f, y, col in [("Marcos Diaz", nf, 862, IVORY),
                            ("Keller Williams Realty Sioux Falls", bf, 914, COPPER_SOFT),
                            ("605homesearch.com  ·  Link in bio", bf, 960, IVORY)]:
        w = d.textlength(text, font=f)
        d.text(((S - w) / 2, y), text, font=f, fill=col)

    img.save(out, "JPEG", quality=90, optimize=True)


def main():
    n = 0
    for page in sorted((ROOT / "blog").glob("*/index.html")):
        t = page.read_text(encoding="utf-8")
        ld = None
        for block in re.findall(r'<script type="application/ld\+json">(.*?)</script>', t, flags=re.S):
            try:
                x = json.loads(block)
            except Exception:
                continue
            if isinstance(x, dict) and x.get("@type") == "BlogPosting":
                ld = x
                break
        if not ld:
            continue
        title = html.unescape(ld.get("headline", "")).strip()
        title = re.sub(r"\s*\((?:[A-Z][a-z]{2,8}\.?\s+\d{1,2},\s*\d{4})\)\s*$", "", title)  # drop "(Nov. 23, 2026)"
        m = re.search(r'<p class="post-tag">(.*?)</p>', t, flags=re.S)
        tag = re.sub(r"<[^>]+>", "", html.unescape(m.group(1))).strip() if m else ""
        if not tag or len(tag) > 32:
            tag = "Sioux Falls Real Estate"
        make(title, tag, page.parent / "social.jpg")
        n += 1
    print("social images:", n)


if __name__ == "__main__":
    main()
