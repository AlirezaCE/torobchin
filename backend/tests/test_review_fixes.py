"""Review fixes A1-A8 and performance changes B2-B4, B6-B8 (2026-11-28)."""
import io
import time
from datetime import datetime, timedelta, timezone as dt_timezone

import pytest
from django.core.cache import cache
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import Client
from django.utils import timezone

from core import counters
from core.domain import catalog as catalog_mod
from core.domain import recommend as recommend_mod
from core.models import GpuChip, Offer, PriceSnapshot, Product, SharedCounter, Shop
from test_api_smoke import BUILD_BODY, M, _fresh_cache, seeded  # noqa: F401  (pytest fixtures)
from tests.test_build_golden import seeded_catalog  # noqa: F401  (fixture)


def _post(path, body):
    return Client().post(path, data=body, content_type="application/json")


# --- A1: Steam cache before quota; a cached hit without a profile fetches details ---

APPDETAILS = {"1245620": {"success": True, "data": {
    "id": 1245620, "type": "game", "name": "ELDEN RING",
    "pc_requirements": {"recommended": (
        "<ul><li><strong>Processor:</strong> Intel Core i5-8400</li>"
        "<li><strong>Memory:</strong> 12 GB RAM</li>"
        "<li><strong>Graphics:</strong> NVIDIA GeForce GTX 1060 3GB / AMD Radeon RX 580 4GB</li>"
        "<li><strong>Storage:</strong> 60 GB available space</li></ul>"
    )},
}}}


def _steam_mock(monkeypatch, calls):
    import httpx

    import core.requirements.steam as steam

    def handler(request):
        url = str(request.url)
        if "/api/storesearch" in url:
            calls.append("search")
            return httpx.Response(200, json={"items": [{"type": "app", "name": "ELDEN RING", "id": 1245620}]})
        if "/api/appdetails" in url:
            calls.append("details")
            return httpx.Response(200, json=APPDETAILS)
        raise httpx.HTTPError(f"unexpected url {url}")

    monkeypatch.setattr(steam, "_pace", lambda *a, **k: True)
    monkeypatch.setattr(steam, "_get_client", lambda: httpx.Client(transport=httpx.MockTransport(handler)))
    return steam


def test_steam_cached_hit_without_profile_fetches_details(seeded, monkeypatch):
    from core.models import GameProfile, GameSearchCache

    calls = []
    steam = _steam_mock(monkeypatch, calls)
    # an earlier lookup cached the search hit but its appdetails missed the deadline
    GameSearchCache.objects.create(query="elden ring", steam_appid=1245620)
    hit = steam.resolve_unknown_game("Elden Ring")
    assert hit == {"gameId": "steam-1245620", "tier": "tier-online", "source": "steam"}
    assert calls == ["details"]  # no second search, only the missing details
    assert GameProfile.objects.filter(pk="steam-1245620").exists()


def test_steam_cache_hits_do_not_spend_live_quota(seeded, monkeypatch):
    from core.models import GameProfile, GameSearchCache

    calls = []
    steam = _steam_mock(monkeypatch, calls)
    GameSearchCache.objects.create(query="elden ring", steam_appid=1245620)
    GameProfile.objects.create(id="steam-1245620", steam_appid=1245620, name="ELDEN RING",
                               tier="tier-online", status="ok")
    for _ in range(steam.LIVE_PER_MINUTE + 5):
        assert steam.resolve_unknown_game("Elden Ring")["gameId"] == "steam-1245620"
    assert calls == []
    assert counters.peek("rl:steam:global") == 0  # cache hits counted nothing
    # a real lookup still counts (and the cap still holds)
    for _ in range(steam.LIVE_PER_MINUTE):
        counters.hit("rl:steam:global", 60)
    assert steam.resolve_unknown_game("Some Other Game") is None
    assert calls == []


# --- A2: upgrade honours the apps' hard GPU limits; RAM warning ---------------------

