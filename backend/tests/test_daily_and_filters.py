"""Daily-jobs mode (usage="daily", no graphics card), the results-page filters
returned by /api/build and the per-card `specs` rows (2026-11-25)."""
import pytest
from django.test import Client
from django.utils import timezone

from core.domain import filters as filters_mod
from core.domain.generator import daily_score
from core.models import CpuModel, Offer, Product, Shop
from test_api_smoke import M, _fresh_cache, seeded  # noqa: F401  (pytest fixtures)


def _post(body):
    return Client().post("/api/build", data=body, content_type="application/json")


@pytest.fixture
def daily_seeded(seeded):  # noqa: F811
    """seeded + a CPU with built-in graphics (i5-14400, box with stock cooler),
    a 450 W PSU and a 512 GB SSD."""
    shop = Shop.objects.get(id="sample-1")
    igpu = CpuModel.objects.create(
        id="i5-14400", brand="intel", name="Core i5-14400", socket="LGA1700",
        memory_support="DDR4,DDR5", power_w=110, gaming_index=108, single_index=109, multi_index=129,
        quick_sync=True, igpu=True, box_includes_cooler=True, msrp_usd=219,
    )
    rows = [
        Product.objects.create(
            id="cpu--i5-14400--box", category="cpu", brand="intel", name="Core i5-14400 (باکس)",
            cpu_model=igpu, packaging="box", socket="LGA1700", msrp_usd=219,
        ),
        Product.objects.create(
            id="psu--generic--450-bronze", category="psu", brand="generic", name="پاور ۴۵۰",
            is_generic=True, watt=450, rating="bronze", msrp_usd=40,
        ),
        Product.objects.create(
            id="ssd--generic--nvme-512", category="ssd", brand="generic", name="SSD 512",
            is_generic=True, interface="NVMe", capacity_gb=512, msrp_usd=40,
        ),
    ]
    for i, p in enumerate(rows):
        Offer.objects.create(
            url=f"https://example.com/sample-1/{p.id}", shop=shop, product=p, title=p.name,
            price_toman=(5 + i) * M, in_stock=True, match_method="manual", match_confidence=1,
            last_seen_at=timezone.now(),
        )
    return seeded


DAILY = {"budgetToman": 200 * M, "games": [], "apps": [], "usage": "daily",
         "resolution": "1080p", "ram32": False, "ramGb": 16, "targetFps": None}


def test_daily_build_has_no_graphics_card(daily_seeded):
    res = _post(DAILY)
    assert res.status_code == 200
    data = res.json()
    assert data["cards"], data
    for card in data["cards"]:
        cats = [p["category"] for p in card["parts"]]
        assert "gpu" not in cats
        assert card["scoreKind"] == "daily"
        assert card["limiter"] is None and card["perGame"] == [] and card["gpuName"] is None
        assert card["cpuName"] == "Core i5-14400"  # the only CPU with built-in graphics
        assert card["specs"]["gpu"] is None
        assert card["specs"]["storage"] == {"type": "NVMe", "capacityGb": 512}
        assert "cooler" not in cats  # box CPU ships with a stock cooler
        psu = next(p for p in card["parts"] if p["category"] == "psu")
        assert psu["productId"] == "psu--generic--450-bronze"  # sized for the CPU alone
        assert not any("کارت گرافیک" in c["text"] for c in card["compat"])
        assert card["facts"]["mode"] == "daily"
        assert card["score"] == pytest.approx(0.6 * 109 + 0.4 * 129, abs=0.05)
    assert data["diminishingText"] is None
    assert data["filters"] == {"ram": [16, 32, 64], "res": [], "target": []}
    assert data["input"]["usage"] == "daily"


def test_daily_titles_and_template(daily_seeded):
    card = _post(DAILY).json()["cards"][0]
    assert "گرافیک داخلی" in card["explanation"]
    assert card["facts"]["cardTitle"] in ("به‌صرفه‌ترین", "بیشترین عملکرد", "با کمی بیشتر")


def test_daily_rejects_games_or_apps_and_old_requests_still_need_a_workload(daily_seeded):
    assert _post({**DAILY, "games": ["warzone"]}).status_code == 400
    assert _post({**DAILY, "apps": ["design"]}).status_code == 400
    no_usage = {k: v for k, v in DAILY.items() if k != "usage"}
    assert _post(no_usage).status_code == 400  # no usage = old behaviour: >= 1 workload


def test_daily_score_formula():
    assert daily_score({"singleIndex": 100, "multiIndex": 100}) == 100
    assert daily_score({"singleIndex": 130, "multiIndex": 140}) == pytest.approx(134)


def test_games_build_returns_filters_and_specs(seeded):  # noqa: F811
    data = _post({"budgetToman": 200 * M, "games": ["warzone"], "resolution": "1080p",
                  "ram32": False, "targetFps": None}).json()
    assert set(data["filters"]) == {"ram", "res", "target"}
    assert data["filters"]["res"][0] == "1080p"
    assert data["filters"]["target"][0] == 0
    spec = data["cards"][0]["specs"]
    assert spec == {"ram": {"type": "DDR4", "capacityGb": 16}, "storage": {"type": "NVMe", "capacityGb": 1000},
                    "cpu": "Core i5-12400F", "gpu": "GeForce RTX 4060"}


def test_unreachable_target_is_normalised(seeded):  # noqa: F811
    # one RTX 4060 + i5-12400F cannot reach 240 FPS in Cyberpunk at 1440p
    data = _post({"budgetToman": 200 * M, "games": ["cyberpunk"], "resolution": "1440p",
                  "ram32": False, "targetFps": 240}).json()
    assert 240 not in data["filters"]["target"]
    assert data["input"]["targetFps"] is None


def test_work_requests_hide_monitor_and_target(seeded):  # noqa: F811
    data = _post({"budgetToman": 300 * M, "games": [], "apps": ["design"], "resolution": "1440p",
                  "ram32": False, "ramGb": 16, "targetFps": 60}).json()
    assert data["filters"]["res"] == [] and data["filters"]["target"] == []
    assert data["input"]["resolution"] == "1080p" and data["input"]["targetFps"] is None


def test_ram_filter_hides_capacities_below_the_recommendation(seeded, monkeypatch):  # noqa: F811
    monkeypatch.setattr(filters_mod, "requirements", lambda: {"warzone": {"rec": {"ramGb": 32}}})
    data = _post({"budgetToman": 200 * M, "games": ["warzone"], "resolution": "1080p",
                  "ram32": False, "ramGb": 16, "targetFps": None}).json()
    assert data["filters"]["ram"] == [32, 64]
    assert data["input"]["ramGb"] == 32  # 16 is not allowed -> smallest allowed


def test_ram_need_falls_back_to_minimum_and_steam_rec():
    assert filters_mod.rec_ram_gb({"min": {"ramGb": 8}, "rec": None}) == 8
    assert filters_mod.allowed_ram(0) == [16, 32, 64]
    assert filters_mod.allowed_ram(17) == [32, 64]
    assert filters_mod.allowed_ram(128) == [64]


def test_ram_filter_never_offers_less_than_the_work_profile_builds(seeded):  # noqa: F811
    # video-edit: the generator always builds >= 32 GB (apps.json ramGb), so 16 is hidden
    data = _post({"budgetToman": 300 * M, "games": [], "apps": ["video-edit"], "resolution": "1080p",
                  "ram32": False, "ramGb": 16, "targetFps": None}).json()
    assert data["filters"]["ram"][0] >= 32
    assert data["input"]["ramGb"] == data["filters"]["ram"][0]
