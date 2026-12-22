# Adds a live "housing market right now" section to each town page (areas/*.html and es/areas/*.html),
# built from the homes for sale in the MLS feed: how many homes, typical asking price, price range,
# how long homes have been listed, newer builds, home types, homes under $300K, and the neighborhoods
# with the most homes for sale. Also adds two town-specific questions to the page's FAQ (and its FAQ schema).
#
# Runs during every publish (deploy.yml), right after the listing pages are built, so the numbers stay
# current (the scheduled publish runs every 4 hours). Our feed has no sold data, so everything here is
# about homes FOR SALE, and the page says so.
#
# Safe to run again: everything it adds sits between <!--town-market--> markers and is replaced each time.
# Test without the network: LISTINGS_FILE=sample.json python3 tools/build_town_market.py
import os, re, sys, json, html, datetime, statistics
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import build_listing_pages as L
from build_town_pages import TOWNS, NAMES, NAMES_ES

TODAY = datetime.date.today()
FOR_SALE = ('active', '')
M0, M1 = '<!--town-market-->', '<!--/town-market-->'
F0, F1 = '<!--town-market-faq-->', '<!--/town-market-faq-->'
MONTHS_ES = ['enero', 'febrero', 'marzo', 'abril', 'mayo', 'junio', 'julio', 'agosto', 'septiembre', 'octubre', 'noviembre', 'diciembre']

def T(es, en, sp): return sp if es else en
def money(n): return '${:,.0f}'.format(n)
def k(n):
    if n < 999_500: return f'${round(n / 1000):,}K'
    return '$' + f'{n / 1_000_000:.2f}'.rstrip('0').rstrip('.') + 'M'

def status(h): return str((h.get('mls') or {}).get('status') or 'Active').replace(' ', '').lower()
def days_listed(h):
    ld = str(h.get('listDate') or '')[:10]
    try: return max(0, (TODAY - datetime.date.fromisoformat(ld)).days)
    except ValueError: return (h.get('mls') or {}).get('daysOnMarket')

TOWN_WORDS = r'(tea|hsbg|harrisburg|brandon|sioux falls|sf|crooks|baltic|hartford|lennox|canton|garretson|dell rapids)'
def sub_name(s):
    s = re.sub(rf'^\s*{TOWN_WORDS}\s*-\s*', '', str(s or ''), flags=re.I)       # "TEA - HERITAGE", "HSBG- MYDLAND"
    s = re.sub(rf'\s*-\s*{TOWN_WORDS}\s*$', '', s, flags=re.I)                  # "PINNACLE ESTATES - Tea"
    s = re.sub(r'\bADD\b\.?', '', s, flags=re.I)
    s = re.sub(rf'\s+(an\s+|a\s+)?(to|of|in)?\s*(the\s+)?(city\s+of\s+)?({TOWN_WORDS}|lincoln county|minnehaha county)\s*$', '', s, flags=re.I)
    s = re.sub(r'\s+(to|of)\s*$', '', s, flags=re.I)
    if re.fullmatch(rf'\s*(original\s+)?(town\s+of\s+|city\s+of\s+)?{TOWN_WORDS}(\s+original)?(\s+(town|city))?\s*', s, flags=re.I): return ''
    n = L.nice_sub(s)
    n = re.sub(r'\s+\d+(st|nd|rd|th)$', '', n, flags=re.I)          # "High Pointe Estates 3rd" joins "High Pointe Estates"
    if re.fullmatch(r'original(\s+(town|city|plat))?', n, re.I): return ''
    if not n or re.match(r'^(no|none)\b', n, re.I) or re.search(r'\btwp\b|township|out\s*lot|^lots?\b|^tract\b|\d+-\d+-\d+', n, re.I): return ''
    if n.isupper() or n.islower() or sum(w.isupper() and len(w) > 3 for w in n.split()) >= 1:
        n = L.nice_case(n)
    return n

def kind(h):
    p = h.get('property') or {}
    t = str(p.get('subTypeText') or p.get('subType') or '')
    if re.search(r'condo', t, re.I) or p.get('type') == 'CND': return 'condo'
    if re.search(r'town|twin', t, re.I): return 'town'
    if re.search(r'single', t, re.I): return 'house'
    return 'other'

def in_box(h, box):
    g = h.get('geo') or {}
    try: la, lo = float(g.get('lat')), float(g.get('lng'))
    except (TypeError, ValueError): return False
    s, w, n, e = box
    return s <= la <= n and w <= lo <= e