def _add_gpu(chip_id, vram, perf, vendor="nvidia", price=12):
    chip = GpuChip.objects.create(
        id=chip_id, family=chip_id, vendor=vendor, name=f"Test {chip_id}", vram_gb=vram,
        board_power_w=100, perf_index=perf, default_length_mm=240, msrp_usd=300,
    )
    p = Product.objects.create(
        id=f"gpu--generic--{chip_id}", category="gpu", brand="generic", name=f"Test {chip_id}",
        is_generic=True, gpu_chip=chip, length_mm=240, msrp_usd=300,
    )
    Offer.objects.create(
        url=f"https://example.com/sample-1/{chip_id}", shop=Shop.objects.get(id="sample-1"), product=p,
        title=p.name, price_toman=price * M, in_stock=True, match_method="manual", match_confidence=1,
    )
    return p


UPGRADE = {
    "cpuId": "i5-12400f", "gpuChipId": "gtx-1650", "ramType": "DDR4", "ramGb": 16,
    "psuW": 650, "caseMaxGpuMm": None, "budgetToman": 60 * M, "resolution": "1080p",
}


def _gpu_ids(data):
    return {p["productId"] for r in data["results"] for p in r["parts"] if p["category"] == "gpu"}


def test_upgrade_gpu_candidates_respect_app_vram_minimum(seeded):
    small = _add_gpu("test-6g", vram=6, perf=140)
    catalog_mod.reset_catalog_cache()
    games = _post("/api/upgrade", {**UPGRADE, "games": ["warzone"]}).json()
    assert small.id in _gpu_ids(games)  # games set no hard VRAM limit
    motion = _post("/api/upgrade", {**UPGRADE, "games": [], "apps": ["motion"]}).json()  # min 6 GB
    assert small.id in _gpu_ids(motion)
    video = _post("/api/upgrade", {**UPGRADE, "ramGb": 32, "games": [], "apps": ["video-edit"]}).json()  # min 8 GB
    assert video["results"] and small.id not in _gpu_ids(video)
    assert all(p["productId"] != small.id for r in video["results"] for p in r["parts"])


def test_upgrade_gpu_vendor_rule_is_the_generator_rule():
    from core.domain.upgrade import gpu_meets_app_limits

    limits = {"vramMin": 8, "requiredVendor": "nvidia"}
    assert gpu_meets_app_limits({"vramGb": 8, "vendor": "nvidia"}, limits)
    assert not gpu_meets_app_limits({"vramGb": 16, "vendor": "amd"}, limits)
    assert not gpu_meets_app_limits({"vramGb": 6, "vendor": "nvidia"}, limits)


def test_upgrade_warns_when_ram_is_below_the_app_need(seeded):
    low = _post("/api/upgrade", {**UPGRADE, "games": [], "apps": ["video-edit"]}).json()  # needs 32 GB
    assert low["results"]
    want = "رم فعلی (۱۶ گیگابایت) برای"
    assert all(any(w.startswith(want) for w in r["warnings"]) for r in low["results"])
    ok = _post("/api/upgrade", {**UPGRADE, "ramGb": 32, "games": [], "apps": ["video-edit"]}).json()
    assert not any(w.startswith("رم فعلی (") for r in ok["results"] for w in r["warnings"])
    games = _post("/api/upgrade", {**UPGRADE, "ramGb": 8, "games": ["warzone"]}).json()
    assert not any(w.startswith("رم فعلی (") for r in games["results"] for w in r["warnings"])


# --- A7: the "both" option drops its parts' PSU warnings by code, not by wording ----

def test_both_option_filters_psu_warnings_by_code(seeded, monkeypatch):
    from core.fa import fa

    _add_gpu("test-big", vram=8, perf=180)
    catalog_mod.reset_catalog_cache()
    body = {**UPGRADE, "cpuId": "i3-12100f", "psuW": 300, "budgetToman": 200 * M, "games": ["warzone"]}
    # re-word the PSU warning so it no longer starts with «پاور»
    monkeypatch.setitem(fa["upgrade"]["warn"], "psuAdded", lambda w: f"PSU-ADDED {w}")
    data = _post("/api/upgrade", body).json()
    both = [r for r in data["results"] if r["kind"] == "both"]
    assert both
    for r in both:
        assert sum(w.startswith("PSU-ADDED") for w in r["warnings"]) <= 1


