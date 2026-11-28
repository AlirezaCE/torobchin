"""Pure scheduling rules of the `prices` service (manage.py price_scheduler).
No database, no clock: every function takes `now`, so the tests pin it.

- next_run_at: the next PRICE_REFRESH_AT (default 09:00) in Asia/Tehran.
- last_refresh: the newest of (finish of the last PriceRun that wrote prices,
  the newest real offer's last sighting). The offer time is the fallback for a
  database that has no PriceRun rows yet (runs before the run record existed).
- catch_up_due: on start, run at once (after a short delay) ONLY when the
  last refresh is older than 24 h or unknown — never on every restart.
- scheduled_run_due: the daily run is skipped when a refresh finished less
  than PRICE_MIN_GAP_HOURS (6) ago: Torob throttles an IP that searched within
  the last hour or so (a run 30 min after a manual one lost 28 of 65 searches).
"""
from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

LOCAL_TZ = ZoneInfo("Asia/Tehran")
DEFAULT_AT = time(9, 0)
CATCH_UP_AFTER = timedelta(hours=24)
DEFAULT_MIN_GAP = timedelta(hours=6)
# torob_prices exit codes after which prices were written (4 = some searches
# still failed, what was found is stored)
WROTE_PRICES_CODES = (0, 4)


def parse_hhmm(value: str | None, default: time = DEFAULT_AT) -> time:
    """"09:00" / "9:5" -> time(9, 0) / time(9, 5); anything invalid -> default."""
    try:
        h, m = (int(x) for x in (value or "").strip().split(":"))
    except ValueError:
        return default
    if 0 <= h <= 23 and 0 <= m <= 59:
        return time(h, m)
    return default


def next_run_at(now: datetime, at: time = DEFAULT_AT, tz: ZoneInfo = LOCAL_TZ) -> datetime:
    """The first `at` (local wall-clock time in `tz`) strictly after `now`.
    `now` must be timezone-aware; the result is aware (in `tz`)."""
    if now.tzinfo is None:
        raise ValueError("now must be timezone-aware")
    local = now.astimezone(tz)
    day = local.date()
    for _ in range(3):
        candidate = datetime.combine(day, at, tzinfo=tz)
        if candidate > now:
            return candidate
        day += timedelta(days=1)
    raise AssertionError("unreachable")  # pragma: no cover


def last_refresh(*times: datetime | None) -> datetime | None:
    """The newest of the given times (None entries ignored)."""
    known = [t for t in times if t is not None]
    return max(known) if known else None


def catch_up_due(now: datetime, last: datetime | None, max_age: timedelta = CATCH_UP_AFTER) -> bool:
    """True when the last refresh is unknown or older than `max_age`."""
    return last is None or now - last > max_age


def scheduled_run_due(now: datetime, last: datetime | None, min_gap: timedelta = DEFAULT_MIN_GAP) -> bool:
    """False when a refresh finished less than `min_gap` ago."""
    return last is None or min_gap <= timedelta(0) or now - last >= min_gap


def describe_age(now: datetime, last: datetime | None) -> str:
    if last is None:
        return "never"
    return f"{last.astimezone(LOCAL_TZ).isoformat(timespec='minutes')} ({(now - last).total_seconds() / 3600:.1f} h ago)"