def homes_for(slug, homes):
    city, _, _, box = TOWNS[slug]
    out = [h for h in homes if status(h) in FOR_SALE and (h.get('listPrice') or 0) > 0
           and L.town_of(h) == city and kind(h) != 'other']
    if slug in ('southwest-sioux-falls', 'southeast-sioux-falls'):
        out = [h for h in out if in_box(h, box)]
    return out

def stats(hs):
    prices = sorted(h['listPrice'] for h in hs)
    q = statistics.quantiles(prices, n=4) if len(prices) >= 4 else [prices[0], 0, prices[-1]]
    days = [d for d in (days_listed(h) for h in hs) if d is not None]
    ppsf = [h['listPrice'] / a for h in hs for a in [L._num((h.get('property') or {}).get('area')) or 0] if a > 300]
    new = [h for h in hs if L.is_new(h)]
    subs = {}
    for h in hs:
        n = sub_name((h.get('property') or {}).get('subdivision'))
        if n: subs.setdefault(n, []).append(h['listPrice'])
    top = sorted(((n, v) for n, v in subs.items() if len(v) >= 2), key=lambda x: (-len(x[1]), x[0]))[:6]
    kinds = {x: sum(1 for h in hs if kind(h) == x) for x in ('house', 'town', 'condo')}
    return dict(n=len(hs), med=statistics.median(prices), lo=q[0], hi=q[-1], min=prices[0], max=prices[-1],
                days=statistics.median(days) if days else None, ppsf=statistics.median(ppsf) if ppsf else None,
                new=len(new), new_med=statistics.median([h['listPrice'] for h in new]) if new else None,
                under300=sum(1 for p in prices if p <= 300000), kinds=kinds, top=top)

def when(es):
    return f'{TODAY.day} de {MONTHS_ES[TODAY.month - 1]} de {TODAY.year}' if es else TODAY.strftime('%B %-d, %Y')

