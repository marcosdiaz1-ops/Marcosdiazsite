"""Google-friendly listing pages, built from the live RASE feed every time the site publishes.

Runs inside .github/workflows/deploy.yml (never committed), only after the new search is live
(the file data/listing-pages-on exists; tools/go_live_search.py creates it).

Makes, from every active listing the feed allows on the internet:
  /homes/<address>-<mlsId>/  and  /es/casas/<address>-<mlsId>/      one page per home (EN + ES)
  /homes-for-sale/<town>/    and  /es/casas-en-venta/<town>/        town pages
     .../<town>/under-300k/, .../<town>/3-bedrooms/                  price and bedroom pages per town
  /homes-for-sale/acreage/, new-construction/, condos-townhomes/, under-300k/ ...   area-wide searches
  /homes-for-sale/neighborhoods/<name>/, /homes-for-sale/school-districts/<name>/
  (every page in English and Spanish; Spanish pages live under /es/casas-en-venta/)
  /homes-sitemap.xml (+ a line in robots.txt) so Google finds them
and points the "See homes for sale" buttons on the area pages at the new town pages.

Test without the feed:  LISTINGS_FILE=sample.json python3 tools/build_listing_pages.py
"""
import os, re, sys, json, html, datetime, urllib.request, urllib.error, urllib.parse, io, contextlib
from collections import defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if HERE not in sys.path: sys.path.insert(0, HERE)
# Reuse the site's page shell (menu, footer, legal lines) from build_pages.py without running the rest of it
_src = open(os.path.join(HERE, 'build_pages.py')).read().split('# ---------------- PRIVACY (EN)')[0]
_quiet = {'__file__': os.path.join(HERE, 'build_pages.py')}
exec(_src, _quiet)
_page_raw = _quiet['page']
def _page(*a, **k):
    with contextlib.redirect_stdout(io.StringIO()): _page_raw(*a, **k)
_quiet['SEARCH'] = '/search/'

SITE = 'https://605homesearch.com'
API = os.environ.get('LISTINGS_API', 'https://listings.605homesearch.com')
BOOK = 'https://calendly.com/marcosdiaz1-kw/home-showing'
MAX_TOWN_CARDS = 60
ALERTS_URL = 'https://script.google.com/macros/s/AKfycbxklqP-b5JNN1e2hsuwLXQvC0P6_4ZmJBORJLDojLWMwqWiUx5JFn0oiKDVXvu4c-6-/exec'
DPA_LIMIT = 410000  # South Dakota Housing "Give Me Five" purchase price limit
try:
    RATE = float(json.load(open(os.path.join(ROOT, 'data/rate.json')))['rate'])
except Exception:
    RATE = 7.25
DOWN, INS_YR, TAX_PCT = 0.05, 1800, 0.012  # same defaults as the homepage payment calculator

def payment(h):
    """Estimated monthly payment: 5% down, 30-year fixed at this week's average rate, taxes, insurance, HOA."""
    price = h.get('listPrice') or 0
    if not price: return 0
    loan, r, n = price * (1 - DOWN), RATE / 100 / 12, 360
    pi = loan * r / (1 - (1 + r) ** -n)
    tx = (h.get('tax') or {}).get('taxAnnualAmount') or price * TAX_PCT
    ass = h.get('association') or {}
    fee, fq = ass.get('fee') or 0, str(ass.get('frequency') or 'monthly').lower()
    hoa = fee / 12 if 'ann' in fq or 'year' in fq else fee / 3 if 'quarter' in fq else fee
    return int(round((pi + tx / 12 + INS_YR / 12 + hoa) / 10.0) * 10)

def pay_note(es=False):
    if es:
        return (f'Estimado con 5% de pago inicial y préstamo fijo a 30 años al {RATE}% (promedio nacional de esta semana, Freddie Mac); '
                'incluye impuestos, seguro y cuota HOA si hay. No es una oferta de préstamo ni la APR. Su tasa, APR y pago serán diferentes.')
    return (f'Estimate assumes 5% down and a 30-year fixed loan at {RATE}% (this week’s national average, Freddie Mac), plus taxes, '
            'insurance and any HOA. Not a loan offer or APR. Your rate, APR and payment will be different.')

def is_dpa(h):
    ty = str((h.get('property') or {}).get('type') or '')
    return bool(h.get('listPrice')) and h['listPrice'] <= DPA_LIMIT and not re.search(r'LND|land|MLF|multi', ty, re.I)
e = lambda s: html.escape(str(s if s is not None else ''), quote=True)
money = lambda n: '${:,.0f}'.format(n) if n else ''

# Towns with an area page on the site: feed city name -> (page slug, area page slug)
TOWNS = {
    'Sioux Falls': ('sioux-falls-sd', 'sioux-falls'), 'Tea': ('tea-sd', 'tea'), 'Harrisburg': ('harrisburg-sd', 'harrisburg'),
    'Brandon': ('brandon-sd', 'brandon'), 'Dell Rapids': ('dell-rapids-sd', 'dell-rapids'), 'Garretson': ('garretson-sd', 'garretson'), 'Hartford': ('hartford-sd', 'hartford'),
    'Crooks': ('crooks-sd', 'crooks'), 'Lennox': ('lennox-sd', 'lennox'), 'Canton': ('canton-sd', 'canton'),
    'Baltic': ('baltic-sd', 'baltic'),
}
AREA_TO_TOWN = {'sioux-falls': 'sioux-falls-sd', 'southwest-sioux-falls': 'sioux-falls-sd', 'southeast-sioux-falls': 'sioux-falls-sd',
                'tea': 'tea-sd', 'harrisburg': 'harrisburg-sd', 'brandon': 'brandon-sd', 'dell-rapids': 'dell-rapids-sd', 'garretson': 'garretson-sd',
                'hartford': 'hartford-sd', 'crooks': 'crooks-sd', 'lennox': 'lennox-sd', 'canton': 'canton-sd', 'baltic': 'baltic-sd'}

# Town guide pages (/areas/<town>.html) are merged into the town "homes for sale" pages: the guide sections
# (at a glance, live market, living there, around town, schools, FAQ) are copied onto /homes-for-sale/<town>-sd/,
# and the old guide URL forwards there (Cloudflare redirect rule + a forwarding page left in its place).
# Southwest/Southeast Sioux Falls guides stay as their own pages (no matching town page).
MERGED = {a: t for a, t in AREA_TO_TOWN.items() if a not in ('southwest-sioux-falls', 'southeast-sioux-falls')}

def area_guide(area, es):
    fp = os.path.join(ROOT, ('es/areas/' if es else 'areas/') + area + '.html')
    if area not in MERGED or not os.path.exists(fp): return '', ''
    s = open(fp, encoding='utf-8').read()
    i, j = s.find('<section class="tp-sec tp-overview">'), s.find('<section class="tp-others">')
    if i < 0 or j < 0: return '', ''
    chunk = re.sub(r'(?<=["\'])(?:\.\./)+', '/', s[i:j])
    chunk = re.sub(r'/(es/)?areas/([a-z-]+)\.html', lambda m: area_url(m.group(2), bool(m.group(1))), chunk)
    faq = re.search(r'<script type="application/ld\+json">\{"@context": "https://schema.org", "@type": "FAQPage".*?</script>', s, re.S)
    return '<div class="town-page tp-merged">' + chunk + '</div>', (faq.group(0) if faq else '')

def area_url(area, es):
    if area in MERGED: return T(es, '/homes-for-sale/', '/es/casas-en-venta/') + MERGED[area] + '/'
    return T(es, '/areas/', '/es/areas/') + area + '.html'

SUFFIX = {'rd': 'road', 'dr': 'drive', 'st': 'street', 'ave': 'avenue', 'av': 'avenue', 'ln': 'lane', 'ct': 'court', 'cir': 'circle',
          'pl': 'place', 'blvd': 'boulevard', 'trl': 'trail', 'pkwy': 'parkway', 'ter': 'terrace', 'hwy': 'highway', 'cv': 'cove',
          'pt': 'point', 'sq': 'square', 'xing': 'crossing'}

def clean_addr(full):  # same fix as the search page: "508 E Plum Creek Rd Road" -> "508 E Plum Creek Rd"
    out = []
    for w in str(full or '').split():
        prev = out[-1].rstrip('.').lower() if out else ''
        if prev in SUFFIX and SUFFIX[prev] == w.lower(): continue
        out.append(re.sub(r'^(\d+)(st|nd|rd|th)$', lambda m: m.group(1) + m.group(2).lower(), w, flags=re.I))  # "73Rd" -> "73rd"
    return ' '.join(out)

def meta_desc(first, *extras):
    """Google cuts descriptions off around 160 characters: add each extra only while it still fits."""
    d = first
    for x in extras:
        if len(d) + len(x) <= 160: d += x
        elif x.startswith('.'): break  # never leave a sentence without its period
    return d

def slugify(s):
    return re.sub(r'[^a-z0-9]+', '-', s.lower()).strip('-')

# ---------- Get the listings ----------
def for_sale(homes):
    """The MLS feed also carries rentals (type RNT). Their monthly rent would show as a sale price and skew the price stats."""
    return [h for h in homes if (h.get('property') or {}).get('type') != 'RNT']

def fetch_listings():
    if os.environ.get('LISTINGS_FILE'):
        return for_sale(json.load(open(os.environ['LISTINGS_FILE'])))
    out, offset = [], 0
    while True:
        url = API + '/properties?' + urllib.parse.urlencode({'limit': 500, 'offset': offset, 'include': 'compliance'})
        req = urllib.request.Request(url, headers={'User-Agent': '605homesearch-builder', 'Accept': 'application/json'})
        for attempt in range(4):  # the listings service can answer 429 "too many requests" for a moment
            try:
                batch = json.load(urllib.request.urlopen(req, timeout=60)); break
            except urllib.error.HTTPError as err:
                if err.code not in (429, 500, 502, 503) or attempt == 3: raise
                import time; time.sleep(5 * (attempt + 1))
        out += batch
        if len(batch) < 500 or offset > 20000: break
        offset += 500
    return for_sale(out)

def last_update():
    if os.environ.get('LISTINGS_FILE'): return ''
    try:
        o = json.load(urllib.request.urlopen(urllib.request.Request(API + '/last-update', headers={'User-Agent': '605homesearch-builder'}), timeout=30))
        u = o.get('lastUpdate') or sorted(v for v in (o.get('updates') or {}).values() if v)[-1]
        d = datetime.datetime.fromisoformat(u.replace('Z', '+00:00')).astimezone(datetime.timezone(datetime.timedelta(hours=-6)))
        return d.strftime('%b %-d, %Y at %-I:%M %p') + ' CT'
    except Exception:
        return ''

# ---------- Small helpers ----------
NUM_FIELDS = ('bedrooms', 'bathrooms', 'bathsFull', 'bathsHalf', 'bathsThreeQuarter', 'area', 'acres', 'lotSizeArea', 'garageSpaces', 'yearBuilt', 'stories', 'fireplaces')
def _num(v):
    if isinstance(v, (int, float)) or v is None: return v
    try:
        f = float(str(v).replace(',', '').strip())
        return int(f) if f.is_integer() else f
    except ValueError:
        return None
def numbers(h):
    """The MLS sometimes sends numbers as text ("2.5"); make them real numbers so math and formatting work."""
    p = h.get('property') or {}
    for k in NUM_FIELDS:
        if k in p: p[k] = _num(p[k])
    for k in ('listPrice', 'originalListPrice'):
        if k in h: h[k] = _num(h[k])
    return h

def baths(p):
    b = (p.get('bathsFull') or 0) + (p.get('bathsThreeQuarter') or 0) + 0.5 * (p.get('bathsHalf') or 0)
    b = b or p.get('bathrooms') or 0
    return ('%g' % b) if b else ''

def show_addr(h): return h.get('internetAddressDisplay') is not False

def street(h): return clean_addr((h.get('address') or {}).get('full')) if show_addr(h) else ''

def town_of(h): return ((h.get('address') or {}).get('city') or '').strip().title()

def url_of(h, es=False):
    a = h.get('address') or {}
    base = (street(h) + ' ' if street(h) else 'home ') + f"{town_of(h)} {a.get('state') or 'SD'} {a.get('postalCode') or ''}"
    return ('/es/casas/' if es else '/homes/') + f"{slugify(base)}-{h['mlsId']}/"

def attribution(h):  # RASE IDX Policy 18.2.12: listing firm + listing agent + contact
    ag, of = h.get('agent') or {}, h.get('office') or {}
    name = ' '.join(x for x in [ag.get('firstName'), ag.get('lastName')] if x)
    c = (of.get('contact') or {}); ac = (ag.get('contact') or {})
    # AttributionContact (SimplyRETS ?include=compliance) first; otherwise the listing office phone, then email
    contact = (h.get('compliance') or {}).get('attributionContact') or c.get('office') or c.get('email') or ac.get('office') or ac.get('email') or ''
    return ' · '.join(x for x in [of.get('name') or of.get('servingName') or '', name, contact] if x)

def lot(p):
    if p.get('lotSizeArea'):
        return '{:,} {}'.format(p['lotSizeArea'], p.get('lotSizeAreaUnits') or ('sq ft' if p['lotSizeArea'] > 200 else 'acres'))
    if p.get('acres'): return '%s acres' % p['acres']
    return ''

def as_list(v): return ', '.join(v) if isinstance(v, list) else (v or '')

