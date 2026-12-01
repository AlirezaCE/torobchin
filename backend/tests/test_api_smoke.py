"""Smoke tests for the API views against a minimal ORM-seeded database."""
from datetime import timedelta

import pytest
from django.core.cache import cache
from django.test import Client
from django.utils import timezone

from core.domain.catalog import reset_catalog_cache
from core.models import CpuModel, GpuChip, Offer, PriceSnapshot, Product, Shop

M = 1_000_000

BUILD_BODY = {"budgetToman": 200 * M, "games": ["warzone"], "resolution": "1080p", "ram32": False, "targetFps": None}


@pytest.fixture(autouse=True)
def _fresh_cache(db):
    # the shared cache is a database table (rolled back after every test)
    reset_catalog_cache()
    cache.clear()  # rate-limit counters, the explain cache, the catalog version


@pytest.fixture
def seeded(db):
    real_shop = Shop.objects.create(id="shop-1", name="فروشگاه واقعی", city="تهران", base_url="https://a.example", is_sample=False)
    sample_shop = Shop.objects.create(id="sample-1", name="فروشگاه نمونه ۱", city="تهران", base_url="https://example.com", is_sample=True)
    chip = GpuChip.objects.create(
        id="rtx-4060", family="rtx-4060", vendor="nvidia", name="GeForce RTX 4060",
        vram_gb=8, board_power_w=115, perf_index=100, default_length_mm=240, msrp_usd=300,
    )
    cpu = CpuModel.objects.create(
        id="i5-12400f", brand="intel", name="Core i5-12400F", socket="LGA1700",
        memory_support="DDR4,DDR5", power_w=90, gaming_index=100, box_includes_cooler=True, msrp_usd=150,
    )
    gpu = Product.objects.create(
        id="gpu--generic--rtx-4060--reference", category="gpu", brand="generic",
        name="GeForce RTX 4060", is_generic=True, gpu_chip=chip, length_mm=240,
        length_estimated=True, msrp_usd=300,
    )
    cpu_product = Product.objects.create(
        id="cpu--i5-12400f--box", category="cpu", brand="intel",
        name="Core i5-12400F (باکس)", cpu_model=cpu, packaging="box", socket="LGA1700", msrp_usd=150,
    )
    mobo = Product.objects.create(
        id="motherboard--generic--b760m-ddr4", category="motherboard", brand="generic",
        name="مادربرد B760M (DDR4)", is_generic=True, socket="LGA1700", chipset="B760",
        memory_type="DDR4", form_factor="mATX", msrp_usd=100,
    )
    ram = Product.objects.create(
        id="ram--generic--ddr4-16-3200", category="ram", brand="generic",
        name="رم DDR4 نمونه", is_generic=True, memory_type="DDR4", capacity_gb=16, speed_mhz=3200, msrp_usd=40,
    )
    psu = Product.objects.create(
        id="psu--generic--650-gold", category="psu", brand="generic", name="پاور نمونه",
        is_generic=True, watt=650, rating="gold", msrp_usd=80,
    )
    case = Product.objects.create(
        id="case--generic--mid", category="case", brand="generic", name="کیس نمونه",
        is_generic=True, supported_form_factors="ATX,mATX,ITX", max_gpu_length_mm=400,
        max_cooler_height_mm=165, msrp_usd=60,
    )
    ssd = Product.objects.create(
        id="ssd--generic--nvme-1000", category="ssd", brand="generic", name="SSD نمونه",
        is_generic=True, interface="NVMe", capacity_gb=1000, msrp_usd=70,
    )
    products = [gpu, cpu_product, mobo, ram, psu, case, ssd]
    for i, p in enumerate(products):
        offer = Offer.objects.create(
            url=f"https://example.com/sample-1/{p.id}",
            shop=sample_shop, product=p, title=p.name,
            price_toman=(10 + i) * M, in_stock=True, warranty=None,
            match_method="manual", match_confidence=1,
        )
        PriceSnapshot.objects.create(offer=offer, price_toman=(10 + i) * M, in_stock=True)
    # expired real-shop offer (older than OFFER_MAX_AGE_HOURS=336) -> not valid
    old = timezone.now() - timedelta(hours=400)
    Offer.objects.create(
        url="https://a.example/gpu-old", shop=real_shop, product=gpu, title="RTX 4060",
        price_toman=1 * M, in_stock=True, match_method="manual", match_confidence=1,
        first_seen_at=old, last_seen_at=old,
    )
    # out-of-stock sample offer -> not valid
    Offer.objects.create(
        url="https://example.com/sample-1/gpu-oos", shop=sample_shop, product=gpu, title="RTX 4060",
        price_toman=2 * M, in_stock=False, match_method="manual", match_confidence=1,
    )
    return {"gpu": gpu, "products": products}


