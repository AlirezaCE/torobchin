"""POST /api/build/alternatives + POST /api/build/custom (swap one part of a
recommended build). Catalog = data/*.json with deterministic sample prices."""
from datetime import timedelta

import pytest
from django.test import Client
from django.utils import timezone

from core.domain.catalog import get_catalog, reset_catalog_cache
from core.domain.compat import cpu_fits_mobo, mobo_fits_case
from core.domain.psu import required_psu_w
from core.models import GpuChip, Offer, Product
from tests.test_build_golden import seeded_catalog  # noqa: F401  (fixture)

M = 1_000_000
GAMING = {"budgetToman": 250 * M, "games": ["warzone"], "resolution": "1080p", "ram32": False, "targetFps": None}
WORK = {"budgetToman": 400 * M, "usage": "work", "games": [], "apps": ["video-edit"], "resolution": "1080p",
        "ram32": False, "ramGb": 32, "targetFps": None}
DAILY = {"budgetToman": 200 * M, "usage": "daily", "games": [], "apps": [], "resolution": "1080p", "ram32": False,
         "ramGb": 16, "targetFps": None}


@pytest.fixture(autouse=True)
def _limits(settings):
    settings.BUILD_RATE_LIMIT_PER_MINUTE = 1000


def _post(path: str, body):
    return Client().post(path, data=body, content_type="application/json")


def _base_parts(request: dict, card_id: str = "value") -> dict:
    res = _post("/api/build", request)
    assert res.status_code == 200
    cards = res.json()["cards"]
    card = next((c for c in cards if c["id"] == card_id), cards[0])
    return {p["category"]: p["productId"] for p in card["parts"]}


def _alternatives(request: dict, parts: dict, category: str):
    return _post("/api/build/alternatives", {"request": request, "parts": parts, "category": category})


def _products() -> dict:
    return {p["id"]: p for p in get_catalog()["products"]}


def test_custom_card_matches_the_recommended_card(seeded_catalog):
    built = _post("/api/build", GAMING).json()["cards"][0]
    parts = {p["category"]: p["productId"] for p in built["parts"]}
    res = _post("/api/build/custom", {"request": GAMING, "parts": parts})
    assert res.status_code == 200
    data = res.json()
    card = data["card"]
    assert card["id"] == "custom" and card["badges"] == ["custom"]
    assert data["explainToken"] and data["dataStatus"]["isSample"] is True
    # same parts -> same numbers as the engine's own card
    for key in ("totalToman", "score", "fpsPerMillion", "limiter", "perGame", "parts", "compat", "specs"):
        assert card[key] == built[key], key
    assert card["facts"]["cardId"] == "custom"
    assert "شخصی‌سازی" in card["explanation"]


def test_custom_total_is_the_sum_of_its_parts(seeded_catalog):
    parts = _base_parts(GAMING)
    alt = _alternatives(GAMING, parts, "gpu").json()["items"][0]
    card = _post("/api/build/custom", {"request": GAMING, "parts": alt["parts"]}).json()["card"]
    products = _products()
    assert card["totalToman"] == sum(products[pid]["best"]["priceToman"] for pid in alt["parts"].values())
    assert card["totalToman"] == sum(p["priceToman"] for p in card["parts"])
    assert card["totalToman"] == alt["totalToman"]
    assert all(c["ok"] for c in card["compat"] if "تخمینی" not in c["text"])
    assert {p["category"]: p["productId"] for p in card["parts"]}["gpu"] == alt["productId"]
    assert card["perGame"][0]["fps"] == pytest.approx(alt["perGame"][0]["fps"], abs=0.5)