# The MLS's fixed values in Spanish: same word list the Spanish search uses (mls-es.js)
MLS_ES = json.loads(re.search(r'/\*WORDS\*/(.*?)/\*END\*/', open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'mls-es.js'), encoding='utf-8').read(), re.S).group(1))
MLS_MISSING = defaultdict(int)
def mw(es, v, count=True):
    """An MLS value ("Carpet,Tile" or a list) in Spanish on Spanish pages. Values not in the list stay in English."""
    if not es or v in (None, '', []): return as_list(v)
    out = []
    for x in as_list(v).split(','):
        x = x.strip()
        if not x: continue
        k = re.sub(r'\s+', ' ', re.sub('[–—]', '-', x.lower()))
        if k not in MLS_ES and count: MLS_MISSING[x] += 1
        out.append(MLS_ES.get(k, x))
    return ', '.join(out)
def mls_missing(homes):
    """Prints MLS values the Spanish word list doesn't have yet (shows in the publish log)."""
    for h in homes:
        p = h.get('property') or {}
        for k in ('subTypeText', 'style', 'heating', 'cooling', 'foundation', 'flooring', 'interiorFeatures', 'exteriorFeatures', 'laundryFeatures', 'construction', 'roof', 'lotDescription', 'lotSizeAreaUnits'):
            before = dict(MLS_MISSING); mw(True, p.get(k))
            for v in MLS_MISSING:
                if v not in before: MLS_WHERE[v] = k
        mw(True, (p.get('parking') or {}).get('description')); mw(True, (h.get('association') or {}).get('frequency'))
    if MLS_MISSING:
        print('MLS words with no Spanish yet (add to mls-es.js): ' + ' | '.join(f"{v} [{MLS_WHERE.get(v, 'parking/HOA')}] x{n}" for v, n in sorted(MLS_MISSING.items(), key=lambda kv: -kv[1])[:300]))
MLS_WHERE = {}

# What's special about a home (same rules as the search page), read from its MLS features and description
def highlights(h, es=False):
    p = h.get('property') or {}
    lc = lambda v: (','.join(v) if isinstance(v, list) else str(v or '')).lower()
    x = ' | '.join(lc(v) for v in [p.get('exteriorFeatures'), p.get('interiorFeatures'), p.get('lotDescription'), p.get('fencing'), (p.get('parking') or {}).get('description')])
    r = str(h.get('remarks') or '').lower()
    T2 = lambda en, sp: sp if es else en
    out = []
    if re.search(r'walk-?out', x + ' ' + r): out.append(T2('Walkout basement', 'Sótano con salida'))
    if re.search(r'\bshop\b|pole barn|outbuilding|quonset', x + ' ' + r): out.append(T2('Shop / outbuilding', 'Taller o bodega'))
    if p.get('pool') or re.search(r'\bpool\b', x) or re.search(r'(in-?ground|above-?ground|heated) pool', r): out.append(T2('Pool', 'Alberca'))
    try: ac = float(p.get('acres') or 0)
    except Exception: ac = 0
    if ac >= 1:
        n = round(ac) if ac >= 10 else round(ac, 1)
        out.append(f"{n:g} acre" + ('' if n == 1 else 's'))
    if (p.get('yearBuilt') or 0) >= THIS_YEAR - 1: out.append(T2('New construction', 'Construcción nueva'))
    if (p.get('garageSpaces') or 0) >= 3: out.append(T2('%d-car garage', 'Garaje para %d autos') % round(p['garageSpaces']))
    if re.search(r'(updated|new|remodell?ed|renovated|brand-new) kitchen', r): out.append(T2('Updated kitchen', 'Cocina renovada'))
    if 'cul-de-sac' in x + ' ' + r: out.append(T2('Cul-de-sac', 'Calle cerrada'))
    if re.search(r'privacy fence|fence [–-] other|wood fence|chain link|fenced', x) or re.search(r'fenced[- ]in|fenced (back ?)?yard|privacy fenc', r): out.append(T2('Fenced yard', 'Patio cercado'))
    elif 'partial fence' in x: out.append(T2('Partly fenced yard', 'Patio cercado en parte'))
    if 'finished lower level' in r or 'finished basement' in r.replace('unfinished basement', ''): out.append(T2('Finished basement', 'Sótano terminado'))
    if re.search(r'master bed main level|primary bed(room)? main', x): out.append(T2('Main-floor primary suite', 'Recámara principal en planta baja'))
    if re.search(r'main[- ](floor|level) laundry', x + ' ' + r): out.append(T2('Main-floor laundry', 'Lavandería en planta baja'))
    if 'hardwood' in lc(p.get('flooring')): out.append(T2('Hardwood floors', 'Pisos de madera'))
    if 'vaulted' in x: out.append(T2('Vaulted ceilings', 'Techos altos'))
    if 'sprinkler' in x: out.append(T2('Sprinkler system', 'Riego automático'))
    if (p.get('fireplaces') or 0) > 0: out.append(T2('Fireplace', 'Chimenea'))
    return out

def px(u, w):
    """Smaller copy of an MLS photo (they come at ~3000px / 1 MB). The two numbers after the photo number are max width/height."""
    return re.sub(r'(/ParagonImages/Property/[^/]+/[^/]+/\d+/\d+/)\d+/\d+/', lambda m: f'{m.group(1)}{w}/{round(w * 3 / 4)}/', str(u or ''))

def card(h, href, es=False):
    p, ph = h.get('property') or {}, (h.get('photos') or [None])[0]
    dom = (h.get('mls') or {}).get('daysOnMarket')
    tag = ('<span class="lp-new">' + ('Nueva' if es else 'New') + '</span>') if is_new_week(h) else ''
    if price_cut(h): tag += f'<span class="lp-cut">↓ {money(price_cut(h))}</span>'
    elif not tag and highlights(h, es): tag = f'<span class="lp-new lp-hl">{e(highlights(h, es)[0])}</span>'
    bd = f"{p.get('bedrooms') or 0} {'rec' if es else 'bd'} · {baths(p) or 0} {'baños' if es else 'ba'}" + (f" · {p['area']:,} {'pies²' if es else 'sq ft'}" if p.get('area') else '')
    where = (street(h) + ', ' if street(h) else '') + town_of(h)
    alt = ('Casa en venta: ' if es else 'Home for sale: ') + where
    return (f'<a class="lp-card" href="{href}">'
            + (f'<span class="lp-img"><img src="{e(px(ph, 640))}" alt="{e(alt)}" loading="lazy" width="400" height="267">{tag}</span>' if ph else f'<span class="lp-img lp-noimg">{tag}</span>')
            + f'<span class="lp-body"><b>{money(h.get("listPrice"))}</b>' + (f'<em class="lp-mo">{"Aprox." if es else "Est."} {money(payment(h))}{"/mes" if es else "/mo"}*</em>' if payment(h) else '') + f'<span>{e(bd)}</span><span>{e(where)}</span>'
            + f'<small>{e(("Cortesía de " if es else "Listing courtesy of ") + attribution(h))}</small></span></a>')

CSS = '''<style>
.lp-wrap{max-width:1120px;margin:0 auto;padding:0 20px}
.lp-hero{background:var(--navy);color:#d9d2c6;padding:118px 0 28px}
.lp-hero h1{color:#fff;font-weight:400;font-size:clamp(1.8rem,4vw,2.7rem);margin:4px 0 6px}
.lp-hero p{margin:0}.lp-hero a{color:var(--gold-soft)}
.lp-crumbs{font-size:.85rem;letter-spacing:.04em}
.lp-price{font-size:clamp(1.6rem,3.4vw,2.2rem);color:#fff;font-weight:500}
.lp-stats{display:flex;flex-wrap:wrap;gap:6px 18px;margin-top:6px;font-size:1.02rem}
.lp-attr{font-size:1rem;color:var(--ink);margin:18px 0 0}
.lp-gal{display:grid;grid-template-columns:repeat(3,1fr);gap:8px;margin:22px 0 8px}
.lp-gal img{width:100%;height:clamp(90px,14vw,170px);object-fit:cover;border-radius:10px;display:block}
.lp-gal img:first-child{grid-column:1/-1;height:clamp(220px,52vw,560px)}
.lp-btns{display:flex;flex-wrap:wrap;gap:10px;margin:18px 0}
.lp-btn{display:inline-block;padding:12px 18px;border-radius:10px;font-weight:500;text-decoration:none;border:1.5px solid var(--navy);color:var(--navy)}
.lp-btn.gold{background:var(--gold-btn,#9a6b3c);border-color:var(--gold-btn,#9a6b3c);color:#fff}
.lp-sec{margin:30px 0}.lp-sec h2{font-size:1.5rem;margin-bottom:10px}
.lp-facts{display:grid;grid-template-columns:repeat(auto-fill,minmax(240px,1fr));gap:6px 24px;list-style:none;padding:0}
.lp-facts li{border-bottom:1px solid var(--line);padding:7px 0}
.lp-grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(250px,1fr));gap:18px;margin:22px 0}
.lp-card{display:block;background:#fff;border:1px solid var(--line);border-radius:14px;overflow:hidden;color:var(--ink);text-decoration:none}
.lp-card:hover{box-shadow:0 8px 24px rgba(19,32,59,.12)}
.lp-img{display:block;position:relative;aspect-ratio:3/2;background:#e9e3d8}
.lp-img{overflow:hidden}.lp-img img{width:100%;height:100%;object-fit:cover;display:block}
.lp-new{position:absolute;left:10px;top:10px;background:var(--gold-btn,#9a6b3c);color:#fff;font-size:12px;padding:3px 8px;border-radius:6px}
.lp-hl{background:#fff;color:var(--navy);box-shadow:0 1px 4px rgba(0,0,0,.25);font-weight:600}
.lp-hls{display:flex;flex-wrap:wrap;gap:8px;margin:16px 0 0}.lp-hls span{background:#f1ebe2;color:var(--navy);border-radius:20px;padding:6px 12px;font-size:.92rem;font-weight:500}
.lp-cut{position:absolute;right:10px;top:10px;background:#1f6b45;color:#fff;font-size:12px;padding:3px 8px;border-radius:6px}
.lp-body{display:flex;flex-direction:column;gap:2px;padding:12px 14px}
.lp-body b{font-size:1.25rem;color:var(--navy)}.lp-body small{color:#555;margin-top:6px;line-height:1.4}
.lp-towns{display:flex;flex-wrap:wrap;gap:10px;margin:16px 0}
.lp-groups{margin-top:36px}.lp-gh{font-size:20px;margin:26px 0 4px}.lp-quick{margin:4px 0 20px}.lp-more summary{cursor:pointer;color:var(--navy);font-weight:600;margin:10px 0}
.lp-towns a{border:1px solid var(--line);background:#fff;border-radius:10px;padding:10px 14px;text-decoration:none;color:var(--navy)}
.lp-disc{font-size:.85rem;color:#555;border-top:1px solid var(--line);padding-top:14px;margin:30px 0}
.lp-body-sec{padding:10px 0 40px}
.lp-bedinfo{max-width:760px;margin:34px 0 10px}.lp-bedinfo h3{font-size:17px;margin:18px 0 4px}.lp-bedinfo p{margin:0 0 8px;line-height:1.6}
.lp-mo{font-style:normal;font-size:.9rem;color:var(--gold-ink,#8a6237)}
.lp-pay{display:grid;gap:12px;grid-template-columns:repeat(auto-fit,minmax(260px,1fr));margin:18px 0}
.lp-box{background:#fff;border:1px solid var(--line);border-radius:14px;padding:16px 18px}
.lp-box h2,.lp-box h3{font-size:1.15rem;margin:0 0 4px}.lp-box .big{font-size:1.6rem;color:var(--navy);font-weight:500}
.lp-box small{display:block;color:#555;line-height:1.45;margin-top:6px}
.lp-g5{border-left:4px solid var(--gold)}
.lp-alert{background:var(--navy);color:#d9d2c6;border-radius:16px;padding:22px 20px;margin:30px 0}
.lp-alert h2{color:#fff;margin:0 0 4px}.lp-alert a{color:var(--gold-soft)}
.lp-alert form{display:grid;gap:10px;grid-template-columns:repeat(auto-fit,minmax(200px,1fr));margin-top:14px}
.lp-alert input[type=text],.lp-alert input[type=email],.lp-alert input[type=tel]{font:inherit;font-size:16px;padding:11px 12px;border-radius:10px;border:0;width:100%}
.lp-alert .ok{grid-column:1/-1;display:flex;gap:8px;align-items:flex-start;font-size:13px;line-height:1.45}.lp-alert .ok input{margin-top:3px;flex:none;accent-color:var(--gold)}
.lp-alert button{grid-column:1/-1;font:inherit;font-weight:500;background:var(--gold-btn,#9a6b3c);color:#fff;border:0;border-radius:10px;padding:13px;cursor:pointer}
.lp-alert .msg{grid-column:1/-1;margin:0;min-height:1em}
.lp-foot{font-size:.8rem;color:#666}
</style>
'''


