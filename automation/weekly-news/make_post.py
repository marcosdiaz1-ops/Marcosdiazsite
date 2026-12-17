import re, sys, json, pathlib
def short_title(title, seo_title=None):
    # Google shows about 60 characters: use seo_title if given, add the name only when it fits
    s = seo_title or title
    if len(s + ' | Marcos Diaz') <= 60: s += ' | Marcos Diaz'
    assert len(s) <= 60, f'page title over 60 characters, add a shorter "seo_title": {s}'
    return s

# Internal links: every weekly post points readers (and Google) to the in-depth guides
GUIDES_EN = ('<div class="post-guides"><h2>Helpful guides for Sioux Falls buyers and sellers</h2><ul>'
  '<li><a href="/new-construction-sioux-falls/">Buying a new construction home in Sioux Falls</a></li>'
  '<li><a href="/blog/first-time-home-buyer-guide-sioux-falls/">First-time home buyer guide</a></li>'
  '<li><a href="/blog/va-home-loans-sioux-falls/">VA home loans in Sioux Falls</a></li>'
  '<li><a href="/blog/homeowners-insurance-south-dakota/">Homeowners insurance in South Dakota</a></li>'
  '<li><a href="/home-value/">What is my home worth?</a></li></ul></div>')
GUIDES_ES = ('<div class="post-guides"><h2>Guías útiles para comprar o vender en Sioux Falls</h2><ul>'
  '<li><a href="/es/construccion-nueva-sioux-falls/">Comprar una casa nueva en Sioux Falls</a></li>'
  '<li><a href="/es/blog/guia-comprar-primera-casa-sioux-falls/">Guía para comprar su primera casa</a></li>'
  '<li><a href="/es/blog/prestamos-va-sioux-falls/">Préstamos VA en Sioux Falls</a></li>'
  '<li><a href="/es/blog/seguro-de-casa-dakota-del-sur/">Seguro de casa en Dakota del Sur</a></li>'
  '<li><a href="/es/valor-de-casa/">¿Cuánto vale mi casa?</a></li></ul></div>')

def add_guides(article_html, lang):
    if 'post-guides' in article_html: return article_html
    return article_html.rstrip() + '\n' + (GUIDES_ES if lang == 'es' else GUIDES_EN)

def build(template, out, slug_url, alt_en, alt_es, title, desc, date_iso, date_human, tag, crumbs_blog, other_link_html, article_html, lang, seo_title=None, photo_query=None):
    t = pathlib.Path(template).read_text()
    page_title = short_title(title, seo_title)
    # head
    t = re.sub(r"<title>.*?</title>", f"<title>{page_title}</title>", t, flags=re.S)
    t = re.sub(r'(<meta name="description" content=")[^"]*', lambda m: m.group(1)+desc, t)
    # photo search for this post (tools/fetch_post_photos.py finds a Pixabay photo at publish)
    t = re.sub(r'\n<meta name="(?:photo-query|post-photo)" content="[^"]*">', "", t)
    if photo_query:
        t = re.sub(r'(<meta name="description" content="[^"]*">)', lambda m: m.group(1)+'\n<meta name="photo-query" content="'+photo_query.replace('"', "'")+'">', t, count=1)
    t = re.sub(r'(<meta property="og:title" content=")[^"]*', lambda m: m.group(1)+title+" | Marcos Diaz", t)
    t = re.sub(r'(<meta property="og:description" content=")[^"]*', lambda m: m.group(1)+desc, t)
    t = re.sub(r'(<meta property="og:url" content=")[^"]*', lambda m: m.group(1)+slug_url, t)
    t = re.sub(r'(<link rel="canonical" href=")[^"]*', lambda m: m.group(1)+slug_url, t)
    t = re.sub(r'(<link rel="alternate" hreflang="en" href=")[^"]*', lambda m: m.group(1)+alt_en, t)
    t = re.sub(r'(<link rel="alternate" hreflang="es" href=")[^"]*', lambda m: m.group(1)+alt_es, t)
    t = re.sub(r'(<link rel="alternate" hreflang="x-default" href=")[^"]*', lambda m: m.group(1)+alt_en, t)
    ld = {"@context":"https://schema.org","@type":"BlogPosting","headline":title,"description":desc,"inLanguage":lang,"datePublished":date_iso,"dateModified":date_iso,"mainEntityOfPage":slug_url,"image":"https://605homesearch.com/images/og-image.jpg","author":{"@type":"Person","@id":"https://605homesearch.com/about/#marcos","name":"Marcos Diaz","url":("https://605homesearch.com/es/sobre-mi/" if lang=="es" else "https://605homesearch.com/about/")},"publisher":{"@type":"Organization","name":"Marcos Diaz, Keller Williams Realty Sioux Falls","logo":{"@type":"ImageObject","url":"https://605homesearch.com/images/og-image.jpg"}}}
    t = re.sub(r'<script type="application/ld\+json">\{"@context": "https://schema.org", "@type": "BlogPosting".*?</script>', lambda m: '<script type="application/ld+json">'+json.dumps(ld, ensure_ascii=False)+'</script>', t, flags=re.S)
    # language switch link in header (points to other-language post)
    other = alt_es if lang=="en" else alt_en
    rel_other = other.replace("https://605homesearch.com/", "../../" if lang=="en" else "../../../")
    t = re.sub(r'(<a href=")[^"]*(" class="lang")', lambda m: m.group(1)+rel_other+m.group(2), t, count=1)
    # hero
    t = re.sub(r'<p class="post-tag">.*?</p>', f'<p class="post-tag">{tag}</p>', t, count=1, flags=re.S)
    t = re.sub(r'<h1 class="post-title">.*?</h1>', f'<h1 class="post-title">{title}</h1>', t, count=1, flags=re.S)
    t = re.sub(r'<p class="post-meta">.*?</p>', f'<p class="post-meta">{other_link_html.format(date=date_human)}</p>', t, count=1, flags=re.S)
    # article
    article_html = add_guides(article_html, lang)
    t = re.sub(r'<article class="prose post">.*?</article>', lambda m: '<article class="prose post">\n'+article_html.strip()+'\n        </article>', t, count=1, flags=re.S)
    pathlib.Path(out).parent.mkdir(parents=True, exist_ok=True)
    pathlib.Path(out).write_text(t)
if __name__=="__main__":
    cfg = json.loads(pathlib.Path(sys.argv[1]).read_text())
    for p in cfg["posts"]:
        p["article_html"] = pathlib.Path(p.pop("article_file")).read_text()
        build(**p)
