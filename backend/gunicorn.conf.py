"""gunicorn settings (used by the Dockerfile CMD and the compose `api` command:
`gunicorn -c gunicorn.conf.py config.wsgi:application`). Everything is env-driven.

Builds are CPU-bound pure Python (one GIL per process), so parallelism comes
from worker PROCESSES; a few threads per worker only cover waiting on the
database / the LLM.

  WEB_CONCURRENCY        worker processes (default 4)
  GUNICORN_THREADS       threads per worker (default 4; gthread worker)
  GUNICORN_TIMEOUT       worker timeout in s (default 60)
  GUNICORN_MAX_REQUESTS  recycle a worker after this many requests (default 1000,
                         + up to GUNICORN_MAX_REQUESTS_JITTER = 100) — bounds memory
  GUNICORN_BIND          default 0.0.0.0:8000

Each worker builds its in-memory catalog right after it starts
(post_worker_init), so the first user request never pays for it.
Database connections come from a per-process psycopg pool sized by
DB_POOL_MAX_SIZE (config/settings.py): keep WEB_CONCURRENCY x DB_POOL_MAX_SIZE
well under PostgreSQL's max_connections (100).
"""
import os
import sys


def _int(name: str, default: int, minimum: int = 1) -> int:
    try:
        return max(minimum, int(os.environ.get(name, "") or default))
    except ValueError:
        return default


bind = os.environ.get("GUNICORN_BIND", "0.0.0.0:8000")
workers = _int("WEB_CONCURRENCY", 4)
threads = _int("GUNICORN_THREADS", 4)
# config/settings.py reads these: the server keeps one open pooled connection
# per thread (opening one costs 200-500 ms), management commands only 1
os.environ.setdefault("GUNICORN_THREADS", str(threads))
os.environ.setdefault("DB_POOL_MIN_SIZE", str(threads))
worker_class = "gthread"
timeout = _int("GUNICORN_TIMEOUT", 60)
graceful_timeout = 30
max_requests = _int("GUNICORN_MAX_REQUESTS", 1000, 0)
max_requests_jitter = _int("GUNICORN_MAX_REQUESTS_JITTER", 100, 0)
# heartbeat files in RAM, not on the container's overlay disk
worker_tmp_dir = "/dev/shm" if os.path.isdir("/dev/shm") else None
# the access log line comes from core.middleware.RequestLogMiddleware (stdout,
# with request id + client IP): gunicorn's own access log stays off, errors go
# to stderr
accesslog = None
errorlog = "-"

if os.environ.get("LOG_FORMAT", "").strip().lower() == "json":
    # gunicorn's own lines (worker start/stop/timeouts) as JSON too
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from core.logfmt import JsonFormatter

    logconfig_dict = {
        "version": 1,
        "disable_existing_loggers": False,
        "formatters": {"json": {"()": JsonFormatter}},
        "handlers": {
            "console": {"class": "logging.StreamHandler", "formatter": "json", "stream": "ext://sys.stdout"},
            "error_console": {"class": "logging.StreamHandler", "formatter": "json", "stream": "ext://sys.stderr"},
        },
        "root": {"level": "INFO", "handlers": ["console"]},
        "loggers": {
            "gunicorn.error": {"level": "INFO", "handlers": ["error_console"], "propagate": False, "qualname": "gunicorn.error"},
            "gunicorn.access": {"level": "INFO", "handlers": ["console"], "propagate": False, "qualname": "gunicorn.access"},
        },
    }


def post_worker_init(worker):
    """Warm this worker before it takes requests: the URLconf / views, its
    catalog, the parsed registry files, and the connection pool (opened here; it fills to
    DB_POOL_MIN_SIZE in the background). The warm-up connection goes back to
    the pool afterwards (the request threads borrow their own)."""
    try:
        from django.db import connections

        from core.datafiles import CACHED_FILES, read_data
        from core.domain.catalog import get_catalog

        from django.urls import get_resolver

        get_resolver().url_patterns  # imports the URLconf + views (Django does it lazily on the 1st request)
        for name in sorted(CACHED_FILES):
            read_data(name)
        get_catalog()
        connections.close_all()
    except Exception:  # never stop a worker from starting
        worker.log.exception("catalog warm-up failed (it will be built on the first request)")
