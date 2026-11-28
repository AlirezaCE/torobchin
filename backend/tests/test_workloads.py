"""Workload registry (plan §8.1): the four kinds of id, invalid ids,
benchmarked_games, and the /api/meta payload."""
import pytest

from core.domain.workloads import _merge_fps, benchmarked_games, meta, resolve_game, tier_ids
from core.models import GameProfile


@pytest.fixture
def steam_profile(db):
    return GameProfile.objects.create(
        id="steam-1091500", steam_appid=1091500, name="Cyberpunk 2077",
        tier="tier-aaa-heavy", status="ok", rec_gpu_perf=79.3,
        rec_vram_gb=8, rec_ram_gb=16,
    )


def test_resolve_benchmarked_game_unchanged():
    g = resolve_game("warzone")
    assert g is not None
    # measured on the reference card (ComputerBase, Call of Duty: Black Ops 6)
    assert g["gpuRefFps"] == {"1080p": 102, "1440p": 40}
    assert g["cpuRefFps"] == {"1080p": 150, "1440p": 150}
    assert g["approx"] is False
    assert "tier" not in g


def test_resolve_curated_tiered_game():
    g = resolve_game("pubg")
    assert g is not None
    assert g["nameFa"] == "پابجی"
    assert g["tier"] == "tier-online"
    assert g["approx"] is True
    # numbers come from the tier record (predict_game_fps shape)
    tier = resolve_game("tier-online")
    assert g["gpuRefFps"] == tier["gpuRefFps"]
    assert g["cpuRefFps"] == tier["cpuRefFps"]


def test_resolve_tier_directly():
    g = resolve_game("tier-aaa-heavy")
    assert g is not None
    assert g["id"] == "tier-aaa-heavy"
    assert g["approx"] is True
    assert "gpuRefFps" in g and "cpuRefFps" in g and "vramNeedGb" in g


def test_resolve_steam_profile(db, steam_profile):
    g = resolve_game("steam-1091500")
    assert g is not None
    assert g["tier"] == "tier-aaa-heavy"
    assert g["approx"] is True
    assert g["vramNeedGb"]["1080p"] == 10  # max(tier 10, rec 8)


def test_resolve_steam_unparsed_returns_none(db):
    GameProfile.objects.create(
        id="steam-730", steam_appid=730, name="Counter-Strike 2",
        tier=None, status="unparsed",
    )
    assert resolve_game("steam-730") is None


def test_resolve_missing_steam_profile_returns_none(db):
    assert resolve_game("steam-999999") is None


def test_resolve_invalid_id():
    assert resolve_game("not-a-game") is None
    assert resolve_game("") is None


def test_benchmarked_games_only_five_with_numbers():
    bench = benchmarked_games()
    assert {g["id"] for g in bench} == {"cs2", "warzone", "eafc", "gta5", "cyberpunk"}
    assert all("gpuRefFps" in g for g in bench)


def test_tiered_game_uses_its_measured_numbers_rest_from_tier():
    """A measured FPS for one game of a tier (ComputerBase, RTX 4060 / Core
    i5-12400) is used for that game and resolution only; every other number of
    the tiered record still comes from its tier, and the record stays approx."""
    heavy = resolve_game("tier-aaa-heavy")
    hogwarts = resolve_game("hogwarts")
    assert hogwarts["gpuRefFps"]["1080p"] == 45
    assert hogwarts["gpuRefFps"]["1440p"] == heavy["gpuRefFps"]["1440p"]
    assert hogwarts["cpuRefFps"] == heavy["cpuRefFps"]
    assert hogwarts["tier"] == "tier-aaa-heavy" and hogwarts["approx"] is True

    wukong = resolve_game("blackmyth")
    assert wukong["gpuRefFps"] == {"1080p": 27, "1440p": 22}

    rdr2, aaa = resolve_game("rdr2"), resolve_game("tier-aaa")
    assert rdr2["cpuRefFps"]["1080p"] == 114
    assert rdr2["gpuRefFps"] == aaa["gpuRefFps"]

    valorant = resolve_game("valorant")
    assert valorant["cpuRefFps"]["1080p"] == 628
    assert valorant["gpuRefFps"] == resolve_game("tier-esports")["gpuRefFps"]


def test_merge_fps_handles_partial_and_missing_overrides():
    assert _merge_fps({"1080p": 80, "1440p": 55}, None) == {"1080p": 80, "1440p": 55}
    assert _merge_fps({"1080p": 80, "1440p": 55}, {"1080p": 45}) == {"1080p": 45, "1440p": 55}
    # a value for a resolution the tier does not have is ignored
    assert _merge_fps({"1080p": 80}, {"1440p": 1}) == {"1080p": 80}


def test_meta_lists_games_and_tiers():
    m = meta()
    ids = [g["id"] for g in m["games"]]
    assert ids[:5] == ["cs2", "warzone", "eafc", "gta5", "cyberpunk"]
    pubg = next(g for g in m["games"] if g["id"] == "pubg")
    assert pubg["tier"] == "tier-online"
    assert pubg["popularIr"] is True
    assert [t["id"] for t in m["gameTiers"]] == tier_ids()
    assert len(m["gameTiers"]) == 4