ALERT_JS = """<script>
(function () {
  var URL_ = '""" + ALERTS_URL + """', RE = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;
  var ES = document.documentElement.lang === 'es', t = function (en, es) { return ES ? es : en; };
  function getAid() { try { var v = localStorage.getItem('mdAlertId'); return RE.test(v || '') ? v : ''; } catch (e) { return ''; } }
  function newId() { return (window.crypto && crypto.randomUUID) ? crypto.randomUUID() : 'xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx'.replace(/[xy]/g, function (c) { var r = Math.random() * 16 | 0; return (c === 'x' ? r : (r & 3 | 8)).toString(16); }); }
  var f = document.getElementById('lp-al'); if (!f) return;
  var aid = getAid();
  if (aid && f.dataset.mls) { var v = new URLSearchParams(); v.set('action', 'view'); v.set('id', aid); v.set('mlsId', f.dataset.mls); fetch(URL_, { method: 'POST', mode: 'no-cors', body: v, keepalive: true }).catch(function () {}); }
  var msg = f.querySelector('.msg');
  f.addEventListener('submit', function (e) {
    e.preventDefault();
    var name = f.name.value.trim(), email = f.email.value.trim();
    if (!name || !/^[^\\s@]+@[^\\s@]+\\.[^\\s@]{2,}$/.test(email)) { msg.textContent = t('Please add your name and a good email.', 'Escriba su nombre y un correo válido.'); return; }
    if (!f.consent.checked) { msg.textContent = t('Please check the box so I can email you.', 'Marque la casilla para poder enviarle correos.'); return; }
    var d = new URLSearchParams(), id = getAid() || newId();
    d.set('name', name); d.set('email', email); d.set('phone', f.phone.value.trim()); d.set('freq', 'Daily'); d.set('consent', 'yes');
    d.set('botcheck', f.botcheck.value); d.set('id', id); d.set('lang', ES ? 'es' : 'en'); d.set('source', location.href.slice(0, 130) + (window.mdSrcText ? ' | Came from: ' + mdSrcText() : ''));
    ['q', 'minprice', 'maxprice', 'minbeds', 'type'].forEach(function (k) { if (f.dataset[k]) d.set(k, f.dataset[k]); });
    f.querySelector('button').disabled = true;
    fetch(URL_, { method: 'POST', mode: 'no-cors', body: d }).then(function () {
      try { localStorage.setItem('mdAlertId', id); } catch (e) {} if (window.gtag) gtag('event', 'generate_lead', { method: 'listing_alert' });
      f.innerHTML = '<p style="grid-column:1/-1;margin:0;color:#fff"><b>' + t('You’re all set!', '¡Listo!') + '</b> ' + t('Check your email. I sent you the homes that match right now.', 'Revise su correo. Le mandé las casas que hay ahora.') + '</p>';
    }).catch(function () { msg.textContent = t('That didn’t go through. Please try again, or text me at 605-838-9140.', 'No se pudo enviar. Intente de nuevo o envíeme un texto al 605-838-9140.'); f.querySelector('button').disabled = false; });
  });
})();
</script>"""

def T(es, en, sp): return sp if es else en

def disclaimer(es, updated):
    if es:
        return ('La información se considera confiable pero no está garantizada y debe verificarse. '
                + (f'Información actualizada el {e(updated)}. ' if updated else '')
                + 'Las casas son cortesía de la oficina indicada en cada una. Información de las casas proporcionada por el MLS de la REALTOR® Association of the Sioux Empire.')
    return ('Listing information is deemed reliable but not guaranteed and should be independently verified. '
            + (f'Listing data last updated {e(updated)}. ' if updated else '')
            + 'Listings shown are courtesy of the listing brokerage named on each listing. Listing data provided by the REALTOR® Association of the Sioux Empire MLS.')

def alert_box(es, q='', minp='', maxp='', beds='', ptype='', mls='', lead=''):
    return f'''<div class="lp-alert" id="alerts"><h2>{T(es, 'Get new homes like these by email', 'Reciba casas nuevas como estas por correo')}</h2>
      <p style="margin:0">{lead}</p>
      <form id="lp-al" novalidate data-q="{e(q)}" data-minprice="{minp}" data-maxprice="{maxp}" data-minbeds="{beds}" data-type="{ptype}" data-mls="{mls}">
        <input type="text" name="name" placeholder="{T(es, 'Name', 'Nombre')}" aria-label="{T(es, 'Name', 'Nombre')}" autocomplete="name" maxlength="100">
        <input type="email" name="email" placeholder="{T(es, 'Email', 'Correo')}" aria-label="{T(es, 'Email', 'Correo')}" autocomplete="email" maxlength="120">
        <input type="tel" name="phone" placeholder="{T(es, 'Phone (optional)', 'Teléfono (opcional)')}" aria-label="{T(es, 'Phone (optional)', 'Teléfono (opcional)')}" autocomplete="tel" maxlength="40">
        <input type="text" name="botcheck" tabindex="-1" autocomplete="off" style="position:absolute;left:-9999px" aria-hidden="true">
        <label class="ok"><input type="checkbox" name="consent" value="yes"><span>{T(es,
          'Yes, email me new listings from Marcos Diaz, and use the homes I open on this site to fine-tune my alerts. If I add my phone, Marcos may call or text me about homes. I can unsubscribe anytime. <a href="/privacy.html" target="_blank">Privacy</a>',
          'Sí, envíenme casas nuevas de Marcos Diaz por correo, y usen las casas que abro en este sitio para ajustar mis alertas. Si doy mi teléfono, Marcos me puede llamar o mandar textos sobre casas. Puedo cancelar cuando quiera. <a href="/es/privacidad.html" target="_blank">Privacidad</a>')}</span></label>
        <button type="submit">{T(es, 'Start my alerts', 'Empezar mis alertas')}</button><p class="msg" role="alert"></p>
      </form></div>'''

def alts(en_url, es_url):
    return (f'<link rel="alternate" hreflang="en" href="{SITE}{en_url}">\n<link rel="alternate" hreflang="es" href="{SITE}{es_url}">\n'
            f'<link rel="alternate" hreflang="x-default" href="{SITE}{en_url}">\n')

def set_og_image(path, photo, alt):
    fp = os.path.join(ROOT, path); doc = open(fp).read()
    doc = re.sub(r'<meta property="og:image" content="[^"]*">', lambda m: f'<meta property="og:image" content="{e(photo)}">\n<meta property="og:image:alt" content="{e(alt)}">', doc, count=1)
    open(fp, 'w').write(doc)

