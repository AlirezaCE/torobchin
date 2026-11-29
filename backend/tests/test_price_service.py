"""I2 (2026-11-28): the `prices` service — schedule maths and the catch-up
decision (pure, core/price_schedule.py), the torob_prices run lock and the
PriceRun record (Torob mocked), /api/health lastPriceRun and the admin list."""
import io
import logging
from datetime import datetime, time, timedelta, timezone

import psycopg
import pytest
from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import connection
from django.test import Client
from django.utils import timezone as dj_tz

from core import price_schedule as ps
from core.management.commands import price_scheduler, torob_prices
from core.models import Offer, PriceRun, Shop
from tests.test_torob_prices import RTX_4060_RESULTS, FakeClient, _result, seeded  # noqa: F401  (fixture)

M = 1_000_000
TEH = ps.LOCAL_TZ
UTC = timezone.utc


# --- pure schedule maths ----------------------------------------------------

def test_parse_hhmm():
    assert ps.parse_hhmm("09:00") == time(9, 0)
    assert ps.parse_hhmm(" 7:5 ") == time(7, 5)
    for bad in (None, "", "9", "25:00", "09:60", "x:y", "1:2:3"):
        assert ps.parse_hhmm(bad) == time(9, 0)


def test_next_run_is_the_next_0900_tehran():
    # 2026-11-28 05:00 UTC = 08:30 Tehran (+03:30) -> today 09:00 Tehran
    now = datetime(2026, 11, 28, 5, 0, tzinfo=UTC)
    nxt = ps.next_run_at(now, time(9, 0))
    assert nxt == datetime(2026, 11, 28, 9, 0, tzinfo=TEH)
    assert nxt.astimezone(UTC) == datetime(2026, 11, 28, 5, 30, tzinfo=UTC)
    # exactly 09:00 Tehran -> tomorrow (strictly after now)
    assert ps.next_run_at(nxt, time(9, 0)) == datetime(2026, 11, 29, 9, 0, tzinfo=TEH)
    # 13:12 UTC = 16:42 Tehran -> tomorrow
    assert ps.next_run_at(datetime(2026, 11, 28, 13, 12, tzinfo=UTC)) == datetime(2026, 11, 29, 9, 0, tzinfo=TEH)
    # UTC date already tomorrow's Tehran date: 21:00 UTC = 00:30 Tehran 11-29 -> 11-29 09:00
    assert ps.next_run_at(datetime(2026, 11, 28, 21, 0, tzinfo=UTC)) == datetime(2026, 11, 29, 9, 0, tzinfo=TEH)
    # year end
    assert ps.next_run_at(datetime(2026, 12, 31, 10, 0, tzinfo=UTC)) == datetime(2027, 1, 1, 9, 0, tzinfo=TEH)
    with pytest.raises(ValueError):
        ps.next_run_at(datetime(2026, 11, 28, 5, 0))


def test_catch_up_only_when_older_than_24h():
    now = datetime(2026, 11, 28, 13, 12, tzinfo=UTC)
    assert ps.catch_up_due(now, None) is True
    assert ps.catch_up_due(now, now - timedelta(hours=4)) is False
    assert ps.catch_up_due(now, now - timedelta(hours=24)) is False
    assert ps.catch_up_due(now, now - timedelta(hours=24, minutes=1)) is True


def test_last_refresh_is_the_newest_known_time():
    a = datetime(2026, 11, 27, 6, 0, tzinfo=UTC)
    b = datetime(2026, 11, 28, 9, 18, tzinfo=UTC)
    assert ps.last_refresh(None, None) is None
    assert ps.last_refresh(a, None) == a
    assert ps.last_refresh(None, b) == b
    assert ps.last_refresh(a, b) == b


def test_scheduled_run_min_gap():
    now = datetime(2026, 11, 28, 5, 30, tzinfo=UTC)
    assert ps.scheduled_run_due(now, None) is True
    assert ps.scheduled_run_due(now, now - timedelta(hours=1)) is False
    assert ps.scheduled_run_due(now, now - timedelta(hours=6)) is True
    assert ps.scheduled_run_due(now, now - timedelta(hours=1), timedelta(0)) is True


# --- catch-up decision against the database --------------------------------

def _torob_offer(last_seen):
    shop, _ = Shop.objects.get_or_create(id="torob", defaults={"name": "ترب", "base_url": "https://torob.com/"})
    return Offer.objects.create(
        url=f"https://torob.com/p/{last_seen.timestamp()}", shop=shop, title="x",
        price_toman=10 * M, in_stock=True, last_seen_at=last_seen,
    )


def test_last_refresh_falls_back_to_the_newest_offer_without_price_runs(db):
    assert price_scheduler.last_refresh_from_db() is None
    seen = dj_tz.now() - timedelta(hours=4)
    _torob_offer(seen)
    assert PriceRun.objects.count() == 0
    assert price_scheduler.last_refresh_from_db() == seen
    assert ps.catch_up_due(dj_tz.now(), price_scheduler.last_refresh_from_db()) is False