# --- A3: swap endpoints apply the request's hard limits; machine-readable reasons ---

def test_custom_build_reasons(seeded_catalog, settings):
    settings.BUILD_RATE_LIMIT_PER_MINUTE = 1000
    work = {"budgetToman": 400 * M, "usage": "work", "games": [], "apps": ["video-edit"], "resolution": "1080p",
            "ram32": False, "ramGb": 32, "targetFps": None}
    card = _post("/api/build", work).json()["cards"][0]
    parts = {p["category"]: p["productId"] for p in card["parts"]}
    assert _post("/api/build/custom", {"request": work, "parts": parts}).status_code == 200

    catalog = catalog_mod.get_catalog()
    ram16 = next(p["id"] for p in catalog["byPrice"]["ram"]
                 if p["capacityGb"] == 16 and p["memoryType"] == catalog["byId"][parts["ram"]]["memoryType"])
    res = _post("/api/build/custom", {"request": work, "parts": {**parts, "ram": ram16}})
    assert res.status_code == 400
    assert res.json() == {"error": "invalid", "reason": "below-limits", "part": "ram"}

    res = _post("/api/build/custom", {"request": work, "parts": {**parts, "gpu": "gpu--nope"}})
    assert res.json() == {"error": "invalid", "reason": "unknown", "part": "gpu"}
    res = _post("/api/build/custom", {"request": work, "parts": {**parts, "gpu": parts["cpu"]}})
    assert res.json() == {"error": "invalid", "reason": "unknown", "part": "gpu"}  # wrong category

    res = _post("/api/build/alternatives", {"request": work, "parts": {**parts, "ram": ram16}, "category": "gpu"})
    assert res.json()["reason"] == "below-limits"

    Offer.objects.filter(product_id=parts["ssd"]).update(in_stock=False)
    catalog_mod.reset_catalog_cache()
    res = _post("/api/build/custom", {"request": work, "parts": parts})
    assert res.json() == {"error": "invalid", "reason": "unpriced", "part": "ssd"}

    # schema errors keep the plain contract
    assert _post("/api/build/custom", {"request": work}).json() == {"error": "invalid"}


def test_custom_build_incompatible_reason(seeded_catalog, settings):
    settings.BUILD_RATE_LIMIT_PER_MINUTE = 1000
    gaming = {"budgetToman": 250 * M, "games": ["warzone"], "resolution": "1080p", "ram32": False, "targetFps": None}
    card = _post("/api/build", gaming).json()["cards"][0]
    parts = {p["category"]: p["productId"] for p in card["parts"]}
    catalog = catalog_mod.get_catalog()
    board_mem = catalog["byId"][parts["motherboard"]]["memoryType"]
    wrong_ram = next(p["id"] for p in catalog["byPrice"]["ram"] if p["memoryType"] != board_mem)
    res = _post("/api/build/custom", {"request": gaming, "parts": {**parts, "ram": wrong_ram}})
    assert res.json() == {"error": "invalid", "reason": "incompatible", "part": "motherboard"}
    no_gpu = {k: v for k, v in parts.items() if k != "gpu"}
    res = _post("/api/build/custom", {"request": gaming, "parts": no_gpu})
    assert res.json() == {"error": "invalid", "reason": "missing", "part": "gpu"}


# --- A4: coverage in /api/health and price_age; torob_prices --max-failed -------------

