"""Download free-to-use photos for the blog from Wikimedia Commons (run by .github/workflows/fetch-photos.yml).

Only CC0 / public domain / CC BY / CC BY-SA photos, landscape, at least 1600 px wide.
Saves images/blog-photos/<id>.jpg (1600 px wide) and adds an entry to data/blog-photos.json
with the credit line each post must show (author + license + link).
Usage: python3 tools/fetch_photos.py data/photo-searches.json
"""
import json, re, sys, html, pathlib, urllib.request, urllib.parse, io, time
from PIL import Image

ROOT = pathlib.Path(__file__).resolve().parent.parent
OUT = ROOT / "images" / "blog-photos"
DB = ROOT / "data" / "blog-photos.json"
UA = {"User-Agent": "605homesearch-blog-photos/1.0 (https://605homesearch.com/)"}
OK_LICENSE = re.compile(r"^(CC0|Public domain|PD|CC BY(-SA)? [0-9.]+)", re.I)


def get(url):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=60) as r:
        return r.read()


def clean(s):
    s = re.sub(r"<[^>]+>", "", html.unescape(s or "")).strip()
    return re.sub(r"\s+", " ", s)


def slug(s):
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")[:60]


def main(cfg_path):
    cfg = json.loads(pathlib.Path(cfg_path).read_text())
    OUT.mkdir(parents=True, exist_ok=True)
    db = json.loads(DB.read_text()) if DB.exists() else []
    have = {p["source"] for p in db}
    rej = ROOT / "data" / "blog-photos-rejected.json"
    if rej.exists():
        have |= {p["source"] for p in json.loads(rej.read_text())}
    for s in cfg["searches"]:
        q = urllib.parse.urlencode({
            "action": "query", "format": "json", "generator": "search", "gsrnamespace": 6,
            "gsrsearch": s["q"] + " filetype:bitmap", "gsrlimit": 30,
            "prop": "imageinfo", "iiprop": "url|size|extmetadata|mime", "iiurlwidth": 1600})
        try:
            data = json.loads(get("https://commons.wikimedia.org/w/api.php?" + q))
        except Exception as e:
            print("search failed", s["q"], e); continue
        pages = sorted((data.get("query") or {}).get("pages", {}).values(), key=lambda p: p.get("index", 99))
        got = 0
        for p in pages:
            if got >= s.get("max", 3):
                break
            ii = (p.get("imageinfo") or [{}])[0]
            if ii.get("mime") != "image/jpeg" or ii.get("width", 0) < 1600 or ii.get("width", 0) < ii.get("height", 0) * 1.2:
                continue
            md = ii.get("extmetadata", {})
            lic = clean(md.get("LicenseShortName", {}).get("value"))
            if not OK_LICENSE.match(lic):
                continue
            src = ii.get("descriptionurl")
            if src in have:
                continue
            author = clean(md.get("Artist", {}).get("value")) or "Unknown"
            if len(author) > 60:
                author = author[:57] + "…"
            title = clean(p.get("title", "")).replace("File:", "")
            pid = slug(s["tag"][0] + "-" + re.sub(r"\.[a-z]+$", "", title, flags=re.I))
            try:
                im = Image.open(io.BytesIO(get(ii["thumburl"]))).convert("RGB")
            except Exception as e:
                print("download failed", title, e); continue
            if im.width < 1200:
                continue
            if im.width > 1600:
                im = im.resize((1600, round(im.height * 1600 / im.width)), Image.LANCZOS)
            im.save(OUT / f"{pid}.jpg", "JPEG", quality=76, optimize=True, progressive=True)
            db.append({"id": pid, "file": f"images/blog-photos/{pid}.jpg", "title": title,
                       "tags": s["tag"], "author": author, "license": lic,
                       "license_url": clean(md.get("LicenseUrl", {}).get("value")), "source": src,
                       "approved": False})
            have.add(src)
            got += 1
            print("saved", pid, "|", lic, "|", author)
            time.sleep(1)
    DB.parent.mkdir(parents=True, exist_ok=True)
    DB.write_text(json.dumps(db, indent=1, ensure_ascii=False))
    print(len(db), "photos in library")


if __name__ == "__main__":
    main(sys.argv[1])
