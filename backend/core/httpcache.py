"""HTTP caching of the public GET endpoints (/api/meta, /api/filters,
/api/parts, /api/parts/<id>, /api/about).

The ETag is computed BEFORE the view runs, from what the payload is a
function of — so a matching `If-None-Match` is answered `304 Not Modified`
without building the payload:

  - the code (a stamp of the backend's .py files: a deploy changes it),
  - the data files (data/*.json: mtime + size),
  - the catalog: the shared catalog version (bumped by every write to
    products/offers/matches) + the next offer expiry of the catalog in use
    (offers expire by time without a write; the catalog is rebuilt then),
  - the path and the normalised query (sorted parameters),
  - for payloads with values relative to "now" (part history / price
    change), the local (Asia/Tehran) day.

Identical on every gunicorn worker for the same state. The tag is WEAK
(W/"...") because the bytes differ with and without gzip: Django's
GZipMiddleware leaves weak tags alone, and If-None-Match uses the weak
comparison, so one tag serves both encodings. `Vary: Accept-Encoding` is set
on 200 and 304 alike."""
import hashlib
import logging
import os
from functools import wraps
from pathlib import Path

from django.conf import settings
from django.http import HttpResponseNotModified
from django.utils.cache import patch_vary_headers

logger = logging.getLogger(__name__)

CACHE_CONTROL = "public, max-age=60, stale-while-revalidate=300"

_code_stamp: str | None = None


def code_stamp() -> str:
    """Hash of (path, size, mtime) of every backend .py file; computed once
    per process."""
    global _code_stamp
    if _code_stamp is None:
        base = Path(settings.BASE_DIR)
        h = hashlib.sha256()
        for sub in ("core", "config"):
            for root, dirs, files in os.walk(base / sub):
                dirs[:] = sorted(d for d in dirs if d != "__pycache__")
                for name in sorted(files):
                    if name.endswith(".py"):
                        st = os.stat(os.path.join(root, name))
                        h.update(f"{os.path.relpath(os.path.join(root, name), base)}:{st.st_size}:{st.st_mtime_ns};".encode())
        _code_stamp = h.hexdigest()[:16]
    return _code_stamp


def data_stamp_all() -> str:
    data_dir = Path(settings.BASE_DIR) / "data"
    parts = []
    for name in sorted(os.listdir(data_dir)):
        if name.endswith(".json"):
            st = os.stat(data_dir / name)
            parts.append(f"{name}:{st.st_size}:{st.st_mtime_ns}")
    return ";".join(parts)


def normalized_query(request) -> str:
    return "&".join(f"{k}={v}" for k, values in sorted(request.GET.lists()) for v in values)


def compute_etag(request, day_bucket: bool) -> str | None:
    """W/"<32 hex>" or None when the catalog version is unknown (no caching)."""
    from core.domain.catalog import get_catalog, iso_z, local_today

    cat = get_catalog()
    version = cat.get("version")
    if version is None:
        return None
    nxt = cat.get("nextExpiry")
    parts = [
        code_stamp(), data_stamp_all(), str(version), iso_z(nxt) if nxt else "-",
        request.path, normalized_query(request),
    ]
    if day_bucket:
        parts.append(local_today().isoformat())
    return 'W/"' + hashlib.sha256("|".join(parts).encode("utf-8")).hexdigest()[:32] + '"'


def _opaque(tag: str) -> str:
    tag = tag.strip()
    return tag[2:] if tag.startswith("W/") else tag


def etag_matches(if_none_match: str | None, etag: str) -> bool:
    """Weak comparison (RFC 9110 13.1.2): W/"x" matches "x"; `*` matches."""
    if not if_none_match:
        return False
    if if_none_match.strip() == "*":
        return True
    mine = _opaque(etag)
    return any(_opaque(t) == mine for t in if_none_match.split(",") if t.strip())


def _decorate(response, etag: str) -> None:
    response["ETag"] = etag
    response["Cache-Control"] = CACHE_CONTROL
    patch_vary_headers(response, ("Accept-Encoding",))


def public_cache(day_bucket: bool = False):
    """ETag + Cache-Control + 304 for a public GET view (see module doc)."""

    def deco(view):
        @wraps(view)
        def wrapped(request, *args, **kwargs):
            if request.method not in ("GET", "HEAD"):
                return view(request, *args, **kwargs)
            try:
                etag = compute_etag(request, day_bucket)
            except Exception:
                logger.warning("etag computation failed; answering without caching headers", exc_info=True)
                etag = None
            if etag is None:
                return view(request, *args, **kwargs)
            if etag_matches(request.headers.get("If-None-Match"), etag):
                response = HttpResponseNotModified()
                _decorate(response, etag)
                return response
            response = view(request, *args, **kwargs)
            if response.status_code == 200:
                _decorate(response, etag)
            return response

        return wrapped

    return deco