def test_health_reports_coverage(seeded):
    data = Client().get("/api/health").json()
    assert data["totalProducts"] == 7 and data["pricedProducts"] == 0
    assert data["coverage"] == 0 and data["coverageLow"] is True
    assert data["oldestValidPriceAt"] is None and data["oldestValidPriceAgeHours"] is None

    real = Shop.objects.get(id="shop-1")
    seen = timezone.now() - timedelta(hours=30)
    for p in seeded["products"][:6]:
        Offer.objects.create(url=f"https://a.example/{p.id}", shop=real, product=p, title=p.name,
                             price_toman=9 * M, in_stock=True, match_method="manual", match_confidence=1,
                             first_seen_at=seen, last_seen_at=seen + timedelta(hours=p.pk.count("-")))
    data = Client().get("/api/health").json()
    assert data["pricedProducts"] == 6 and data["totalProducts"] == 7
    assert data["coverage"] == round(6 / 7, 3) and data["coverageLow"] is False
    assert 25 < data["oldestValidPriceAgeHours"] <= 30.1
    assert data["stale"] is False


def test_price_age_low_coverage(seeded):
    real = Shop.objects.get(id="shop-1")
    Offer.objects.create(url="https://a.example/fresh", shop=real, product=seeded["gpu"], title="x",
                         price_toman=12 * M, in_stock=True, match_method="manual", match_confidence=1)
    out = io.StringIO()
    with pytest.raises(SystemExit) as e:
        call_command("price_age", "--max-hours", "48", stdout=out)
    assert e.value.code == 1
    assert "LOW PRICE COVERAGE: coverage 1/7" in out.getvalue()
    out = io.StringIO()
    call_command("price_age", "--max-hours", "48", "--min-coverage", "0.1", stdout=out)
    assert out.getvalue().startswith("prices ok") and "coverage 1/7" in out.getvalue()


def test_torob_prices_exits_4_on_too_many_failed_searches(db, monkeypatch):
    from core.management.commands import torob_prices

    for i in range(3):
        chip = GpuChip.objects.create(id=f"chip-{i}", family="x", vendor="nvidia", name=f"Chip {i}", vram_gb=8,
                                      board_power_w=100, perf_index=100, default_length_mm=240, msrp_usd=300)
        Product.objects.create(id=f"gpu--generic--chip-{i}", category="gpu", brand="generic", name=f"Chip {i}",
                               is_generic=True, gpu_chip=chip, msrp_usd=300)

    class Failing:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def get(self, url, params=None):
            raise torob_prices.httpx.HTTPError("490")

    monkeypatch.setattr(torob_prices, "_make_client", lambda: Failing())
    monkeypatch.setattr(torob_prices.time, "sleep", lambda s: None)
    out = io.StringIO()
    call_command("torob_prices", "--delay-ms", "0", "--max-failed", "3", stdout=out)  # 3 failed: not over
    with pytest.raises(CommandError) as e:
        call_command("torob_prices", "--delay-ms", "0", "--max-failed", "2", stdout=out)
    assert e.value.returncode == torob_prices.FAILED_EXIT_CODE == 4
    assert "TOO MANY FAILED SEARCHES: 3 > --max-failed 2" in str(e.value)
    assert "searchFailed=3" in out.getvalue()  # the summary was still written


# --- A5: one snapshot per local day; the history opens with the price in effect ------

def test_torob_prices_writes_one_snapshot_per_local_day(db, monkeypatch):
    from core.management.commands import torob_prices
    from test_torob_prices import RTX_4060_RESULTS, FakeClient, _chip, _gpu_product

    gpu = _gpu_product(_chip(db, "rtx-4060"))
    monkeypatch.setattr(torob_prices, "_make_client", lambda: FakeClient({"RTX 4060": RTX_4060_RESULTS}))
    run = lambda: call_command("torob_prices", "--delay-ms", "0", "--categories", "gpu", stdout=io.StringIO())  # noqa: E731
    run()
    run()  # same price, same day -> no second snapshot
    assert PriceSnapshot.objects.filter(product=gpu).count() == 1
    # the day's snapshot is from yesterday (local time): an unchanged price gets today's
    PriceSnapshot.objects.filter(product=gpu).update(taken_at=timezone.now() - timedelta(days=1, hours=1))
    run()
    assert PriceSnapshot.objects.filter(product=gpu).count() == 2
    assert torob_prices.local_day_start(datetime(2026, 11, 27, 21, 0, tzinfo=dt_timezone.utc)).isoformat() \
        == "2026-11-28T00:00:00+03:30"


