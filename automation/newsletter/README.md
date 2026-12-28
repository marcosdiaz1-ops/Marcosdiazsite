# Animated market newsletter (English)

Used by the "Monthly market report update" scheduled task for Marcos's English market-update sign-ups.

1. Update the market page first (automation/market-update), so months.json has the new month.
2. Setup: `pip install --break-system-packages pillow cairosvg`; `npm i --prefix /tmp/gs gifsicle` and `export GIFSICLE=/tmp/gs/node_modules/gifsicle/vendor/gifsicle` (keeps pictures small).
3. Copy example-config.json to /tmp/newsletter.json and fill it in:
   - `month_key` = report month (YYYY-MM). `send_month` = month number it goes out (sets the header: snow Dec-Feb, spring/summer lights, fall leaves).
   - `stats` = exactly 4 cards. `to` = the published number, `from` = where the count starts, `fmt` = Python format, `note` = change from last year (under ~26 characters).
   - `intro`, `buyers`, `sellers`, `preheader` = 1-2 plain sentences each, only facts on the market page.
   - `source_url` = the article. `blog` = 0-3 of his English posts.
4. `python3 automation/newsletter/newsletter.py /tmp/newsletter.json /tmp/newsletter-out.html`
   Writes images/newsletter/YYYY-MM/{hero,stats,chart,button}.gif and the email HTML.
5. Look at it at phone width, commit and push the images, and wait until they load on the live site before sending.
   Never change or delete an older month's pictures: emails already sent still use them.

The first frame of each picture shows the finished numbers, because some Outlook versions freeze GIFs.
Send with Composio Gmail (the built-in Gmail connector strips web pictures), with is_html=true and include_signature=false.

Keep a copy of each month's finished email at automation/newsletter/emails/YYYY-MM.html, so the exact version Marcos approved is the one that gets sent.

newsletter.py writes two versions: the sign-up version (YYYY-MM.html) and a past-client version (YYYY-MM-clients.html). They are identical except for the "You're getting this because..." line. Keep both in automation/newsletter/emails/. Never write anyone's name or email address in this folder (the code is public).
