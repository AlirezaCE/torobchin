"""Security / robustness / ops additions (2026-11-28): trusted-proxy client IP,
build+upgrade rate limits, signed admin cookie + failure throttle, strict
upgrade ids, empty catalog, offer expiry for every shop, /api/health,
parts search `q`, `offerTitle`, shared catalog version, data-file cache,
LLM intent clamping, prune_snapshots / price_age."""
import io
import time
from datetime import timedelta

import pytest
from django.core.cache import cache
from django.core.management import call_command
from django.test import Client, RequestFactory, override_settings
from django.utils import timezone

from core.domain import catalog as catalog_mod
from core import counters
from core.models import Offer, PriceSnapshot, Product, SharedCounter, Shop
from core.ratelimit import client_ip
from test_api_smoke import BUILD_BODY, M, _fresh_cache, seeded  # noqa: F401  (pytest fixtures)

UPGRADE_BODY = {
    "cpuId": "i5-12400f", "gpuChipId": "rtx-4060", "ramType": "DDR4", "ramGb": 16,
    "psuW": None, "caseMaxGpuMm": None, "budgetToman": 30 * M, "games": ["warzone"], "resolution": "1080p",
}


def _post(c, url, body):
    return c.post(url, data=body, content_type="application/json")


# --- C4: client IP behind trusted proxies ----------------------------------

def _req(remote, xff=None):
    extra = {"REMOTE_ADDR": remote}
    if xff is not None:
        extra["HTTP_X_FORWARDED_FOR"] = xff
    return RequestFactory().get("/api/meta", **extra)


@override_settings(TRUSTED_PROXY_CIDRS=["127.0.0.1/32", "::1/128", "10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16"])
def test_client_ip_trusted_proxy_chain():
    # untrusted peer: its own address, XFF ignored (a browser can send anything)
    assert client_ip(_req("203.0.113.7", "1.1.1.1")) == "203.0.113.7"
    # trusted peer, no XFF -> the peer
    assert client_ip(_req("127.0.0.1")) == "127.0.0.1"
    # trusted peer (Next.js) forwarding the browser address
    assert client_ip(_req("172.18.0.3", "198.51.100.20")) == "198.51.100.20"
    # spoofed left-most entry is never believed: right-most untrusted wins
    assert client_ip(_req("127.0.0.1", "6.6.6.6, 198.51.100.20")) == "198.51.100.20"
    # trusted hops on the right are skipped
    assert client_ip(_req("10.0.0.2", "198.51.100.20, 192.168.1.5, 10.0.0.9")) == "198.51.100.20"
    # only trusted entries -> the peer
    assert client_ip(_req("127.0.0.1", "10.1.1.1, 192.168.0.4")) == "127.0.0.1"
    # IPv6 + ports + IPv4-mapped peers
    assert client_ip(_req("::1", "2001:db8::5")) == "2001:db8::5"
    assert client_ip(_req("::ffff:127.0.0.1", "198.51.100.20:5555")) == "198.51.100.20"
    # garbage appended by a trusted hop stops the walk
    assert client_ip(_req("127.0.0.1", "198.51.100.20, not-an-ip")) == "127.0.0.1"


@override_settings(TRUSTED_PROXY_CIDRS=[])
def test_client_ip_no_trusted_proxies():
    assert client_ip(_req("127.0.0.1", "198.51.100.20")) == "127.0.0.1"


# --- task 1: build / upgrade rate limits ------------------------------------

def test_build_and_upgrade_rate_limit(seeded, settings):
    settings.BUILD_RATE_LIMIT_PER_MINUTE = 2
    c = Client()
    codes = [_post(c, "/api/build", BUILD_BODY).status_code for _ in range(3)]
    assert codes == [200, 200, 429]
    res = _post(c, "/api/build", BUILD_BODY)
    assert res.json() == {"error": "rate_limited"}
    # upgrade counts separately
    codes = [_post(c, "/api/upgrade", UPGRADE_BODY).status_code for _ in range(3)]
    assert codes == [200, 200, 429]
    # another client (forwarded by the trusted Next.js server) is not affected
    res = c.post("/api/build", data=BUILD_BODY, content_type="application/json",
                 HTTP_X_FORWARDED_FOR="198.51.100.20")
    assert res.status_code == 200


# --- C3: signed admin cookie + failure throttle -----------------------------

