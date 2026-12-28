"""Give every blog post a photo (runs during publish, before build_social_images.py and build_feed.py).

- Picks a photo for each English post from the approved photos in data/blog-photos.json
  (free Wikimedia Commons photos, with credit) plus Marcos's own site photos below.
  Choice = best keyword match with the post's title/tag/description; never the same photo as
  the 8 posts before it. Posts are processed oldest → newest, so adding a new post never changes
  older posts' photos. A post can force a photo with <meta name="post-photo" content="<id>">.
- Post pages (EN + matching ES): the title area becomes a photo banner (with photo credit),
  og:image / schema image point to the post's own share picture (share.jpg, made by
  build_social_images.py).
- Blog index pages (EN + ES): every post card gets its photo.
- Writes data/_post-photos.json (build-time only) for build_social_images.py.
"""
import json, re, html, hashlib, pathlib

ROOT = pathlib.Path(__file__).resolve().parent.parent
SITE = "https://605homesearch.com"

# Marcos's own photos (no credit needed)
OWN = [
    {"id": "own-sioux-falls", "file": "images/towns/sioux-falls.jpg", "tags": ["sioux-falls", "falls-park", "news", "market"]},
    {"id": "own-sunset", "file": "images/towns/hero-sunset.jpg", "tags": ["homes", "neighborhood", "buyers", "sellers", "market"]},
    {"id": "own-brandon", "file": "images/towns/brandon.jpg", "tags": ["brandon", "news"]},
    {"id": "own-harrisburg", "file": "images/towns/harrisburg.jpg", "tags": ["harrisburg", "news"]},
    {"id": "own-tea", "file": "images/towns/tea.jpg", "tags": ["tea", "news"]},
    {"id": "own-hartford", "file": "images/towns/hartford.jpg", "tags": ["hartford", "news"]},
    {"id": "own-canton", "file": "images/towns/canton.jpg", "tags": ["canton", "news"]},
    {"id": "own-garretson", "file": "images/towns/garretson.jpg", "tags": ["garretson", "news"]},
    {"id": "own-kitchen", "file": "images/kitchen.jpg", "tags": ["kitchen", "sellers", "homes", "inspection", "closing"]},
]

# words in a post → photo tags they call for (weight)
KEYWORDS = [
    (r"\bbrandon\b", "brandon", 5), (r"\bharrisburg\b", "harrisburg", 5), (r"\btea\b", "tea", 5),
    (r"\bhartford\b", "hartford", 5), (r"\bcanton\b", "canton", 5), (r"\blennox\b", "lennox", 5),
    (r"\bgarretson\b", "garretson", 5), (r"falls park", "falls-park", 5), (r"downtown", "downtown", 4),
    (r"radon|inspect", "inspection", 6), (r"radon|basement", "radon", 5),
    (r"closing cost|closing day|title compan", "closing", 6), (r"contract for deed|contract", "contract", 5),
    (r"\bva\b|veteran|military", "va", 7), (r"property tax|owner-occupied|assessment|\btax", "taxes", 6),
    (r"first[- ]time|first home|down payment|give me five", "first-time", 6), (r"loan|mortgage|rate", "loans", 3), (r"home loan|\bva\b|guide", "homes", 4),
    (r"new construction|construction|permit|build", "new-construction", 4), (r"road", "roads", 3),
    (r"mall|opens|opening|restaurant|store|business|shop", "business", 3),
    (r"winter|snow|cold", "winter", 3), (r"market|prices?|sales|sold", "market", 3),
    (r"\bsell", "sellers", 3), (r"\bbuy", "buyers", 2), (r"kitchen", "kitchen", 4), (r"keys?\b", "keys", 2),
    (r"news|this week", "news", 3), (r"sioux falls", "sioux-falls", 1),
]


def load_photos():
    db_path = ROOT / "data" / "blog-photos.json"
    lib = json.loads(db_path.read_text()) if db_path.exists() else []
    photos = [p for p in lib if p.get("approved") and (ROOT / p["file"]).exists()]
    photos += [p for p in OWN if (ROOT / p["file"]).exists()]
    return {p["id"]: p for p in photos}