def test_history_starts_with_the_price_in_effect(seeded):
    gpu = seeded["gpu"]
    PriceSnapshot.objects.all().delete()
    now = datetime(2026, 11, 28, 9, 0, tzinfo=dt_timezone.utc)
    PriceSnapshot.objects.create(product=gpu, price_toman=11 * M, in_stock=True, taken_at=now - timedelta(days=45))
    PriceSnapshot.objects.create(product=gpu, price_toman=12 * M, in_stock=True, taken_at=now - timedelta(days=40))
    # a stable price: nothing inside the window yet -> one point at the window start
    assert catalog_mod.price_history(gpu.id, now=now) == [{"date": "2026-10-29", "minPrice": 12 * M}]
    # daily minimum per local (Tehran) day: 21:00 UTC is already the next day there
    PriceSnapshot.objects.create(product=gpu, price_toman=10 * M, in_stock=True,
                                 taken_at=datetime(2026, 11, 20, 21, 0, tzinfo=dt_timezone.utc))
    PriceSnapshot.objects.create(product=gpu, price_toman=9 * M, in_stock=True,
                                 taken_at=datetime(2026, 11, 21, 8, 0, tzinfo=dt_timezone.utc))
    PriceSnapshot.objects.create(product=gpu, price_toman=1 * M, in_stock=False,
                                 taken_at=datetime(2026, 11, 22, 8, 0, tzinfo=dt_timezone.utc))
    assert catalog_mod.price_history(gpu.id, now=now) == [
        {"date": "2026-10-29", "minPrice": 12 * M},
        {"date": "2026-11-21", "minPrice": 9 * M},
    ]
    # out of stock at the window start -> no opening point
    PriceSnapshot.objects.create(product=gpu, price_toman=12 * M, in_stock=False, taken_at=now - timedelta(days=31))
    assert catalog_mod.price_history(gpu.id, now=now)[0]["date"] == "2026-11-21"


def test_snapshot_backfill_migration(seeded):
    import importlib

    from django.apps import apps as django_apps

    mig = importlib.import_module("core.migrations.0010_snapshot_product_backfill")
    offer = Offer.objects.filter(product=seeded["gpu"]).first()
    snap = PriceSnapshot.objects.create(offer=offer, price_toman=5 * M, in_stock=True)
    PriceSnapshot.objects.filter(pk=snap.pk).update(product=None)
    mig.backfill(django_apps, None)
    assert PriceSnapshot.objects.get(pk=snap.pk).product_id == seeded["gpu"].id


# --- A6: duplicate workload ids ---------------------------------------------------

def test_duplicate_ids_are_deduplicated(seeded):
    one = _post("/api/build", BUILD_BODY).json()
    dup = _post("/api/build", {**BUILD_BODY, "games": ["warzone", "warzone", "warzone"]}).json()
    one.pop("explainToken"), dup.pop("explainToken")
    assert dup == one
    assert dup["input"]["games"] == ["warzone"]


# --- A8: JSON for unknown paths and oversized bodies --------------------------------

def test_unknown_path_is_json_404(db):
    res = Client().get("/api/nope")
    assert res.status_code == 404 and res.json() == {"error": "not_found"}
    res = Client().get("/not-api")
    assert res.status_code == 404 and res["Content-Type"].startswith("application/json")


def test_oversized_body_is_413(seeded):
    res = _post("/api/build", {**BUILD_BODY, "pad": "x" * 70_000})
    assert res.status_code == 413 and res.json() == {"error": "too_large"}
    assert _post("/api/build", {**BUILD_BODY, "pad": "x" * 1000}).status_code == 200