def test_admin_signed_cookie_valid_expired_tampered(seeded, monkeypatch):
    from core.views import admin_cookie_value

    monkeypatch.setenv("ADMIN_TOKEN", "test-token")
    c = Client()
    good = admin_cookie_value("test-token", int(time.time()) + 600)
    c.cookies["fy_admin"] = good
    assert c.get("/api/admin/unmatched").status_code == 200

    expired = admin_cookie_value("test-token", int(time.time()) - 1)
    c.cookies["fy_admin"] = expired
    assert c.get("/api/admin/unmatched").status_code == 404

    exp, mac = good.split(".")
    c.cookies["fy_admin"] = f"{int(exp) + 999999}.{mac}"  # extended expiry, old signature
    assert c.get("/api/admin/unmatched").status_code == 404
    c.cookies["fy_admin"] = f"{exp}.{mac[:-1]}{'0' if mac[-1] != '0' else '1'}"  # flipped digit
    assert c.get("/api/admin/unmatched").status_code == 404
    c.cookies["fy_admin"] = admin_cookie_value("other-token", int(time.time()) + 600)  # wrong key
    assert c.get("/api/admin/unmatched").status_code == 404


def test_admin_cookie_hmac_format_matches_contract():
    import hashlib
    import hmac

    from core.views import admin_cookie_value

    exp = 1893456000
    want = hmac.new(b"tok", f"fy-admin:{exp}".encode(), hashlib.sha256).hexdigest()
    assert admin_cookie_value("tok", exp) == f"{exp}.{want}"


def test_admin_failed_attempts_are_throttled(seeded, monkeypatch, settings):
    monkeypatch.setenv("ADMIN_TOKEN", "test-token")
    settings.ADMIN_FAIL_LIMIT_PER_MINUTE = 3
    c = Client()
    codes = [c.get("/api/admin/unmatched", headers={"x-admin-token": "wrong"}).status_code for _ in range(4)]
    assert codes == [404, 404, 404, 429]
    # while throttled, even the right token waits for the window to pass
    res = c.get("/api/admin/unmatched", headers={"x-admin-token": "test-token"})
    assert res.status_code == 429
    assert res.json() == {"error": "rate_limited"}
    # requests WITHOUT credentials are not counted (other client)
    c2 = Client(REMOTE_ADDR="203.0.113.9")
    for _ in range(5):
        assert c2.get("/api/admin/unmatched").status_code == 404
    assert c2.get("/api/admin/unmatched", headers={"x-admin-token": "test-token"}).status_code == 200


def test_admin_match_unknown_offer_is_404(seeded, monkeypatch):
    monkeypatch.setenv("ADMIN_TOKEN", "test-token")
    c = Client()
    for body in (
        {"offerId": "missing", "productId": None, "ignore": True},
        {"offerId": "missing", "productId": "gpu--generic--rtx-4060--reference"},
    ):
        res = c.post("/api/admin/match", data=body, content_type="application/json",
                     headers={"x-admin-token": "test-token"})
        assert res.status_code == 404
        assert res.json() == {"error": "not_found"}


# --- task 7: unknown upgrade ids --------------------------------------------

def test_upgrade_unknown_ids_are_400(seeded):
    c = Client()
    for patch in ({"cpuId": "i9-99999k"}, {"gpuChipId": "rtx-9999"}):
        res = _post(c, "/api/upgrade", {**UPGRADE_BODY, **patch})
        assert res.status_code == 400
        assert res.json() == {"error": "invalid"}
    # legacy (non-catalog) parts are still valid CURRENT parts
    res = _post(c, "/api/upgrade", {**UPGRADE_BODY, "cpuId": "i5-9400f", "gpuChipId": "gtx-1650"})
    assert res.status_code == 200


# --- empty catalog -------------------------------------------------------------

def test_empty_catalog_build_upgrade_daily_are_not_500(db):
    c = Client()
    res = _post(c, "/api/build", BUILD_BODY)
    assert res.status_code == 200
    data = res.json()
    assert data["cards"] == [] and data["noResult"] == {"cheapestTotal": None}
    daily = {"budgetToman": 200 * M, "games": [], "apps": [], "resolution": "1080p", "ram32": False,
             "targetFps": None, "usage": "daily"}
    res = _post(c, "/api/build", daily)
    assert res.status_code == 200 and res.json()["cards"] == []
    res = _post(c, "/api/upgrade", UPGRADE_BODY)
    assert res.status_code == 200 and res.json()["results"] == []
    res = c.get("/api/meta")
    assert res.status_code == 200 and res.json()["stats"] == {"shops": 0, "offers": 0, "products": 0}