def test_last_refresh_uses_price_runs_that_wrote_prices(db):
    old = dj_tz.now() - timedelta(hours=40)
    _torob_offer(old)
    newer = dj_tz.now() - timedelta(hours=2)
    PriceRun.objects.create(started_at=newer - timedelta(minutes=9), finished_at=newer, exit_code=4)
    # a failed or locked-out run does not count as a refresh
    PriceRun.objects.create(started_at=dj_tz.now(), finished_at=dj_tz.now(), exit_code=1)
    assert price_scheduler.last_refresh_from_db() == newer


def test_scheduler_check_logs_the_decision_and_never_runs(db, monkeypatch, caplog):
    _torob_offer(dj_tz.now() - timedelta(hours=4))
    ran = []
    monkeypatch.setattr(price_scheduler.subprocess, "Popen", lambda *a, **k: ran.append(a))
    with caplog.at_level(logging.INFO, logger="core.prices"):
        call_command("price_scheduler", "--check")
    text = caplog.text
    assert "catch-up decision" in text and "no catch-up" in text
    assert "next daily run at" in text
    assert ran == []


def test_scheduler_check_wants_a_catch_up_when_stale(db, caplog):
    _torob_offer(dj_tz.now() - timedelta(hours=30))
    with caplog.at_level(logging.INFO, logger="core.prices"):
        call_command("price_scheduler", "--check")
    assert "RUN in" in caplog.text


def test_cycle_runs_prune_only_after_written_prices(monkeypatch):
    calls = []

    class FakePopen:
        def __init__(self, cmd):
            self.cmd = cmd
            calls.append(cmd[2])

        def wait(self):
            return {"torob_prices": self_code[0], "prune_snapshots": 0, "price_age": 1}[self.cmd[2]]

        def poll(self):
            return 0

    self_code = [5]
    monkeypatch.setattr(price_scheduler.subprocess, "Popen", FakePopen)
    cmd = price_scheduler.Command()
    import threading
    cmd._stop = threading.Event()
    cmd._child = None
    cmd._cycle("test")  # locked out: no prune
    assert calls == ["torob_prices", "price_age"]
    calls.clear()
    self_code[0] = 4
    cmd._cycle("test")
    assert calls == ["torob_prices", "prune_snapshots", "price_age"]
    # a step that cannot even start never stops the scheduler
    monkeypatch.setattr(price_scheduler.subprocess, "Popen", lambda cmd: (_ for _ in ()).throw(OSError("x")))
    cmd._cycle("test")


# --- torob_prices: run lock + PriceRun ---------------------------------------

def _responses():
    return {
        "RTX 4060": RTX_4060_RESULTS,
        "RX 9070 XT": {"results": [_result("کارت گرافیک سافایر PULSE RX 9070 XT 16GB", 263 * M, "rk-9070")]},
    }


def test_price_run_written_on_success(seeded, monkeypatch):
    monkeypatch.setattr(torob_prices, "_make_client", lambda: FakeClient(_responses()))
    call_command("torob_prices", "--delay-ms", "0", "--trigger", "schedule", stdout=io.StringIO())
    run = PriceRun.objects.get()
    assert run.exit_code == 0
    assert run.trigger == "schedule"
    assert run.finished_at is not None and run.finished_at >= run.started_at
    assert run.searches == 2 and run.failed == 0 and run.missed == 0
    assert run.created == 2 and run.updated == 0


def test_price_run_written_when_too_many_searches_fail(seeded, monkeypatch):
    monkeypatch.setattr(torob_prices, "_search", lambda *a, **k: None)
    monkeypatch.setattr(torob_prices, "_make_client", lambda: FakeClient({}))
    with pytest.raises(CommandError) as e:
        call_command("torob_prices", "--delay-ms", "0", "--max-failed", "0", stdout=io.StringIO())
    assert e.value.returncode == torob_prices.FAILED_EXIT_CODE
    run = PriceRun.objects.get()
    assert run.exit_code == 4 and run.trigger == "manual"
    assert run.failed == 2 and run.searches == 2
    assert "TOO MANY FAILED SEARCHES" in run.note


def test_price_run_written_when_the_run_crashes(seeded, monkeypatch):
    monkeypatch.setattr(torob_prices, "_make_client", lambda: FakeClient(_responses()))

    def boom(*a, **k):
        raise RuntimeError("disk full")

    monkeypatch.setattr(torob_prices.Command, "_write", boom)
    with pytest.raises(RuntimeError):
        call_command("torob_prices", "--delay-ms", "0", stdout=io.StringIO())
    run = PriceRun.objects.get()
    assert run.exit_code == 1
    assert run.note == "RuntimeError: disk full"
    assert run.finished_at is not None
    assert run.searches == 2