def post_meta(path):
    t = path.read_text(encoding="utf-8")
    ld = None
    for block in re.findall(r'<script type="application/ld\+json">(.*?)</script>', t, flags=re.S):
        try:
            x = json.loads(block)
        except Exception:
            continue
        if isinstance(x, dict) and x.get("@type") == "BlogPosting":
            ld = x
    if not ld:
        return None
    tag = re.search(r'<p class="post-tag">(.*?)</p>', t, flags=re.S)
    es = re.search(r'<link rel="alternate" hreflang="es" href="([^"]+)"', t)
    force = re.search(r'<meta name="post-photo" content="([^"]+)"', t)
    return {"path": path, "slug": path.parent.name, "date": ld.get("datePublished", "")[:10],
            "title": html.unescape(ld.get("headline", "")), "desc": html.unescape(ld.get("description", "")),
            "tag": html.unescape(re.sub(r"<[^>]+>", "", tag.group(1))) if tag else "",
            "es_url": es.group(1) if es else "", "force": force.group(1) if force else ""}


def score(photo, text):
    s = 0
    for pat, tag, w in KEYWORDS:
        if tag in photo["tags"] and re.search(pat, text):
            s += w
    return s


def choose(posts, photos):
    chosen, recent = {}, []
    for p in sorted(posts, key=lambda p: (p["date"], p["slug"])):
        if p["force"] in photos:
            pick = p["force"]
        else:
            text = f'{p["title"]} {p["tag"]} {p["desc"]}'.lower()
            h = lambda pid: hashlib.md5((p["slug"] + pid).encode()).hexdigest()
            pool = [pid for pid in photos if not pid.startswith("post-")]
            cands = [pid for pid in pool if pid not in recent[-8:]] or pool
            pick = max(cands, key=lambda pid: (score(photos[pid], text), not pid.startswith("own-"), h(pid)))
        chosen[p["slug"]] = pick
        recent.append(pick)
    return chosen


def credit_html(photo, lang):
    if photo.get("id", "").startswith("own-"):
        return ""
    word = "Foto" if lang == "es" else "Photo"
    lic = html.escape(photo.get("license", ""))
    if photo.get("license_url"):
        lic = f'<a href="{html.escape(photo["license_url"])}" rel="license noopener" target="_blank">{lic}</a>'
    src = html.escape(photo["source"])
    site = photo.get("site", "wikimedia")
    via = {"wikimedia": ", via Wikimedia Commons", "flickr": ", via Flickr", "pixabay": " / Pixabay"}.get(site, "")
    if site == "pixabay":
        return (f'<p class="photo-credit">{word}: <a href="{src}" rel="noopener" target="_blank">'
                f'{html.escape(photo.get("author", ""))}</a> / Pixabay</p>')
    return (f'<p class="photo-credit">{word}: <a href="{src}" rel="noopener" target="_blank">'
            f'{html.escape(photo.get("author", ""))}</a>, {lic}{via}</p>')


def inline_html(ph, lang, depth):
    cred = credit_html(ph, lang)
    cred = re.sub(r'^<p class="photo-credit">|</p>$', "", cred)
    cap = f"<figcaption>{cred}</figcaption>" if cred else ""
    return (f'<figure class="post-inline-photo"><img src="{"../" * depth}{ph["file"]}" alt="" loading="lazy" '
            f'width="1280" height="720">{cap}</figure>\n')


def add_inline(t, ph, lang, depth):
    """second photo partway down the article: before the 3rd section heading (or the 2nd)"""
    t = re.sub(r'<figure class="post-inline-photo">.*?</figure>\n', "", t, flags=re.S)
    if not ph:
        return t
    m = re.search(r'<article class="prose post">(.*?)</article>', t, flags=re.S)
    if not m:
        return t
    heads = [h.start() for h in re.finditer(r"<h2>", m.group(1))]
    if len(heads) < 2:
        return t
    at = m.start(1) + heads[2 if len(heads) >= 4 else 1]
    return t[:at] + inline_html(ph, lang, depth) + t[at:]


