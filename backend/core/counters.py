"""Shared counters (table core_sharedcounter), one SQL statement each.

`hit(key, window_s)` counts one event in a fixed window that starts with the
first event: INSERT ... ON CONFLICT DO UPDATE ... RETURNING n. A row whose
window has passed restarts at 1 in the same statement, so the counter never
needs a separate "create if missing" step and two workers can never lose a
count. It replaces cache.add() + cache.incr() on the DatabaseCache, which cost
7-8 round trips (the cache's SELECT COUNT(*) cull check, then BEGIN / SELECT
FOR UPDATE / UPDATE / COMMIT).

Expired window rows are harmless (the next hit restarts them) and are deleted
by `purge_expired()` at most every PURGE_EVERY_S per process — never on every
request. Rows without `expires` (the catalog version) are never deleted.

PostgreSQL only (ON CONFLICT / RETURNING), like the rest of the project.
"""
import logging
import threading
import time
from datetime import datetime, timedelta

from django.db import connection
from django.utils import timezone

logger = logging.getLogger(__name__)

TABLE = "core_sharedcounter"
PURGE_EVERY_S = 600.0

_purge = {"at": time.monotonic()}
_purge_lock = threading.Lock()

_HIT_SQL = f"""
INSERT INTO {TABLE} (key, n, expires) VALUES (%s, 1, %s)
ON CONFLICT (key) DO UPDATE SET
    n = CASE WHEN {TABLE}.expires IS NOT NULL AND {TABLE}.expires <= %s THEN 1 ELSE {TABLE}.n + 1 END,
    expires = CASE WHEN {TABLE}.expires IS NOT NULL AND {TABLE}.expires <= %s THEN EXCLUDED.expires
                   ELSE {TABLE}.expires END
RETURNING n
"""

_PEEK_SQL = f"SELECT n FROM {TABLE} WHERE key = %s AND (expires IS NULL OR expires > %s)"

_INCR_FOREVER_SQL = f"""
INSERT INTO {TABLE} (key, n, expires) VALUES (%s, 1, NULL)
ON CONFLICT (key) DO UPDATE SET n = {TABLE}.n + 1, expires = NULL
RETURNING n
"""


def hit(key: str, window_s: float, now: datetime | None = None) -> int:
    """Count one event for `key`; returns the count inside the current window."""
    now = now or timezone.now()
    with connection.cursor() as cur:
        cur.execute(_HIT_SQL, [key, now + timedelta(seconds=window_s), now, now])
        n = cur.fetchone()[0]
    _maybe_purge()
    return int(n)


def peek(key: str, now: datetime | None = None) -> int:
    """The current count (0 when missing or expired); counts nothing."""
    with connection.cursor() as cur:
        cur.execute(_PEEK_SQL, [key, now or timezone.now()])
        row = cur.fetchone()
    return int(row[0]) if row else 0


def incr_forever(key: str) -> int:
    """+1 on a counter that never expires (the catalog version)."""
    with connection.cursor() as cur:
        cur.execute(_INCR_FOREVER_SQL, [key])
        return int(cur.fetchone()[0])


def purge_expired(now: datetime | None = None) -> int:
    """Delete window rows that ended (a grace minute later). Returns the count."""
    cutoff = (now or timezone.now()) - timedelta(seconds=60)
    with connection.cursor() as cur:
        cur.execute(f"DELETE FROM {TABLE} WHERE expires IS NOT NULL AND expires < %s", [cutoff])
        return cur.rowcount


def _maybe_purge() -> None:
    now = time.monotonic()
    if now - _purge["at"] < PURGE_EVERY_S or not _purge_lock.acquire(blocking=False):
        return
    try:
        _purge["at"] = now
        purge_expired()
    except Exception:
        logger.warning("counter purge failed", exc_info=True)
    finally:
        _purge_lock.release()