def test_dry_run_writes_no_price_run(seeded, monkeypatch):
    monkeypatch.setattr(torob_prices, "_make_client", lambda: FakeClient(_responses()))
    call_command("torob_prices", "--delay-ms", "0", "--dry-run", stdout=io.StringIO())
    assert PriceRun.objects.count() == 0


def _other_session():
    s = connection.settings_dict
    return psycopg.connect(
        host=s["HOST"], port=s["PORT"], user=s["USER"], password=s["PASSWORD"], dbname=s["NAME"], autocommit=True,
    )


def test_second_concurrent_run_exits_5_without_touching_torob(seeded, monkeypatch):
    def no_torob():
        raise AssertionError("Torob must not be contacted while another run holds the lock")

    monkeypatch.setattr(torob_prices, "_make_client", no_torob)
    with _other_session() as other:
        assert other.execute("SELECT pg_try_advisory_lock(%s)", [torob_prices.RUN_LOCK_KEY]).fetchone()[0]
        with pytest.raises(CommandError) as e:
            call_command("torob_prices", "--delay-ms", "0", stdout=io.StringIO())
        assert e.value.returncode == torob_prices.LOCKED_EXIT_CODE == 5
        assert "ANOTHER RUN IS IN PROGRESS" in str(e.value)
        other.execute("SELECT pg_advisory_unlock(%s)", [torob_prices.RUN_LOCK_KEY])
    assert PriceRun.objects.count() == 0
    # lock free again -> the next run goes ahead and releases it afterwards
    monkeypatch.setattr(torob_prices, "_make_client", lambda: FakeClient(_responses()))
    call_command("torob_prices", "--delay-ms", "0", stdout=io.StringIO())
    with _other_session() as other:
        assert other.execute("SELECT pg_try_advisory_lock(%s)", [torob_prices.RUN_LOCK_KEY]).fetchone()[0]


# --- /api/health + admin list -------------------------------------------------

def test_health_reports_the_last_price_run(db):
    c = Client()
    assert c.get("/api/health").json()["lastPriceRun"] is None
    t0 = datetime(2026, 11, 28, 5, 30, tzinfo=UTC)
    PriceRun.objects.create(started_at=t0, finished_at=t0 + timedelta(minutes=9), trigger="schedule",
                            searches=65, failed=1, missed=2, created=0, updated=62, pruned=1, exit_code=0, note="n")
    PriceRun.objects.create(started_at=t0 - timedelta(days=1), exit_code=None)
    body = c.get("/api/health").json()
    assert body["lastPriceRun"] == {
        "id": PriceRun.objects.order_by("-started_at").first().id,
        "startedAt": "2026-11-28T05:30:00.000Z", "finishedAt": "2026-11-28T05:39:00.000Z",
        "trigger": "schedule", "searches": 65, "failed": 1, "missed": 2, "created": 0,
        "updated": 62, "pruned": 1, "exitCode": 0, "note": "n", "running": False,
    }


def test_admin_price_runs_paginated(db, monkeypatch):
    monkeypatch.setenv("ADMIN_TOKEN", "test-token")
    t0 = dj_tz.now()
    for i in range(5):
        PriceRun.objects.create(started_at=t0 - timedelta(days=i), exit_code=0)
    c = Client()
    assert c.get("/api/admin/price-runs").status_code == 404  # no token
    h = {"HTTP_X_ADMIN_TOKEN": "test-token"}
    body = c.get("/api/admin/price-runs?offset=1&limit=2", **h).json()
    assert body["total"] == 5 and body["offset"] == 1 and body["limit"] == 2
    assert len(body["rows"]) == 2
    assert body["rows"][0]["startedAt"] > body["rows"][1]["startedAt"]  # newest first
    assert c.get("/api/admin/price-runs?limit=999", **h).json()["limit"] == 200
    assert c.get("/api/admin/price-runs?limit=abc", **h).status_code == 400


def test_scheduled_run_spreads_searches_over_the_day(monkeypatch):
    """2026-11-29: 8 s spacing got throttled after one search; the daily run
    now waits 3 min between searches (~3 h for the catalog), set by env."""
    monkeypatch.delenv("PRICE_DELAY_MS", raising=False)
    monkeypatch.delenv("PRICE_RETRY_WAIT_MIN", raising=False)
    args = price_scheduler.torob_args()
    assert args[args.index("--delay-ms") + 1] == "180000"
    assert args[args.index("--retry-wait-min") + 1] == "60"
    assert args[-2:] == ["--trigger", "schedule"]

    monkeypatch.setenv("PRICE_DELAY_MS", "120000")
    monkeypatch.setenv("PRICE_RETRY_WAIT_MIN", "bogus")  # invalid -> default
    args = price_scheduler.torob_args()
    assert args[args.index("--delay-ms") + 1] == "120000"
    assert args[args.index("--retry-wait-min") + 1] == "60"