# ---------- One page per home (EN + ES) ----------
def home_page(h, same_town, updated, es, links):
    """links: dict with optional 'town', 'sub', 'district' -> (label, en_url, es_url)"""
    p, a, s, tx, ass, m = (h.get(k) or {} for k in ('property', 'address', 'school', 'tax', 'association', 'mls'))
    st, town = street(h), town_of(h)
    full = (st + ', ' if st else '') + f"{town}, {a.get('state') or 'SD'} {a.get('postalCode') or ''}".strip()
    en_url, es_url = url_of(h), url_of(h, True)
    url = es_url if es else en_url; path = url.strip('/') + '/index.html'
    lp = h.get('listPrice') or 0
    price = money(lp)
    bd, ba, sq = p.get('bedrooms') or 0, baths(p), p.get('area')
    condo = p.get('type') == 'CND' or re.search(r'condo|town', str(p.get('subTypeText') or ''), re.I)
    kind = T(es, p.get('subTypeText') or ('Condo/townhome' if condo else 'Home'), 'Condominio o casa adosada' if condo else 'Casa')
    mls_no = h.get('listingId')
    if es:
        title = f"{st or 'Casa en venta'}, {town}, SD | {price} | {bd} rec"
        desc = meta_desc(f"{price} · casa de {bd} recámaras y {ba} baños" + (f", {sq:,} pies²" if sq else '') + f" en venta en {town}, SD"
                , f" (MLS #{mls_no})" if mls_no else '', '. Vea fotos y pida una visita.', ' Marcos Diaz, Keller Williams Realty Sioux Falls.', ' Se habla español.')
    else:
        title = f"{st or kind + ' for sale'}, {town}, SD {a.get('postalCode') or ''} | {price} | {bd} bd".strip()
        if len(title) > 60: title = f"{st or kind + ' for sale'}, {town}, SD | {price} | {bd} bd"  # Google cuts titles near 60: drop the ZIP
        desc = meta_desc(f"{price} · {bd} bed, {ba} bath" + (f", {sq:,} sq ft" if sq else '') + f" {kind.lower()} for sale in {town}, SD"
                , f" (MLS #{mls_no})" if mls_no else '', '. See photos and request a showing.', ' Marcos Diaz, Keller Williams Realty Sioux Falls.')
    photos = h.get('photos') or []
    gal = ''.join(f'<img src="{e(px(u, 1600 if i == 0 else 1200))}" alt="{e(T(es, "Photo %d of ", "Foto %d de ") % (i + 1) + full)}" width="1200" height="800"' + (' loading="lazy"' if i else ' fetchpriority="high"') + '>'
                  for i, u in enumerate(photos[:7]))
    live = T(es, '/search/', '/es/buscar-casas/') + f"#home={h['mlsId']}"
    which = st or 'MLS #' + str(mls_no)
    book = BOOK + '?' + urllib.parse.urlencode({'a1': T(es, 'Home: ', 'Casa: ') + which + ', ' + town + (f" (MLS #{mls_no})" if mls_no else '')})
    sms = 'sms:+16058389140?&body=' + urllib.parse.quote(T(es, "Hi Marcos, I'd like to see ", 'Hola Marcos, quiero ver ') + which + (f" (MLS #{mls_no})" if mls_no and st else ''))
    dom = m.get('daysOnMarket')
    yes = lambda v: v not in (None, '', 0)
    facts = [(T(es, 'Bedrooms', 'Recámaras'), bd), (T(es, 'Full baths', 'Baños completos'), p.get('bathsFull')), (T(es, '3/4 baths', 'Baños 3/4'), p.get('bathsThreeQuarter')),
             (T(es, 'Half baths', 'Medios baños'), p.get('bathsHalf')), (T(es, 'Finished sq ft', 'Pies² terminados'), sq and f'{sq:,}'),
             (T(es, 'Price per sq ft', 'Precio por pie²'), sq and lp and money(lp / sq)), (T(es, 'Type', 'Tipo'), kind), (T(es, 'Style', 'Estilo'), mw(es, p.get('style'), False)),
             (T(es, 'Year built', 'Año de construcción'), p.get('yearBuilt')), (T(es, 'Stories', 'Niveles'), p.get('stories')),
             (T(es, 'Garage', 'Garaje'), p.get('garageSpaces') and T(es, '%d-car', 'para %d autos') % round(p['garageSpaces'])),
             (T(es, 'Lot', 'Terreno'), re.sub(r'(?i)sq ?ft|square feet', 'pies²', lot(p)) if es else lot(p)), (T(es, 'Heating', 'Calefacción'), mw(es, p.get('heating'), False)), (T(es, 'Cooling', 'Aire acondicionado'), mw(es, p.get('cooling'), False)),
             (T(es, 'Foundation', 'Cimientos'), mw(es, p.get('foundation'), False)), (T(es, 'Flooring', 'Pisos'), mw(es, p.get('flooring'), False)),
             (T(es, 'Interior', 'Interior'), mw(es, p.get('interiorFeatures'), False)), (T(es, 'Outside', 'Afuera'), mw(es, p.get('exteriorFeatures'), False)),
             (T(es, 'Subdivision', 'Vecindario'), p.get('subdivision')), (T(es, 'County', 'Condado'), (h.get('geo') or {}).get('county')),
             (T(es, 'Yearly taxes', 'Impuestos al año'), tx.get('taxAnnualAmount') and money(tx['taxAnnualAmount']) + (f" ({tx['taxYear']})" if tx.get('taxYear') else '')),
             ('HOA', ass.get('fee') and money(ass['fee']) + (f" / {str(mw(es, ass.get('frequency'), False)).lower()}" if ass.get('frequency') else '')),
             (T(es, 'Days on market', 'Días en el mercado'), dom), ('MLS #', mls_no)]
    facts_html = ''.join(f'<li>{k}: <b>{e(v)}</b></li>' for k, v in facts if yes(v))
    schools = [(T(es, 'School district', 'Distrito escolar'), s.get('district')), (T(es, 'Elementary', 'Primaria'), s.get('elementarySchool')),
               (T(es, 'Middle', 'Secundaria'), s.get('middleSchool')), (T(es, 'High', 'Preparatoria'), s.get('highSchool'))]
    schools_html = ''.join(f'<li>{k}: <b>{e(fix_typos(v))}</b></li>' for k, v in schools if v)
    pick = lambda k: (links[k][2] if es else links[k][1]) if links.get(k) else None
    tlink = pick('town') or T(es, '/homes-for-sale/', '/es/casas-en-venta/')
    more = sorted((x for x in same_town if x['mlsId'] != h['mlsId']), key=lambda x: abs((x.get('listPrice') or 0) - lp))
    more_html = ''.join(card(x, url_of(x, es), es) for x in more[:4])
    explore = [(T(es, f'All homes for sale in {town}', f'Todas las casas en venta en {town}'), pick('town'))]
    if links.get('sub'): explore.append((T(es, f"Homes in {links['sub'][0]}", f"Casas en {links['sub'][0]}"), pick('sub')))
    if links.get('district'): explore.append((T(es, f"Homes in the {links['district'][0]} School District", f"Casas en el distrito escolar {links['district'][0]}"), pick('district')))
    explore_html = ''.join(f'<a href="{u}">{e(l)}</a>' for l, u in explore if u)
    ld = {'@context': 'https://schema.org', '@type': 'RealEstateListing', 'name': full, 'url': SITE + url, 'description': desc, 'inLanguage': 'es' if es else 'en',
          'image': photos[:5], 'datePosted': (h.get('listDate') or '')[:10] or None,
          'offers': {'@type': 'Offer', 'price': lp, 'priceCurrency': 'USD', 'availability': 'https://schema.org/InStock'},
          'about': {'@type': 'Apartment' if condo else 'SingleFamilyResidence',
                    'address': {'@type': 'PostalAddress', 'streetAddress': st or None, 'addressLocality': town, 'addressRegion': a.get('state') or 'SD', 'postalCode': a.get('postalCode')},
                    'numberOfBedrooms': bd or None, 'numberOfBathroomsTotal': float(ba) if ba else None,
                    'floorSize': {'@type': 'QuantitativeValue', 'value': sq, 'unitCode': 'FTK'} if sq else None,
                    'yearBuilt': p.get('yearBuilt')},
          'broker': {'@type': 'RealEstateAgent', 'name': 'Marcos Diaz, Keller Williams Realty Sioux Falls', 'telephone': '+1-605-838-9140'}}
    if (h.get('geo') or {}).get('lat') and show_addr(h):
        ld['about']['geo'] = {'@type': 'GeoCoordinates', 'latitude': h['geo']['lat'], 'longitude': h['geo']['lng']}
    strip = lambda o: {k: strip(v) for k, v in o.items() if v not in (None, '', [])} if isinstance(o, dict) else o
    # A link Marcos shares from the search ("?s=1") shows this page's photo preview in texts, then opens the
    # full search view of the home for the person who taps it. Google and plain visits see this page as usual.
    go = ('/es/buscar-casas/' if es else '/search/') + '#home=' + str(h['mlsId'])
    head = f'<script>if(/[?&]s=1(&|$)/.test(location.search))location.replace("{go}");</script>\n' + CSS + alts(en_url, es_url) + '<script type="application/ld+json">' + json.dumps(strip(ld)).replace('</', '<\\/') + '</script>\n'
    remarks = h.get('remarks') or ''
    mo = payment(h)
    pay_html = ''
    if mo:
        pay_html += (f'<div class="lp-box"><h2>{T(es, "Estimated payment", "Pago mensual aproximado")}</h2><div class="big">{money(mo)}{T(es, "/mo", "/mes")}*</div>'
                     f'<small>{T(es, "Principal, interest, taxes and insurance.", "Préstamo, interés, impuestos y seguro.")} <a href="{T(es, "/", "/es/")}?price={int(lp)}#calculator">{T(es, "Change the numbers →", "Cambie los números →")}</a></small></div>')
    if is_dpa(h):
        five = round(lp * 0.95 * 0.05 / 100) * 100
        pay_html += (f'<div class="lp-box lp-g5"><h2>{T(es, "First-time buyer?", "¿Su primera casa?")}</h2><p style="margin:0">'
                     + T(es, f'This price is under the {money(DPA_LIMIT)} limit for South Dakota’s <b>Give Me Five</b> program: up to 5% of your loan (about {money(five)}) toward your down payment, if you qualify.',
                            f'Este precio está bajo el límite de {money(DPA_LIMIT)} del programa <b>Give Me Five</b> de Dakota del Sur: hasta 5% de su préstamo (unos {money(five)}) para su pago inicial, si califica.')
                     + f'</p><small><a href="{T(es, "/blog/give-me-five-down-payment-assistance/", "/es/blog/give-me-five-ayuda-pago-inicial/")}">{T(es, "See who qualifies →", "Vea quién califica →")}</a></small></div>')
    pay_html = f'<div class="lp-pay">{pay_html}</div>' if pay_html else ''
    lead = T(es, f'New {e(town)} homes around {money(lp)}' + (f' with {bd}+ bedrooms' if bd else '') + ', sent to you as soon as they hit the market. Free, and you can stop anytime.',
                 f'Casas nuevas en {e(town)} cerca de {money(lp)}' + (f' con {bd} recámaras o más' if bd else '') + ', apenas salgan a la venta. Es gratis y puede parar cuando quiera.')
    alert_html = alert_box(es, town, int(round(lp * 0.8, -4)), int(round(lp * 1.2, -4)), bd or '', 'condominium' if condo else 'residential', h['mlsId'], lead)
    crumbs = (f'<a href="{T(es, "/", "/es/")}">{T(es, "Home", "Inicio")}</a> / <a href="{T(es, "/homes-for-sale/", "/es/casas-en-venta/")}">{T(es, "Homes for sale", "Casas en venta")}</a> / <a href="{tlink}">{e(town)}</a>')
    about_me = T(es, "I'm Marcos Diaz, a Broker Associate with Keller Williams Realty Sioux Falls. I can tell you what's around it, what similar homes sold for, and whether it's priced right. I speak Spanish too, so se habla español.",
                     'Soy Marcos Diaz, Broker Associate con Keller Williams Realty Sioux Falls. Le puedo decir qué hay cerca, en cuánto se vendieron casas parecidas y si el precio es justo. Hablo español e inglés.')
    body = f'''  <section class="lp-hero"><div class="lp-wrap">
    <p class="lp-crumbs">{crumbs}</p>
    <h1>{e(full)}</h1>
    <div class="lp-price">{price}</div>
    <div class="lp-stats"><span>{bd} {T(es, "bed" if str(bd) == "1" else "beds", "recámara" if str(bd) == "1" else "recámaras")}</span><span>{ba or 0} {T(es, "bath" if str(ba) == "1" else "baths", "baño" if str(ba) == "1" else "baños")}</span>{f"<span>{sq:,} {T(es, 'sq ft', 'pies²')}</span>" if sq else ""}<span>{e(kind)}</span>{f"<span>{T(es, 'Built', 'Construida en')} {p['yearBuilt']}</span>" if p.get('yearBuilt') else ""}</div>
  </div></section>
  <section class="lp-body-sec"><div class="lp-wrap">
    <p class="lp-attr">{T(es, "Listing courtesy of", "Cortesía de")} {e(attribution(h))}</p>
    {('<div class="lp-hls">' + ''.join(f'<span>{e(x)}</span>' for x in highlights(h, es)[:8]) + '</div>') if highlights(h, es) else ''}
    {pay_html}
    {f'<div class="lp-gal">{gal}</div>' if gal else ''}
    <p><a href="{live}">{T(es, f"See all {len(photos)} photos, the map and drive times →", f"Vea las {len(photos)} fotos, el mapa y el tiempo de manejo →")}</a></p>
    <div class="lp-btns">
      <a class="lp-btn gold" href="{e(book)}" target="_blank" rel="noopener">{T(es, "Request a showing", "Pedir una visita")}</a>
      <a class="lp-btn" href="tel:+16058389140">{T(es, "Call", "Llamar")} 605-838-9140</a>
      <a class="lp-btn" href="{e(sms)}">{T(es, "Text Marcos", "Mandar texto")}</a>
    </div>
    {f'<div class="lp-sec"><h2>{T(es, "About this home", "Sobre esta casa")}</h2>' + (f'<p><small>{T(es, "", "Descripción del agente de la casa:")}</small></p>' if es else '') + f'<p{' id="lp-rem" lang="en"' if es else ''}>{e(remarks)}</p></div>' + (f'<script src="/mls-es.js?v=BUILD"></script><script>(function(){{var p=document.getElementById("lp-rem");if(p&&window.mlsEs)mlsEs.button(p,"{h["mlsId"]}",p.textContent)}})();</script>' if es else '') if remarks else ''}
    <div class="lp-sec"><h2>{T(es, "Facts &amp; features", "Detalles de la casa")}</h2><ul class="lp-facts">{facts_html}</ul></div>
    {f'<div class="lp-sec"><h2>{T(es, "Schools", "Escuelas")}</h2><ul class="lp-facts">{schools_html}</ul><p><small>{T(es, "Always confirm schools with the district for a specific address.", "Siempre confirme las escuelas con el distrito para cada dirección.")}</small></p></div>' if schools_html else ''}
    <div class="lp-sec"><h2>{T(es, "Thinking about this home?", "¿Le interesa esta casa?")}</h2><p>{about_me} {T(es, "Call or text", "Llame o mande un texto al")} <a href="tel:+16058389140">605-838-9140</a>.</p></div>
    {alert_html}
    {f'<div class="lp-sec"><h2>{T(es, f"More homes for sale in {e(town)}", f"Más casas en venta en {e(town)}")}</h2><div class="lp-grid">{more_html}</div></div>' if more_html else ''}
    {f'<div class="lp-towns">{explore_html}</div>' if explore_html else ''}
    <p class="lp-disc">{e(h.get("disclaimer") or "")} {disclaimer(es, updated)}</p>
    {f'<p class="lp-foot">*{e(pay_note(es))}</p>' if mo else ''}
  </div></section>
{ALERT_JS}
'''
    _page(path, title, desc, body, lang='es' if es else 'en', canonical=SITE + url, alt_es=es_url, alt_en=en_url, head_extra=head, news=False)
    if photos: set_og_image(path, px(photos[0], 1200), full)
    return url

# ---------- Collection pages (towns, prices, bedrooms, neighborhoods, districts...) ----------
class Coll:
    """One list page, in English and Spanish."""
    def __init__(self, en_url, es_url, h1, title, desc_kw, homes, crumbs=(), area=None, q='', alert=None, sub=()):
        self.en_url, self.es_url, self.h1, self.title, self.desc_kw = en_url, es_url, h1, title, desc_kw
        self.homes, self.crumbs, self.area, self.q, self.alert, self.sub = homes, list(crumbs), area, q, alert or {}, list(sub)

# Guide pages linked from matching list pages (internal links: list page -> in-depth guide)
GUIDES = {
    '/homes-for-sale/new-construction/': (('New construction buyer guide', '/new-construction-sioux-falls/'), ('Guía de casas nuevas', '/es/construccion-nueva-sioux-falls/')),
    '/homes-for-sale/condos-townhomes/': (('First-time buyer guide', '/blog/first-time-home-buyer-guide-sioux-falls/'), ('Guía para comprar su primera casa', '/es/blog/guia-comprar-primera-casa-sioux-falls/')),
    '/homes-for-sale/sioux-falls-sd/condos-townhomes/': (('First-time buyer guide', '/blog/first-time-home-buyer-guide-sioux-falls/'), ('Guía para comprar su primera casa', '/es/blog/guia-comprar-primera-casa-sioux-falls/')),
    '/homes-for-sale/acreage/': (('Contract for deed vs. mortgage', '/blog/contract-for-deed-vs-mortgage-sioux-falls/'), ('Contrato por escritura vs. hipoteca', '/es/blog/contrato-por-escritura-vs-hipoteca/')),
}
def guide_btn(c, es):
    g = GUIDES.get(c.en_url)
    if not g and '/under-' in c.en_url:
        try:
            if int(c.en_url.rstrip('/').rsplit('under-', 1)[1].rstrip('kK')) <= 300:
                g = (('Give Me Five down payment help', '/blog/give-me-five-down-payment-assistance/'), ('Ayuda Give Me Five para el pago inicial', '/es/blog/give-me-five-ayuda-pago-inicial/'))
        except ValueError:
            g = None
    if not g: return ''
    lab, u = g[1] if es else g[0]
    return f'<a class="lp-btn" href="{u}">{e(lab)} →</a>'

