"""Find a topic photo for each blog post from Pixabay (pixabay.com) — free for business use under
the Pixabay Content License, no credit required (we show a small "Photo: <name> / Pixabay" anyway).
Needs the PIXABAY_API_KEY secret (set in GitHub → Settings → Secrets → Actions).
Pixabay's API rules: download the photos to our own server (we do), don't hotlink.

For every English post in blog/ that has no entry in data/post-photos.json yet:
  - search Pixabay with the post's <meta name="photo-query" content="..."> (one or more
    searches separated by "|", tried in order), or, if the post has none, words from its title;
  - keep wide, large photos; download the best one to images/blog-photos/posts/<slug>.jpg;
  - record the credit (creator, license, link) in data/post-photos.json.
build_blog_photos.py then uses that photo for the post (banner, blog card, Facebook/Instagram
pictures). Posts with no usable result fall back to the photo library.
Runs in .github/workflows/deploy.yml ("photos" job), which commits the new photo.

Review mode: python3 tools/fetch_post_photos.py --candidates <slug> "<query>"  saves up to 8
candidates to /tmp/candidates/<slug>/ and prints their credits.
"""
import json, os, re, sys, html, io, pathlib, urllib.request, urllib.parse, time
from PIL import Image

ROOT = pathlib.Path(__file__).resolve().parent.parent
DB = ROOT / "data" / "post-photos.json"
OUT = ROOT / "images" / "blog-photos" / "posts"
UA = {"User-Agent": "605homesearch-blog-photos/1.0 (https://605homesearch.com/)"}
STOP = {"sioux", "falls", "south", "dakota", "sd", "the", "a", "an", "and", "for", "of", "in", "to",
        "what", "your", "you", "this", "week", "new", "simple", "guide", "should", "know", "s"}


def get(url):
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=60) as r:
        return r.read()


def search(q, n=20):
    key = os.environ.get("PIXABAY_API_KEY", "")
    if not key:
        print("  no PIXABAY_API_KEY set; skipping")
        return []
    time.sleep(1)
    url = "https://pixabay.com/api/?" + urllib.parse.urlencode({
        "key": key, "q": q[:100], "image_type": "photo", "orientation": "horizontal",
        "safesearch": "true", "min_width": 1600, "per_page": n, "order": "popular"})
    try:
        hits = json.loads(get(url)).get("hits", [])
    except Exception as e:
        print("  search failed:", q, type(e).__name__)
        return []
    return [{"url": h["largeImageURL"], "width": 1280, "height": round(1280 * h["imageHeight"] / h["imageWidth"]),
             "creator": h.get("user"), "foreign_landing_url": h.get("pageURL"), "tags": h.get("tags", ""),
             "title": h.get("tags", "")} for h in hits]


def credit(r):
    return {"author": (r.get("creator") or "Pixabay")[:60], "license": "Pixabay License",
            "license_url": "https://pixabay.com/service/license-summary/", "source": r.get("foreign_landing_url"),
            "site": "pixabay", "title": (r.get("title") or "")[:120]}


def download(r):
    w, h = r.get("width") or 0, r.get("height") or 0
    if w and h and (w < 1200 or w < h * 1.2):
        return None
    try:
        im = Image.open(io.BytesIO(get(r["url"]))).convert("RGB")
    except Exception as e:
        print("  download failed:", e)
        return None
    if im.width < 1200 or im.width < im.height * 1.2:
        return None
    if im.width > 1600:
        im = im.resize((1600, round(im.height * 1600 / im.width)), Image.LANCZOS)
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
            got = []
            for r in search(q):
                if (r.get("foreign_landing_url") or r.get("url")) in used:
                    continue
                im = download(r)
                if im:
                    got.append((r, im))
                    if len(got) == 2:
                        break
                time.sleep(.5)
            if got:
                r, im = got[0]
                f = OUT / f"{p['slug']}.jpg"
                im.save(f, "JPEG", quality=76, optimize=True, progressive=True)
                db[p["slug"]] = {"file": f"images/blog-photos/posts/{f.name}", "query": q, **credit(r)}
                used.add(db[p["slug"]]["source"])
                if len(got) > 1:  # second photo, shown partway down the post
                    r2, im2 = got[1]
                    f2 = OUT / f"{p['slug']}-2.jpg"
                    im2.save(f2, "JPEG", quality=76, optimize=True, progressive=True)
                    db[p["slug"]]["inline"] = {"file": f"images/blog-photos/posts/{f2.name}", **credit(r2)}
                    used.add(db[p["slug"]]["inline"]["source"])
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
