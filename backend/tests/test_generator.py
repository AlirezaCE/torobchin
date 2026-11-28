"""Port of tests/generator.test.ts — in-memory fixture catalog, no DB."""
import pytest

from core.domain.compat import compat_checklist
from core.domain.generator import generate_builds
from core.domain.recommend import select_cards

M = 1_000_000


def _best(price):
    return {
        "id": f"offer-{price}",
        "shopId": "sample-1",
        "shopName": "فروشگاه نمونه",
        "shopCity": "تهران",
        "shopIsSample": True,
        "priceToman": price,
        "url": "https://example.com",
        "warranty": None,
        "inStock": True,
        "lastSeenAt": "2026-01-01T00:00:00.000Z",
    }


def _product(pid, category, price, **over):
    p = {
        "id": pid, "category": category, "brand": "generic", "name": pid,
        "isGeneric": True, "needsReview": False,
        "gpuChipId": None, "gpuChip": None, "modelLine": None,
        "lengthMm": None, "lengthEstimated": False,
        "cpuModelId": None, "cpuModel": None, "packaging": None,
        "socket": None, "chipset": None, "memoryType": None, "formFactor": None,
        "capacityGb": None, "speedMhz": None, "watt": None, "rating": None,
        "supportedFormFactors": None, "maxGpuLengthMm": None, "maxCoolerHeightMm": None,
        "dimensionsEstimated": False, "interface": None, "coolerSockets": None,
        "heightMm": None, "maxPowerW": None, "msrpUsd": None,
        "best": _best(price), "offerCount": 1,
    }
    p.update(over)
    return p


def _cpu_row(pid, socket, memory_support, **over):
    row = {
        "brand": "intel", "id": pid, "name": pid, "socket": socket,
        "memorySupport": memory_support, "powerW": 90, "gamingIndex": 100,
        "boxIncludesCooler": True, "msrpUsd": 100, "legacy": False, "verified": False,
    }
    row.update(over)
    return row


def _chip_row(pid, perf_index, **over):
    row = {
        "id": pid, "family": pid, "vendor": "nvidia", "name": pid,
        "vramGb": 8, "boardPowerW": 115, "perfIndex": perf_index,
        "defaultLengthMm": 245, "msrpUsd": 300, "legacy": False, "verified": False,
    }
    row.update(over)
    return row


def _fixture():
    cpu1 = _cpu_row("cpu1", socket="LGA1700", memory_support="DDR4,DDR5", gamingIndex=100)
    cpu2 = _cpu_row("cpu2", socket="AM5", memory_support="DDR5", gamingIndex=120, boxIncludesCooler=False)
    chip1 = _chip_row("chip1", 100, vramGb=8, boardPowerW=115)
    chip2 = _chip_row("chip2", 140, vramGb=12, boardPowerW=220)
    chip3 = _chip_row("chip3", 200, vramGb=16, boardPowerW=300)
    return [
        _product("cpu1-box", "cpu", 10 * M, cpuModel=cpu1, packaging="box", socket="LGA1700"),
        _product("cpu2-tray", "cpu", 12 * M, cpuModel=cpu2, packaging="tray", socket="AM5"),
        _product("gpu1", "gpu", 30 * M, gpuChip=chip1, lengthMm=245),
        _product("gpu2", "gpu", 55 * M, gpuChip=chip2, lengthMm=330),
        _product("gpu3", "gpu", 80 * M, gpuChip=chip3, lengthMm=320),
        _product("mobo-lga1700-ddr4", "motherboard", 5 * M, socket="LGA1700", memoryType="DDR4", formFactor="mATX"),
        _product("mobo-lga1700-ddr5", "motherboard", 6 * M, socket="LGA1700", memoryType="DDR5", formFactor="mATX"),
        _product("mobo-am5-ddr5", "motherboard", 7 * M, socket="AM5", memoryType="DDR5", formFactor="mATX"),
        _product("ram-ddr4-16", "ram", 2 * M, memoryType="DDR4", capacityGb=16),
        _product("ram-ddr5-16", "ram", 3 * M, memoryType="DDR5", capacityGb=16),
        _product("psu-450", "psu", 2 * M, watt=450),
        _product("psu-650", "psu", 3 * M, watt=650),
        _product("psu-850", "psu", 4 * M, watt=850),
        _product("case-small", "case", 2 * M, supportedFormFactors="mATX,ITX", maxGpuLengthMm=300, maxCoolerHeightMm=155),
        _product("case-big", "case", 3 * M, supportedFormFactors="ATX,mATX,ITX", maxGpuLengthMm=400, maxCoolerHeightMm=165),
        _product("ssd-1tb", "ssd", 3 * M, capacityGb=1000, interface="NVMe"),
        _product("cooler-tower", "cooler", 1 * M, coolerSockets="AM4,AM5,LGA1700", heightMm=150, maxPowerW=150),
    ]


GAME = {
    "id": "warzone",
    "name": "Warzone",
    "nameFa": "کالاف دیوتی: وارزون",
    "keywords": ["warzone"],
    "gpuRefFps": {"1080p": 110, "1440p": 80},
    "cpuRefFps": {"1080p": 150, "1440p": 150},
    "vramNeedGb": {"1080p": 8, "1440p": 10},
    "verified": False,
}