def section(slug, es, s, area):
    name = (NAMES_ES if es else NAMES)[slug]
    up = '../../' if es else '../'
    city = TOWNS[slug][0]
    tslug = city.lower().replace(' ', '-') + '-sd'
    allhomes = T(es, f'/homes-for-sale/{tslug}/', f'/es/casas-en-venta/{tslug}/')
    pct_new = round(100 * s['new'] / s['n'])
    cards = [
        (str(s['n']), T(es, 'Homes for sale now', 'Casas en venta hoy')),
        (k(s['med']), T(es, 'Typical asking price', 'Precio típico que piden')),
        (f"{round(s['days'])} {T(es, 'days', 'días')}" if s['days'] is not None else '—', T(es, 'Typical time on the market', 'Tiempo típico en el mercado')),
        (f"{money(round(s['ppsf']))}" if s['ppsf'] else '—', T(es, 'Asking price per sq ft', 'Precio por pie cuadrado')),
    ]
    cards_html = ''.join(f'<div class="tp-stat"><b>{v}</b><span>{l}</span></div>' for v, l in cards)
    # A few plain sentences, built only from the numbers above
    p = []
    p.append(T(es,
        f"Right now there are {s['n']} homes for sale in {name}. Half are listed below {k(s['med'])}, and most fall between {k(s['lo'])} and {k(s['hi'])}"
        + (f" (the full range runs from {k(s['min'])} to {k(s['max'])})." if s['n'] >= 4 else '.'),
        f"Hoy hay {s['n']} casas en venta en {name}. La mitad piden menos de {k(s['med'])}, y la mayoría está entre {k(s['lo'])} y {k(s['hi'])}"
        + (f" (van desde {k(s['min'])} hasta {k(s['max'])})." if s['n'] >= 4 else '.')))
    kd = s['kinds']; parts_en, parts_es = [], []
    for key, en1, enN, es1, esN in (('house', 'house', 'houses', 'casa', 'casas'), ('town', 'townhome or twin home', 'townhomes and twin homes', 'townhome o casa gemela', 'townhomes y casas gemelas'), ('condo', 'condo', 'condos', 'condominio', 'condominios')):
        if kd[key]:
            parts_en.append(f"{kd[key]} {en1 if kd[key] == 1 else enN}"); parts_es.append(f"{kd[key]} {es1 if kd[key] == 1 else esN}")
    if len(parts_en) > 1:
        j = lambda xs, a: ', '.join(xs[:-1]) + f' {a} ' + xs[-1]
        p.append(T(es, f"That's {j(parts_en, 'and')}.", f"Son {j(parts_es, 'y')}."))
    if s['new']:
        p.append(T(es,
            f"{s['new']} of them ({pct_new}%) were built in {L.THIS_YEAR - 1} or {L.THIS_YEAR}, with a typical asking price of {k(s['new_med'])}."
            + (' New construction is a big part of the market here, so ask me about builder warranties, HOA rules and special assessments.' if pct_new >= 30 else ''),
            f"{s['new']} de ellas ({pct_new}%) se construyeron en {L.THIS_YEAR - 1} o {L.THIS_YEAR}, y el precio típico que piden es {k(s['new_med'])}."
            + (' La construcción nueva es una gran parte del mercado aquí; pregúnteme por garantías del constructor, reglas de HOA y cargos especiales.' if pct_new >= 30 else '')))
    else:
        p.append(T(es, f"None of the homes for sale right now were built in the last two years, so most choices here are established homes.",
                   f"Ninguna de las casas en venta hoy se construyó en los últimos dos años, así que la mayoría ya tiene tiempo."))
    if s['under300']:
        p.append(T(es,
            f"{s['under300']} {'is' if s['under300'] == 1 else 'are'} listed at $300K or less. <a href=\"/down-payment-assistance/\">Down payment help</a> can often be used on homes in this range.",
            f"{s['under300']} {'cuesta' if s['under300'] == 1 else 'cuestan'} $300K o menos. Muchas veces se puede usar <a href=\"/es/ayuda-pago-inicial/\">ayuda para el pago inicial</a> en casas de este precio."))
    if area and slug != 'sioux-falls' and area['n']:
        diff = s['med'] - area['med']
        if abs(diff) >= 10000:
            p.append(T(es,
                f"For comparison, the typical asking price across all of Sioux Falls right now is {k(area['med'])}, so {name} runs about {k(abs(diff))} {'higher' if diff > 0 else 'lower'}.",
                f"Para comparar, el precio típico que piden en todo Sioux Falls hoy es {k(area['med'])}, así que {name} está unos {k(abs(diff))} más {'alto' if diff > 0 else 'bajo'}."))
    subs = ''
    if s['top']:
        lis = ''.join(f"<li><b>{html.escape(n)}</b> <span>{len(v)} {T(es, 'homes', 'casas')} · {k(min(v))}{'' if min(v) == max(v) else ' – ' + k(max(v))}</span></li>" for n, v in s['top'])
        subs = (f'<div class="tp-msubs"><h3>{T(es, f"Neighborhoods with the most homes for sale in {name}", f"Vecindarios con más casas en venta en {name}")}</h3>'
                f'<ul>{lis}</ul></div>')
    note = T(es,
        f"Homes for sale in the REALTOR® Association of the Sioux Empire MLS on {when(es)} (houses, townhomes and condos; pending sales not counted). Typical = the middle price. Updated automatically. Deemed reliable but not guaranteed.",
        f"Casas en venta en el MLS de la REALTOR® Association of the Sioux Empire el {when(es)} (casas, townhomes y condominios; no cuenta las que ya están en proceso de venta). Típico = el precio de en medio. Se actualiza solo. Información confiable pero no garantizada.")
    return f'''{M0}
  <section class="tp-sec tp-market" id="market">
    <div class="wrap">
      <div class="tp-head"><p class="eyebrow">{T(es, 'Market right now', 'El mercado hoy')}</p><h2>{T(es, f'{name} housing market right now', f'El mercado de casas en {name} hoy')}</h2></div>
      <div class="tp-stats">{cards_html}</div>
      <div class="tp-mgrid">
        <div class="prose">{''.join(f'<p>{x}</p>' for x in p)}
          <p><a href="{allhomes}" class="btn btn-navy">{T(es, f'See all {s["n"]} homes', f'Ver las {s["n"]} casas')}</a> <a href="{up}{T(es, 'home-value/', 'es/valor-de-casa/')}" class="tp-mlink">{T(es, 'Selling? Get your home value →', '¿Va a vender? Vea cuánto vale su casa →')}</a></p>
        </div>
        {subs}
      </div>
      <p class="tp-note">{note}</p>
    </div>
  </section>
  {M1}
'''

