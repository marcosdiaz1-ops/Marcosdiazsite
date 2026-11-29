"""Build RSS feeds for the blog so new posts can be shared automatically (e.g. Zapier -> Facebook Page).

Writes blog/feed.xml (English) and es/blog/feed.xml (Spanish) from the post pages themselves,
so every new post that lands in blog/<slug>/index.html shows up in the feed with no extra step.
Runs during publish (.github/workflows/deploy.yml).
"""
import json, re, pathlib, datetime, html
from email.utils import format_datetime

SITE = "https://605homesearch.com"
ROOT = pathlib.Path(__file__).resolve().parent.parent


def meta(t, prop):
    m = re.search(r'<meta (?:property|name)="%s" content="([^"]*)"' % re.escape(prop), t)
    return html.unescape(m.group(1)) if m else ""


def post_info(path):
    t = path.read_text(encoding="utf-8")
    ld = None
    for block in re.findall(r'<script type="application/ld\+json">(.*?)</script>', t, flags=re.S):
        try:
            d = json.loads(block)
        except Exception:
            continue
        if isinstance(d, dict) and d.get("@type") == "BlogPosting":
            ld = d
            break
    if not ld or not ld.get("datePublished"):
        return None
    url = meta(t, "og:url") or ld.get("mainEntityOfPage") or ""
    if not url.startswith(SITE):
        return None
    d = datetime.date.fromisoformat(ld["datePublished"][:10])
    # 8 AM Central (14:00 UTC) so the date never shifts a day
    when = datetime.datetime(d.year, d.month, d.day, 14, 0, tzinfo=datetime.timezone.utc)
    return {
        "title": ld.get("headline") or meta(t, "og:title"),
        "desc": ld.get("description") or meta(t, "description"),
        "url": url,
        "image": meta(t, "og:image") or ld.get("image") or "",
        # branded square picture made by build_social_images.py (used for Instagram)
        "social": url + "social.jpg" if (path.parent / "social.jpg").exists() else "",
        "social_len": (path.parent / "social.jpg").stat().st_size if (path.parent / "social.jpg").exists() else 0,
        "date": when,
    }


def build(blog_dir, feed_url, page_url, title, desc, lang):
    posts = [p for p in (post_info(f) for f in sorted(blog_dir.glob("*/index.html"))) if p]
    posts.sort(key=lambda p: (p["date"], p["url"]), reverse=True)
    e = lambda s: html.escape(s or "", quote=True)
    items = []
    for p in posts[:30]:
        pic, size = (p["social"], p["social_len"]) if p["social"] else (p["image"], 0)
        img = f'\n      <enclosure url="{e(pic)}" type="image/jpeg" length="{size}"/>\n      <media:content url="{e(pic)}" medium="image"/>' if pic else ""
        items.append(f"""    <item>
      <title>{e(p["title"])}</title>
      <link>{e(p["url"])}</link>
      <guid isPermaLink="true">{e(p["url"])}</guid>
      <pubDate>{format_datetime(p["date"])}</pubDate>
      <description>{e(p["desc"])}</description>{img}
    </item>""")
    last = format_datetime(posts[0]["date"]) if posts else format_datetime(datetime.datetime.now(datetime.timezone.utc))
    xml = f"""<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0" xmlns:atom="http://www.w3.org/2005/Atom" xmlns:media="http://search.yahoo.com/mrss/">
  <channel>
    <title>{e(title)}</title>
    <link>{page_url}</link>
    <description>{e(desc)}</description>
    <language>{lang}</language>
    <lastBuildDate>{last}</lastBuildDate>
    <atom:link href="{feed_url}" rel="self" type="application/rss+xml"/>
{chr(10).join(items)}
  </channel>
</rss>
"""
    (blog_dir / "feed.xml").write_text(xml, encoding="utf-8")
    print(f"{feed_url}: {len(posts)} posts")


if __name__ == "__main__":
    build(ROOT / "blog", f"{SITE}/blog/feed.xml", f"{SITE}/blog/",
          "Marcos Diaz | Sioux Falls Real Estate Blog",
          "Sioux Falls home buying, selling and local news from Marcos Diaz, Keller Williams Realty Sioux Falls.", "en-us")
    build(ROOT / "es" / "blog", f"{SITE}/es/blog/feed.xml", f"{SITE}/es/blog/",
          "Marcos Diaz | Blog de bienes raíces en Sioux Falls",
          "Consejos para comprar y vender casa y noticias de Sioux Falls, de Marcos Diaz, Keller Williams Realty Sioux Falls.", "es-us")