# --- task 6: expiry for every shop -------------------------------------------

def test_stale_sample_offer_never_wins_but_estimated_stays(seeded):
    gpu = seeded["gpu"]
    old = timezone.now() - timedelta(hours=100)
    sample = Shop.objects.get(id="sample-1")
    # a much cheaper but expired SAMPLE offer
    Offer.objects.create(
        url="https://example.com/sample-1/gpu-stale", shop=sample, product=gpu, title=gpu.name,
        price_toman=3 * M, in_stock=True, match_method="manual", match_confidence=1,
        first_seen_at=old, last_seen_at=old,
    )
    # an old ESTIMATED price (synthesized on purpose, never refreshed) stays valid
    est = Shop.objects.create(id="estimated", name="قیمت تخمینی", city="—", base_url="https://example.com", is_sample=True)
    ssd = Product.objects.get(id="ssd--generic--nvme-1000")
    Offer.objects.create(
        url="https://example.com/estimated/ssd", shop=est, product=ssd, title=ssd.name,
        price_toman=4 * M, in_stock=True, match_method="manual", match_confidence=1,
        first_seen_at=old, last_seen_at=old,
    )
    products = {p["id"]: p for p in catalog_mod.get_catalog()["products"]}
    assert products[gpu.id]["best"]["priceToman"] == 10 * M
    assert products[ssd.id]["best"]["priceToman"] == 4 * M
    assert products[ssd.id]["best"]["shopId"] == "estimated"

    detail = Client().get(f"/api/parts/{gpu.id}").json()
    assert 3 * M not in [o["priceToman"] for o in detail["offers"]]
    assert detail["product"]["best"]["priceToman"] == 10 * M
    items = Client().get("/api/parts", {"category": "gpu"}).json()["items"]
    assert items[0]["priceToman"] == 10 * M


# --- C5: health ---------------------------------------------------------------

def test_health(seeded, monkeypatch):
    c = Client()
    # only sample offers + one 100h-old real offer -> stale
    data = c.get("/api/health").json()
    assert data["ok"] is True and data["db"] is True
    assert data["stale"] is True and data["priceAgeHours"] >= 99
    assert data["newestPriceAt"].endswith("Z")

    real = Shop.objects.get(id="shop-1")
    Offer.objects.create(
        url="https://a.example/gpu-new", shop=real, product=seeded["gpu"], title="RTX 4060 new",
        price_toman=12 * M, in_stock=True, match_method="manual", match_confidence=1,
    )
    data = c.get("/api/health").json()
    assert data["stale"] is False and data["priceAgeHours"] < 1

    Offer.objects.filter(shop__is_sample=False).delete()
    data = c.get("/api/health").json()
    assert data == {
        "ok": True, "db": True, "newestPriceAt": None, "priceAgeHours": None, "stale": True,
        "pricedProducts": 0, "totalProducts": 7, "coverage": 0.0, "coverageLow": True,
        "oldestValidPriceAt": None, "oldestValidPriceAgeHours": None, "lastPriceRun": None,
    }

    def boom():
        raise RuntimeError("db down")

    monkeypatch.setattr("core.views.newest_real_price", boom)
    res = c.get("/api/health")
    assert res.status_code == 503
    assert res.json() == {"ok": False, "db": False}


def test_health_is_not_rate_limited(seeded, settings):
    settings.RATE_LIMIT_PER_MINUTE = 1
    settings.BUILD_RATE_LIMIT_PER_MINUTE = 1
    c = Client()
    assert all(c.get("/api/health").status_code == 200 for _ in range(5))


# --- C2: parts search ------------------------------------------------------------