def test_gzip_when_accepted(seeded):
    res = Client().post("/api/build", data=BUILD_BODY, content_type="application/json",
                        headers={"accept-encoding": "gzip"})
    assert res["Content-Encoding"] == "gzip"
    plain = _post("/api/build", BUILD_BODY)
    assert not plain.has_header("Content-Encoding")


# --- B2: shared counters --------------------------------------------------------------

def test_counter_is_one_atomic_statement_with_a_window(db, django_assert_num_queries):
    t0 = datetime(2026, 1, 1, 12, 0, tzinfo=dt_timezone.utc)
    with django_assert_num_queries(1):
        assert counters.hit("rl:t:a", 60, now=t0) == 1
    assert [counters.hit("rl:t:a", 60, now=t0 + timedelta(seconds=s)) for s in (1, 30, 59)] == [2, 3, 4]
    assert counters.peek("rl:t:a", now=t0 + timedelta(seconds=59)) == 4
    # window over: peek says 0 and the next hit restarts at 1 with a new window
    assert counters.peek("rl:t:a", now=t0 + timedelta(seconds=60)) == 0
    assert counters.hit("rl:t:a", 60, now=t0 + timedelta(seconds=61)) == 1
    assert counters.hit("rl:t:a", 60, now=t0 + timedelta(seconds=120)) == 2  # new window runs to 121 s
    assert counters.hit("rl:t:b", 60, now=t0) == 1  # keys are independent


def test_counter_purge_keeps_version_rows(db):
    t0 = datetime(2026, 1, 1, 12, 0, tzinfo=dt_timezone.utc)
    counters.hit("rl:t:old", 60, now=t0)
    counters.hit("rl:t:new", 60, now=t0 + timedelta(minutes=10))
    counters.incr_forever("catalog:version")
    assert counters.purge_expired(now=t0 + timedelta(minutes=10)) == 1
    assert set(SharedCounter.objects.values_list("key", flat=True)) == {"rl:t:new", "catalog:version"}


def test_rate_limit_uses_one_statement_per_request(seeded, settings, django_assert_max_num_queries):
    settings.RATE_LIMIT_PER_MINUTE = 2
    from django.test import RequestFactory

    from core.ratelimit import is_rate_limited

    req = RequestFactory().post("/api/intent", REMOTE_ADDR="198.51.100.7")
    with django_assert_max_num_queries(1):
        assert is_rate_limited(req, "intent") is False
    assert is_rate_limited(req, "intent") is False
    assert is_rate_limited(req, "intent") is True
    assert SharedCounter.objects.get(key="rl:intent:198.51.100.7").n == 3


# --- B3: catalog TTL and version ------------------------------------------------------

def test_catalog_ttl_runs_until_the_next_offer_expiry(monkeypatch):
    now = datetime(2026, 1, 1, tzinfo=dt_timezone.utc)
    monkeypatch.delenv("CATALOG_TTL_MAX_S", raising=False)
    assert catalog_mod.ttl_for(None, now) == 600
    assert catalog_mod.ttl_for(now + timedelta(seconds=120), now) == 121
    assert catalog_mod.ttl_for(now + timedelta(hours=5), now) == 600
    assert catalog_mod.ttl_for(now - timedelta(seconds=30), now) == catalog_mod.CACHE_TTL_MIN_S
    monkeypatch.setenv("CATALOG_TTL_MAX_S", "900")
    assert catalog_mod.ttl_for(None, now) == 900


def test_catalog_ttl_follows_offer_expiry(seeded, monkeypatch):
    monkeypatch.setenv("OFFER_MAX_AGE_HOURS", "72")
    seen = timezone.now() - timedelta(hours=72) + timedelta(seconds=90)
    Offer.objects.filter(product=seeded["gpu"], in_stock=True).update(last_seen_at=seen)
    catalog_mod.reset_catalog_cache()
    catalog_mod.get_catalog()
    assert 60 < catalog_mod._cache["ttl"] <= 92


