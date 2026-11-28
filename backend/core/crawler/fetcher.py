"""Port of src/lib/crawl/fetcher.ts."""
import time

import httpx

from core.env import env_str

USER_AGENT = env_str("CRAWLER_USER_AGENT") or "TorobchinBot/0.1 (+https://YOUR-DOMAIN/about)"

_client = httpx.Client(
    headers={"User-Agent": USER_AGENT, "Accept-Language": "fa-IR,fa;q=0.9"},
    timeout=15.0,
    follow_redirects=True,  # native fetch follows redirects; httpx does not by default
)


def sleep(ms: float) -> None:
    time.sleep(ms / 1000)


def fetch_page(url: str) -> str | None:
    """Fetch a page with the polite UA. Retry up to 2 times on network error /
    5xx with waits of 3s and 9s. Returns None on failure."""
    for attempt in range(3):
        try:
            res = _client.get(url)
            if res.is_success:
                return res.text
            if res.status_code >= 500 and attempt < 2:
                sleep(3000 if attempt == 0 else 9000)
                continue
            return None  # 4xx (or final 5xx)
        except Exception:
            if attempt < 2:
                sleep(3000 if attempt == 0 else 9000)
                continue
            return None
    return None