def _c():
    return Client()


def test_meta(seeded):
    res = _c().get("/api/meta")
    assert res.status_code == 200
    data = res.json()
    assert len(data["games"]) == 25  # 5 benchmarked + 20 curated tiered
    assert [t["id"] for t in data["gameTiers"]] == ["tier-esports", "tier-online", "tier-aaa", "tier-aaa-heavy"]
    assert {"id", "name", "brand", "legacy"} <= set(data["cpus"][0])
    assert {"id", "name", "vendor", "legacy"} <= set(data["gpuChips"][0])
    # valid offers only: the expired real-shop offer and the out-of-stock one do not count
    assert data["stats"] == {"shops": 1, "offers": 7, "products": 7}


def test_parts_requires_category(seeded):
    res = _c().get("/api/parts")
    assert res.status_code == 400
    assert res.json() == {"error": "invalid"}


def test_parts_filters_and_pagination(seeded):
    res = _c().get("/api/parts", {"category": "gpu"})
    assert res.status_code == 200
    data = res.json()
    assert data["total"] == 1
    item = data["items"][0]
    assert item["id"] == "gpu--generic--rtx-4060--reference"
    assert item["priceToman"] == 10 * M  # expired 1M + OOS 2M excluded
    assert item["offerCount"] == 1

    res = _c().get("/api/parts", {"category": "gpu", "min": str(50 * M)})
    assert res.json()["total"] == 0


def test_part_detail_and_404(seeded):
    res = _c().get("/api/parts/gpu--generic--rtx-4060--reference")
    assert res.status_code == 200
    data = res.json()
    assert data["product"]["id"] == "gpu--generic--rtx-4060--reference"
    assert data["product"]["gpuChip"]["name"] == "GeForce RTX 4060"
    # the expired real-shop offer (1M, older than 72h) is not listed; the fresh
    # out-of-stock one is (last)
    assert len(data["offers"]) == 2
    assert [o["priceToman"] for o in data["offers"]] == [10 * M, 2 * M]
    assert data["offers"][0]["inStock"] is True  # in-stock first
    assert data["offers"][1]["inStock"] is False
    assert all("lastSeenAt" in o for o in data["offers"])
    assert len(data["history"]) >= 1
    assert data["gameFps"] is not None and "warzone" in {g["gameId"] for g in data["gameFps"]}

    res = _c().get("/api/parts/does-not-exist")
    assert res.status_code == 404
    assert res.json() == {"error": "not_found"}


def test_build_ok_and_invalid(seeded):
    body = {"budgetToman": 200 * M, "games": ["warzone"], "resolution": "1080p", "ram32": False, "targetFps": None}
    res = _c().post("/api/build", data=body, content_type="application/json")
    assert res.status_code == 200
    data = res.json()
    assert len(data["cards"]) >= 1
    assert data["dataStatus"]["isSample"] is True
    card = data["cards"][0]
    assert card["parts"][0]["category"] == "cpu"
    assert isinstance(card["explanation"], str) and card["explanation"]

    for bad in (
        {},
        {"budgetToman": 1000, "games": ["warzone"], "resolution": "1080p", "ram32": False, "targetFps": None},
        {"budgetToman": "60000000", "games": ["warzone"], "resolution": "1080p", "ram32": False, "targetFps": None},
        {"budgetToman": 200 * M, "games": [], "resolution": "1080p", "ram32": False, "targetFps": None},
    ):
        res = _c().post("/api/build", data=bad, content_type="application/json")
        assert res.status_code == 400, bad
        assert res.json() == {"error": "invalid"}, bad

    res = _c().post("/api/build", data="not json", content_type="application/json")
    assert res.status_code == 400
    assert res.json() == {"error": "invalid"}