def patch_post(path, photo, share_url, lang, depth, inline=None):
    t = path.read_text(encoding="utf-8")
    t = add_inline(t, inline, lang, depth)
    img = "../" * depth + photo["file"]
    # photo banner on the title area (idempotent)
    t = re.sub(r'<section class="page-hero(?: post-photo-hero)?"(?: style="[^"]*")?>',
               f'<section class="page-hero post-photo-hero" style="--hero:url(\'{img}\')">', t, count=1)
    t = re.sub(r'\s*<p class="photo-credit">.*?</p>', "", t, flags=re.S)
    cred = credit_html(photo, lang)
    if cred:
        t = re.sub(r'(<p class="post-meta">.*?</p>)', lambda m: m.group(1) + "\n      " + cred, t, count=1, flags=re.S)
    # share picture for Facebook/link previews
    t = re.sub(r'(<meta property="og:image" content=")[^"]*', lambda m: m.group(1) + share_url, t, count=1)
    if 'property="og:image:width"' not in t:
        t = t.replace(f'content="{share_url}">', f'content="{share_url}">\n<meta property="og:image:width" content="1200">\n<meta property="og:image:height" content="630">', 1)
    t = re.sub(r'("@type": "BlogPosting".*?"image": ")[^"]*', lambda m: m.group(1) + share_url, t, count=1, flags=re.S)
    path.write_text(t, encoding="utf-8")


def patch_index(path, cards, depth, alts=None):
    t = path.read_text(encoding="utf-8")
    t = re.sub(r'\s*<img class="post-card-img"[^>]*>', "", t)
    def add(m):
        href = m.group(1)
        slug = href.strip("/").split("/")[-1]
        if slug not in cards:
            return m.group(0)
        return m.group(0) + f'\n          <img class="post-card-img" src="{"../" * depth}{cards[slug]}" alt="{html.escape((alts or {}).get(slug, ""))}" loading="lazy" width="800" height="450">'
    t = re.sub(r'<a class="post-card" href="([^"]+)">', add, t)
    path.write_text(t, encoding="utf-8")


def main():
    photos = load_photos()
    posts = [m for m in (post_meta(f) for f in sorted((ROOT / "blog").glob("*/index.html"))) if m]
    # topic photos found for each post (tools/fetch_post_photos.py) come first
    pp = ROOT / "data" / "post-photos.json"
    topic = json.loads(pp.read_text()) if pp.exists() else {}
    for slug, v in topic.items():
        if (ROOT / v["file"]).exists():
            photos["post-" + slug] = {"id": "post-" + slug, "tags": [], **v}
    for p in posts:
        if not p["force"] and ("post-" + p["slug"]) in photos:
            p["force"] = "post-" + p["slug"]
    chosen = choose(posts, {k: v for k, v in photos.items() if not k.startswith("post-")} | {k: v for k, v in photos.items() if k.startswith("post-")})
    out, en_cards, es_cards = {}, {}, {}
    en_alts, es_alts = {}, {}  # photo descriptions ("alt" / "alt_es" in data/post-photos.json)
    for p in posts:
        ph = photos[chosen[p["slug"]]]
        share = f'{SITE}/blog/{p["slug"]}/share.jpg'
        inline = topic.get(p["slug"], {}).get("inline")
        if inline and not (ROOT / inline["file"]).exists():
            inline = None
        patch_post(p["path"], ph, share, "en", 2, inline)
        en_cards[p["slug"]] = ph["file"]
        en_alts[p["slug"]] = ph.get("alt", "")
        if p["es_url"].startswith(SITE + "/es/blog/"):
            es_path = ROOT / p["es_url"][len(SITE) + 1:] / "index.html"
            if es_path.exists():
                patch_post(es_path, ph, share, "es", 3, inline)
                es_cards[es_path.parent.name] = ph["file"]
                es_alts[es_path.parent.name] = ph.get("alt_es", "")
        out[p["slug"]] = {"photo": ph["file"], "id": ph["id"], "tag": p["tag"], "title": p["title"]}
    patch_index(ROOT / "blog" / "index.html", en_cards, 1, en_alts)
    if (ROOT / "es" / "blog" / "index.html").exists():
        patch_index(ROOT / "es" / "blog" / "index.html", es_cards, 2, es_alts)
    (ROOT / "data" / "_post-photos.json").write_text(json.dumps(out, indent=1, ensure_ascii=False))
    for s, v in out.items():
        print(f"{s:55s} {v['id']}")


if __name__ == "__main__":
    main()
