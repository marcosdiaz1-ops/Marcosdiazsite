# Weekly "This Week in Sioux Falls" blog post

A scheduled Claude task writes one original news roundup every week (English + Spanish) and pushes it here.

1. Write the article body HTML for each language (no copying news articles: summarize in our own words, add "what it means for homeowners/buyers", link to the source).
1b. Page titles must be 60 characters or less (Google cuts longer ones off). The headline (`title`) can be longer; then add a short `seo_title` per language, e.g. "Sioux Falls News: Avera Tower, Winter Market (Nov 16)". The script refuses titles that are too long.
1c. Add `"photo_query"` to each post in the config: 2–3 short Pixabay searches separated by " | ", most specific first, describing a PHOTO (things you can see), e.g. "home inspector basement | house inspection | house exterior". No brand or place names Pixabay won't have (no "Raising Cane's", no "Sioux Falls"). The publish step downloads the first good match and uses it for the post's banner, blog card and Facebook/Instagram pictures (falls back to the site's photo library). To force a library photo instead, put `<meta name="post-photo" content="<id>">` in the page.
1d. Start each article (EN and ES) with a Key takeaways box, right at the top of the article HTML:
   `<div class="takeaways"><p class="takeaways-title">Key takeaways</p><ul><li>…</li></ul></div>` (Spanish title: "Lo más importante"). 3–4 short bullets with the post's most useful facts, one line each, same facts as the article. The publish step also adds a second photo partway down the post automatically (the next Pixabay match).
1e. GUIDE posts (not the weekly news): write most H2 headings as the question people type into Google or ask an AI assistant, naming the topic (e.g. "How much earnest money do I need in Sioux Falls?"). Right under each question, answer it directly in one 40–60 word paragraph that makes sense on its own, then add details or bullets. Same in Spanish.
1f. Research tip: if fetching a news site's page fails with PROVENANCE_REQUIRED, the address wasn't in a search result yet. Run WebSearch for the story or the site's name first, then fetch the exact links the search returns. Don't give up on a week until you've tried this for every source.
2. `python3 automation/weekly-news/make_post.py post-config.json` builds both post pages from an existing post template (see `example-post-config.json`).
3. `python3 automation/weekly-news/add_listing.py listing-config.json` adds the cards to `blog/index.html` and `es/blog/index.html` and the URLs to `sitemap.xml` (see `example-listing-config.json`).
4. Commit and push to `main`; GitHub Pages publishes automatically.
