"""Make branded share pictures for every English blog post, using the post's photo.

blog/<slug>/social.jpg  1080x1080  (Instagram; used as the RSS feed image)
blog/<slug>/share.jpg   1200x630   (Facebook / link previews; the page's og:image)

Photo full-bleed with a navy fade, copper tag, post title, MD mark, name + brokerage + site.
Reads the photo chosen by build_blog_photos.py (data/_post-photos.json); without it, falls back
to a plain navy design. Runs during publish, after build_blog_photos.py and before build_feed.py.
"""
import json, re, html, pathlib
from PIL import Image, ImageDraw, ImageFont

ROOT = pathlib.Path(__file__).resolve().parent.parent
FONTS = pathlib.Path(__file__).resolve().parent / "fonts"
NAVY, NAVY_DEEP = (19, 32, 59), (13, 23, 48)
COPPER, COPPER_SOFT = (185, 139, 92), (215, 180, 140)
IVORY = (248, 245, 240)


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


def diamond(draw, cx, cy, r, w, col=COPPER):
    k = r / 44
    P = lambda x, y: (cx + (x - 50) * k, cy + (y - 50) * k)
    draw.line([P(50, 6), P(94, 50), P(50, 94), P(6, 50), P(50, 6)], fill=col, width=w, joint="curve")
    for a, b in [((35, 21), (79, 65)), ((21, 35), (65, 79)), ((65, 21), (21, 65)), ((79, 35), (35, 79))]:
        draw.line([P(*a), P(*b)], fill=col, width=max(2, w - 1))


def cover(photo_path, W, H):
    im = Image.open(photo_path).convert("RGB")
    s = max(W / im.width, H / im.height)
    im = im.resize((round(im.width * s), round(im.height * s)), Image.LANCZOS)
    l, t = (im.width - W) // 2, (im.height - H) // 2
    return im.crop((l, t, l + W, t + H))


def fade(W, H, start, top_alpha=60, bottom_alpha=240):
    """navy overlay mask: light at the top, solid from `start` (0-1) of the height down"""
    g = Image.new("L", (1, H))
    for y in range(H):
        f = y / H
        if f < start - .3:
            a = top_alpha
        elif f > start:
            a = bottom_alpha
        else:
            a = top_alpha + (bottom_alpha - top_alpha) * (f - (start - .3)) / .3
        g.putpixel((0, y), int(a))
    return g.resize((W, H))


def spaced(d, x, y, text, f, fill, sp):
    for ch in text:
        d.text((x, y), ch, font=f, fill=fill)
        x += d.textlength(ch, font=f) + sp


def make(title, tag, photo, out, W, H):
    sq = H >= W
    if photo and pathlib.Path(photo).exists():
        img = cover(photo, W, H)
        navy = Image.new("RGB", (W, H), NAVY_DEEP)
        img = Image.composite(navy, img, fade(W, H, .55 if sq else .62))
    else:
        img = Image.new("RGB", (W, H), NAVY)
    d = ImageDraw.Draw(img)
    pad = 70 if sq else 60
    # top-left brand
    diamond(d, pad + 24, pad + 24, 24, 4, COPPER_SOFT)
    bf = font("jost-latin-500-normal", 26 if sq else 22)
    spaced(d, pad + 64, pad + 10, "MARCOS DIAZ", bf, IVORY, 3)

    # title block, bottom-up
    tagf = font("jost-latin-500-normal", 26 if sq else 21)
    maxw = W - 2 * pad
    sizes = (86, 78, 72, 66, 60, 54) if sq else (64, 58, 54, 50, 46, 42)
    max_lines = 4 if sq else 3
    for size in sizes:
        tf = font("cormorant-garamond-latin-500-normal", size)
        lines = wrap(d, title, tf, maxw)
        if len(lines) <= max_lines:
            break
    lh = int(size * 1.08)
    foot_h = 104 if sq else 66
    y = H - pad - foot_h - len(lines) * lh
    d.line([(pad, y - 30), (pad + 44, y - 30)], fill=COPPER, width=3)
    spaced(d, pad + 58, y - 30 - (16 if sq else 13), tag.upper(), tagf, COPPER_SOFT, 5)
    for i, ln in enumerate(lines):
        d.text((pad, y + i * lh), ln, font=tf, fill=IVORY)
    # footer
    nf = font("jost-latin-500-normal", 30 if sq else 24)
    sf = font("jost-latin-400-normal", 25 if sq else 20)
    fy = H - pad - foot_h + 34
    d.line([(pad, fy - 20), (W - pad, fy - 20)], fill=(64, 76, 102), width=2)
    site = "605homesearch.com"
    if sq:
        d.text((pad, fy), "Keller Williams Realty Sioux Falls", font=sf, fill=COPPER_SOFT)
        d.text((pad, fy + 36), "605-838-9140", font=sf, fill=IVORY)
        d.text((W - pad - d.textlength(site, font=nf), fy + 18), site, font=nf, fill=IVORY)
    else:
        d.text((pad, fy + 2), "Keller Williams Realty Sioux Falls  ·  605-838-9140", font=sf, fill=COPPER_SOFT)
        d.text((W - pad - d.textlength(site, font=nf), fy - 1), site, font=nf, fill=IVORY)
    img.save(out, "JPEG", quality=88, optimize=True, progressive=True)


def main():
    chosen_path = ROOT / "data" / "_post-photos.json"
    chosen = json.loads(chosen_path.read_text()) if chosen_path.exists() else {}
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
        c = chosen.get(page.parent.name)
        photo = ROOT / c["photo"] if c else None
        make(title, tag, photo, page.parent / "social.jpg", 1080, 1080)
        make(title, tag, photo, page.parent / "share.jpg", 1200, 630)
        n += 1
    print("social images:", n)


if __name__ == "__main__":
    main()
