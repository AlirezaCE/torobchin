"""Port of src/lib/crawl/robots.ts — stdlib urllib.robotparser replaces the
robots-parser npm package (same default-allow semantics + crawl_delay)."""
import urllib.robotparser

from core.crawler.fetcher import USER_AGENT, fetch_page

_ALLOW_ALL = {"is_allowed": lambda url: True, "crawl_delay_ms": 0}


def load_robots(base_url: str) -> dict:
    """Fetch {baseUrl}/robots.txt (404/unreachable -> allow all)."""
    base = base_url.rstrip("/")
    robots_url = f"{base}/robots.txt"
    try:
        text = fetch_page(robots_url)
        if text is None:
            return _ALLOW_ALL.copy()  # 404 or unreachable -> allow all
        parser = urllib.robotparser.RobotFileParser()
        parser.parse(text.splitlines())
        delay_s = parser.crawl_delay(USER_AGENT)
        return {
            "is_allowed": lambda url, _p=parser: _p.can_fetch(USER_AGENT, url),
            "crawl_delay_ms": (delay_s * 1000) if isinstance(delay_s, (int, float)) else 0,
        }
    except Exception:
        return _ALLOW_ALL.copy()
