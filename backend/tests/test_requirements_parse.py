"""Steam requirements parser (plan §7.3) against saved appdetails fixtures.
No test touches the network."""
import json
from pathlib import Path

import pytest

from core.requirements.parse import parse_requirements

FIXTURES = Path(__file__).parent / "fixtures" / "steam"


def _load_by(name: str) -> dict:
    data = json.loads((FIXTURES / f"{name}.json").read_text(encoding="utf-8"))
    return next(iter(data.values()))["data"]


def test_pubg_mean_over_options_and_tier_online():
    parsed = parse_requirements(_load_by("pubg")["pc_requirements"])
    assert parsed["status"] == "ok"
    # real PassMark values: gtx-1060=51, rx-580=45 -> mean 48 (< tier-online cap 50)
    assert parsed["rec_gpu_perf"] == pytest.approx(48)
    assert parsed["tier"] == "tier-online"
    assert parsed["rec_vram_gb"] == 4  # max(3, 4)
    assert parsed["rec_ram_gb"] == 16
    assert parsed["storage_gb"] == 40
    assert parsed["used_minimum"] is False
    assert "GTX 1060" in parsed["rec_gpu_text"]


def test_cyberpunk_or_separator_and_heavy_tier():
    parsed = parse_requirements(_load_by("cyberpunk")["pc_requirements"])
    assert parsed["status"] == "ok"
    # rtx-2060-super=84, rx-5700-xt=82, arc-a770=69 -> mean 78.3 -> no cap -> heavy
    assert parsed["rec_gpu_perf"] == pytest.approx((84 + 82 + 69) / 3)
    assert parsed["tier"] == "tier-aaa-heavy"
    assert parsed["rec_vram_gb"] is None  # the line names no VRAM sizes
    assert parsed["rec_ram_gb"] == 16


def test_cs2_unparsed_and_minimum_fallback():
    parsed = parse_requirements(_load_by("cs2")["pc_requirements"])
    assert parsed["status"] == "unparsed"
    assert parsed["tier"] is None
    assert parsed["rec_gpu_perf"] is None
    assert parsed["used_minimum"] is True  # recommended section was empty


def test_gta5_old_recommended_lands_in_esports():
    parsed = parse_requirements(_load_by("gta5")["pc_requirements"])
    assert parsed["status"] == "ok"
    assert parsed["rec_gpu_perf"] == pytest.approx(21)  # gtx-660 only (real PassMark)
    assert parsed["tier"] == "tier-esports"
    assert parsed["rec_vram_gb"] == 2


def test_blackmyth_chip_catalog_wins_and_heavy():
    parsed = parse_requirements(_load_by("blackmyth")["pc_requirements"])
    assert parsed["status"] == "ok"
    # rtx-4060=100 (gpu-chips.json), rx-7700-xt=145 (gpu-chips.json)
    assert parsed["rec_gpu_perf"] == pytest.approx(122.5)
    assert parsed["tier"] == "tier-aaa-heavy"
    assert parsed["rec_ram_gb"] == 32
    assert parsed["rec_vram_gb"] is None  # no GB sizes in the GPU line
    assert parsed["storage_gb"] == 130


def test_valheim_vega_family():
    parsed = parse_requirements(_load_by("valheim")["pc_requirements"])
    assert parsed["status"] == "ok"
    # rtx-2060=70 (gpu-chips perfIndex wins), vega-56=66 (legacy table)
    assert parsed["rec_gpu_perf"] == pytest.approx(68)
    assert parsed["tier"] == "tier-aaa"


def test_used_minimum_multiplies_1_6():
    html = ("<ul><li><strong>Processor:</strong> Quad Core</li>"
            "<li><strong>Memory:</strong> 8 GB RAM</li>"
            "<li><strong>Graphics:</strong> NVIDIA GeForce GTX 970 4GB</li>"
            "<li><strong>Storage:</strong> 30 GB available space</li></ul>")
    parsed = parse_requirements({"minimum": html, "recommended": ""})
    assert parsed["used_minimum"] is True
    assert parsed["rec_gpu_perf"] == pytest.approx(50 * 1.6)  # gtx-970=50 (real) -> 80 -> heavy
    assert parsed["tier"] == "tier-aaa-heavy"


def test_empty_requirements():
    parsed = parse_requirements({})
    assert parsed["status"] == "unparsed"
    assert parsed["tier"] is None
    assert parsed["used_minimum"] is False
