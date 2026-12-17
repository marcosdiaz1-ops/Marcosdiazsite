"""Branded share pictures (1200x630, the og:image) for the main service pages, EN + ES.

Before: every page below shared the same /images/og-image.jpg, so links to different pages looked identical
on Facebook, in texts and in AI answers. Each page now gets its own picture with its own title, in the
same navy + copper style as the blog share pictures (uses make() from build_social_images.py).

Writes images/share/<name>.jpg and points the page's og:image / twitter:image at it.
Run by hand after changing a page title or photo:  python3 tools/build_page_share_images.py
"""
import re, pathlib, sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from build_social_images import make  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parent.parent
P = "images/blog-photos/posts/"
SITE = "https://605homesearch.com/"

# (page, share name, title, tag, photo)
PAGES = [
    ("buyers/index.html", "buyers", "Buying a Home in Sioux Falls", "Buyers", P + "first-time-home-buyer-guide-sioux-falls.jpg"),
    ("sellers/index.html", "sellers", "Selling Your Home in Sioux Falls", "Sellers", P + "cost-of-selling-a-house-south-dakota.jpg"),
    ("va-loans-sioux-falls/index.html", "va-loans", "VA Home Loans for Veterans & Military Families", "VA Loans", P + "va-home-loans-sioux-falls.jpg"),
    ("down-payment-assistance/index.html", "down-payment-help", "Down Payment Help & First-Time Buyer Programs", "First-Time Buyers", P + "give-me-five-down-payment-assistance.jpg"),
    ("new-construction-sioux-falls/index.html", "new-construction", "New Construction Homes in Sioux Falls", "New Construction", "images/blog-photos/new-construction-new-construction-framing-and-sheathing-unde.jpg"),
    ("itin-mortgage-sioux-falls/index.html", "itin-mortgage", "ITIN Mortgages: Buy a Home Without an SSN", "ITIN Loans", P + "closing-costs-sioux-falls.jpg"),
    ("buy-a-home-with-low-credit/index.html", "low-credit", "Buying a Home With Low Credit", "Credit", P + "owner-occupied-property-tax-sioux-falls.jpg"),
    ("serve-and-save/index.html", "serve-and-save", "Serve & Save Home Program", "For Heroes", P + "serve-and-save-closing-cost-credit-sioux-falls.jpg"),
    ("market/index.html", "market", "Sioux Falls Housing Market Update", "Market Report", "images/towns/sioux-falls.jpg"),
    ("home-value/index.html", "home-value", "What's My Home Worth?", "Free Home Value", "images/towns/hero-sunset.jpg"),

    ("es/compradores/index.html", "es-compradores", "Comprar casa en Sioux Falls", "Compradores", P + "first-time-home-buyer-guide-sioux-falls.jpg"),
    ("es/vendedores/index.html", "es-vendedores", "Vender su casa en Sioux Falls", "Vendedores", P + "cost-of-selling-a-house-south-dakota.jpg"),
    ("es/prestamo-va-sioux-falls/index.html", "es-prestamo-va", "Préstamos VA para veteranos y familias militares", "Préstamos VA", P + "va-home-loans-sioux-falls.jpg"),
    ("es/ayuda-pago-inicial/index.html", "es-ayuda-pago-inicial", "Ayuda para el pago inicial", "Primera casa", P + "give-me-five-down-payment-assistance.jpg"),
    ("es/construccion-nueva-sioux-falls/index.html", "es-construccion-nueva", "Casas nuevas en Sioux Falls", "Construcción nueva", "images/blog-photos/new-construction-new-construction-framing-and-sheathing-unde.jpg"),
    ("es/prestamo-itin-sioux-falls/index.html", "es-prestamo-itin", "Préstamo ITIN: compre casa sin Seguro Social", "Préstamo ITIN", P + "closing-costs-sioux-falls.jpg"),
    ("es/comprar-casa-con-poco-credito/index.html", "es-poco-credito", "Comprar casa con poco crédito", "Crédito", P + "owner-occupied-property-tax-sioux-falls.jpg"),
    ("es/serve-and-save/index.html", "es-serve-and-save", "Programa Serve & Save", "Para héroes", P + "serve-and-save-closing-cost-credit-sioux-falls.jpg"),
    ("es/mercado/index.html", "es-mercado", "El mercado de casas en Sioux Falls", "Mercado", "images/towns/sioux-falls.jpg"),
    ("es/valor-de-casa/index.html", "es-valor-de-casa", "¿Cuánto vale mi casa?", "Valor de su casa", "images/towns/hero-sunset.jpg"),
]


def main():
    out_dir = ROOT / "images" / "share"
    out_dir.mkdir(parents=True, exist_ok=True)
    for page, name, title, tag, photo in PAGES:
        path = ROOT / page
        if not path.exists():
            print("missing page, skipped:", page)
            continue
        make(title, tag, ROOT / photo, out_dir / f"{name}.jpg", 1200, 630)
        url = f"{SITE}images/share/{name}.jpg"
        t = path.read_text(encoding="utf-8")
        t = re.sub(r'(<meta property="og:image" content=")[^"]*', lambda m: m.group(1) + url, t, count=1)
        t = re.sub(r'(<meta name="twitter:image" content=")[^"]*', lambda m: m.group(1) + url, t, count=1)
        path.write_text(t, encoding="utf-8")
        print("ok", page)


if __name__ == "__main__":
    main()