def test_parts_q_search(seeded):
    Product.objects.filter(id="motherboard--generic--b760m-ddr4").update(name="مادربرد B760M (DDR4) گيگابايت ۱۶")
    c = Client()

    def ids(params):
        res = c.get("/api/parts", params)
        assert res.status_code == 200
        return [i["id"] for i in res.json()["items"]]

    gpu_id = "gpu--generic--rtx-4060--reference"
    assert ids({"category": "gpu", "q": "4060"}) == [gpu_id]
    assert ids({"category": "gpu", "q": "  rtx 4060 "}) == [gpu_id]  # trimmed, case-insensitive
    assert ids({"category": "gpu", "q": "۴۰۶۰"}) == [gpu_id]  # Persian digits
    assert ids({"category": "gpu", "q": "٤٠٦٠"}) == [gpu_id]  # Arabic digits
    assert ids({"category": "gpu", "q": "4070"}) == []
    assert ids({"category": "gpu", "q": ""}) == [gpu_id]  # empty = no filter
    # ي/ك in the stored name and ی/ک in the query (and the other way round)
    mobo = "motherboard--generic--b760m-ddr4"
    assert ids({"category": "motherboard", "q": "گیگابایت"}) == [mobo]
    assert ids({"category": "motherboard", "q": "16"}) == [mobo]
    assert ids({"category": "motherboard", "q": "b760m"}) == [mobo]
    # %/_ are literal characters, not LIKE wildcards
    assert ids({"category": "gpu", "q": "%"}) == []
    # combined with other filters and the 80-char cap
    assert ids({"category": "gpu", "q": "4060", "min": str(50 * M)}) == []
    assert ids({"category": "gpu", "q": "4060" + "x" * 200}) == []


# --- C1: offerTitle ------------------------------------------------------------

def test_offer_title_on_part_rows(seeded):
    c = Client()
    card = _post(c, "/api/build", BUILD_BODY).json()["cards"][0]
    # sample prices are no real listing -> null, but the key is always there
    assert all("offerTitle" in p and p["offerTitle"] is None for p in card["parts"])

    real = Shop.objects.get(id="shop-1")
    Offer.objects.create(
        url="https://a.example/gpu-real", shop=real, product=seeded["gpu"],
        title="کارت گرافیک RTX 4060 مدل واقعی", price_toman=9 * M, in_stock=True,
        match_method="manual", match_confidence=1,
    )
    catalog_mod.reset_catalog_cache()
    cache.clear()
    card = _post(c, "/api/build", BUILD_BODY).json()["cards"][0]
    gpu_row = next(p for p in card["parts"] if p["category"] == "gpu")
    assert gpu_row["offerTitle"] == "کارت گرافیک RTX 4060 مدل واقعی"
    assert gpu_row["priceToman"] == 9 * M

    res = _post(c, "/api/upgrade", {**UPGRADE_BODY, "gpuChipId": "gtx-1650", "budgetToman": 50 * M})
    rows = [p for r in res.json()["results"] for p in r["parts"]]
    assert rows and all("offerTitle" in p for p in rows)


# --- task 10: shared catalog version -----------------------------------------------

def test_catalog_version_bump_rebuilds_other_workers(seeded):
    first = catalog_mod.get_catalog()
    assert catalog_mod.get_catalog() is first  # cached
    # another worker (torob_prices / seed / admin) bumped the shared version
    SharedCounter.objects.update_or_create(key=catalog_mod.VERSION_KEY, defaults={"n": 12345, "expires": None})
    # pretend the check interval passed (relative to now: monotonic() starts at boot)
    catalog_mod._cache["checked"] = time.monotonic() - catalog_mod.VERSION_CHECK_S - 1
    second = catalog_mod.get_catalog()
    assert second is not first
    assert catalog_mod.get_catalog() is second


def test_catalog_rebuild_does_not_block_other_threads(seeded):
    first = catalog_mod.get_catalog()
    # expired, relative to now: monotonic() counts from boot, so on a freshly booted
    # machine (a CI runner) 0.0 can still be inside the TTL
    catalog_mod._cache["at"] = time.monotonic() - catalog_mod._cache["ttl"] - 1
    assert catalog_mod._cache_lock.acquire(blocking=False)  # "another thread is rebuilding"
    try:
        assert catalog_mod.get_catalog() is first  # served the previous catalog at once
    finally:
        catalog_mod._cache_lock.release()
    assert catalog_mod.get_catalog() is not first


def test_admin_match_bumps_catalog_version(seeded, monkeypatch):
    monkeypatch.setenv("ADMIN_TOKEN", "test-token")
    before = counters.peek(catalog_mod.VERSION_KEY)
    offer = Offer.objects.filter(match_method="manual").first()
    res = Client().post("/api/admin/match", data={"offerId": offer.id, "productId": None, "ignore": True},
                        content_type="application/json", headers={"x-admin-token": "test-token"})
    assert res.status_code == 200
    assert counters.peek(catalog_mod.VERSION_KEY) == before + 1


