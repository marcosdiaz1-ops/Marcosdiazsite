# Site build tools (not published)

- `build_pages.py` – privacy, area, market, home value and review pages (EN + ES)
- `build_es.py` – builds `es/index.html` from `index.html`
- `build_blog.py` – blog index + posts from `blog_posts.py`, updates `sitemap.xml`
- `lender.py` – preferred lender card

## Add a blog post
1. Append a new dict to `POSTS` in `blog_posts.py` (newest date shows first).
2. `python3 tools/build_blog.py`
3. Commit and push to `main`; GitHub Actions publishes to 605homesearch.com.

- `build_guides.py` + `guides_content.py`: build the 6 free-guide PDFs into guides/files/ (needs `python3 -m http.server 8766` running).
- `build_guide_pages.py`: builds /guides/ and /es/guias/ download pages (lead form) and adds them to the sitemap.
- `news.py`: monthly market-update signup band, added to every generated page by `page()` (pass news=False to skip) and to the homepage.
- `build_dpa.py`: down payment assistance pages (/down-payment-assistance/, /es/ayuda-pago-inicial/).
- Area pages: "See homes for sale" buttons use `town_search()` in build_pages.py (KW map search framed on each town).
- `build_resources.py`: ITIN mortgage and low-credit pages (EN + ES, Spanish-first SEO), with FAQPage schema.

- `go_live_search.py`: when RASE approves, makes the new map/photo search the real Search Homes page (EN + ES). `--undo` puts the old page back.
- `build_listing_pages.py`: Google-friendly pages for every home (/homes/...) and town (/homes-for-sale/, /es/casas-en-venta/), built from the MLS feed during each publish and every 4 hours. Off until go-live (data/listing-pages-on).
- `build_town_market.py`: live "housing market right now" section and two FAQ questions on each town page (areas/, es/areas/), from the homes for sale in the MLS feed. Runs during every publish after go-live, so the numbers refresh every 4 hours. Test offline with LISTINGS_FILE=sample.json.
- `build_feed.py`: RSS feeds `blog/feed.xml` and `es/blog/feed.xml`, built from the post pages during each publish. Zapier watches the English feed and shares each new post to Marcos's Facebook Page.
- `build_social_images.py`: a branded 1080x1080 picture `blog/<slug>/social.jpg` for every English post (fonts in `tools/fonts/`), built during each publish before the feed. The feed uses it as each post's image; Zapier posts it to Instagram.
- `build_blog_photos.py`: gives every blog post a photo at publish: photo banner on the post (EN + ES, with credit), photo on each blog card, and og:image = the post's `share.jpg`. Photos = approved entries in `data/blog-photos.json` (free Wikimedia Commons photos, credited) + Marcos's own photos. Picked by keywords in the title/tag; no repeats within 8 posts; force one with `<meta name="post-photo" content="<id>">`.
- `fetch_photos.py` + `.github/workflows/fetch-photos.yml`: adds more photos to the library (searches in `data/photo-searches.json`). New photos come in with `"approved": false`; review them and set `true` (or delete) before they're used. Rejected sources are listed in `data/blog-photos-rejected.json`.
- `build_social_images.py` now makes two pictures per post from its photo: `social.jpg` (1080x1080, Instagram/feed) and `share.jpg` (1200x630, Facebook link preview).
