"""JS numeric helpers + Persian digit formatting — port of src/lib/format.ts
(backend-side; the frontend keeps its own TS copy)."""
import math
import re
from decimal import ROUND_HALF_UP, Decimal

from core.fa import fa

FA_DIGITS = "۰۱۲۳۴۵۶۷۸۹"
_ASCII_DIGITS = re.compile(r"[0-9]")


def js_round(x: float) -> int:
    """JavaScript Math.round: floor(x + 0.5). Python's round() is banker's
    rounding and would diverge on .5 boundaries."""
    return math.floor(x + 0.5)


def js_to_fixed(x: float, digits: int) -> str:
    """JavaScript Number.prototype.toFixed: round the exact binary value half
    away from zero at the given digit count (Decimal ROUND_HALF_UP on the
    exact float matches the ECMA "pick the larger n" tie rule)."""
    q = Decimal(1).scaleb(-digits)
    dec = Decimal(x).quantize(q, rounding=ROUND_HALF_UP)
    return f"{dec:.{digits}f}"


def round_to(v: float, step: float) -> int:
    """roundTo from scripts/seed-sample-offers.ts: Math.round(v / step) * step."""
    return js_round(v / step) * step


def to_fa_digits(v) -> str:
    return _ASCII_DIGITS.sub(lambda m: FA_DIGITS[int(m.group())], str(v))


def group_thousands(n: float) -> str:
    """Torob groups thousands with U+066B (٫). 84290000 -> "84٫290٫000" (ASCII)."""
    return f"{js_round(n):,}".replace(",", "٫")


def format_toman(n: float) -> str:
    return f"{to_fa_digits(group_thousands(n))} تومان"


def format_number_fa(n: float) -> str:
    return to_fa_digits(group_thousands(n))


def format_millions(n: float) -> str:
    """80_000_000 -> "۸۰ میلیون", 74_800_000 -> "۷۴٫۸ میلیون"."""
    m = n / 1_000_000
    if float(m).is_integer():
        s = str(int(m))
    else:
        s = js_to_fixed(m, 1)
        if s.endswith(".0"):
            s = s[:-2]
    return f"{to_fa_digits(s.replace('.', '٫'))} میلیون"


def format_millions_toman(n: float) -> str:
    return f"{format_millions(n)} تومان"


def format_decimal_fa(n: float, digits: int = 2) -> str:
    return to_fa_digits(js_to_fixed(n, digits).replace(".", "٫"))


def relative_time_fa(date, now=None) -> str:
    from datetime import datetime, timezone

    now = now or datetime.now(timezone.utc)
    diff_ms = (now - date).total_seconds() * 1000
    minutes = math.floor(diff_ms / 60_000)
    if minutes < 1:
        return fa["time"]["justNow"]
    if minutes < 60:
        return fa["time"]["minutesAgo"](to_fa_digits(minutes))
    hours = math.floor(minutes / 60)
    if hours < 24:
        return fa["time"]["hoursAgo"](to_fa_digits(hours))
    days = math.floor(hours / 24)
    return fa["time"]["daysAgo"](to_fa_digits(days))