def test_intent_rules_only(seeded):
    res = _c().post("/api/intent", data={"text": "یه سیستم برای وارزون و فیفا تا ۸۰ تومن، مانیتورم 2K"}, content_type="application/json")
    assert res.status_code == 200
    data = res.json()
    assert data["ok"] is True
    assert data["method"] == "rules"
    assert data["parsed"]["budgetToman"] == 80000000
    assert data["parsed"]["resolution"] == "1440p"

    res = _c().post("/api/intent", data={"text": ""}, content_type="application/json")
    assert res.status_code == 400


def test_intent_without_budget_returns_partial(seeded):
    res = _c().post("/api/intent", data={"text": "یه سیستم خوب"}, content_type="application/json")
    data = res.json()
    assert data["ok"] is False
    assert data["missing"] == ["budget", "workload"]  # neither budget nor any workload
    assert data["partial"]["games"] == []

    res = _c().post("/api/intent", data={"text": "سیستم برای وارزون با مانیتور 2K"}, content_type="application/json")
    data = res.json()
    assert data["ok"] is False
    assert data["missing"] == ["budget"]
    assert data["partial"]["games"] == ["warzone"]
    assert data["partial"]["resolution"] == "1440p"


def test_intent_without_workload_asks_instead_of_warzone(seeded):
    # G4: no silent substitution — «یه سیستم خوب ۸۰ میلیون» must NOT become warzone
    res = _c().post("/api/intent", data={"text": "یه سیستم خوب ۸۰ میلیون"}, content_type="application/json")
    data = res.json()
    assert data["ok"] is False
    assert data["missing"] == ["workload"]
    assert data["partial"]["games"] == []
    assert data["partial"]["mode"] == "build"


def test_intent_curated_tiered_game(seeded):
    res = _c().post("/api/intent", data={"text": "برای پابجی ۶۰ میلیون"}, content_type="application/json")
    data = res.json()
    assert data["ok"] is True
    assert data["method"] == "rules"
    assert data["parsed"]["games"] == ["pubg"]
    assert data["parsed"]["budgetToman"] == 60 * M
    assert data["approximations"] == [
        {"title": "پابجی", "gameId": "pubg", "tier": "tier-online", "source": "curated"}
    ]

    # build page can use the curated tiered id directly
    res = _c().post(
        "/api/build",
        data={"budgetToman": 200 * M, "games": ["pubg"], "resolution": "1080p", "ram32": False, "targetFps": None},
        content_type="application/json",
    )
    assert res.status_code == 200
    card = res.json()["cards"][0]
    assert card["perGame"][0]["gameId"] == "pubg"
    assert card["perGame"][0]["approx"] is True  # «تقریبی» badge


def test_build_accepts_tier_id_rejects_unknown(seeded):
    body = {"budgetToman": 200 * M, "games": ["tier-aaa-heavy"], "resolution": "1080p", "ram32": False, "targetFps": None}
    res = _c().post("/api/build", data=body, content_type="application/json")
    assert res.status_code == 200
    data = res.json()
    assert len(data["cards"]) >= 1
    assert data["cards"][0]["perGame"][0]["gameId"] == "tier-aaa-heavy"
    assert data["cards"][0]["perGame"][0]["approx"] is True

    # shape-valid but unresolvable id -> 400 invalid (existence is checked by the registry)
    bad = {"budgetToman": 200 * M, "games": ["not-a-game"], "resolution": "1080p", "ram32": False, "targetFps": None}
    res = _c().post("/api/build", data=bad, content_type="application/json")
    assert res.status_code == 400
    assert res.json() == {"error": "invalid"}


def test_build_benchmarked_games_have_no_approx_key(seeded):
    # parity shape: benchmarked-only responses never gain an approx key
    res = _c().post("/api/build", data=BUILD_BODY, content_type="application/json")
    assert res.status_code == 200
    data = res.json()
    card = data["cards"][0]
    assert "approx" not in card["perGame"][0]
    # ...and no phase-2 keys either (byte-parity with the pre-workload contract)
    assert "scoreKind" not in card
    assert "perApp" not in card
    assert "apps" not in data["input"] and "ramGb" not in data["input"]


