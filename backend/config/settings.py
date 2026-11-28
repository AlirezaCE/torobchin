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
    "django.middleware.security.SecurityMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

# The JSON API has no trailing slashes (Next clients fetch /api/build, not /api/build/),
# and APPEND_SLASH redirects would drop POST bodies.
APPEND_SLASH = False

ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"

TEMPLATES: list[dict] = []


def _db_from_url(url: str) -> dict:
    p = urlparse(url)
    return {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": p.path.lstrip("/"),
        "USER": p.username or "",
        "PASSWORD": p.password or "",
        "HOST": p.hostname or "127.0.0.1",
        "PORT": str(p.port or 5432),
        # keep a connection per thread for a minute instead of reconnecting on
        # every request; health checks drop connections the server closed
        "CONN_MAX_AGE": 60,
        "CONN_HEALTH_CHECKS": True,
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
LOG_LEVEL = os.environ.get("DJANGO_LOG_LEVEL", "INFO").upper()
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {
        "plain": {"format": "%(asctime)s %(levelname)s %(name)s: %(message)s"},
    },
    "handlers": {
        "stdout": {"class": "logging.StreamHandler", "stream": "ext://sys.stdout", "formatter": "plain"},
    },
    "root": {"handlers": ["stdout"], "level": LOG_LEVEL},
    "loggers": {
        # Django logs every 4xx/5xx itself; the request log below covers them
        "django.request": {"level": "ERROR"},
        "django.server": {"level": "WARNING"},
        "httpx": {"level": "WARNING"},
        "httpcore": {"level": "WARNING"},
    },
}
