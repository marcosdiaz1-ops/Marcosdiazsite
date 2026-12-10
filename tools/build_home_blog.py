# Copies the 3 newest blog cards from blog/index.html (and es/blog/index.html) into the
# homepage "Latest from the blog" section, so the saved page (what Google sees) is never stale.
# The small script on the homepage still refreshes the cards in the browser too.
# Runs during every publish, after build_blog_photos.py (so cards include their photos).
import os, re
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

def cards(blog_html, base):
    out = []
    for m in re.finditer(r'<a class="post-card" href="([^"]+)">(.*?)</a>', blog_html, re.S):
        href, inner = m.groups()
        if not re.match(r'(/|https?:)', href): href = base + href
        inner = inner.replace('src="../images/', 'src="images/').replace('src="../../images/', 'src="../images/')
        inner = re.sub(r'<h2>(.*?)</h2>', r'<h3>\1</h3>', inner, flags=re.S)
        out.append(f'<a class="post-card" href="{href}">{inner}</a>')
        if len(out) == 3: break
    return out

def run(home, blog, base):
    hp, bp = os.path.join(ROOT, home), os.path.join(ROOT, blog)
    h, b = open(hp, encoding='utf-8').read(), open(bp, encoding='utf-8').read()
    cs = cards(b, base)
    if len(cs) < 3: return
    m = re.search(r'(<div class="post-list" id="homeBlog"[^>]*>)(.*?)(\n      </div>\n      <p class="home-blog-all">)', h, re.S)
    if not m: print('homeBlog not found in', home); return
    new = m.group(1) + '\n        ' + '\n        '.join(cs) + m.group(3)
    open(hp, 'w', encoding='utf-8').write(h[:m.start()] + new + h[m.end():])
    print(home, 'blog cards updated')

run('index.html', 'blog/index.html', 'blog/')
run('es/index.html', 'es/blog/index.html', 'blog/')