def test_intent_with_app(seeded):
    res = _c().post("/api/intent", data={"text": "برای تدوین با پریمیر ۱۰۰ تومن"}, content_type="application/json")
    data = res.json()
    assert data["ok"] is True
    assert data["parsed"]["apps"] == ["video-edit"]
    assert data["parsed"]["games"] == []


def test_build_apps_only_index_mode(seeded):
    body = {"budgetToman": 200 * M, "games": [], "apps": ["design"], "resolution": "1080p", "ram32": False, "targetFps": None}
    res = _c().post("/api/build", data=body, content_type="application/json")
    assert res.status_code == 200
    data = res.json()
    assert data["input"]["apps"] == ["design"]
    card = data["cards"][0]
    assert card["scoreKind"] == "index"
    assert card["perApp"][0]["appId"] == "design"
    assert card["perApp"][0]["score"] == 100.0  # fixture parts have no indices -> reference
    assert {"kind": "ram", "need": 16, "have": 16, "ok": True} in card["perApp"][0]["checks"]
    assert card["perGame"] == []
    assert "امتیاز" in card["explanation"] or "سیستم مرجع" in card["explanation"]


def test_build_combined_games_and_apps(seeded):
    body = {"budgetToman": 150 * M, "games": ["warzone"], "apps": ["design"], "resolution": "1080p", "ram32": False, "targetFps": None}
    res = _c().post("/api/build", data=body, content_type="application/json")
    assert res.status_code == 200
    card = res.json()["cards"][0]
    assert card["scoreKind"] == "index"
    assert card["perApp"] and card["perGame"]  # both views present
    assert card["perGame"][0]["gameId"] == "warzone"


def test_build_unknown_app_id_400(seeded):
    body = {"budgetToman": 200 * M, "games": ["warzone"], "apps": ["not-an-app"], "resolution": "1080p", "ram32": False, "targetFps": None}
    res = _c().post("/api/build", data=body, content_type="application/json")
    assert res.status_code == 400
    assert res.json() == {"error": "invalid"}


def test_build_with_ramgb(seeded):
    body = {"budgetToman": 200 * M, "games": ["warzone"], "resolution": "1080p", "ram32": False, "ramGb": 16, "targetFps": None}
    res = _c().post("/api/build", data=body, content_type="application/json")
    assert res.status_code == 200
    assert res.json()["input"]["ramGb"] == 16


def test_steam_live_lookup_end_to_end(seeded, monkeypatch):
    """unknown title -> storesearch -> appdetails -> GameProfile -> buildable.
    Steam is simulated with an httpx.MockTransport; no network."""
    import httpx

    import core.requirements.steam as steam

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.host == "store.steampowered.com" and "/api/storesearch" in str(request.url):
            return httpx.Response(200, json=
                {"items": [{"type": "app", "name": "ELDEN RING", "id": 1245620, "tiny_image": ""}]}
            )
        if request.url.host == "store.steampowered.com" and "/api/appdetails" in str(request.url):
            return httpx.Response(200, json=
                {"1245620": {"success": True, "data": {
                    "id": 1245620, "type": "game", "name": "ELDEN RING",
                    "pc_requirements": {"recommended": (
                        "<ul><li><strong>Processor:</strong> Intel Core i5-8400</li>"
                        "<li><strong>Memory:</strong> 12 GB RAM</li>"
                        "<li><strong>Graphics:</strong> NVIDIA GeForce GTX 1060 3GB / AMD Radeon RX 580 4GB</li>"
                        "<li><strong>Storage:</strong> 60 GB available space</li></ul>"
                    )},
                }}}
            )
        raise httpx.HTTPError(f"unexpected url {request.url}")

    monkeypatch.setattr(steam, "_pace", lambda *a, **k: True)
    monkeypatch.setattr(
        steam, "_get_client",
        lambda: httpx.Client(transport=httpx.MockTransport(handler), headers=steam.HEADERS),
    )

    hit = steam.resolve_unknown_game("Elden Ring")
    assert hit == {"gameId": "steam-1245620", "tier": "tier-online", "source": "steam"}
    from core.models import GameProfile, GameSearchCache
    assert GameProfile.objects.filter(pk="steam-1245620", tier="tier-online").exists()
    assert GameSearchCache.objects.get(pk="elden ring").steam_appid == 1245620

    # the steam- id is buildable through the registry
    res = _c().post(
        "/api/build",
        data={"budgetToman": 200 * M, "games": ["steam-1245620"], "resolution": "1080p", "ram32": False, "targetFps": None},
        content_type="application/json",
    )
    assert res.status_code == 200
    card = res.json()["cards"][0]
    assert card["perGame"][0]["gameId"] == "steam-1245620"
    assert card["perGame"][0]["approx"] is True


