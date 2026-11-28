"""Django settings for the Torobchin backend.

Mirrors the env-var contract of the old Next.js backend (see frameyab/.env.example):
DATABASE_URL, LLM_BASE_URL, LLM_API_KEY, LLM_MODEL, LLM_MATCH_LIMIT, USD_TO_TOMAN,
OFFER_MAX_AGE_HOURS, FPS_ERROR_MARGIN, CRAWLER_USER_AGENT, ADMIN_TOKEN.
"""
import os
from pathlib import Path
from urllib.parse import urlparse

from django.core.exceptions import ImproperlyConfigured
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent

load_dotenv(BASE_DIR / ".env")


def _env_flag(name: str, default: str = "0") -> bool:
    return os.environ.get(name, default) in ("1", "true", "True")


SECRET_KEY = os.environ.get("DJANGO_SECRET_KEY", "dev-insecure-key")
# DEBUG is OFF unless DJANGO_DEBUG=1 is set explicitly (backend/.env sets it for local dev).
DEBUG = _env_flag("DJANGO_DEBUG")
# Host names this API answers to. "api" is the docker-compose service name that
# the Next.js server uses (http://api:8000).
ALLOWED_HOSTS = [
    h.strip()
    for h in os.environ.get("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1,api").split(",")
    if h.strip()
]

if not DEBUG and SECRET_KEY.strip() in ("dev-insecure-key", "change-me", ""):
    # SECRET_KEY signs the /api/explain tokens. With a public default key anyone
    # can forge a token, so production MUST set a long random DJANGO_SECRET_KEY.
    raise ImproperlyConfigured(
        "DJANGO_SECRET_KEY is empty or a known default while DEBUG is off. "
        "Set a long random value in backend/.env (or DJANGO_DEBUG=1 for local development)."
    )

INSTALLED_APPS = [
    "core",
]

