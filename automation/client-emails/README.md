# Animated client emails

Marcos (Dec 28, 2026): no past-client email goes out as plain text. Every one uses an animated header.

1. Write the email as usual, then save ONLY the message as simple HTML in /tmp/body.html: `<p>`, `<ul><li>`, `<a href>`, `<b>`, `<br>`, `<h2>`, with no styles. Start with "Hi <first name>,". Leave out the signature, office address and STOP line, because the script adds them.
2. `python3 automation/client-emails/client_email.py <header> /tmp/body.html /tmp/email.html` (add ` es` at the end for a Spanish email; the header picture stays in English)
3. Send the full contents of /tmp/email.html with Composio Gmail (COMPOSIO_SEARCH_TOOLS, then GMAIL_SEND_EMAIL): is_html=true, include_signature=false, one client per email, never CC/BCC. The built-in Gmail connector removes web pictures, so do not send these with it.
4. Before the first client email of a run, open the picture's address in WebFetch or a browser to confirm it loads, send one to marcosdiaz1@kw.com with "[TEST]" at the start of the subject, and read it back from Gmail to confirm it holds the whole design (picture address, message, STOP line). If it is wrong, fix it before emailing any client.
5. If the design can't be made to work after a real try, do not send plain text. Send nothing and tell Marcos what failed.

Headers (images/email-headers/<name>.gif):
- Quarterly home value: home-value (January), home-value-spring (April), home-value-summer (July), home-value-fall (October)
- Seller check-ins: hello-winter, hello-spring, hello-summer, hello-fall
- January tax + maintenance: home-calendar. March assessment notice: assessment. Home anniversary: anniversary
- Seasonal: winter (Feb), spring (Mar), summer (May), fourth (June), late-summer (Aug), fall (Sep), thanksgiving (Nov), holidays (Dec)

This code is public: never save a client's name, email, address or message in it. Keep those files in /tmp. Never delete a header, because emails already sent still show it.