def test_gpu_alternatives_exclude_parts_that_do_not_fit(seeded_catalog):
    parts = _base_parts(GAMING)
    products = _products()
    psu_w = products[parts["psu"]]["watt"]
    before = _alternatives(GAMING, parts, "gpu").json()
    ids = [it["productId"] for it in before["items"]]
    assert ids and parts["gpu"] not in ids
    # every listed card fits the case and the current PSU (no auto PSU change)
    for it in before["items"]:
        assert it["parts"]["psu"] == parts["psu"] and it["parts"]["case"] == parts["case"]
        assert it["changes"] == []
        assert it["priceDeltaToman"] == it["totalToman"] - before["current"]["totalToman"]
    cpu_w = products[parts["cpu"]]["cpuModel"]["powerW"]
    for it in before["items"]:
        assert required_psu_w(cpu_w, products[it["productId"]]["gpuChip"]["boardPowerW"]) <= psu_w

    # one listed card too long for the case, another one needing more than
    # the PSU gives -> both disappear
    too_long, too_hungry = ids[0], ids[1]
    Product.objects.filter(id=too_long).update(length_mm=999)
    GpuChip.objects.filter(products__id=too_hungry).update(board_power_w=psu_w)
    reset_catalog_cache()
    after = _alternatives(GAMING, parts, "gpu").json()
    left = [it["productId"] for it in after["items"]]
    assert too_long not in left and too_hungry not in left
    assert after["excludedCount"] == before["excludedCount"] + 2
    for pid in (too_long, too_hungry):
        assert _post("/api/build/custom", {"request": GAMING, "parts": {**parts, "gpu": pid}}).status_code == 400


def test_gpu_alternatives_carry_fps_deltas_and_value_order(seeded_catalog):
    parts = _base_parts(GAMING)
    data = _alternatives(GAMING, parts, "gpu").json()
    assert data["scoreKind"] == "fps"
    items = data["items"]
    fpm = [it["fpsPerMillion"] for it in items]
    assert fpm == sorted(fpm, reverse=True)  # best value first
    row = items[0]["perGame"][0]
    assert row["gameId"] == "warzone" and isinstance(row["fpsDelta"], int)
    # cheaper cards are offered; dearer ones too unless they need a stronger PSU
    assert any(it["priceDeltaToman"] < 0 for it in items)
    assert any(it["priceDeltaToman"] > 0 for it in items) or data["excluded"].get("psu", 0) > 0
    assert data["excludedCount"] == sum(data["excluded"].values())
    for it in items:
        assert it["scoreDelta"] == pytest.approx(it["score"] - data["current"]["score"], abs=0.11)


def test_ram_and_psu_alternatives_stay_compatible(seeded_catalog):
    parts = _base_parts(GAMING)
    products = _products()
    board_mem = products[parts["motherboard"]]["memoryType"]
    rams = _alternatives(GAMING, parts, "ram").json()["items"]
    assert rams and all(products[it["productId"]]["memoryType"] == board_mem for it in rams)
    deltas = [it["priceDeltaToman"] for it in rams]
    assert deltas == sorted(deltas)  # non-performance parts: cheapest first
    assert "perGame" not in rams[0]
    psus = _alternatives(GAMING, parts, "psu").json()["items"]
    assert psus
    for it in psus:
        res = _post("/api/build/custom", {"request": GAMING, "parts": it["parts"]})
        assert res.status_code == 200, it["productId"]
        assert all(c["ok"] for c in res.json()["card"]["compat"] if "تخمینی" not in c["text"])


def test_cpu_platform_switch_picks_the_cheapest_board(seeded_catalog):
    parts = _base_parts(GAMING)
    products = _products()
    board = products[parts["motherboard"]]
    data = _alternatives(GAMING, parts, "cpu").json()
    switched = [it for it in data["items"] if products[it["productId"]]["cpuModel"]["socket"] != board["socket"]]
    assert switched, "the catalog has CPUs of another platform"
    kase = products[parts["case"]]
    for it in switched:
        cpu_model = products[it["productId"]]["cpuModel"]
        new_board = products[it["parts"]["motherboard"]]
        assert cpu_fits_mobo(cpu_model, new_board)
        assert [c["category"] for c in it["changes"]][0] == "motherboard"
        assert it["changes"][0]["productId"] == new_board["id"]
        # no cheaper board of the same platform and memory type fits the case
        cheaper = [m for m in get_catalog()["byPrice"]["motherboard"]
                   if cpu_fits_mobo(cpu_model, m) and m["memoryType"] == new_board["memoryType"]
                   and mobo_fits_case(m, kase) and m["best"]["priceToman"] < new_board["best"]["priceToman"]]
        assert cheaper == []
        new_ram = products[it["parts"]["ram"]]
        assert new_ram["memoryType"] == new_board["memoryType"]
        if new_ram["id"] != parts["ram"]:
            assert "ram" in [c["category"] for c in it["changes"]]
            assert new_ram["capacityGb"] >= products[parts["ram"]]["capacityGb"]
        # the switched build is accepted as it is
        assert _post("/api/build/custom", {"request": GAMING, "parts": it["parts"]}).status_code == 200