def test_steam_live_lookup_kill_switch(seeded, monkeypatch):
    import core.requirements.steam as steam

    monkeypatch.setenv("STEAM_LIVE_LOOKUP", "0")
    assert steam.live_lookup_enabled() is False
    assert steam.resolve_unknown_game("Elden Ring") is None


def test_steam_negative_cache(seeded, monkeypatch):
    from datetime import timedelta

    from core.models import GameSearchCache

    import core.requirements.steam as steam

    GameSearchCache.objects.create(query="elden ring", steam_appid=None)  # negative, fresh
    called = []
    monkeypatch.setattr(steam, "storesearch", lambda *a, **k: called.append(1) or [])
    assert steam.resolve_unknown_game("Elden Ring") is None
    assert called == []  # the negative cache stopped the live search


def test_intent_rate_limit(seeded, settings):
    settings.RATE_LIMIT_PER_MINUTE = 3
    c = _c()
    codes = [
        c.post("/api/intent", data={"text": "۸۰ تومن"}, content_type="application/json").status_code
        for _ in range(4)
    ]
    assert codes == [200, 200, 200, 429]


def test_explain_needs_signed_token(seeded):
    build = _c().post("/api/build", data=BUILD_BODY, content_type="application/json").json()
    token = build["explainToken"]
    assert isinstance(token, str) and token

    # LLM is disabled in tests -> template answer
    res = _c().post("/api/explain", data={"kind": "build", "token": token}, content_type="application/json")
    assert res.status_code == 200
    assert res.json() == {"cards": [], "method": "template"}

    # modified token -> 400
    res = _c().post("/api/explain", data={"kind": "build", "token": token + "x"}, content_type="application/json")
    assert res.status_code == 400
    # token of another kind -> 400
    res = _c().post("/api/explain", data={"kind": "upgrade", "token": token}, content_type="application/json")
    assert res.status_code == 400
    # the old contract (raw facts from the browser) is rejected
    res = _c().post(
        "/api/explain",
        data={"kind": "build", "facts": [{"cardId": "best", "avgFps": 130}]},
        content_type="application/json",
    )
    assert res.status_code == 400


def test_explain_answer_is_cached(seeded, monkeypatch):
    calls = []

    def fake_llm_explain(facts):
        calls.append(1)
        return {"cards": [{"id": facts[0]["cardId"], "text": "متن آزمایشی"}], "method": "llm"}

    monkeypatch.setattr("core.views.llm_explain", fake_llm_explain)
    token = _c().post("/api/build", data=BUILD_BODY, content_type="application/json").json()["explainToken"]
    first = _c().post("/api/explain", data={"kind": "build", "token": token}, content_type="application/json").json()
    second = _c().post("/api/explain", data={"kind": "build", "token": token}, content_type="application/json").json()
    assert first == second
    assert first["method"] == "llm"
    assert len(calls) == 1  # the second answer came from the cache


def test_upgrade_returns_explain_token(seeded):
    body = {
        "cpuId": "i5-12400f", "gpuChipId": "rtx-4060", "ramType": "DDR4", "ramGb": 16,
        "psuW": None, "caseMaxGpuMm": None, "budgetToman": 30 * M, "games": ["warzone"], "resolution": "1080p",
    }
    res = _c().post("/api/upgrade", data=body, content_type="application/json")
    assert res.status_code == 200
    assert isinstance(res.json()["explainToken"], str)
    # games-only upgrade responses keep the old shape (no perApp key anywhere)
    data = res.json()
    assert "perApp" not in data["current"]
    assert all("perApp" not in r for r in data["results"])


