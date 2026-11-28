"""Port of src/lib/crawl/jsonld.ts — product page parsing
(first success wins: JSON-LD -> meta tags -> shop CSS selectors)."""
import json
import re
from urllib.parse import urljoin

from bs4 import BeautifulSoup

_WARRANTY_RE = re.compile(r"گارانتی[^\n<]{0,60}")


def _flatten(nodes: list) -> list:
    out: list[dict] = []
    for n in nodes:
        if isinstance(n, list):
            out.extend(_flatten(n))
        elif isinstance(n, dict):
            out.append(n)
            if isinstance(n.get("@graph"), list):
                out.extend(_flatten(n["@graph"]))
    return out


def _is_product_type(node: dict) -> bool:
    t = node.get("@type")
    if isinstance(t, str):
        return t in ("Product", "IndividualProduct")
    if isinstance(t, list):
        return any(x in ("Product", "IndividualProduct") for x in t)
    return False


def _offers_price(offers) -> tuple:
    lst = offers if isinstance(offers, list) else ([offers] if offers else [])
    for o in lst:
        if not isinstance(o, dict):
            continue
        # obj.lowPrice ?? obj.price ?? obj.lowprice ?? null (null falls through)
        price = o.get("lowPrice")
        if price is None:
            price = o.get("price")
        if price is None:
            price = o.get("lowprice")
        currency = o.get("priceCurrency")
        availability = str(o.get("availability") or "")
        in_stock = "InStock" in availability
        if price is not None and price != "":
            return price, currency, in_stock
        if in_stock:
            return price, currency, in_stock
    return None, None, False


def _first_image(value):
    """JSON-LD "image" can be a string, a list, or an ImageObject {"url": ...}.
    Return the first non-empty URL string, or None."""
    if isinstance(value, str):
        return value.strip() or None
    if isinstance(value, list):
        for v in value:
            found = _first_image(v)
            if found:
                return found
        return None
    if isinstance(value, dict):
        return _first_image(value.get("url") or value.get("contentUrl"))
    return None


def _absolute_http_url(url, base_url: str):
    """Make "/img/a.jpg" or "//cdn.x/a.jpg" absolute; keep only http(s) URLs."""
    if not url:
        return None
    full = urljoin(base_url or "", url)
    return full if full.startswith(("http://", "https://")) else None


def parse_product_page(html: str, shop: dict):
    """Returns {title, price, currency, inStock, warranty, image} or None."""
    soup = BeautifulSoup(html, "html.parser")

    title = None
    price = None
    currency = None
    in_stock = True
    image = None

    # a. JSON-LD
    ld_nodes: list[dict] = []
    for el in soup.find_all("script", type="application/ld+json"):
        try:
            ld_nodes.extend(_flatten([json.loads(el.get_text())]))
        except Exception:
            pass  # skip on error
    product = next((n for n in ld_nodes if _is_product_type(n)), None)
    if product:
        title = product["name"] if isinstance(product.get("name"), str) else None
        p, c, s = _offers_price(product.get("offers"))
        price = str(p) if p is not None else None
        currency = c
        in_stock = s
        image = _first_image(product.get("image"))

    # b. Meta tags
    def meta(prop):
        el = soup.find("meta", attrs={"property": prop})
        return el.get("content") if el else None

    if title is None:
        title = meta("og:title") or None
    if price is None:
        price = meta("product:price:amount") or None
    if currency is None:
        currency = meta("product:price:currency") or None
    if image is None:
        image = meta("og:image") or None
    image = _absolute_http_url(image, shop.get("baseUrl", ""))
    if product is None:
        avail = meta("og:availability")
        if avail is None:
            avail = meta("product:availability")
        if avail:
            low = avail.lower()
            in_stock = "in stock" in low or "instock" in low

    # c. CSS selectors from the shop config
    if title is None and shop["selectors"].get("title"):
        el = soup.select_one(shop["selectors"]["title"])
        if el:
            title = el.get_text().strip() or None
    if price is None and shop["selectors"].get("price"):
        el = soup.select_one(shop["selectors"]["price"])
        if el:
            price = el.get_text().strip() or None
    if shop["selectors"].get("inStock"):
        in_stock = len(soup.select(shop["selectors"]["inStock"])) > 0

    # d. Warranty: first match of /گارانتی[^\n<]{0,60}/ in the page text; trim.
    warranty = None
    body = soup.find("body")
    page_text = body.get_text() if body else ""
    wm = _WARRANTY_RE.search(page_text)
    if wm:
        warranty = wm.group(0).strip()

    if title is None or price is None:
        return None
    return {
        "title": title,
        "price": price,
        "currency": currency,
        "inStock": in_stock,
        "warranty": warranty,
        "image": image,
    }