def test_work_mode_cpu_alternatives_carry_score_deltas(seeded_catalog):
    parts = _base_parts(WORK)
    data = _alternatives(WORK, parts, "cpu").json()
    assert data["scoreKind"] == "index"
    it = data["items"][0]
    assert it["perGame"] == [] and it["perApp"][0]["appId"] == "video-edit"
    assert it["scoreDelta"] == pytest.approx(it["score"] - data["current"]["score"], abs=0.11)


def test_daily_mode_has_no_gpu_swap_and_igpu_cpus_only(seeded_catalog):
    parts = _base_parts(DAILY)
    assert "gpu" not in parts
    assert _alternatives(DAILY, parts, "gpu").status_code == 400
    data = _alternatives(DAILY, parts, "cpu").json()
    products = _products()
    assert data["scoreKind"] == "daily"
    assert all(products[it["productId"]]["cpuModel"]["igpu"] for it in data["items"])
    card = _post("/api/build/custom", {"request": DAILY, "parts": parts}).json()["card"]
    assert card["scoreKind"] == "daily" and card["gpuName"] is None


def test_invalid_part_sets_are_400(seeded_catalog):
    parts = _base_parts(GAMING)
    products = _products()
    board_mem = products[parts["motherboard"]]["memoryType"]
    wrong_ram = next(p["id"] for p in get_catalog()["byPrice"]["ram"] if p["memoryType"] != board_mem)
    no_gpu = {k: v for k, v in parts.items() if k != "gpu"}
    bad_bodies = [
        {"request": GAMING, "parts": {**parts, "gpu": "gpu--does-not-exist"}},       # unknown id
        {"request": GAMING, "parts": {**parts, "cpu": parts["gpu"]}},                # wrong category
        {"request": GAMING, "parts": {**parts, "ram": wrong_ram}},                   # DDR4 vs DDR5
        {"request": GAMING, "parts": no_gpu},                                        # gaming needs a GPU
        {"request": GAMING, "parts": {**parts, "fan": "x"}},                         # unknown key
        {"request": GAMING, "parts": {**parts, "gpu": "bad id!"}},                   # id shape
        {"request": {**GAMING, "games": []}, "parts": parts},                        # invalid request
        {"parts": parts},
        None,
    ]
    for body in bad_bodies:
        for path in ("/api/build/custom", "/api/build/alternatives"):
            payload = body if body is None or path.endswith("custom") else {**body, "category": "gpu"}
            res = _post(path, payload)
            assert res.status_code == 400, (path, body)
            # schema errors: the plain contract; part-set errors also carry a reason
            assert res.json()["error"] == "invalid"
            assert set(res.json()) in ({"error"}, {"error", "reason", "part"})
    assert _alternatives(GAMING, parts, "motherboard").status_code == 400  # follows the CPU
    assert Client().get("/api/build/custom").status_code == 405
    # only valid offers count: once every offer of the GPU is stale (older
    # than OFFER_MAX_AGE_HOURS) the product has no price and is refused
    Offer.objects.filter(product_id=parts["gpu"]).update(last_seen_at=timezone.now() - timedelta(hours=400))
    reset_catalog_cache()
    assert _post("/api/build/custom", {"request": GAMING, "parts": parts}).status_code == 400


def test_swap_endpoints_are_rate_limited(seeded_catalog, settings):
    parts = _base_parts(GAMING)
    settings.BUILD_RATE_LIMIT_PER_MINUTE = 2
    assert _post("/api/build/custom", {"request": GAMING, "parts": parts}).status_code == 200
    assert _alternatives(GAMING, parts, "ssd").status_code == 200
    res = _post("/api/build/custom", {"request": GAMING, "parts": parts})
    assert res.status_code == 429 and res.json() == {"error": "rate_limited"}
    # /api/build keeps its own counter
    assert _post("/api/build", GAMING).status_code == 200