def test_shared_cache_incr_is_a_database_counter(db):
    cache.add("rl:test:x", 0, timeout=60)
    assert [cache.incr("rl:test:x") for _ in range(3)] == [1, 2, 3]
    with pytest.raises(ValueError):
        cache.incr("rl:test:missing")


# --- task 9: data-file cache ------------------------------------------------------

def test_read_data_is_cached_by_mtime(tmp_path, settings, monkeypatch):
    import os

    from core import datafiles
    from core.datafiles import read_data

    monkeypatch.setattr(datafiles, "_cache", {})  # isolate from the real data files

    (tmp_path / "data").mkdir()
    f = tmp_path / "data" / "games.json"
    f.write_text('[{"id": "a"}]', encoding="utf-8")
    settings.BASE_DIR = tmp_path
    one = read_data("games.json")
    assert read_data("games.json") is one  # parsed once
    f.write_text('[{"id": "a"}, {"id": "b"}]', encoding="utf-8")
    st = f.stat()
    os.utime(f, ns=(st.st_atime_ns, st.st_mtime_ns + 5_000_000_000))
    assert [g["id"] for g in read_data("games.json")] == ["a", "b"]


# --- task 8: LLM intent clamping / explain template cache ---------------------------

def test_llm_intent_rounds_and_clamps(monkeypatch):
    from core.llm import intent

    answer = {"budgetToman": 99_999_999.6, "games": ["warzone"], "unknownGames": [], "apps": [],
              "resolution": None, "targetFps": 1000.4, "ram32": False, "mode": "build"}
    monkeypatch.setattr(intent, "llm_enabled", True)
    monkeypatch.setattr(intent, "chat_json", lambda system, text: dict(answer))
    out = intent.llm_parse_intent("x")
    assert out["budgetToman"] == 150 * M  # below the build minimum -> clamped, whole number
    assert out["targetFps"] == 360
    answer.update(budgetToman=250_400_000.5, targetFps=59.5)
    out = intent.llm_parse_intent("x")
    assert out["budgetToman"] == 250_400_001 and isinstance(out["budgetToman"], int)
    assert out["targetFps"] == 60
    answer.update(targetFps=5, mode="upgrade", budgetToman=1.0)
    out = intent.llm_parse_intent("x")
    assert out["targetFps"] == 30 and out["budgetToman"] == 5 * M


def test_intent_prompt_rebuilt_when_data_changes(monkeypatch):
    from core.llm import intent

    builds = []
    monkeypatch.setattr(intent, "_build_system", lambda: builds.append(1) or f"prompt{len(builds)}")
    monkeypatch.setattr(intent, "_system_cache", {"stamp": None, "text": ""})
    stamp = [("games.json", 1, 1)]
    monkeypatch.setattr(intent, "data_stamp", lambda *names: tuple(stamp))
    assert intent.system_prompt() == "prompt1"
    assert intent.system_prompt() == "prompt1"
    stamp[0] = ("games.json", 2, 1)
    assert intent.system_prompt() == "prompt2"


def test_explain_template_answer_is_cached(seeded, monkeypatch):
    calls = []

    def guard_failed(facts):
        calls.append(1)
        return {"cards": [], "method": "template"}

    monkeypatch.setattr("core.views.llm_explain", guard_failed)
    c = Client()
    token = _post(c, "/api/build", BUILD_BODY).json()["explainToken"]
    for _ in range(3):
        res = _post(c, "/api/explain", {"kind": "build", "token": token})
        assert res.json() == {"cards": [], "method": "template"}
    assert len(calls) == 1


# --- task 13: Steam deadline and size cap -----------------------------------------

def test_steam_size_cap_and_deadline(db, monkeypatch):
    import httpx

    import core.requirements.steam as steam

    big = b'{"items": [' + b'"x",' * 600_000 + b'"x"]}'

    def handler(request):
        return httpx.Response(200, content=big)

    monkeypatch.setattr(steam, "_get_client", lambda: httpx.Client(transport=httpx.MockTransport(handler)))
    monkeypatch.setattr(steam, "_pace", lambda *a, **k: True)
    assert steam._get(steam.STORESEARCH_URL, {}, 2.5, retries=0) == (None, "response too large")

    # the pacing sleep must fit inside the deadline
    monkeypatch.undo()
    cache.set("steam:pace", time.time(), timeout=60)  # a request was just made
    assert steam._pace(deadline=time.monotonic() + 0.5) is False
    assert steam._get(steam.STORESEARCH_URL, {}, 2.5, retries=0, deadline=time.monotonic() + 0.5) == (None, "deadline")