def test_upgrade_with_apps(seeded):
    body = {
        "cpuId": "i5-12400f", "gpuChipId": "rtx-4060", "ramType": "DDR4", "ramGb": 16,
        "psuW": None, "caseMaxGpuMm": None, "budgetToman": 30 * M,
        "games": [], "apps": ["render-cpu"], "resolution": "1080p",
    }
    res = _c().post("/api/upgrade", data=body, content_type="application/json")
    assert res.status_code == 200
    data = res.json()
    assert data["input"]["apps"] == ["render-cpu"]
    # current system app score (reference-ish fixture -> ~100 for the cpu part
    # is NOT guaranteed here; just shape and ordering)
    assert data["current"]["perApp"][0]["appId"] == "render-cpu"
    assert data["current"]["perGame"] == []
    for r in data["results"]:
        assert r["perApp"][0]["appId"] == "render-cpu"
        assert r["perApp"][0]["newScore"] > r["perApp"][0]["oldScore"]  # upgrades must help
        assert "امتیاز" in r["explanation"]

    # apps-only with no workload at all -> 400
    bad = {**body, "apps": []}
    res = _c().post("/api/upgrade", data=bad, content_type="application/json")
    assert res.status_code == 400


def test_admin_unknown_games_report(seeded, monkeypatch):
    from core import views as core_views
    from core.models import UnknownGameTitle

    monkeypatch.setenv("STEAM_LIVE_LOOKUP", "0")  # no network: resolve fails -> count + llm tier

    # two intents mentioning an unknown title (only reachable via the LLM path,
    # so drive the helper directly like api_intent would)
    for _ in range(2):
        ids, approx = core_views._resolve_unknowns([{"title": "Baldur's Gate 3", "tier": "tier-aaa"}])
    assert ids == ["tier-aaa"]
    assert approx[0]["source"] == "llm"
    row = UnknownGameTitle.objects.get(pk="baldur's gate 3")
    assert row.count == 2

    # resolved titles are NOT counted
    monkeypatch.setattr("core.requirements.steam.resolve_unknown_game", lambda title: {"gameId": "steam-1", "tier": "tier-aaa", "source": "steam"})
    core_views._resolve_unknowns([{"title": "Resolved Game", "tier": "tier-aaa"}])
    assert not UnknownGameTitle.objects.filter(pk="resolved game").exists()

    # admin endpoint: token-gated, top rows by count
    monkeypatch.setenv("ADMIN_TOKEN", "test-token")
    c = _c()
    res = c.get("/api/admin/unknown-games")
    assert res.status_code == 404  # hidden without the token
    res = c.get("/api/admin/unknown-games", headers={"x-admin-token": "test-token"})
    assert res.status_code == 200
    rows = res.json()["rows"]
    assert rows[0] == {"title": "baldur's gate 3", "count": 2, "lastSeen": rows[0]["lastSeen"]}
    assert set(rows[0].keys()) == {"title", "count", "lastSeen"}


def test_filters(seeded):
    res = _c().get("/api/filters", {"category": "gpu"})
    assert res.status_code == 200
    data = res.json()
    assert "generic" in data["brands"]
    assert {"id": "rtx-4060", "name": "GeForce RTX 4060"} in data["chips"]
    assert data["vram"] == [8]


def test_about(seeded):
    res = _c().get("/api/about")
    assert res.status_code == 200
    data = res.json()
    assert data["shops"] == 2
    assert data["offers"] == 9
    assert data["matched"] == 9
    assert data["needsReview"] == 0
    assert data["lastCrawl"] is not None
    assert [r["category"] for r in data["productsByCategory"]] == sorted(r["category"] for r in data["productsByCategory"])
    assert "evalResults" in data


def test_admin_match_token_gate_and_ignore(seeded, monkeypatch):
    monkeypatch.setenv("ADMIN_TOKEN", "test-token")
    c = _c()

    res = c.post("/api/admin/match", data={"offerId": "x"}, content_type="application/json")
    assert res.status_code == 404
    assert res.json() == {"error": "invalid"}

    offer = Offer.objects.filter(match_method="manual").first()
    res = c.post(
        "/api/admin/match",
        data={"offerId": offer.id, "productId": None, "ignore": True},
        content_type="application/json",
        headers={"x-admin-token": "wrong"},
    )
    assert res.status_code == 404

    res = c.post(
        "/api/admin/match",
        data={"offerId": offer.id, "productId": None, "ignore": True},
        content_type="application/json",
        headers={"x-admin-token": "test-token"},
    )
    assert res.status_code == 200
    assert res.json() == {"ok": True}
    offer.refresh_from_db()
    assert offer.match_method == "ignored" and offer.product is None


