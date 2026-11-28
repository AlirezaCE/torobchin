"""Crawler parser tests — inline HTML fixtures, no network."""
import core.crawler.discover as discover_mod
from core.crawler.jsonld import parse_product_page
from core.crawler.parse_price import parse_price

SHOP = {
    "id": "t1",
    "name": "تست",
    "city": "تهران",
    "baseUrl": "https://shop.example",
    "currency": "IRT",
    "selectors": {"title": ".product-title", "price": ".product-price", "inStock": ".in-stock", "productLink": "a.product"},
}

# no CSS selectors configured -> JSON-LD / meta parsing is not overridden
PASSIVE_SHOP = {**SHOP, "selectors": {"title": "", "price": "", "inStock": "", "productLink": ""}}


def test_parse_jsonld_product_with_aggregate_offer():
    html = """
    <html><body>
    <script type="application/ld+json">
    {"@graph": [{"@type": "Store"}, {"@type": "Product", "name": "کارت گرافیک RTX 4060",
      "offers": {"@type": "AggregateOffer", "lowPrice": "32,500,000", "priceCurrency": "IRT",
                 "availability": "https://schema.org/InStock"}}]}
    </script>
    <div>گارانتی ۱۸ ماهه طلایی</div>
    </body></html>
    """
    page = parse_product_page(html, PASSIVE_SHOP)
    assert page is not None
    assert page["title"] == "کارت گرافیک RTX 4060"
    assert page["price"] == "32,500,000"
    assert page["currency"] == "IRT"
    assert page["inStock"] is True
    assert page["warranty"] is not None and page["warranty"].startswith("گارانتی")


def test_parse_meta_tags_fallback():
    html = """
    <html><head>
    <meta property="og:title" content="پاور 650 وات">
    <meta property="product:price:amount" content="4500000">
    <meta property="product:price:currency" content="IRT">
    <meta property="og:availability" content="in stock">
    </head><body></body></html>
    """
    page = parse_product_page(html, PASSIVE_SHOP)
    assert page is not None
    assert page["title"] == "پاور 650 وات"
    assert page["price"] == "4500000"
    assert page["currency"] == "IRT"
    assert page["inStock"] is True


def test_parse_css_selectors_fallback():
    html = """
    <html><body>
    <h1 class="product-title"> رم DDR4 16GB </h1>
    <span class="product-price">2,900,000 تومان</span>
    <span class="in-stock">موجود</span>
    </body></html>
    """
    page = parse_product_page(html, SHOP)
    assert page is not None
    assert page["title"] == "رم DDR4 16GB"
    assert page["price"] == "2,900,000 تومان"
    assert page["inStock"] is True

    page = parse_product_page(html.replace('<span class="in-stock">موجود</span>', ""), SHOP)
    assert page["inStock"] is False


def test_parse_returns_none_without_title_or_price():
    assert parse_product_page("<html><body>nothing</body></html>", SHOP) is None


def _ld_page(image_json: str) -> str:
    return (
        '<html><body><script type="application/ld+json">'
        '{"@type": "Product", "name": "RTX 4060", "image": ' + image_json + ', '
        '"offers": {"price": "32000000", "priceCurrency": "IRT", "availability": "InStock"}}'
        "</script></body></html>"
    )


def test_parse_image_from_jsonld():
    # plain string
    page = parse_product_page(_ld_page('"https://cdn.shop.example/a.jpg"'), PASSIVE_SHOP)
    assert page["image"] == "https://cdn.shop.example/a.jpg"
    # list -> first item
    page = parse_product_page(_ld_page('["https://cdn.shop.example/b.jpg", "https://x/c.jpg"]'), PASSIVE_SHOP)
    assert page["image"] == "https://cdn.shop.example/b.jpg"
    # ImageObject
    page = parse_product_page(_ld_page('{"@type": "ImageObject", "url": "https://cdn.shop.example/d.jpg"}'), PASSIVE_SHOP)
    assert page["image"] == "https://cdn.shop.example/d.jpg"
    # relative path -> made absolute with the shop baseUrl
    page = parse_product_page(_ld_page('"/img/e.jpg"'), PASSIVE_SHOP)
    assert page["image"] == "https://shop.example/img/e.jpg"


def test_parse_image_from_og_image_and_missing():
    html = """
    <html><head>
    <meta property="og:title" content="پاور 650 وات">
    <meta property="og:image" content="https://shop.example/psu.png">
    <meta property="product:price:amount" content="4500000">
    </head><body></body></html>
    """
    assert parse_product_page(html, PASSIVE_SHOP)["image"] == "https://shop.example/psu.png"
    no_image = html.replace('<meta property="og:image" content="https://shop.example/psu.png">', "")
    assert parse_product_page(no_image, PASSIVE_SHOP)["image"] is None


def test_parse_price():
    assert parse_price("۳۲,۵۰۰,۰۰۰", "IRT", "IRT") == 32500000
    assert parse_price("120000000 ریال", "IRR", "IRT") == 12000000  # rial -> /10
    assert parse_price(None, None, "IRT") is None
    assert parse_price("abc", None, "IRT") is None
    assert parse_price("0", None, "IRT") is None
    assert parse_price("2000000000", None, "IRT") is None  # >= 2e9 rejected


def test_discover_listing(monkeypatch):
    pages = {
        "https://shop.example/list?page=1": '<html><body><a class="product" href="/p/1">a</a><a class="product" href="/p/2">b</a></body></html>',
        "https://shop.example/list?page=2": '<html><body><a class="product" href="/p/3">c</a></body></html>',
        "https://shop.example/list?page=3": '<html><body>no links</body></html>',
    }

    def fake_fetch(url):
        return pages.get(url)

    monkeypatch.setattr(discover_mod, "fetch_page", fake_fetch)
    monkeypatch.setattr(discover_mod, "sleep", lambda ms: None)
    shop = {**SHOP, "discovery": {"type": "listing", "listingUrls": ["https://shop.example/list?page={page}"], "maxPages": 10}, "delayMs": 0}
    urls = discover_mod.discover_product_urls(shop, 100)
    assert urls == [
        "https://shop.example/p/1",
        "https://shop.example/p/2",
        "https://shop.example/p/3",
    ]


def test_discover_sitemap(monkeypatch):
    index = '<sitemapindex><sitemap><loc>https://shop.example/s/products.xml</loc></sitemap><sitemap><loc>https://shop.example/s/other.xml</loc></sitemap></sitemapindex>'
    products = '<urlset><url><loc>https://shop.example/product/rtx-4060</loc></url><url><loc>https://shop.example/pages/about</loc></url></urlset>'

    def fake_fetch(url):
        return {"https://shop.example/s.xml": index, "https://shop.example/s/products.xml": products}.get(url)

    monkeypatch.setattr(discover_mod, "fetch_page", fake_fetch)
    monkeypatch.setattr(discover_mod, "sleep", lambda ms: None)
    shop = {**SHOP, "discovery": {"type": "sitemap", "sitemapUrls": ["https://shop.example/s.xml"], "urlIncludesAny": ["product"]}, "delayMs": 0}
    urls = discover_mod.discover_product_urls(shop, 100)
    assert urls == ["https://shop.example/product/rtx-4060"]
