"""Port of src/lib/crawl/discover.ts — sitemap / listing URL discovery."""
from urllib.parse import unquote, urljoin

from bs4 import BeautifulSoup

from core.crawler.fetcher import fetch_page, sleep


def _collect_sitemap(url: str, depth: int = 0) -> list:
    if depth > 2:
        return []
    xml = fetch_page(url)
    if xml is None:
        return []
    soup = BeautifulSoup(xml, "xml")
    sitemap_locs = [
        loc.get_text().strip()
        for sm in soup.find_all("sitemap")
        for loc in sm.find_all("loc")
    ]
    if sitemap_locs:
        # recurse into sub-sitemaps whose URL contains "product"
        out: list[str] = []
        for loc in sitemap_locs:
            if "product" in loc.lower():
                out.extend(_collect_sitemap(loc, depth + 1))
        return out
    urls = []
    for u in soup.find_all("url"):
        loc = u.find("loc")
        if loc is not None:
            text = loc.get_text().strip()
            if text:
                urls.append(text)
    return urls


def discover_product_urls(shop: dict, limit: int) -> list:
    urls: list[str] = []
    seen: set[str] = set()

    def push(u: str) -> None:
        if u and u not in seen:
            seen.add(u)
            urls.append(u)

    if shop["discovery"]["type"] == "sitemap":
        sitemap_urls = shop["discovery"]["sitemapUrls"]
        url_includes_any = shop["discovery"]["urlIncludesAny"]
        for sm in sitemap_urls:
            sleep(shop["delayMs"])
            found = _collect_sitemap(sm)
            for url in found:
                decoded = unquote(url).lower()
                if any(needle.lower() in decoded for needle in url_includes_any):
                    push(url)
            if len(urls) >= limit:
                break
    else:
        listing_urls = shop["discovery"]["listingUrls"]
        max_pages = shop["discovery"]["maxPages"]
        for listing in listing_urls:
            for page in range(1, max_pages + 1):
                url = listing.replace("{page}", str(page))
                sleep(shop["delayMs"])
                html = fetch_page(url)
                if html is None:
                    break  # 404 -> stop
                soup = BeautifulSoup(html, "html.parser")
                hrefs = []
                for el in soup.select(shop["selectors"]["productLink"]):
                    href = el.get("href") or ""
                    try:
                        hrefs.append(urljoin(shop["baseUrl"], href))
                    except Exception:
                        continue
                if not hrefs:
                    break  # zero links -> stop
                for href in hrefs:
                    push(href)
                if len(urls) >= limit:
                    break
            if len(urls) >= limit:
                break

    return urls[:limit]
