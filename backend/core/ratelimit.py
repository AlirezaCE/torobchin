"""Per-IP rate limiter on top of the SHARED cache (DatabaseCache).

Fixed 60-second window per (scope, ip). The counter lives in the shared cache,
so the limit holds across all gunicorn workers; `cache.add(key, 0, ttl)` +
`cache.incr(key)` is atomic (core.cache_backend locks the row).

client_ip() trusts X-Forwarded-For only as far as the chain of TRUSTED proxies
reaches (settings.TRUSTED_PROXY_CIDRS): the entries are read from the RIGHT,
trusted proxy addresses are skipped, and the first untrusted address is the
client. The left-most entry is whatever the browser sent and is never believed
on its own.
"""
import ipaddress
import logging
from functools import lru_cache

from django.conf import settings
from django.core.cache import cache

logger = logging.getLogger(__name__)

WINDOW_SECONDS = 60


@lru_cache(maxsize=8)
def _networks(cidrs: tuple[str, ...]) -> tuple:
    out = []
    for c in cidrs:
        try:
            out.append(ipaddress.ip_network(c, strict=False))
        except ValueError:
            logger.warning("TRUSTED_PROXY_CIDRS: ignoring invalid entry %r", c)
    return tuple(out)


def _parse_ip(value: str):
    """'1.2.3.4', '1.2.3.4:5678', '[::1]:80', '::1' -> ip_address, else None."""
    v = (value or "").strip()
    if not v:
        return None
    if v.startswith("[") and "]" in v:
        v = v[1:v.index("]")]
    elif v.count(":") == 1 and "." in v:
        v = v.split(":", 1)[0]
    try:
        ip = ipaddress.ip_address(v)
    except ValueError:
        return None
    if ip.version == 6 and ip.ipv4_mapped is not None:
        ip = ip.ipv4_mapped
    return ip


def _is_trusted(ip) -> bool:
    if ip is None:
        return False
    nets = _networks(tuple(settings.TRUSTED_PROXY_CIDRS))
    return any(ip.version == n.version and ip in n for n in nets)


def client_ip(request) -> str:
    remote_raw = request.META.get("REMOTE_ADDR", "") or ""
    remote = _parse_ip(remote_raw)
    if remote is None:
        return remote_raw[:64] or "unknown"
    if not _is_trusted(remote):
        return str(remote)
    forwarded = request.META.get("HTTP_X_FORWARDED_FOR", "") or ""
    for entry in reversed(forwarded.split(",")):
        entry = entry.strip()
        if not entry:
            continue
        ip = _parse_ip(entry)
        if ip is None:
            # appended by a trusted proxy but not an address — stop walking,
            # nothing to the left of it can be trusted either
            break
        if _is_trusted(ip):
            continue
        return str(ip)
    return str(remote)


def _count(key: str) -> int:
    cache.add(key, 0, timeout=WINDOW_SECONDS)  # creates the key only if missing
    try:
        return cache.incr(key)
    except ValueError:  # the key expired between add() and incr()
        cache.set(key, 1, timeout=WINDOW_SECONDS)
        return 1


def is_rate_limited(request, scope: str, limit: int | None = None) -> bool:
    """Count this request; return True if the client is over the limit.
    The default limit is RATE_LIMIT_PER_MINUTE (the LLM endpoints). A cache
    failure never blocks the request (fail open, logged)."""
    if limit is None:
        limit = settings.RATE_LIMIT_PER_MINUTE
    try:
        count = _count(f"rl:{scope}:{client_ip(request)}")
    except Exception:
        logger.exception("rate limiter unavailable (scope=%s)", scope)
        return False
    return count > limit


def failures_exceeded(request, scope: str, limit: int) -> bool:
    """True if this client already has `limit` recorded failures in the
    current window (does NOT count this request)."""
    try:
        return int(cache.get(f"rl:{scope}:{client_ip(request)}", 0) or 0) >= limit
    except Exception:
        logger.exception("failure counter unavailable (scope=%s)", scope)
        return False


def record_failure(request, scope: str) -> None:
    try:
        _count(f"rl:{scope}:{client_ip(request)}")
    except Exception:
        logger.exception("failure counter unavailable (scope=%s)", scope)
