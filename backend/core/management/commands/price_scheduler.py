"""Long-running daily price refresh (the compose service `prices`; replaces the
Windows scheduled task "Torobchin price refresh").

Every day at PRICE_REFRESH_AT (default 09:00, Asia/Tehran) it runs, each as a
child process whose output goes to this container's stdout:

  1. torob_prices --delay-ms $PRICE_DELAY_MS (180000: one search every 3 min, ~3 h)
     --size 100 --retries 2 --retry-wait-min $PRICE_RETRY_WAIT_MIN (60) --trigger schedule
  2. prune_snapshots              (only when step 1 wrote prices: exit 0 or 4)
  3. price_age --max-hours 48     (always; logs STALE PRICES / LOW PRICE COVERAGE)

A failed step is logged and the scheduler carries on with the next day.

On start it decides ONCE whether to catch up: only when the last refresh (the
last PriceRun that wrote prices, or — when there is none yet — the newest real
offer's last sighting) is older than 24 h, and then only after
PRICE_CATCHUP_DELAY_S (120 s). A restart never starts a run by itself
otherwise. A daily run is skipped when a refresh finished less than
PRICE_MIN_GAP_HOURS (6) ago. The rules are pure functions in
core/price_schedule.py.

    python manage.py price_scheduler            # run forever
    python manage.py price_scheduler --check    # print the decisions and exit

SIGTERM (docker compose stop) stops the scheduler; a running child gets
SIGTERM too, so torob_prices records its PriceRun as stopped (exit 143)."""
import logging
import os
import signal
import subprocess
import sys
import threading
from datetime import datetime, timedelta, timezone

from django.conf import settings
from django.core.management.base import BaseCommand
from django.db import connections

from core import price_schedule as ps

logger = logging.getLogger("core.prices")

# Torob's burst quota is roughly a few dozen searches per hour per IP, and a
# throttled IP stays blocked for about an hour. 8 s spacing (62 searches in
# ~10 min) was throttled after one search on 2026-11-29, so the daily run is
# spread over the day instead: 3 min apart, ~3 h for the full catalog.
DEFAULT_DELAY_MS = 180_000
DEFAULT_RETRY_WAIT_MIN = 60


def torob_args() -> list[str]:
    delay_ms = int(_env_float("PRICE_DELAY_MS", DEFAULT_DELAY_MS))
    retry_wait = int(_env_float("PRICE_RETRY_WAIT_MIN", DEFAULT_RETRY_WAIT_MIN))
    return [
        "torob_prices", "--delay-ms", str(delay_ms), "--size", "100",
        "--retries", "2", "--retry-wait-min", str(retry_wait), "--trigger", "schedule",
    ]


DB_RETRY_S = 30
# longest single sleep: the wall clock is re-read after each one (host sleep,
# clock changes)
MAX_NAP_S = 300


def _env_float(name: str, default: float) -> float:
    try:
        v = float(os.environ.get(name, "") or default)
    except ValueError:
        return default
    return v if v == v and v >= 0 else default


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def last_refresh_from_db() -> datetime | None:
    """Newest of: the last PriceRun that wrote prices, the newest real offer."""
    from core.domain.catalog import newest_real_price
    from core.models import PriceRun

    run_at = (
        PriceRun.objects
        .filter(exit_code__in=ps.WROTE_PRICES_CODES, finished_at__isnull=False)
        .order_by("-finished_at")
        .values_list("finished_at", flat=True)
        .first()
    )
    offer_at, _ = newest_real_price()
    return ps.last_refresh(run_at, offer_at)


