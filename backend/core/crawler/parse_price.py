"""Port of src/lib/crawl/parsePrice.ts."""
import re

from core.format_fa import js_round
from core.normalize import normalize_digits


def parse_price(raw, currency, shop_currency: str):
    """Price <= 0 or >= 2,000,000,000 (Int limit guard) -> unavailable (None)."""
    if raw is None or raw == "":
        return None
    digits = re.sub(r"[^0-9]", "", normalize_digits(str(raw)))
    if not digits:
        return None
    value = int(digits)
    if value <= 0 or value >= 2_000_000_000:
        return None
    cur = (currency if currency is not None else (shop_currency if shop_currency is not None else "")).lower()
    if cur in ("irr", "rial", "ریال"):
        return js_round(value / 10)
    # IRT / toman / تومان -> as is
    return value