def test_admin_unmatched(seeded, monkeypatch):
    monkeypatch.setenv("ADMIN_TOKEN", "test-token")
    c = _c()
    res = c.get("/api/admin/unmatched", headers={"x-admin-token": "test-token"})
    assert res.status_code == 200
    # all sample offers are matched (manual)
    assert res.json() == {"rows": [], "total": 0, "offset": 0, "limit": 100}

    res = c.get("/api/admin/unmatched", headers={"x-admin-token": "nope"})
    assert res.status_code == 404

    # the token in the URL is NOT accepted any more
    res = c.get("/api/admin/unmatched", {"token": "test-token"})
    assert res.status_code == 404


def test_admin_cookie_auth(seeded, monkeypatch):
    monkeypatch.setenv("ADMIN_TOKEN", "test-token")
    import time

    from core.views import admin_cookie_value

    c = _c()
    c.cookies["fy_admin"] = admin_cookie_value("test-token", int(time.time()) + 3600)
    res = c.get("/api/admin/unmatched")
    assert res.status_code == 200
    # the raw token in the cookie is NOT accepted any more (only the header takes it)
    c.cookies["fy_admin"] = "test-token"
    assert c.get("/api/admin/unmatched").status_code == 404


def test_admin_disabled_without_real_token(seeded, monkeypatch):
    c = _c()
    for value in ("", "change-me"):
        monkeypatch.setenv("ADMIN_TOKEN", value)
        res = c.get("/api/admin/unmatched", headers={"x-admin-token": value})
        assert res.status_code == 404


def test_parts_sorting(seeded):
    chip2 = GpuChip.objects.create(
        id="rtx-4070", family="rtx-4070", vendor="nvidia", name="GeForce RTX 4070",
        vram_gb=12, board_power_w=200, perf_index=150, default_length_mm=270, msrp_usd=550,
    )
    gpu2 = Product.objects.create(
        id="gpu--generic--rtx-4070--reference", category="gpu", brand="generic",
        name="GeForce RTX 4070", is_generic=True, gpu_chip=chip2, msrp_usd=550,
    )
    sample_shop = Shop.objects.get(id="sample-1")
    Offer.objects.create(
        url="https://example.com/sample-1/gpu2", shop=sample_shop, product=gpu2, title=gpu2.name,
        price_toman=20 * M, in_stock=True, match_method="manual", match_confidence=1,
        image_url="https://example.com/img/4070.jpg",
    )
    c = _c()

    ids = [i["id"] for i in c.get("/api/parts", {"category": "gpu"}).json()["items"]]
    assert ids == ["gpu--generic--rtx-4060--reference", "gpu--generic--rtx-4070--reference"]  # cheapest first

    ids = [i["id"] for i in c.get("/api/parts", {"category": "gpu", "sort": "price_desc"}).json()["items"]]
    assert ids == ["gpu--generic--rtx-4070--reference", "gpu--generic--rtx-4060--reference"]

    # value = perfIndex / price: 4060 -> 100/10M, 4070 -> 150/20M. Best value first.
    ids = [i["id"] for i in c.get("/api/parts", {"category": "gpu", "sort": "value"}).json()["items"]]
    assert ids == ["gpu--generic--rtx-4060--reference", "gpu--generic--rtx-4070--reference"]

    items = c.get("/api/parts", {"category": "gpu", "vram": "12"}).json()["items"]
    assert [i["id"] for i in items] == ["gpu--generic--rtx-4070--reference"]
    assert items[0]["imageUrl"] == "https://example.com/img/4070.jpg"
    assert items[0]["perfIndex"] == 150

    # value sort for a category without a performance index -> empty list
    assert c.get("/api/parts", {"category": "ram", "sort": "value"}).json()["total"] == 0