MIDDLEWARE = [
    "core.middleware.RequestLogMiddleware",
    # JSON answers are 20-28 KB; gzip when the client accepts it (Next.js does)
    "django.middleware.gzip.GZipMiddleware",
    "core.middleware.RequestTooLargeMiddleware",
    "django.middleware.security.SecurityMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

# Request bodies are small JSON documents; anything over 64 KB is refused with
# 413 {"error":"too_large"} (core.middleware.RequestTooLargeMiddleware).
DATA_UPLOAD_MAX_MEMORY_SIZE = 64 * 1024

# The JSON API has no trailing slashes (Next clients fetch /api/build, not /api/build/),
# and APPEND_SLASH redirects would drop POST bodies.
APPEND_SLASH = False

ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"

TEMPLATES: list[dict] = []


def _env_int(name: str, default: int, minimum: int = 0) -> int:
    try:
        return max(minimum, int(os.environ.get(name, "") or default))
    except ValueError:
        return default


def _db_from_url(url: str) -> dict:
    """Connections come from psycopg's pool (one pool per process): a request
    borrows a connection and gives it back when it ends, so no gunicorn thread
    ever pays for a new connection after the first ones. Size per process:
    DB_POOL_MIN_SIZE (default 1; gunicorn.conf.py defaults it to
    GUNICORN_THREADS, so a server worker keeps one open connection per thread)
    .. DB_POOL_MAX_SIZE (default GUNICORN_THREADS + 2 = 6); WEB_CONCURRENCY x DB_POOL_MAX_SIZE (4 x 6 = 24) stays well under
    PostgreSQL's max_connections (100). DB_POOL=0 switches the pool off
    (one connection per thread, closed after each request)."""
    p = urlparse(url)
    options: dict = {
        "connect_timeout": _env_int("DB_CONNECT_TIMEOUT_S", 5, 1),
    }
    statement_ms = _env_int("DB_STATEMENT_TIMEOUT_MS", 5000)
    if statement_ms > 0:
        # a runaway query is cancelled instead of tying up a worker thread
        options["options"] = f"-c statement_timeout={statement_ms}"
    if _env_flag("DB_POOL", "1"):
        threads = _env_int("GUNICORN_THREADS", 4, 1)
        min_size = _env_int("DB_POOL_MIN_SIZE", 1, 0)
        options["pool"] = {
            "min_size": min_size,
            "max_size": max(min_size, 1, _env_int("DB_POOL_MAX_SIZE", threads + 2, 1)),
            # how long a request waits for a free connection before failing
            "timeout": _env_int("DB_POOL_TIMEOUT_S", 10, 1),
            # recycle idle / old connections (server restarts, memory)
            "max_idle": 300,
            "max_lifetime": 1800,
        }
    return {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": p.path.lstrip("/"),
        "USER": p.username or "",
        "PASSWORD": p.password or "",
        "HOST": p.hostname or "127.0.0.1",
        "PORT": str(p.port or 5432),
        # the pool keeps the connections; Django must not (CONN_MAX_AGE must be 0 with a pool)
        "CONN_MAX_AGE": 0,
        "OPTIONS": options,
    }


DATABASES = {
    "default": _db_from_url(
        os.environ.get("DATABASE_URL", "postgres://frameyab:frameyab@127.0.0.1:5433/frameyab")
    ),
}

LANGUAGE_CODE = "en-us"
TIME_ZONE = "UTC"
USE_I18N = True
USE_TZ = True

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# "default" is SHARED by every gunicorn worker (a table in PostgreSQL, created
# by migration 0008 / `manage.py createcachetable`): rate-limit counters, the
# /api/explain answer cache, the Steam live-lookup cap and the catalog version
# number that tells every worker to rebuild its in-memory catalog.
# "local" is per process — only for data that may differ between workers.
CACHES = {
    "default": {
        "BACKEND": "core.cache_backend.AtomicDatabaseCache",
        "LOCATION": "django_cache",
        "OPTIONS": {"MAX_ENTRIES": 20000, "CULL_FREQUENCY": 4},
    },
    "local": {
        "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
        "LOCATION": "frameyab",
    },
}

# Max requests per minute from one client IP to each LLM endpoint
# (/api/intent and /api/explain). Read at request time, so tests can change it.
RATE_LIMIT_PER_MINUTE = int(os.environ.get("RATE_LIMIT_PER_MINUTE", "30"))
# Same for /api/build and /api/upgrade (each endpoint counts separately).
BUILD_RATE_LIMIT_PER_MINUTE = int(os.environ.get("BUILD_RATE_LIMIT_PER_MINUTE", "40"))
# Failed admin logins (wrong token / bad cookie) per client IP per minute; above
# it the admin endpoints answer 429 for the rest of the minute.
ADMIN_FAIL_LIMIT_PER_MINUTE = int(os.environ.get("ADMIN_FAIL_LIMIT_PER_MINUTE", "10"))

# Proxies whose X-Forwarded-For entries are believed (the Next.js server, the
# Docker network, a reverse proxy on this host). See core/ratelimit.client_ip.
TRUSTED_PROXY_CIDRS = [
    c.strip()
    for c in os.environ.get(
        "TRUSTED_PROXY_CIDRS", "127.0.0.1/32,::1/128,10.0.0.0/8,172.16.0.0/12,192.168.0.0/16"
    ).split(",")
    if c.strip()
]

# --- hardening (safe behind the Next.js proxy) ---
SECURE_CONTENT_TYPE_NOSNIFF = True
X_FRAME_OPTIONS = "DENY"
SECURE_REFERRER_POLICY = "same-origin"
if _env_flag("DJANGO_BEHIND_HTTPS_PROXY"):
    # only when a TLS-terminating proxy in front sets X-Forwarded-Proto itself
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True

# --- logging: everything to stdout (docker logs / the refresh log) ---
# LOG_FORMAT=json -> one JSON object per line; default: human-readable lines.
# Every record carries the request id ("-" outside a request), see core/logfmt.py.
from core.logfmt import logging_config  # noqa: E402  (no Django imports inside)

LOG_LEVEL = os.environ.get("DJANGO_LOG_LEVEL", "INFO").upper()
LOG_FORMAT = os.environ.get("LOG_FORMAT", "plain").strip().lower()
LOGGING = logging_config(LOG_LEVEL, LOG_FORMAT)

# --- optional error reporting: only with SENTRY_DSN set AND sentry-sdk
# installed (`pip install sentry-sdk`; not in requirements.txt) ---
SENTRY_DSN = os.environ.get("SENTRY_DSN", "").strip()
if SENTRY_DSN:
    try:
        import sentry_sdk
    except ImportError:
        sentry_sdk = None
        import sys as _sys

        print("SENTRY_DSN is set but sentry-sdk is not installed: error reporting is off", file=_sys.stderr)
    if sentry_sdk is not None:
        def _env_rate(name: str) -> float:
            try:
                v = float(os.environ.get(name, "") or 0)
            except ValueError:
                return 0.0
            return v if 0 <= v <= 1 else 0.0

        sentry_sdk.init(
            dsn=SENTRY_DSN,
            environment=os.environ.get("SENTRY_ENVIRONMENT", "production"),
            traces_sample_rate=_env_rate("SENTRY_TRACES_SAMPLE_RATE"),
            send_default_pii=False,  # no IPs, cookies or bodies
        )
