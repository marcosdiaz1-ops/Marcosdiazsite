"""Find a topic photo for each blog post from Openverse (openverse.org) — free photos licensed
for business use (CC0, public domain, CC BY, CC BY-SA; never NonCommercial or NoDerivatives).

For every English post in blog/ that has no entry in data/post-photos.json yet:
  - search Openverse with the post's <meta name="photo-query" content="..."> (one or more
    searches separated by "|", tried in order), or, if the post has none, words from its title;
  - keep wide, large photos; download the best one to images/blog-photos/posts/<slug>.jpg;
  - record the credit (creator, license, link) in data/post-photos.json.
build_blog_photos.py then uses that photo for the post (banner, blog card, Facebook/Instagram
pictures). Posts with no usable result fall back to the photo library.
Runs in .github/workflows/deploy.yml ("photos" job), which commits the new photo.

Review mode: python3 tools/fetch_post_photos.py --candidates <slug> "<query>"  saves up to 8
candidates to /tmp/candidates/<slug>/ and prints their credits.
"""
import json, re, sys, html, io, pathlib, urllib.request, urllib.parse, time
from PIL import Image

ROOT = pathlib.Path(__file__).resolve().parent.parent
DB = ROOT / "data" / "post-photos.json"
OUT = ROOT / "images" / "blog-photos" / "posts"
UA = {"User-Agent": "605homesearch-blog-photos/1.0 (https://605homesearch.com/)"}
LICENSES = "cc0,pdm,by,by-sa"
STOP = {"sioux", "falls", "south", "dakota", "sd", "the", "a", "an", "and", "for", "of", "in", "to",
        "what", "your", "you", "this", "week", "new", "simple", "guide", "should", "know", "s"}


def get(url):
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=60) as r:
        return r.read()


def search(q, n=20):
    time.sleep(4)  # Openverse limits anonymous requests
    url = "https://api.openverse.org/v1/images/?" + urllib.parse.urlencode({
        "q": q, "license": LICENSES, "aspect_ratio": "wide", "size": "large",
        "mature": "false", "page_size": n})
    try:
        return json.loads(get(url)).get("results", [])
    except Exception as e:
        print("  search failed:", q, e)
        return []


def credit(r):
    lic = r.get("license", "")
    name = {"cc0": "CC0", "pdm": "Public domain"}.get(lic, f"CC {lic.upper()} {r.get('license_version') or ''}".strip())
    return {"author": (r.get("creator") or "Unknown")[:60], "license": name,
            "license_url": r.get("license_url") or "", "source": r.get("foreign_landing_url") or r.get("url"),
            "site": r.get("source") or r.get("provider") or "", "title": (r.get("title") or "")[:120]}


def download(r):
    w, h = r.get("width") or 0, r.get("height") or 0
    if w and h and (w < 1200 or w < h * 1.25):
        return None
    try:
        im = Image.open(io.BytesIO(get(r["url"]))).convert("RGB")
    except Exception as e:
        print("  download failed:", e)
        return None
    if im.width < 1200 or im.width < im.height * 1.25:
        return None
    if im.width > 1800:
        im = im.resize((1800, round(im.height * 1800 / im.width)), Image.LANCZOS)
    return im


def post_info(page):
    t = page.read_text(encoding="utf-8")
    if '"@type": "BlogPosting"' not in t and '"@type":"BlogPosting"' not in t:
        return None
    d = re.search(r'"datePublished": "([0-9-]{10})', t)
    if d and d.group(1) < "2026-11-30":
        return None  # posts before this were given hand-picked photos
    m = re.search(r'<meta name="photo-query" content="([^"]+)"', t)
    title = re.search(r'"headline": "([^"]+)"', t)
    title = html.unescape(title.group(1)) if title else page.parent.name.replace("-", " ")
    if m:
        queries = [q.strip() for q in html.unescape(m.group(1)).split("|") if q.strip()]
    else:
        words = [w for w in re.findall(r"[a-z']+", re.sub(r"\(.*?\)", "", title.lower())) if w not in STOP]
        queries = [" ".join(words[:4]), " ".join(words[:2]), "house"]
    return {"slug": page.parent.name, "queries": queries}


def main():
    db = json.loads(DB.read_text()) if DB.exists() else {}
    used = {v["source"] for v in db.values()}
    OUT.mkdir(parents=True, exist_ok=True)
    changed = False
    for page in sorted((ROOT / "blog").glob("*/index.html")):
        p = post_info(page)
        if not p or p["slug"] in db:
            continue
        print("post:", p["slug"], p["queries"])
        for q in p["queries"]:
            pick = None
            for r in search(q):
                if (r.get("foreign_landing_url") or r.get("url")) in used:
                    continue
                im = download(r)
                if im:
                    pick = (r, im)
                    break
                time.sleep(.5)
            if pick:
                r, im = pick
                f = OUT / f"{p['slug']}.jpg"
                im.save(f, "JPEG", quality=82, optimize=True, progressive=True)
                db[p["slug"]] = {"file": f"images/blog-photos/posts/{f.name}", "query": q, **credit(r)}
                used.add(db[p["slug"]]["source"])
                changed = True
                print("  ->", q, "|", db[p["slug"]]["license"], "|", db[p["slug"]]["author"])
                break
        else:
            print("  no usable photo; will use the photo library")
    if changed:
        DB.write_text(json.dumps(db, indent=1, ensure_ascii=False))


def candidates(slug, q):
    d = pathlib.Path("/tmp/candidates") / slug
    d.mkdir(parents=True, exist_ok=True)
    n = 0
    for r in search(q):
        im = download(r)
        if not im:
            continue
        im.save(d / f"{n}.jpg", "JPEG", quality=80)
        (d / f"{n}.json").write_text(json.dumps({"query": q, **credit(r)}, ensure_ascii=False))
        print(slug, n, credit(r)["license"], credit(r)["title"][:60])
        n += 1
        if n >= 8:
            break


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "--candidates":
        candidates(sys.argv[2], sys.argv[3])
    else:
        main()