def bed_info(c, homes, es):
    """Bedroom pages ("3+ bedroom homes in Sioux Falls"): a short guide with live numbers + FAQ, so the page answers
    what people searching that phrase want to know (price, size, where), not just a list of homes."""
    m = re.search(r'/(\d)-bedrooms/$', c.en_url)
    if not m or len(homes) < 5: return '', ''
    b, town = m.group(1), (c.q or 'Sioux Falls')
    prices = sorted(x['listPrice'] for x in homes if x.get('listPrice'))
    if not prices: return '', ''
    n, med = len(homes), prices[len(prices) // 2]
    under = sum(1 for v in prices if v <= 300000)
    areas = sorted(((x.get('property') or {}).get('area') or 0) for x in homes if (x.get('property') or {}).get('area'))
    sqft = areas[len(areas) // 2] if areas else 0
    gar = sum(1 for x in homes if ((x.get('property') or {}).get('garageSpaces') or 0) >= 2)
    cnt = defaultdict(int)
    for x in homes:
        sd = nice_sub((x.get('property') or {}).get('subdivision'))
        if sd and len(sd) > 2: cnt[sd] += 1
    top = [(k, v) for k, v in sorted(cnt.items(), key=lambda kv: -kv[1]) if v >= 2][:3]
    gm5 = T(es, '/blog/give-me-five-down-payment-assistance/', '/es/blog/give-me-five-ayuda-pago-inicial/')
    va = T(es, '/va-loans-sioux-falls/', '/es/prestamo-va-sioux-falls/')
    if es:
        h2 = f'Casas de {b} recámaras o más en {town}: lo que debe saber'
        qa = [(f'¿Cuánto cuesta una casa de {b} recámaras en {town}?',
               f'Hoy el precio mediano de las casas de {b} recámaras o más en venta en {town} es {money(med)}. Van de {money(prices[0])} a {money(prices[-1])}'
               + (f', y {under} de las {n} cuestan $300,000 o menos.' if under else '.') + ' Estos números se actualizan cada día con el MLS.')]
        if sqft: qa.append((f'¿De qué tamaño son?', f'La casa típica de esta lista tiene unos {sqft:,} pies²' + (f', y {gar} de las {n} tienen garaje para 2 autos o más.' if gar else '.')))
        if top: qa.append((f'¿En qué vecindarios hay más casas de {b} recámaras en venta?', 'Ahora mismo: ' + ', '.join(f'{k} ({v})' for k, v in top) + '.'))
        qa.append(('¿Hay ayuda para el pago inicial?', 'Sí, puede haber. El programa Give Me Five de South Dakota Housing puede ayudar a compradores de primera vez con el pago inicial, y los veteranos pueden usar un préstamo VA. Hay que calificar y hay límites de ingresos y de precio. Le ayudo a ver qué le queda.'))
        qa.append(('¿Cómo puedo ver una de estas casas?', 'Toque cualquier casa y pida una cita, o llámeme o mándeme un texto al 605-838-9140. Hablo español.'))
        links = f'<p><a href="{gm5}">Ayuda Give Me Five →</a> · <a href="{va}">Préstamos VA →</a></p>'
    else:
        h2 = f'{b}+ bedroom homes in {town}: what to know'
        qa = [(f'How much does a {b} bedroom home cost in {town}?',
               f'Right now the median list price for homes with {b}+ bedrooms for sale in {town} is {money(med)}. Prices run from {money(prices[0])} to {money(prices[-1])}'
               + (f', and {under} of the {n} homes are listed at $300,000 or less.' if under else '.') + ' These numbers update every day from the MLS.')]
        if sqft: qa.append(('How big are they?', f'The typical home on this list has about {sqft:,} sq ft' + (f', and {gar} of the {n} have a 2+ car garage.' if gar else '.')))
        if top: qa.append((f'Which neighborhoods have the most {b} bedroom homes for sale?', 'Right now: ' + ', '.join(f'{k} ({v})' for k, v in top) + '.'))
        qa.append(('Can I get help with the down payment?', 'You may. South Dakota Housing’s Give Me Five program can help first-time buyers with the down payment, and veterans can use a VA loan. You must qualify, and income and price limits apply. I’ll help you see what fits.'))
        qa.append(('How do I see one of these homes?', 'Tap any home to request a showing, or call or text me at 605-838-9140.'))
        links = f'<p><a href="{gm5}">Give Me Five down payment help →</a> · <a href="{va}">VA loans →</a></p>'
    body = ''.join(f'<h3>{e(q)}</h3><p>{e(a)}</p>' for q, a in qa)
    html_ = f'<div class="lp-bedinfo"><h2 class="lp-gh">{e(h2)}</h2>{body}{links}</div>'
    ld = {'@context': 'https://schema.org', '@type': 'FAQPage', 'mainEntity': [{'@type': 'Question', 'name': q, 'acceptedAnswer': {'@type': 'Answer', 'text': a}} for q, a in qa]}
    return html_, '<script type="application/ld+json">' + json.dumps(ld, ensure_ascii=False).replace('</', '<\\/') + '</script>\n'

def price_info(c, homes, es):
    """Price pages ("homes under $300K in Sioux Falls"): a short guide with live numbers + FAQ, like bed_info."""
    m = re.search(r'/under-(\d+)k/$', c.en_url)
    if not m or len(homes) < 5: return '', ''
    cap, town = int(m.group(1)) * 1000, (c.q or 'the Sioux Falls area')
    prices = sorted(x['listPrice'] for x in homes if x.get('listPrice'))
    if not prices: return '', ''
    n, med = len(homes), prices[len(prices) // 2]
    beds = sorted(((x.get('property') or {}).get('bedrooms') or 0) for x in homes)
    mbed = beds[len(beds) // 2]
    b3 = sum(1 for v in beds if v >= 3)
    areas = sorted(((x.get('property') or {}).get('area') or 0) for x in homes if (x.get('property') or {}).get('area'))
    sqft = areas[len(areas) // 2] if areas else 0
    condo = sum(1 for x in homes if is_condo(x))
    cnt = defaultdict(int)
    for x in homes:
        sd = nice_sub((x.get('property') or {}).get('subdivision'))
        if sd and len(sd) > 2: cnt[sd] += 1
    top = [(k, v) for k, v in sorted(cnt.items(), key=lambda kv: -kv[1]) if v >= 2][:3]
    gm5 = T(es, '/blog/give-me-five-down-payment-assistance/', '/es/blog/give-me-five-ayuda-pago-inicial/')
    va = T(es, '/va-loans-sioux-falls/', '/es/prestamo-va-sioux-falls/')
    capt = kfmt(cap)
    if es:
        h2 = f'Casas por menos de {capt} en {town}: lo que debe saber'
        qa = [(f'¿Qué casas hay por menos de {capt} en {town}?',
               f'Hoy hay {n} casas en venta en {town} por {capt} o menos. El precio mediano es {money(med)}'
               + (f', la casa típica tiene {mbed} recámaras' if mbed else '') + (f' y unos {sqft:,} pies²' if sqft else '') + '.'
               + (f' {b3} de ellas tienen 3 recámaras o más.' if b3 else '') + ' Estos números se actualizan cada día con el MLS.')]
        if condo: qa.append(('¿Son casas o condominios?', f'{n - condo} son casas y {condo} son condominios o casas adosadas (townhomes).'))
        if top: qa.append((f'¿En qué vecindarios hay más casas a este precio?', 'Ahora mismo: ' + ', '.join(f'{k} ({v})' for k, v in top) + '.'))
        qa.append(('¿Hay ayuda para el pago inicial?', 'Sí, puede haber. El programa Give Me Five de South Dakota Housing puede ayudar a compradores de primera vez con el pago inicial, y los veteranos pueden usar un préstamo VA. Hay que calificar y hay límites de ingresos y de precio. Le ayudo a ver qué le queda.'))
        qa.append(('¿Cómo puedo ver una de estas casas?', 'Toque cualquier casa y pida una cita, o llámeme o mándeme un texto al 605-838-9140. Hablo español.'))
        links = f'<p><a href="{gm5}">Ayuda Give Me Five →</a> · <a href="{va}">Préstamos VA →</a></p>'
    else:
        h2 = f'Homes under {capt} in {town}: what to know'
        qa = [(f'What can you buy for under {capt} in {town}?',
               f'Right now there are {n} homes for sale in {town} at {capt} or less. The median list price is {money(med)}'
               + (f', and the typical home has {mbed} bedrooms' if mbed else '') + (f' and about {sqft:,} sq ft' if sqft else '') + '.'
               + (f' {b3} of them have 3 or more bedrooms.' if b3 else '') + ' These numbers update every day from the MLS.')]
        if condo: qa.append(('Are they houses or condos?', f'{n - condo} are houses and {condo} are condos or townhomes.'))
        if top: qa.append(('Which neighborhoods have the most homes at this price?', 'Right now: ' + ', '.join(f'{k} ({v})' for k, v in top) + '.'))
        qa.append(('Can I get help with the down payment?', 'You may. South Dakota Housing’s Give Me Five program can help first-time buyers with the down payment, and veterans can use a VA loan. You must qualify, and income and price limits apply. I’ll help you see what fits.'))
        qa.append(('How do I see one of these homes?', 'Tap any home to request a showing, or call or text me at 605-838-9140.'))
        links = f'<p><a href="{gm5}">Give Me Five down payment help →</a> · <a href="{va}">VA loans →</a></p>'
    body = ''.join(f'<h3>{e(q)}</h3><p>{e(a)}</p>' for q, a in qa)
    html_ = f'<div class="lp-bedinfo"><h2 class="lp-gh">{e(h2)}</h2>{body}{links}</div>'
    ld = {'@context': 'https://schema.org', '@type': 'FAQPage', 'mainEntity': [{'@type': 'Question', 'name': q, 'acceptedAnswer': {'@type': 'Answer', 'text': a}} for q, a in qa]}
    return html_, '<script type="application/ld+json">' + json.dumps(ld, ensure_ascii=False).replace('</', '<\\/') + '</script>\n'

# Buying questions for the condo and townhome pages (sources: HUD/FHA, VA, Fannie Mae and NAR consumer guides, checked Dec 2026)
CONDO_QA = ([
    ('What is the difference between a condo and a townhome?', 'With a condo you usually own the inside of your unit and share ownership of the building and grounds. With a townhome you usually own the building and often the land under it, with one or more shared walls. The legal papers decide it, not the look of the home, so check how each one is recorded before you make an offer.'),
    ('What do HOA dues cover, and what should I ask?', 'It depends on the association. Dues often pay for lawn care, snow removal, outside upkeep and insurance on the building. Before you buy, ask for the budget, the reserve fund, the rules, recent meeting minutes and any special assessments that are planned. Some townhomes and twin homes have no HOA at all.'),
    ('Can I use an FHA or VA loan to buy a condo?', 'Often, but the condo project itself has to meet the loan program’s rules, not just you. FHA and VA each keep a list of approved condo projects, and FHA can sometimes approve a single unit. Ask your lender to check the project before you make an offer. Many townhomes are financed like a regular house.'),
    ('What insurance do I need for a condo?', 'The association’s master policy covers the building and shared areas. You usually need your own policy, called an HO-6, for the inside of your unit, your belongings and liability. Ask for a copy of the master policy so your insurance agent can match it.'),
], [
    ('¿Cuál es la diferencia entre un condominio y una casa adosada?', 'En un condominio normalmente usted es dueño del interior de su unidad y comparte el edificio y los terrenos. En una casa adosada (townhome) normalmente es dueño del edificio y muchas veces del terreno, con una o más paredes compartidas. Lo deciden los papeles legales, no la apariencia; revíselo antes de hacer una oferta.'),
    ('¿Qué cubre la cuota de la asociación (HOA) y qué debo preguntar?', 'Depende de la asociación. Muchas veces paga el pasto, la nieve, el mantenimiento de afuera y el seguro del edificio. Antes de comprar, pida el presupuesto, el fondo de reserva, las reglas, las notas de las juntas y si viene algún cobro especial. Algunas casas adosadas no tienen asociación.'),
    ('¿Puedo usar un préstamo FHA o VA para un condominio?', 'Muchas veces sí, pero el proyecto de condominios también tiene que cumplir las reglas del préstamo. FHA y VA tienen listas de proyectos aprobados, y a veces FHA aprueba una sola unidad. Pida a su prestamista que lo revise antes de hacer una oferta. Muchas casas adosadas se financian como una casa normal.'),
    ('¿Qué seguro necesito para un condominio?', 'La póliza de la asociación cubre el edificio y las áreas compartidas. Normalmente usted necesita su propia póliza, llamada HO-6, para el interior, sus cosas y su responsabilidad. Pida una copia de la póliza de la asociación para su agente de seguros.'),
])

def live_info(c, homes, es):
    """Every other list page (neighborhoods, school districts, acreage, condos, ranch homes, towns without a town guide):
    a short "what to know" section built only from live MLS numbers, plus FAQ data for Google. Facts only; no claims
    about who a place is good for (fair housing)."""
    u = c.en_url
    if len(homes) < 5 or u == '/homes-for-sale/' or re.search(r'/(new-this-week|price-cuts|under-\d+k|\d-bedrooms)/$', u): return '', ''
    P = lambda x: x.get('property') or {}
    prices = sorted(x['listPrice'] for x in homes if x.get('listPrice'))
    if not prices: return '', ''
    n, med = len(homes), prices[len(prices) // 2]
    mid = lambda xs: xs[len(xs) // 2] if xs else 0
    sqft = mid(sorted(P(x).get('area') for x in homes if P(x).get('area')))
    beds = mid(sorted(P(x).get('bedrooms') for x in homes if P(x).get('bedrooms')))
    yb = mid(sorted(P(x).get('yearBuilt') for x in homes if (P(x).get('yearBuilt') or 0) > 1800))
    under = sum(1 for v in prices if v <= 300000)
    def tops(key, k=3, minv=2):
        cnt = defaultdict(int)
        for x in homes:
            v = key(x)
            if v: cnt[v] += 1
        return [(a, b) for a, b in sorted(cnt.items(), key=lambda kv: -kv[1]) if b >= minv][:k]
    towns = tops(town_of)
    subs = tops(lambda x: (lambda s_: s_ if s_ and len(s_) > 2 else '')(nice_sub(P(x).get('subdivision'))))
    dists = tops(lambda x: nice_district((x.get('school') or {}).get('district')), 2, 1)
    ac = mid(sorted(acres(x) for x in homes if acres(x)))
    condo = sum(1 for x in homes if is_condo(x))
    name = (c.h1[1] if es else c.h1[0])
    kind = ('nbhd' if '/neighborhoods/' in u else 'dist' if '/school-districts/' in u else 'acre' if u.endswith('/acreage/')
            else 'condo' if u.endswith('/condos-townhomes/') else 'ranch' if u.endswith('/ranch-homes/') else 'town')
    lst = lambda xs: ', '.join(f'{a} ({b})' for a, b in xs)
    place = re.sub(r'^(Homes for Sale in (the )?|Casas en venta en (el )?(distrito escolar |vecindario )?)', '', name)
    if kind in ('acre', 'condo', 'ranch', 'town') and place == name: place = T(es, 'the Sioux Falls area', 'el área de Sioux Falls')
    if u == '/homes-for-sale/sioux-falls-sd/condos-townhomes/': place = 'Sioux Falls'
    if kind == 'dist': place = T(es, f'the {place}', f'el distrito escolar {place}')
    what = {'acre': T(es, 'acreage homes', 'casas con terreno'), 'condo': T(es, 'condos and townhomes', 'condominios y casas adosadas'), 'ranch': T(es, 'ranch-style homes', 'casas estilo rancho')}.get(kind, T(es, 'homes', 'casas'))
    gm5 = T(es, '/blog/give-me-five-down-payment-assistance/', '/es/blog/give-me-five-ayuda-pago-inicial/')
    va = T(es, '/va-loans-sioux-falls/', '/es/prestamo-va-sioux-falls/')
    qa = []
    if es:
        h2 = f'{name}: lo que debe saber'
        qa.append((f'¿Cuánto cuestan las {what} en venta en {place}?', f'Hoy hay {n} {what} en venta en {place}. El precio mediano es {money(med)} y van de {money(prices[0])} a {money(prices[-1])}'
                   + (f'. {under} cuestan $300,000 o menos.' if under else '.') + ' Estos números se actualizan cada día con el MLS.'))
        size = ' '.join(x for x in ((f'La casa típica tiene {beds} recámaras' if beds else ''), (f'y unos {sqft:,} pies²' if sqft else ''), (f'y se construyó alrededor de {yb}' if yb else '')) if x)
        if size: qa.append((f'¿Cómo son las casas en {place}?', size + '.'))
        if kind == 'acre' and ac: qa.append(('¿Cuánto terreno tienen?', f'La casa típica de esta lista tiene unos {ac:g} acres.' + (f' Pueblos con más casas así: {lst(towns)}.' if towns else '')))
        if kind == 'condo' and towns: qa.append(('¿Dónde hay más?', f'Ahora mismo: {lst(subs if len(towns) == 1 and subs else towns)}. Pregunte siempre qué cubre la cuota de la asociación (HOA).'))
        if kind == 'condo': qa += CONDO_QA[1]
        if kind in ('nbhd',) and dists: qa.append(('¿A qué distrito escolar pertenecen?', 'Según el MLS: ' + ', '.join(a for a, b in dists) + '. Confirme siempre con el distrito.'))
        if kind in ('dist', 'town') and subs: qa.append(('¿En qué vecindarios hay más casas en venta?', f'Ahora mismo: {lst(subs)}.'))
        if kind == 'dist' and towns: qa.append(('¿En qué pueblos?', f'Ahora mismo: {lst(towns)}.'))
        if kind == 'town' and condo: qa.append(('¿Son casas o condominios?', f'{n - condo} son casas y {condo} son condominios o casas adosadas.'))
        qa.append(('¿Hay ayuda para el pago inicial?', 'Puede haber. El programa Give Me Five de South Dakota Housing puede ayudar a compradores de primera vez, y los veteranos pueden usar un préstamo VA. Hay que calificar y hay límites de ingresos y de precio.'))
        qa.append(('¿Cómo puedo ver una de estas casas?', 'Toque cualquier casa y pida una cita, o llámeme o mándeme un texto al 605-838-9140. Hablo español.'))
        links = f'<p><a href="{gm5}">Ayuda Give Me Five →</a> · <a href="{va}">Préstamos VA →</a></p>'
    else:
        h2 = f'{name}: what to know'
        qa.append((f'How much do {what} for sale in {place} cost?', f'Right now there are {n} {what} for sale in {place}. The median list price is {money(med)}, with prices from {money(prices[0])} to {money(prices[-1])}'
                   + (f'. {under} are listed at $300,000 or less.' if under else '.') + ' These numbers update every day from the MLS.'))
        size = ' '.join(x for x in ((f'The typical home has {beds} bedrooms' if beds else ''), (f'and about {sqft:,} sq ft' if sqft else ''), (f'and was built around {yb}' if yb else '')) if x)
        if size: qa.append((f'What are the homes in {place} like?', size + '.'))
        if kind == 'acre' and ac: qa.append(('How much land do they have?', f'The typical home on this list sits on about {ac:g} acres.' + (f' Towns with the most: {lst(towns)}.' if towns else '')))
        if kind == 'condo' and towns: qa.append(('Where are most of them?', f'Right now: {lst(subs if len(towns) == 1 and subs else towns)}. Always ask what the HOA dues cover.'))
        if kind == 'condo': qa += CONDO_QA[0]
        if kind == 'nbhd' and dists: qa.append(('What school district are these homes in?', 'According to the MLS: ' + ', '.join(a for a, b in dists) + '. Always confirm with the district.'))
        if kind in ('dist', 'town') and subs: qa.append(('Which neighborhoods have the most homes for sale?', f'Right now: {lst(subs)}.'))
        if kind == 'dist' and towns: qa.append(('Which towns?', f'Right now: {lst(towns)}.'))
        if kind == 'town' and condo: qa.append(('Are they houses or condos?', f'{n - condo} are houses and {condo} are condos or townhomes.'))
        qa.append(('Can I get help with the down payment?', 'You may. South Dakota Housing’s Give Me Five program can help first-time buyers, and veterans can use a VA loan. You must qualify, and income and price limits apply.'))
        qa.append(('How do I see one of these homes?', 'Tap any home to request a showing, or call or text me at 605-838-9140.'))
        links = f'<p><a href="{gm5}">Give Me Five down payment help →</a> · <a href="{va}">VA loans →</a></p>'
    body = ''.join(f'<h3>{e(q)}</h3><p>{e(a)}</p>' for q, a in qa)
    html_ = f'<div class="lp-bedinfo"><h2 class="lp-gh">{e(h2)}</h2>{body}{links}</div>'
    ld = {'@context': 'https://schema.org', '@type': 'FAQPage', 'mainEntity': [{'@type': 'Question', 'name': q, 'acceptedAnswer': {'@type': 'Answer', 'text': a}} for q, a in qa]}
    return html_, '<script type="application/ld+json">' + json.dumps(ld, ensure_ascii=False).replace('</', '<\\/') + '</script>\n'

def coll_page(c, updated, es):
    homes = sorted(c.homes, key=lambda x: (x.get('listDate') or ''), reverse=True)
    n = len(homes)
    prices = sorted(x['listPrice'] for x in homes if x.get('listPrice'))
    med = prices[len(prices) // 2] if prices else 0
    new7 = sum(1 for x in homes if is_new_week(x))
    url = c.es_url if es else c.en_url
    h1, title, kw = (x[1] if es else x[0] for x in (c.h1, c.title, c.desc_kw))
    if len(title) > 60 and ', ' in title: title = title.rsplit(', ', 1)[0]  # long neighborhood name: drop the town
    search = T(es, '/search/', '/es/buscar-casas/') + (('?q=' + urllib.parse.quote(c.q)) if c.q else '')
    if es:
        lead = f'{n} casas en venta ahora' + (f' · precio mediano {money(med)}' if med else '') + (f' · {new7} nuevas esta semana' if new7 else '')
        desc = meta_desc(f'Vea {n} {kw}', ' con fotos y precios', '. Se actualiza cada día.', ' Marcos Diaz, Keller Williams Realty Sioux Falls.', ' Se habla español.')
    else:
        lead = f'{n} homes for sale right now' + (f' · median price {money(med)}' if med else '') + (f' · {new7} new this week' if new7 else '')
        desc = meta_desc(f'See {n} {kw}', ' with photos and prices', '. Updated daily.', ' Marcos Diaz, Keller Williams Realty Sioux Falls.')
    crumbs = [(T(es, 'Home', 'Inicio'), T(es, '/', '/es/')), (T(es, 'Homes for sale', 'Casas en venta'), T(es, '/homes-for-sale/', '/es/casas-en-venta/'))]
    crumbs += [(lab[1] if es else lab[0], u[1] if es else u[0]) for lab, u in c.crumbs]
    if c.en_url == '/homes-for-sale/': crumbs = crumbs[:1]
    crumbs_html = ' / '.join(f'<a href="{u}">{e(l)}</a>' for l, u in crumbs) + ' / ' + e(h1)
    cards = ''.join(card(x, url_of(x, es), es) for x in homes[:MAX_TOWN_CARDS])
    quick_html, groups_html = sub_groups(c.sub, es)
    a = c.alert
    alert = alert_box(es, a.get('q', ''), a.get('minprice', ''), a.get('maxprice', ''), a.get('minbeds', ''), a.get('type', ''), '',
                      T(es, 'New homes like these, sent to you as soon as they hit the market. Free, and you can stop anytime.',
                            'Casas nuevas como estas, apenas salgan a la venta. Es gratis y puede parar cuando quiera.')) if homes and a else ''
    area_btn = ''
    guide_html, faq_ld = area_guide(c.area, es) if c.area else ('', '')
    bed_html, bed_ld = bed_info(c, homes, es)
    if not bed_html: bed_html, bed_ld = price_info(c, homes, es)
    if not bed_html and not guide_html: bed_html, bed_ld = live_info(c, homes, es)
    if not faq_ld: faq_ld = bed_ld
    if c.area and not guide_html: area_btn = f'<a class="lp-btn" href="{T(es, "/areas/", "/es/areas/")}{c.area}.html">{T(es, "Living in ", "Conozca ")}{e(c.q)}</a>'
    empty = T(es, 'No homes like this are for sale right now. Call or text me and I’ll let you know as soon as one comes up.',
                  'Ahora no hay casas así en venta. Llámeme o mándeme un texto y le aviso cuando salga una.')
    body = f'''  <section class="lp-hero"><div class="lp-wrap">
    <p class="lp-crumbs">{crumbs_html}</p>
    <h1>{e(h1)}</h1><p>{lead}</p>
  </div></section>
  <section class="lp-body-sec"><div class="lp-wrap">
    <div class="lp-btns"><a class="lp-btn gold" href="{e(search)}">{T(es, "See them on the map", "Verlas en el mapa")}</a>{area_btn}{guide_btn(c, es)}<a class="lp-btn" href="tel:+16058389140">{T(es, "Call or text", "Llame o mande texto:")} 605-838-9140</a></div>
    {quick_html}
    {f'<div class="lp-grid">{cards}</div>' if cards else f'<p>{empty}</p>'}
    {f'<p><a href="{e(search)}">{T(es, f"See all {n} homes on the map →", f"Ver las {n} casas en el mapa →")}</a></p>' if n > MAX_TOWN_CARDS else ''}
    {bed_html}
    {groups_html}
    {alert}
  </div></section>
{guide_html}
  <section class="lp-body-sec"><div class="lp-wrap">
    <p class="lp-disc">{disclaimer(es, updated)}</p>
    {f'<p class="lp-foot">*{e(pay_note(es))}</p>' if homes else ''}
  </div></section>
{ALERT_JS if alert else ''}
'''
    _page(url.strip('/') + '/index.html', title if len(title) > 46 else f'{title} | Marcos Diaz', desc, body, lang='es' if es else 'en', canonical=SITE + url,
          alt_es=c.es_url, alt_en=c.en_url, head_extra=CSS + alts(c.en_url, c.es_url) + faq_ld)
    photo = next((x['photos'][0] for x in homes if x.get('photos')), None)
    if photo: set_og_image(url.strip('/') + '/index.html', px(photo, 1200), h1)
    return url


def sub_groups(subs, es):
    """Short quick links above the homes (new / price cuts), the rest grouped under headings below them."""
    def link(l, u, k, short=None):
        return f'<a href="{u[1] if es else u[0]}">{e(short or (l[1] if es else l[0]))} <b>({k})</b></a>'
    quick, price, beds, nb, other = [], [], [], [], []
    for l, u, k in subs:
        url = u[0]
        if url.endswith('new-this-week/'): quick.append(link(l, u, k, T(es, 'New this week', 'Nuevas esta semana')))
        elif url.endswith('price-cuts/'): quick.append(link(l, u, k, T(es, 'Price cuts', 'Bajaron de precio')))
        elif '/under-' in url:
            cap = url.rstrip('/').rsplit('under-', 1)[1].upper()
            price.append(link(l, u, k, T(es, f'Under ${cap}', f'Menos de ${cap}')))
        elif re.search(r'/(\d)-bedrooms/$', url):
            b = re.search(r'/(\d)-bedrooms/$', url).group(1)
            beds.append(link(l, u, k, T(es, f'{b}+ beds', f'{b}+ recámaras')))
        elif '/neighborhoods/' in url:
            name = re.sub(r'^(Homes for Sale in |Casas en venta en )', '', l[1] if es else l[0]).rsplit(',', 1)[0]
            nb.append(link(l, u, k, re.sub(r' neighborhood$', '', name)))
        else: other.append(link(l, u, k))
    quick_html = f'<div class="lp-towns lp-quick">{"".join(quick)}</div>' if quick else ''
    sec = lambda h, xs: f'<h2 class="lp-gh">{h}</h2><div class="lp-towns">{"".join(xs)}</div>' if xs else ''
    more = ''
    if len(nb) > 12:
        more = f'<details class="lp-more"><summary>{T(es, f"{len(nb) - 12} more neighborhoods", f"{len(nb) - 12} vecindarios más")}</summary><div class="lp-towns">{"".join(nb[12:])}</div></details>'
    groups = (sec(T(es, 'Shop by price', 'Por precio'), price) + sec(T(es, 'Shop by bedrooms', 'Por recámaras'), beds)
              + sec(T(es, 'Popular neighborhoods', 'Vecindarios populares'), nb[:12]) + more + sec(T(es, 'More searches', 'Más búsquedas'), other))
    return quick_html, (f'<div class="lp-groups">{groups}</div>' if groups else '')

# ---------- What goes in each set ----------
PRICE_CAPS = [200000, 250000, 300000, 350000, 400000, 500000]
def kfmt(n): return f'${n // 1000}K'
def acres(h):
    p = h.get('property') or {}
    if p.get('acres'): return float(p['acres'])
    if p.get('lotSizeArea'):
        u = str(p.get('lotSizeAreaUnits') or '').lower()
        return float(p['lotSizeArea']) if 'acre' in u or (not u and p['lotSizeArea'] < 200) else float(p['lotSizeArea']) / 43560
    return 0
THIS_YEAR = datetime.date.today().year
def is_new(h): return ((h.get('property') or {}).get('yearBuilt') or 0) >= THIS_YEAR - 1
def is_condo(h):
    p = h.get('property') or {}
    return p.get('type') == 'CND' or bool(re.search(r'condo|town', str(p.get('subTypeText') or ''), re.I))
def price_cut(h):
    o, l = h.get('originalListPrice') or 0, h.get('listPrice') or 0
    return o - l if o and l and o > l else 0
def is_new_week(h):
    # Use the real list date; the MLS days-on-market field is 0 for many older listings
    ld = str(h.get('listDate') or '')[:10]
    if ld:
        try: return (datetime.date.today() - datetime.date.fromisoformat(ld)).days <= 7
        except ValueError: pass
    d = (h.get('mls') or {}).get('daysOnMarket')
    return bool(d) and d <= 7

def fresh_subs(homes, base_en, base_es, where_en, where_es, q, crumbs, always=False):
    """'New this week' and 'Price cuts' pages. Area-wide ones are always built; town ones need 3+ homes."""
    out = []
    for en_s, es_s, test, h1, kw in (
        ('new-this-week', 'nuevas-esta-semana', is_new_week,
         (f'New Listings This Week {where_en}', f'Casas nuevas esta semana {where_es}'),
         (f'homes listed for sale this week {where_en}', f'casas que salieron a la venta esta semana {where_es}')),
        ('price-cuts', 'bajaron-de-precio', price_cut,
         (f'Price Cuts: Homes for Sale {where_en}', f'Casas que bajaron de precio {where_es}'),
         (f'homes with price reductions {where_en}', f'casas que bajaron de precio {where_es}'))):
        hs = [x for x in homes if test(x)]
        if always or len(hs) >= 3:
            if en_s == 'price-cuts': hs = sorted(hs, key=lambda x: -price_cut(x))
            out.append(Coll(f'{base_en}{en_s}/', f'{base_es}{es_s}/', h1, h1, kw, hs, crumbs, q=q, alert={'q': q} if q else {}))
    return out

def is_ranch(h): return bool(re.search(r'ranch', str((h.get('property') or {}).get('style') or ''), re.I))
ROMAN = re.compile(r'^(i{1,3}|iv|v|vi{1,3}|ix|x)$', re.I)
def nice_case(s):  # "KLEIN'S 2ND ADDN III" -> "Klein's 2nd Addn III"
    return ' '.join(w.upper() if ROMAN.match(w) else re.sub(r"^([a-z])", lambda m: m.group(1).upper(), w.lower()) for w in s.split())
SUB_JUNK = re.compile(r'temporary|check back|unknown|^none$|^n/?a$|metes|unplatted|^tbd$', re.I)
def nice_sub(s):
    s = str(s or '')
    if SUB_JUNK.search(s.strip()): return ''  # MLS placeholders, not real neighborhoods
    s = re.sub(r'\b(ADDN?|ADDITION|ADD\.?|SUBD?|SUBDIVISION|PLAT|PH(ASE)?\s*\w+)\b\.?', '', s, flags=re.I)
    # "Copper Creek Heights An To The City Of Sioux Falls" -> "Copper Creek Heights"
    s = re.sub(r'\b(an\s+|a\s+)?to\s+(the\s+)?(city\s+of\s+)?[A-Za-z .]+$', '', s, flags=re.I) if re.search(r'\bto\s+(the\s+)?(city|sioux|tea|harrisburg|brandon)', s, re.I) else s
    s = re.sub(r'(\d)(?!(?:st|nd|rd|th)\b)([A-Za-z]{2,})', r'\1 \2', s, flags=re.I)  # "41Ellis" -> "41 Ellis"
    s = re.sub(r'\s+(an|a)$', '', s.strip(), flags=re.I)
    s = re.sub(r'\s+', ' ', s).strip(' -,')
    if SUB_JUNK.search(s): return ''
    return nice_case(s) if s.isupper() or s.islower() else s
def fix_typos(s):  # spelling mistakes that come in from the MLS feed
    return re.sub(r'\bComminty\b', 'Community', str(s or ''))

def nice_district(s):
    s = fix_typos(s)
    s = re.sub(r'\bschool district\b|\bsd\b|\bdist(rict)?\b', '', str(s or ''), flags=re.I)
    s = re.sub(r'\s+', ' ', s).strip(' -,')
    return s.title() if s.isupper() or s.islower() else s

def price_beds_subs(homes, base_en, base_es, where_en, where_es, q, crumbs, alert_extra=None):
    """Price-cap and bedroom pages for one place. Returns list of Coll."""
    out, last = [], None
    for cap in PRICE_CAPS:
        hs = [x for x in homes if 0 < (x.get('listPrice') or 0) <= cap]
        if len(hs) >= 5 and len(hs) < len(homes) and len(hs) != last:
            last = len(hs); k = kfmt(cap).lower().replace('$', '')
            out.append(Coll(f'{base_en}under-{k}/', f'{base_es}menos-de-{k}/',
                            (f'Homes for Sale Under {kfmt(cap)} {where_en}', f'Casas en venta por menos de {kfmt(cap)} {where_es}'),
                            (f'Homes Under {kfmt(cap)} {where_en}', f'Casas por menos de {kfmt(cap)} {where_es}'),
                            (f'homes for sale under {kfmt(cap)} {where_en}', f'casas en venta por menos de {kfmt(cap)} {where_es}'),
                            hs, crumbs, q=q, alert=dict(alert_extra or {}, q=q, maxprice=cap)))
    for b in (3, 4, 5):
        hs = [x for x in homes if ((x.get('property') or {}).get('bedrooms') or 0) >= b]
        if len(hs) >= 5 and len(hs) < len(homes):
            out.append(Coll(f'{base_en}{b}-bedrooms/', f'{base_es}{b}-recamaras/',
                            (f'{b}+ Bedroom Homes for Sale {where_en}', f'Casas de {b} recámaras o más {where_es}'),
                            (f'{b} Bedroom Homes for Sale {where_en}', f'Casas de {b} recámaras {where_es}'),
                            (f'homes with {b}+ bedrooms for sale {where_en}', f'casas de {b} recámaras o más en venta {where_es}'),
                            hs, crumbs, q=q, alert=dict(alert_extra or {}, q=q, minbeds=b)))
    return out

def build_sets(homes, by_town):
    colls, town_coll, links = [], {}, defaultdict(dict)
    H, HE = '/homes-for-sale/', '/es/casas-en-venta/'
    # Towns + their price/bedroom pages + neighborhoods in town
    subs_by_town = defaultdict(lambda: defaultdict(list))
    for h in homes:
        sd = nice_sub((h.get('property') or {}).get('subdivision'))
        if sd and len(sd) > 2: subs_by_town[town_of(h)][sd].append(h)
    for t, hs in by_town.items():
        if not (t in TOWNS or len(hs) >= 3): continue
        slug, area = TOWNS.get(t, (slugify(t + ' sd'), None))
        en, es_ = f'{H}{slug}/', f'{HE}{slug}/'
        crumb = [((t, t), (en, es_))]
        kids = fresh_subs(hs, en, es_, f'in {t}, SD', f'en {t}, SD', t, crumb) + price_beds_subs(hs, en, es_, f'in {t}, SD', f'en {t}, SD', t, crumb)
        if t == 'Sioux Falls':  # people search "condos for sale sioux falls" and "townhomes for sale sioux falls"
            ch = [x for x in hs if is_condo(x)]
            if len(ch) >= 5:
                kids.append(Coll(f'{en}condos-townhomes/', f'{es_}condominios/',
                    (f'Condos & Townhomes for Sale in {t}, SD', f'Condominios y casas adosadas en venta en {t}, SD'),
                    (f'Condos & Townhomes for Sale in {t}, SD', f'Condominios en venta en {t}, SD'),
                    (f'condos and townhomes for sale in {t}, SD', f'condominios y casas adosadas en venta en {t}, SD'),
                    ch, crumb, q=t, alert={'q': t, 'type': 'condominium'}))
        nbhd = []
        for sd, shs in sorted(subs_by_town[t].items(), key=lambda kv: -len(kv[1])):
            if len(shs) < 3: continue
            ss = slugify(sd)
            c = Coll(f'{H}neighborhoods/{ss}/', f'{HE}vecindarios/{ss}/',
                     (f'Homes for Sale in {sd}, {t}', f'Casas en venta en {sd}, {t}'),
                     (f'{sd} Homes for Sale, {t} SD', f'Casas en venta en {sd}, {t} SD'),
                     (f'homes for sale in the {sd} neighborhood of {t}, SD', f'casas en venta en el vecindario {sd} de {t}, SD'),
                     shs, crumb, q=t, alert={'q': t})
            nbhd.append(c)
            for x in shs: links[x['mlsId']]['sub'] = (sd, c.en_url, c.es_url)
        sub = [((c.h1[0].replace(f' in {t}, SD', ''), c.h1[1].replace(f' en {t}, SD', '')), (c.en_url, c.es_url), len(c.homes)) for c in kids]
        sub += [((f'{c.h1[0].split(" in ")[1].split(",")[0]} neighborhood', f'Vecindario {c.h1[1].split(" en ")[1].split(",")[0]}'), (c.en_url, c.es_url), len(c.homes)) for c in nbhd]
        tc = Coll(en, es_, (f'Homes for Sale in {t}, SD', f'Casas en venta en {t}, SD'),
                  (f'{t}, SD Homes for Sale | {len(hs)} Listings', f'Casas en venta en {t}, SD | {len(hs)} casas'),
                  (f'homes for sale in {t}, SD', f'casas en venta en {t}, SD'), hs, (), area, t, {'q': t}, sub)
        town_coll[t] = tc
        colls += [tc] + kids + nbhd
        for x in hs: links[x['mlsId']]['town'] = (t, en, es_)
    # School districts
    dist = defaultdict(list)
    for h in homes:
        d = nice_district((h.get('school') or {}).get('district'))
        if d and len(d) > 1: dist[d].append(h)
    district_colls = []
    for d, hs in sorted(dist.items(), key=lambda kv: -len(kv[1])):
        if len(hs) < 3: continue
        ds = slugify(d)
        c = Coll(f'{H}school-districts/{ds}/', f'{HE}distritos-escolares/{ds}/',
                 (f'Homes for Sale in the {d} School District', f'Casas en venta en el distrito escolar {d}'),
                 (f'{d} School District Homes for Sale', f'Casas en el distrito escolar {d}'),
                 (f'homes for sale in the {d} School District', f'casas en venta en el distrito escolar {d}'), hs, alert={})
        district_colls.append(c)
        for x in hs: links[x['mlsId']]['district'] = (d, c.en_url, c.es_url)
    # Area-wide searches
    wide = []
    def add(en_slug, es_slug, h1, title, kw, hs, alert=None):
        if len(hs) >= 3: wide.append(Coll(f'{H}{en_slug}/', f'{HE}{es_slug}/', h1, title, kw, hs, alert=alert or {}))
    near = ('near Sioux Falls, SD', 'cerca de Sioux Falls, SD')
    add('acreage', 'con-terreno', (f'Homes with Acreage for Sale {near[0]}', f'Casas con terreno (un acre o más) {near[1]}'),
        ('Acreage Homes for Sale Near Sioux Falls', 'Casas con terreno cerca de Sioux Falls'),
        (f'homes on 1+ acre for sale {near[0]}', f'casas con un acre o más en venta {near[1]}'), [x for x in homes if acres(x) >= 1])
    add('new-construction', 'construccion-nueva', (f'New Construction Homes for Sale {near[0]}', f'Casas nuevas en venta {near[1]}'),
        ('New Construction Homes Near Sioux Falls', 'Casas nuevas cerca de Sioux Falls'),
        (f'new construction homes for sale {near[0]}', f'casas nuevas en venta {near[1]}'), [x for x in homes if is_new(x)])
    add('condos-townhomes', 'condominios', (f'Condos & Townhomes for Sale {near[0]}', f'Condominios y casas adosadas en venta {near[1]}'),
        ('Condos & Townhomes for Sale Near Sioux Falls', 'Condominios en venta cerca de Sioux Falls'),
        (f'condos and townhomes for sale {near[0]}', f'condominios y casas adosadas en venta {near[1]}'), [x for x in homes if is_condo(x)], {'type': 'condominium'})
    add('ranch-homes', 'casas-de-un-piso', (f'Ranch Homes for Sale {near[0]}', f'Casas estilo rancho (un piso) en venta {near[1]}'),
        ('Ranch-Style Homes for Sale Near Sioux Falls', 'Casas de un piso cerca de Sioux Falls'),
        (f'ranch-style homes for sale {near[0]}', f'casas estilo rancho en venta {near[1]}'), [x for x in homes if is_ranch(x)])
    wide = fresh_subs(homes, H, HE, near[0], near[1], '', [], always=True) + wide + price_beds_subs(homes, H, HE, near[0], near[1], '', [])
    colls += district_colls + wide
    # Hub
    tlinks = [((t, t), (c.en_url, c.es_url), len(c.homes)) for t, c in sorted(town_coll.items(), key=lambda kv: (kv[0] != 'Sioux Falls', -len(kv[1].homes), kv[0])) if c.homes]
    wl = [((c.h1[0].replace(' for Sale near Sioux Falls, SD', '').replace(' near Sioux Falls, SD', ''), c.h1[1].replace(' en venta cerca de Sioux Falls, SD', '').replace(' cerca de Sioux Falls, SD', '')), (c.en_url, c.es_url), len(c.homes)) for c in wide]
    dl = [((c.h1[0].replace('Homes for Sale in the ', ''), c.h1[1].replace('Casas en venta en el distrito escolar ', 'Distrito ')), (c.en_url, c.es_url), len(c.homes)) for c in district_colls]
    hub = Coll(H, HE, ('Homes for Sale in Sioux Falls & Nearby Towns', 'Casas en venta en Sioux Falls y pueblos cercanos'),
               ('Homes for Sale in Sioux Falls & Nearby Towns', 'Casas en venta en Sioux Falls y pueblos cercanos'),
               ('homes for sale in Sioux Falls, Tea, Harrisburg, Brandon and nearby towns', 'casas en venta en Sioux Falls, Tea, Harrisburg, Brandon y pueblos cercanos'),
               [], sub=tlinks + wl + dl)
    hub.homes_count = len(homes)
    return [hub] + colls, links

def hub_fix(c, n):
    """The hub lists links, not homes: give it the total count without printing every card."""
    for es in (False, True):
        fp = os.path.join(ROOT, (c.es_url if es else c.en_url).strip('/') + '/index.html')
        s = open(fp).read()
        s = s.replace('<p>0 homes for sale right now</p>', f'<p>{n} homes for sale right now in Sioux Falls and nearby towns. Pick a town or a search below.</p>')
        s = s.replace('<p>0 casas en venta ahora</p>', f'<p>{n} casas en venta ahora en Sioux Falls y pueblos cercanos. Escoja un pueblo o una búsqueda.</p>')
        s = s.replace('See 0 homes for sale', f'See {n} homes for sale').replace('Vea 0 casas en venta', f'Vea {n} casas en venta')
        s = re.sub(r'<p>(No homes like this are for sale right now|Ahora no hay casas así en venta)[^<]*</p>', '', s)
        open(fp, 'w').write(s)

def utc_stamp(m):
    """Listing 'modified' time as YYYY-MM-DDTHH:MM:SSZ in UTC ('' if missing)."""
    m = str(m or '')
    try:
        t = datetime.datetime.fromisoformat(m.replace('Z', '+00:00'))
        if t.tzinfo: t = t.astimezone(datetime.timezone.utc)
        return t.strftime('%Y-%m-%dT%H:%M:%SZ')
    except ValueError:
        return m[:10]

# ---------- Main ----------
NC0, NC1 = '<!--NC-LIVE-->', '<!--/NC-LIVE-->'
NC_GUIDES = (('new-construction-sioux-falls/index.html', False), ('es/construccion-nueva-sioux-falls/index.html', True))
NC_OLD = ('/homes-for-sale/new-construction/', '/es/casas-en-venta/construccion-nueva/')
NC_STYLE = ('.nc-more{margin:14px 0 26px}.nc-table-wrap{overflow-x:auto}'
            '.nc-table{width:100%;border-collapse:collapse;margin:10px 0 18px;font-size:.95rem}'
            '.nc-table th,.nc-table td{text-align:left;padding:9px 10px;border-bottom:1px solid #e6e0d6}'
            '.nc-table th{font-weight:600;color:var(--navy)}')

def newcon_guides(homes, updated, links):
    """New construction buyer guide (EN + ES) gets the live new-build listings and a neighborhood table, so it is the one
    page for "new construction homes Sioux Falls". The old new-construction listing page forwards to it."""
    hs = sorted([x for x in homes if is_new(x)], key=lambda x: (x.get('listDate') or ''), reverse=True)
    if len(hs) < 3: return False
    prices = sorted(x['listPrice'] for x in hs if x.get('listPrice'))
    med = prices[len(prices) // 2] if prices else 0
    lo, hi = (money(prices[0]), money(prices[-1])) if prices else ('', '')
    groups = defaultdict(list)
    for x in hs:
        sd = nice_sub((x.get('property') or {}).get('subdivision'))
        if sd and len(sd) > 2: groups[(sd, town_of(x))].append(x)
    rows = sorted(groups.items(), key=lambda kv: (-len(kv[1]), kv[0]))[:15]

    def nb_row(sd, town, items, es):
        sub = links.get(items[0]['mlsId'], {}).get('sub')
        if sub and sub[0] == sd: u = sub[2] if es else sub[1]
        else: u = T(es, '/search/?q=', '/es/buscar-casas/?q=') + urllib.parse.quote(sd)
        ps = sorted(i['listPrice'] for i in items if i.get('listPrice'))
        rng = (money(ps[0]) if ps[0] == ps[-1] else f'{money(ps[0])} – {money(ps[-1])}') if ps else ''
        return f'<tr><td><a href="{e(u)}">{e(sd)}</a></td><td>{e(town)}</td><td>{len(items)}</td><td>{rng}</td></tr>'

    for fp, es in NC_GUIDES:
        path = os.path.join(ROOT, fp)
        if not os.path.exists(path): continue
        doc = open(path, encoding='utf-8').read()
        doc = re.sub(re.escape(NC0) + r'.*?' + re.escape(NC1) + r'\n?', '', doc, flags=re.S)
        if es:
            summary = (f'<strong>{len(hs)} casas nuevas</strong> (construidas en {THIS_YEAR - 1} o después) están en venta ahora en Sioux Falls y los pueblos cercanos'
                       + (f', de {lo} a {hi} (precio mediano {money(med)})' if prices else '') + '. Se actualiza varias veces al día desde el MLS.')
        else:
            summary = (f'<strong>{len(hs)} new construction homes</strong> (built {THIS_YEAR - 1} or later) are for sale right now in Sioux Falls and nearby towns'
                       + (f', from {lo} to {hi} (median {money(med)})' if prices else '') + '. Updated several times a day from the MLS.')
        table = ''.join(nb_row(sd, t, it, es) for (sd, t), it in rows)
        # Live prices by town (median, houses vs townhomes/condos), so the page answers "how much do new homes cost here?"
        by_t = defaultdict(list)
        for x in hs:
            if x.get('listPrice'): by_t[town_of(x)].append(x)
        trows = ''
        for t_, its in sorted(by_t.items(), key=lambda kv: -len(kv[1]))[:8]:
            if len(its) < 2: continue
            ps = sorted(i['listPrice'] for i in its)
            nc = sum(1 for i in its if is_condo(i))
            trows += (f'<tr><td>{e(t_)}</td><td>{len(its)}</td><td>{money(ps[len(ps) // 2])}</td><td>{money(ps[0])}</td>'
                      f'<td>{len(its) - nc} / {nc}</td></tr>')
        town_html = ''
        if trows:
            th = ''.join(f'<th>{h}</th>' for h in (T(es, 'Town', 'Pueblo'), T(es, 'Homes', 'Casas'), T(es, 'Median price', 'Precio mediano'),
                                                    T(es, 'Lowest price', 'Precio más bajo'), T(es, 'Houses / townhomes & condos', 'Casas / adosadas y condominios')))
            town_html = (f'<h3>{T(es, "What new construction costs by town", "Cuánto cuestan las casas nuevas por pueblo")}</h3>\n'
                         f'      <div class="nc-table-wrap"><table class="nc-table"><thead><tr>{th}</tr></thead><tbody>{trows}</tbody></table></div>')
        table_html = ''
        if table:
            heads = ''.join(f'<th>{h}</th>' for h in (T(es, 'Neighborhood', 'Vecindario'), T(es, 'Town', 'Pueblo'), T(es, 'Homes', 'Casas'), T(es, 'Price range', 'Precios')))
            table_html = (f'<h3>{T(es, "Neighborhoods with new homes for sale", "Vecindarios con casas nuevas en venta")}</h3>\n'
                          f'      <div class="nc-table-wrap"><table class="nc-table"><thead><tr>{heads}</tr></thead><tbody>{table}</tbody></table></div>')
        search = T(es, '/search/', '/es/buscar-casas/') + f'?minyear={THIS_YEAR - 1}'
        cards = ''.join(card(x, url_of(x, es), es) for x in hs[:9])
        see_all = T(es, f'See all {len(hs)} on the map', f'Ver las {len(hs)} en el mapa')
        block = (f'{NC0}\n'
                 f'      <h2 id="homes">{T(es, "New construction homes for sale right now", "Casas nuevas en venta ahora")}</h2>\n'
                 f'      <div class="prose"><p>{summary}</p></div>\n'
                 f'      <div class="lp-grid">{cards}</div>\n'
                 f'      <p class="nc-more"><a class="btn btn-gold" href="{e(search)}">{see_all}</a></p>\n'
                 f'      {town_html}\n'
                 f'      {table_html}\n'
                 f'      <p class="lp-disc">{disclaimer(es, updated)}</p>\n'
                 f'      <p class="lp-foot">*{e(pay_note(es))}</p>\n'
                 f'{NC1}\n')
        h2s = [m.start() for m in re.finditer(r'\n\s*<h2>', doc)]
        if len(h2s) < 2: continue
        doc = doc[:h2s[1]] + '\n' + block + doc[h2s[1]:]
        style = CSS.replace('</style>', NC_STYLE + '</style>')
        doc = re.sub(r'<!--NC-CSS-->.*?<!--/NC-CSS-->\n?', '', doc, flags=re.S)
        doc = doc.replace('</head>', '<!--NC-CSS-->' + style + '<!--/NC-CSS-->\n</head>', 1)
        open(path, 'w', encoding='utf-8').write(doc)
    return True

def main():
    raw = fetch_listings()
    for h in raw: numbers(h)
    homes = [h for h in raw if h.get('mlsId') and h.get('internetEntireListingDisplay') is not False and town_of(h)
             and str((h.get('mls') or {}).get('status') or 'Active').replace(' ', '').lower() in ('active', 'activeundercontract', '')]
    if not homes: sys.exit('No listings could be shown – stopping so the site is not emptied.')
    updated = last_update()
    by_town = defaultdict(list)
    for h in homes: by_town[town_of(h)].append(h)
    for t in TOWNS: by_town.setdefault(t, [])  # every town with an area page gets a page, even with no homes today
    colls, links = build_sets(homes, by_town)
    urls = []
    for t, hs in by_town.items():
        for h in hs:
            d = utc_stamp(h.get('modified'))  # full UTC time, so IndexNow can send only what changed since the last run
            urls += [(home_page(h, hs, updated, False, links[h['mlsId']]), d), (home_page(h, hs, updated, True, links[h['mlsId']]), d)]
    for c in colls:
        urls += [(coll_page(c, updated, False), ''), (coll_page(c, updated, True), '')]
    hub_fix(colls[0], len(homes))
    if newcon_guides(homes, updated, links):
        urls = [(u, d) for u, d in urls if u not in NC_OLD]
        for old_u, guide in zip(NC_OLD, ('/new-construction-sioux-falls/', '/es/construccion-nueva-sioux-falls/')):
            fp = os.path.join(ROOT, old_u.strip('/') + '/index.html'); to = SITE + guide
            if os.path.exists(fp):
                open(fp, 'w', encoding='utf-8').write(f'<!DOCTYPE html><html><head><meta charset="utf-8"><title>Moved</title><link rel="canonical" href="{to}">'
                    f'<meta name="robots" content="noindex"><meta http-equiv="refresh" content="0; url={to}#homes"></head><body><a href="{to}">{to}</a></body></html>\n')

    today = datetime.date.today().isoformat()
    sm = ['<?xml version="1.0" encoding="UTF-8"?>', '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">']
    sm += [f'  <url><loc>{SITE}{u}</loc><lastmod>{d or today}</lastmod></url>' for u, d in urls]
    sm.append('</urlset>')
    open(os.path.join(ROOT, 'homes-sitemap.xml'), 'w').write('\n'.join(sm) + '\n')
    rb = os.path.join(ROOT, 'robots.txt'); r = open(rb).read()
    if 'homes-sitemap.xml' not in r: open(rb, 'a').write(f'Sitemap: {SITE}/homes-sitemap.xml\n')

    # Area pages: "See homes for sale" buttons go to the new town pages instead of the KW search
    for area, tslug in AREA_TO_TOWN.items():
        for f, base in ((f'areas/{area}.html', '/homes-for-sale/'), (f'es/areas/{area}.html', '/es/casas-en-venta/')):
            fp = os.path.join(ROOT, f)
            if not os.path.exists(fp): continue
            s = open(fp).read()
            s = re.sub(r'href="https://marcos\.kw\.com/search/sale\?viewport=[^"]*"( class="btn[^"]*") target="_blank" rel="noopener"', lambda m: f'href="{base}{tslug}/"{m.group(1)}', s)
            open(fp, 'w').write(s)
    for area in MERGED:
        for es in (False, True):
            fp = os.path.join(ROOT, ('es/areas/' if es else 'areas/') + area + '.html')
            if not os.path.exists(fp): continue
            to = SITE + area_url(area, es)
            open(fp, 'w', encoding='utf-8').write(f'<!DOCTYPE html><html lang="{"es" if es else "en"}"><head><meta charset="utf-8"><title>Moved</title>'
                f'<link rel="canonical" href="{to}"><meta name="robots" content="noindex"><meta http-equiv="refresh" content="0; url={to}">'
                f'<script>location.replace("{to}"+location.search+location.hash)</script></head><body><a href="{to}">{to}</a></body></html>\n')
    mls_missing(homes)
    print(f'Listing pages: {len(homes)} homes, {len(colls)} list pages (x2 languages), {len(urls)} URLs in homes-sitemap.xml')

if __name__ == '__main__':
    main()