def test_version_bump_lives_in_the_counter_table_and_invalidates(seeded):
    first = catalog_mod.get_catalog()
    before = counters.peek(catalog_mod.VERSION_KEY)
    catalog_mod.bump_catalog_version()
    assert counters.peek(catalog_mod.VERSION_KEY) == before + 1
    cache.clear()  # culling / clearing the cache table cannot lose the version
    assert counters.peek(catalog_mod.VERSION_KEY) == before + 1
    second = catalog_mod.get_catalog()
    assert second is not first and second["gen"] > first["gen"]
    # another worker's bump is seen after the check interval
    SharedCounter.objects.filter(key=catalog_mod.VERSION_KEY).update(n=before + 50)
    catalog_mod._cache["checked"] = time.monotonic() - catalog_mod.VERSION_CHECK_S - 1  # monotonic() starts at boot
    assert catalog_mod.get_catalog() is not second


@pytest.mark.parametrize("command", ["crawl", "match"])
def test_offer_commands_bump_the_version(db, command, monkeypatch):
    import core.management.commands.crawl as crawl_cmd

    shop = {"id": "s", "name": "S", "city": "T", "baseUrl": "https://s.example", "enabled": True,
            "delayMs": 0, "maxProducts": 1}
    monkeypatch.setattr(crawl_cmd, "read_data", lambda name: [shop])
    monkeypatch.setattr(crawl_cmd, "load_robots", lambda *a, **k: {"crawl_delay_ms": 0})
    monkeypatch.setattr(crawl_cmd, "discover_product_urls", lambda *a, **k: [])  # no network
    Shop.objects.create(id="s", name="S", city="T", base_url="https://s.example", is_sample=False)
    Offer.objects.create(url="https://s.example/x", shop_id="s", title="Mouse pad XL", price_toman=M, in_stock=True)
    before = counters.peek(catalog_mod.VERSION_KEY)
    call_command(command, stdout=io.StringIO())
    assert counters.peek(catalog_mod.VERSION_KEY) == before + 1


# --- B4: build result cache -----------------------------------------------------------

def test_build_cache_returns_equal_payload_with_a_fresh_token(seeded, monkeypatch):
    import core.domain.recommend as rec

    calls = []
    real = rec._run_build
    monkeypatch.setattr(rec, "_run_build", lambda *a: calls.append(1) or real(*a))
    rec._build_cache.clear()
    first = _post("/api/build", BUILD_BODY).json()
    import time as _time

    _time.sleep(1.1)  # tokens carry whole seconds
    second = _post("/api/build", BUILD_BODY).json()
    assert len(calls) == 1  # served from the cache
    assert first["explainToken"] != second["explainToken"]  # signed per response
    t1, t2 = first.pop("explainToken"), second.pop("explainToken")
    assert first == second and t1 and t2
    # a catalog change (version bump -> new generation) recomputes
    catalog_mod.bump_catalog_version()
    _post("/api/build", BUILD_BODY)
    assert len(calls) == 2
    # another input recomputes too
    _post("/api/build", {**BUILD_BODY, "budgetToman": 210 * M})
    assert len(calls) == 3


def test_build_cache_can_be_switched_off(seeded, monkeypatch):
    import core.domain.recommend as rec

    monkeypatch.setenv("BUILD_CACHE_SIZE", "0")
    calls = []
    real = rec._run_build
    monkeypatch.setattr(rec, "_run_build", lambda *a: calls.append(1) or real(*a))
    _post("/api/build", BUILD_BODY)
    _post("/api/build", BUILD_BODY)
    assert len(calls) == 2


def test_build_cache_result_is_not_shared_at_top_level(seeded):
    recommend_mod._build_cache.clear()
    from core.schemas import BuildRequest

    body = BuildRequest.model_validate(BUILD_BODY).model_dump()
    a = recommend_mod.run_build(body)
    a["explainToken"] = "x"
    b = recommend_mod.run_build(body)
    assert "explainToken" not in b


