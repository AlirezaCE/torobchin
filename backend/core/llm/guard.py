"""Port of src/lib/llm/guard.ts — rejects LLM text with numbers not in the facts."""
import json
import re

from core.format_fa import js_round
from core.normalize import normalize_digits

_NUM_RE = re.compile(r"\d+(?:\.\d+)?")
_THOUSANDS_RE = re.compile(r"(\d)[٫٬,](?=\d{3}(?!\d))")
_DECIMAL_RE = re.compile(r"(\d)٫(\d)")


def passes_number_guard(text: str, facts) -> bool:
    # 1. allowed = every number in the facts JSON + fixed constants (+ millions of big values)
    allowed: set[float] = set()
    facts_str = normalize_digits(json.dumps(facts, ensure_ascii=False))
    for m in _NUM_RE.finditer(facts_str):
        allowed.add(float(m.group()))
    for c in (1080, 1440, 2077, 2, 3, 4, 5, 10):
        allowed.add(float(c))
    for a in list(allowed):
        if a >= 1_000_000:
            allowed.add(js_round((a / 1_000_000) * 10) / 10)
            allowed.add(js_round(a / 1_000_000))

    # 2-4. normalize the text digits and separators
    s = normalize_digits(text)
    s = _THOUSANDS_RE.sub(r"\1", s)
    s = _DECIMAL_RE.sub(r"\1.\2", s)

    # 5. every number must be allowed (compare with tolerance)
    for m in _NUM_RE.finditer(s):
        n = float(m.group())
        ok = False
        for a in allowed:
            if abs(n - a) < 1e-6:
                ok = True
                break
        if not ok:
            return False
    return True
