# Weekly "This Week in Sioux Falls" blog post

A scheduled Claude task writes one original news roundup every week (English + Spanish) and pushes it here.

1. Write the article body HTML for each language (no copying news articles: summarize in our own words, add "what it means for homeowners/buyers", link to the source).
1b. Page titles must be 60 characters or less (Google cuts longer ones off). The headline (`title`) can be longer; then add a short `seo_title` per language, e.g. "Sioux Falls News: Avera Tower, Winter Market (Nov 16)". The script refuses titles that are too long.
1c. Add `"photo_query"` to each post in the config: 2–3 short Pixabay searches separated by " | ", most specific first, describing a PHOTO (things you can see), e.g. "home inspector basement | house inspection | house exterior". No brand or place names Pixabay won't have (no "Raising Cane's", no "Sioux Falls"). The publish step downloads the first good match and uses it for the post's banner, blog card and Facebook/Instagram pictures (falls back to the site's photo library). To force a library photo instead, put `<meta name="post-photo" content="<id>">` in the page.
2. `python3 automation/weekly-news/make_post.py post-config.json` builds both post pages from an existing post template (see `example-post-config.json`).
3. `python3 automation/weekly-news/add_listing.py listing-config.json` adds the cards to `blog/index.html` and `es/blog/index.html` and the URLs to `sitemap.xml` (see `example-listing-config.json`).
4. Commit and push to `main`; GitHub Pages publishes automatically.