# --- B6: intent cache + LLM circuit breaker ----------------------------------------------

def test_intent_llm_answer_is_cached(seeded, monkeypatch):
    from core.llm import intent

    answers = []

    def fake(text):
        answers.append(text)
        return {"budgetToman": 200 * M, "games": ["warzone"], "unknownGames": [], "apps": [], "resolution": None,
                "targetFps": None, "ram32": False, "mode": "build", "daily": False}

    monkeypatch.setattr(intent, "llm_parse_intent", fake)
    monkeypatch.setattr("core.views.llm_enabled", True)
    c = Client()
    for text in ("سیستم برای وارزون ۲۰۰ میلیون", "  سیستم برای   وارزون ۲۰۰ میلیون "):
        res = c.post("/api/intent", data={"text": text}, content_type="application/json").json()
        assert res["ok"] is True and res["method"] == "llm" and res["parsed"]["games"] == ["warzone"]
    assert len(answers) == 1  # the second (same text, other spacing) came from the cache
    # a failed LLM call is not cached
    monkeypatch.setattr(intent, "llm_parse_intent", lambda text: answers.append(text) or None)
    assert intent.llm_parse_intent_cached("x1") is None and intent.llm_parse_intent_cached("x1") is None
    assert answers[-2:] == ["x1", "x1"]


def test_llm_circuit_breaker(monkeypatch):
    from core.llm import client

    calls = []

    class Boom:
        pass

    def post(*a, **k):
        calls.append(1)
        raise client.LlmHttpError(503)

    monkeypatch.setattr(client, "get_client", lambda: Boom())
    monkeypatch.setattr(client, "_post", post)
    monkeypatch.setenv("LLM_BREAKER_FAILURES", "3")
    monkeypatch.setenv("LLM_BREAKER_OPEN_S", "60")
    client.breaker.reset()
    try:
        for _ in range(3):
            assert client.chat_json("s", "u", timeout_ms=2000) is None
        assert len(calls) == 3
        for _ in range(5):  # open: no call at all
            assert client.chat_json("s", "u", timeout_ms=2000) is None
        assert len(calls) == 3
        # after the pause one trial call goes through; success closes the breaker
        client.breaker.open_until = 0.0
        monkeypatch.setattr(client, "_post", lambda *a, **k: calls.append(1) or ('{"ok": 1}', None))
        assert client.chat_json("s", "u", timeout_ms=2000) == {"ok": 1}
        assert client.breaker.failures == 0
    finally:
        client.breaker.reset()


# --- B7: generator memoisation keeps the output ---------------------------------------

def test_platform_memo_is_per_catalog(seeded):
    from core.domain import generator

    catalog = catalog_mod.get_catalog()
    body = {**BUILD_BODY, "apps": [], "ramGb": None, "usage": None}
    games = recommend_mod.resolve_games(body["games"])
    a = generator.generate_builds(catalog["products"], body, games, [], 0.15, by_price_cat=catalog["byPrice"])
    b = generator.generate_builds(catalog["products"], body, games, [], 0.15, by_price_cat=catalog["byPrice"])
    c = generator.generate_builds(catalog["products"], body, games, [], 0.15)  # no memo path
    assert a == b == c
    assert generator._platform_memo[0] is catalog["byPrice"]


# --- B9: /api/meta and /api/about without per-hit COUNTs ------------------------------

def test_meta_and_about_use_the_catalog(seeded, django_assert_max_num_queries):
    c = Client()
    assert c.get("/api/meta").json()["stats"] == {"shops": 1, "offers": 7, "products": 7}
    first = c.get("/api/about").json()
    with django_assert_max_num_queries(1):  # the version check at most
        assert c.get("/api/meta").status_code == 200
        assert c.get("/api/about").json() == first