# --- tasks 17/18: prune_snapshots / price_age ------------------------------------------

def test_prune_snapshots(seeded):
    gpu = seeded["gpu"]
    PriceSnapshot.objects.all().delete()
    now = timezone.now()
    day = (now - timedelta(days=40)).replace(hour=10)
    for h, price in ((0, 12), (2, 9), (4, 11)):  # one old day, three rows
        PriceSnapshot.objects.create(product=gpu, price_toman=price * M, in_stock=True, taken_at=day + timedelta(hours=h))
    PriceSnapshot.objects.create(product=gpu, price_toman=1 * M, in_stock=True, taken_at=now - timedelta(days=400))
    recent = [PriceSnapshot.objects.create(product=gpu, price_toman=p * M, in_stock=True, taken_at=now - timedelta(hours=h))
              for h, p in ((1, 10), (2, 11))]
    PriceSnapshot.objects.create(price_toman=5 * M, in_stock=True, taken_at=now)  # orphan

    out = io.StringIO()
    call_command("prune_snapshots", "--dry-run", stdout=out)
    assert "would delete 1 older than 365 days, 2 by daily downsampling" in out.getvalue()
    assert PriceSnapshot.objects.count() == 7

    call_command("prune_snapshots", stdout=io.StringIO())
    left = sorted(PriceSnapshot.objects.values_list("price_toman", flat=True))
    assert left == [9 * M, 10 * M, 11 * M]  # the old day's minimum + the two recent rows
    assert all(PriceSnapshot.objects.filter(id=s.id).exists() for s in recent)


def test_price_age(seeded):
    out = io.StringIO()
    with pytest.raises(SystemExit) as e:
        call_command("price_age", "--max-hours", "48", stdout=out)
    assert e.value.code == 1
    assert out.getvalue().startswith("STALE PRICES")

    Offer.objects.create(
        url="https://a.example/fresh", shop=Shop.objects.get(id="shop-1"), product=seeded["gpu"],
        title="fresh", price_toman=12 * M, in_stock=True, match_method="manual", match_confidence=1,
    )
    out = io.StringIO()
    call_command("price_age", "--max-hours", "48", "--min-coverage", "0", stdout=out)
    assert out.getvalue().startswith("prices ok")


# --- task 8: unknown-title counter ---------------------------------------------------

def test_unknown_title_counter_is_atomic_update(seeded, monkeypatch):
    from core import views as core_views
    from core.models import UnknownGameTitle

    monkeypatch.setenv("STEAM_LIVE_LOOKUP", "0")
    for _ in range(3):
        core_views._resolve_unknowns([{"title": "Some  Game", "tier": "tier-aaa"}])
    assert UnknownGameTitle.objects.get(pk="some game").count == 3


def test_admin_match_requires_json_content_type(seeded, monkeypatch):
    import json as _json
    import time as _time

    from core.views import admin_cookie_value

    monkeypatch.setenv("ADMIN_TOKEN", "test-token")
    c = Client()
    c.cookies["fy_admin"] = admin_cookie_value("test-token", int(_time.time()) + 600)
    offer = Offer.objects.filter(match_method="manual").first()
    body = _json.dumps({"offerId": offer.id, "productId": None, "ignore": True})
    # what a cross-site <form enctype="text/plain"> could send
    assert c.post("/api/admin/match", data=body, content_type="text/plain").status_code == 400
    assert c.post("/api/admin/match", data=body, content_type="application/json").status_code == 200


def test_expired_admin_cookie_is_not_a_failed_attempt(seeded, monkeypatch, settings):
    from core.views import admin_cookie_value

    monkeypatch.setenv("ADMIN_TOKEN", "test-token")
    settings.ADMIN_FAIL_LIMIT_PER_MINUTE = 2
    c = Client()
    c.cookies["fy_admin"] = admin_cookie_value("test-token", int(time.time()) - 10)
    assert [c.get("/api/admin/unmatched").status_code for _ in range(4)] == [404] * 4
    c.cookies["fy_admin"] = admin_cookie_value("test-token", int(time.time()) + 600)
    assert c.get("/api/admin/unmatched").status_code == 200