class Command(BaseCommand):
    help = "Daily Torob price refresh (+ prune_snapshots, price_age) for the compose `prices` service."

    def add_arguments(self, parser) -> None:
        parser.add_argument("--check", action="store_true", help="log the catch-up decision and the next run time, then exit")

    def handle(self, *args, **options) -> None:
        self._stop = threading.Event()
        self._child: subprocess.Popen | None = None
        at = ps.parse_hhmm(os.environ.get("PRICE_REFRESH_AT"))
        catch_up_delay = _env_float("PRICE_CATCHUP_DELAY_S", 120)
        min_gap = timedelta(hours=_env_float("PRICE_MIN_GAP_HOURS", ps.DEFAULT_MIN_GAP.total_seconds() / 3600))
        if not options["check"]:
            self._install_signals()

        logger.info(
            "price scheduler: daily at %s Asia/Tehran; catch-up only when the last refresh is older than %d h "
            "(after %.0f s); min gap between runs %.1f h",
            at.strftime("%H:%M"), ps.CATCH_UP_AFTER.total_seconds() // 3600, catch_up_delay,
            min_gap.total_seconds() / 3600,
        )
        last = self._wait_for_last_refresh()
        if self._stop.is_set():
            return
        now = _utcnow()
        due = ps.catch_up_due(now, last)
        logger.info(
            "catch-up decision: last refresh %s -> %s",
            ps.describe_age(now, last), f"RUN in {catch_up_delay:.0f} s" if due else "no catch-up",
        )
        if options["check"]:
            logger.info("next daily run at %s", ps.next_run_at(now, at).isoformat(timespec="minutes"))
            return

        if due and not self._sleep(catch_up_delay):
            # a manual run may have finished during the delay
            last = self._last_refresh_or_none()
            if ps.catch_up_due(_utcnow(), last):
                self._cycle("catch-up")
            else:
                logger.info("catch-up skipped: a refresh finished meanwhile (%s)", ps.describe_age(_utcnow(), last))

        while not self._stop.is_set():
            nxt = ps.next_run_at(_utcnow(), at)
            logger.info("waiting: next daily run at %s", nxt.isoformat(timespec="minutes"))
            if self._sleep_until(nxt):
                break
            now = _utcnow()
            last = self._last_refresh_or_none()
            if not ps.scheduled_run_due(now, last, min_gap):
                logger.info("daily run skipped: last refresh %s is newer than the min gap", ps.describe_age(now, last))
                continue
            self._cycle("daily")
        logger.info("price scheduler stopped")

    # -- steps ---------------------------------------------------------------

    def _cycle(self, label: str) -> None:
        """One refresh: torob_prices, prune_snapshots (if prices were written),
        price_age. Never raises."""
        logger.info("price refresh (%s) started", label)
        code = self._step(torob_args())
        if code == 4:
            logger.warning("TOO MANY FAILED SEARCHES (torob_prices exit=4) - prices that were found are written")
        elif code == 5:
            logger.warning("torob_prices exit=5: another run holds the lock - nothing fetched")
        elif code != 0:
            logger.error("torob_prices failed (exit=%s)", code)
        if self._stop.is_set():
            return
        if code in ps.WROTE_PRICES_CODES:
            self._step(["prune_snapshots"])
        if self._stop.is_set():
            return
        age = self._step(["price_age", "--max-hours", "48"])
        if age not in (0, 1):
            logger.error("STALE PRICES: freshness check failed (price_age exit=%s)", age)
        logger.info("price refresh (%s) finished: torob_prices exit=%s", label, code)

    def _step(self, args: list[str]) -> int | None:
        if self._stop.is_set():
            return None
        cmd = [sys.executable, str(settings.BASE_DIR / "manage.py"), *args]
        logger.info("run: manage.py %s", " ".join(args))
        try:
            self._child = subprocess.Popen(cmd)
            code = self._child.wait()
        except Exception:
            logger.exception("could not run manage.py %s", args[0])
            return None
        finally:
            self._child = None
        logger.info("%s exit=%s", args[0], code)
        return code

    # -- database ------------------------------------------------------------

    def _last_refresh_or_none(self) -> datetime | None:
        try:
            return last_refresh_from_db()
        except Exception as e:
            logger.warning("last refresh unknown (database: %s)", type(e).__name__)
            return None
        finally:
            connections.close_all()

    def _wait_for_last_refresh(self) -> datetime | None:
        """The start-up decision needs the database: retry until it answers
        (an unreachable database must not look like 'never refreshed')."""
        while not self._stop.is_set():
            try:
                return last_refresh_from_db()
            except Exception as e:
                logger.warning("database not reachable (%s); retrying in %d s", type(e).__name__, DB_RETRY_S)
                if self._sleep(DB_RETRY_S):
                    return None
            finally:
                connections.close_all()
        return None

    # -- waiting / signals ---------------------------------------------------

    def _sleep(self, seconds: float) -> bool:
        """Sleep; True when the scheduler was told to stop meanwhile."""
        return self._stop.wait(max(0.0, seconds))

    def _sleep_until(self, when: datetime) -> bool:
        while not self._stop.is_set():
            left = (when - _utcnow()).total_seconds()
            if left <= 0:
                return False
            if self._stop.wait(min(left, MAX_NAP_S)):
                return True
        return True

    def _install_signals(self) -> None:
        def stop(signum, frame):
            logger.info("signal %s: stopping", signum)
            self._stop.set()
            child = self._child
            if child is not None and child.poll() is None:
                try:
                    child.send_signal(signal.SIGTERM)
                except OSError:
                    pass

        if threading.current_thread() is threading.main_thread():
            signal.signal(signal.SIGTERM, stop)
            signal.signal(signal.SIGINT, stop)