REQ = {
    "budgetToman": 60 * M,
    "games": ["warzone"],
    "resolution": "1080p",
    "ram32": False,
    "targetFps": None,
}


def _builds():
    return generate_builds(_fixture(), REQ, [GAME], [], 0.15)


def test_generates_compatible_builds_only():
    builds = _builds()
    assert len(builds) > 0
    for b in builds:
        checklist = compat_checklist({
            "cpuProduct": b["parts"]["cpu"],
            "cpuModel": b["parts"]["cpu"]["cpuModel"],
            "mobo": b["parts"]["mobo"],
            "ram": b["parts"]["ram"],
            "psu": b["parts"]["psu"],
            "psuNeedW": b["psuNeedW"],
            "gpu": b["parts"]["gpu"],
            "case": b["parts"]["case"],
            "cooler": b["parts"]["cooler"],
        })
        for item in checklist:
            assert item["ok"], f"{b['id']}: {item['text']}"


def test_best_card_max_score_within_budget_value_at_least_08x_best():
    builds = _builds()
    selection = select_cards(builds, REQ)
    assert len(selection["cards"]) > 0
    within_scores = [b["score"] for b in builds if b["total"] <= REQ["budgetToman"]]
    max_score = max(within_scores)
    best_card = next((c for c in selection["cards"] if c["id"] == "best"), None)
    assert best_card is not None
    assert best_card["build"]["score"] == pytest.approx(max_score, abs=1e-6)
    value_card = next((c for c in selection["cards"] if c["id"] == "value"), None)
    if value_card:
        assert value_card["build"]["score"] >= 0.8 * best_card["build"]["score"]
    for card in selection["cards"]:
        if card["id"] in ("stretch", "target"):
            continue
        assert card["build"]["total"] <= REQ["budgetToman"]


def test_long_gpu_only_gets_the_big_case():
    for b in [x for x in _builds() if x["parts"]["gpu"]["id"] == "gpu2"]:
        assert b["parts"]["case"]["id"] == "case-big"


# --- phase 2: app hard constraints + index scoring ---

def _app_profile(app_id, **over):
    base = {
        "id": app_id, "nameFa": app_id, "examplesFa": "",
        "weights": {"cpuSingle": 0.2, "cpuMulti": 0.4, "gpuCompute": 0.4},
        "ramGb": 16, "minVramGb": 4, "minSsdGb": 500,
    }
    base.update(over)
    return base


def test_app_hard_constraints_ram_vram_ssd():
    # video-edit-like profile: 32 GB ram, 8 GB vram, 1 TB ssd
    app = _app_profile("video-edit", ramGb=32, minVramGb=8, minSsdGb=1000)
    fixture = _fixture()
    # add the 32 GB kit the constraint needs (fixture only ships 16 GB)
    fixture.append(_product("ram-ddr4-32", "ram", 4 * M, memoryType="DDR4", capacityGb=32))
    fixture.append(_product("ram-ddr5-32", "ram", 5 * M, memoryType="DDR5", capacityGb=32))
    builds = generate_builds(fixture, REQ, [], [app], 0.15)
    assert builds, "expected at least one build with the 32 GB kit present"
    for b in builds:
        assert b["parts"]["ram"]["capacityGb"] >= 32
        assert b["parts"]["gpu"]["gpuChip"]["vramGb"] >= 8
        assert b["parts"]["ssd"]["capacityGb"] >= 1000


def test_gpu_vendor_require_filters_other_vendors():
    app = _app_profile("cuda-only", gpuVendor={"vendor": "nvidia", "mode": "require"})
    fixture = _fixture()
    amd_chip = _chip_row("amd-chip", 150, vendor="amd")
    fixture.append(_product("gpu-amd", "gpu", 40 * M, gpuChip=amd_chip, lengthMm=250))
    builds = generate_builds(fixture, REQ, [], [app], 0.15)
    assert builds
    assert all(b["parts"]["gpu"]["gpuChip"]["vendor"] == "nvidia" for b in builds)


def test_index_mode_scores_and_per_app():
    app = _app_profile("design")
    builds = generate_builds(_fixture(), REQ, [GAME], [app], 0.15)
    for b in builds:
        assert "perApp" in b and len(b["perApp"]) == 1
        pa = b["perApp"][0]
        assert pa["appId"] == "design"
        assert {"kind": "ram", "need": 16, "have": 16, "ok": True} in pa["checks"]
        # reference-like fixture (all indices fall back to 100): app score = 100
        # and the build score is the mean of app score + 100·fps/fpsRef (ref = 110)
        assert pa["score"] == pytest.approx(100.0)
        expected = (pa["score"] + 100.0 * b["perGame"][0]["fps"] / 110.0) / 2
        assert b["score"] == pytest.approx(expected)


def test_games_only_builds_have_no_index_keys():
    for b in _builds():
        assert "perApp" not in b


def test_ramgb_request_overrides_default_16():
    req = {**REQ, "ramGb": 32}
    fixture = _fixture()
    fixture.append(_product("ram-ddr4-32", "ram", 4 * M, memoryType="DDR4", capacityGb=32))
    fixture.append(_product("ram-ddr5-32", "ram", 5 * M, memoryType="DDR5", capacityGb=32))
    builds = generate_builds(fixture, req, [GAME], [], 0.15)
    assert builds
    assert all(b["parts"]["ram"]["capacityGb"] >= 32 for b in builds)