def faq_items(slug, es, s):
    name = (NAMES_ES if es else NAMES)[slug]
    qa = [(T(es, f'How much does a home cost in {name} right now?', f'¿Cuánto cuesta una casa en {name} hoy?'),
           T(es, f"As of {when(es)}, the typical asking price for a home for sale in {name} is {k(s['med'])}, and most are listed between {k(s['lo'])} and {k(s['hi'])}. There are {s['n']} homes for sale. These are asking prices; I can show you what similar homes actually sold for.",
                 f"Al {when(es)}, el precio típico que piden por una casa en venta en {name} es {k(s['med'])}, y la mayoría está entre {k(s['lo'])} y {k(s['hi'])}. Hay {s['n']} casas en venta. Son precios que piden; yo le puedo mostrar en cuánto se vendieron casas parecidas."))]
    if s['new']:
        top_new = [n for n, v in s['top']][:3]
        where = (T(es, ' Many are in ', ' Muchas están en ') + ', '.join(html.escape(x) for x in top_new) + '.') if top_new else ''
        qa.append((T(es, f'Are there new construction homes for sale in {name}?', f'¿Hay casas nuevas en venta en {name}?'),
                   T(es, f"Yes. {s['new']} of the {s['n']} homes for sale in {name} were built in {L.THIS_YEAR - 1} or {L.THIS_YEAR}, with a typical asking price of {k(s['new_med'])}.",
                         f"Sí. {s['new']} de las {s['n']} casas en venta en {name} se construyeron en {L.THIS_YEAR - 1} o {L.THIS_YEAR}, y el precio típico que piden es {k(s['new_med'])}.")
                   + T(es, ' I can help you compare builders, what each price includes, and the HOA rules before you sign.', ' Le ayudo a comparar constructores, lo que incluye cada precio y las reglas de HOA antes de firmar.')))
    return qa

def apply(path, slug, es, s, area):
    doc = open(path, encoding='utf-8').read()
    doc = re.sub(re.escape(M0) + r'.*?' + re.escape(M1) + r'\n?', '', doc, flags=re.S)
    doc = re.sub(re.escape(F0) + r'.*?' + re.escape(F1), '', doc, flags=re.S)
    anchor = '<section class="tp-sec tp-living">'
    if anchor not in doc: print('  skip (layout changed):', path); return False
    doc = doc.replace(anchor, section(slug, es, s, area) + '  ' + anchor, 1)
    qa = faq_items(slug, es, s)
    det = ''.join(f'<details><summary>{q}</summary><p>{a}</p></details>' for q, a in qa)
    doc = doc.replace('<div class="faq-list">', f'<div class="faq-list">{F0}{det}{F1}', 1)
    # FAQ schema: drop our old questions, put the new ones first
    def fix(m):
        try: d = json.loads(m.group(1))
        except ValueError: return m.group(0)
        if d.get('@type') != 'FAQPage': return m.group(0)
        keep = [x for x in d.get('mainEntity', []) if not re.match(r'^(How much does a home cost|¿Cuánto cuesta una casa|Are there new construction homes|¿Hay casas nuevas)', x.get('name', ''))]
        d['mainEntity'] = [{"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": re.sub(r'<[^>]+>', '', a)}} for q, a in qa] + keep
        return '<script type="application/ld+json">' + json.dumps(d, ensure_ascii=False) + '</script>'
    doc = re.sub(r'<script type="application/ld\+json">(\{"@context": "https://schema.org", "@type": "FAQPage".*?)</script>', fix, doc, count=1, flags=re.S)
    if es:  # "en el Sureste", "del Sureste"
        doc = re.sub(r'\b([Ee]n) (Suroeste|Sureste) de Sioux', r'\1 el \2 de Sioux', doc)
        doc = re.sub(r'\bde (Suroeste|Sureste) de Sioux', r'del \1 de Sioux', doc)
        doc = re.sub(r'así que (Suroeste|Sureste) de', r'así que el \1 de', doc)
    open(path, 'w', encoding='utf-8').write(doc)
    return True

def main():
    homes = L.fetch_listings()
    for h in homes: L.numbers(h)
    print('listings in feed:', len(homes))
    sf = homes_for('sioux-falls', homes)
    area = stats(sf) if sf else None
    done = 0
    for slug in TOWNS:
        hs = homes_for(slug, homes)
        if len(hs) < 3:
            print(f'  {slug}: only {len(hs)} homes for sale, section left off')
            for es in (False, True):
                path = os.path.join(ROOT, 'es' if es else '', 'areas', f'{slug}.html')
                if os.path.exists(path):
                    d = open(path, encoding='utf-8').read()
                    d = re.sub(re.escape(M0) + r'.*?' + re.escape(M1) + r'\n?', '', d, flags=re.S)
                    d = re.sub(re.escape(F0) + r'.*?' + re.escape(F1), '', d, flags=re.S)
                    open(path, 'w', encoding='utf-8').write(d)
            continue
        s = stats(hs)
        for es in (False, True):
            path = os.path.join(ROOT, 'es' if es else '', 'areas', f'{slug}.html')
            if os.path.exists(path) and apply(path, slug, es, s, area): done += 1
        print(f"  {slug}: {s['n']} for sale, typical {k(s['med'])}, {s['new']} new, top subs: {[n for n, _ in s['top']]}")
    print('town market sections written:', done)

if __name__ == '__main__':
    main()
