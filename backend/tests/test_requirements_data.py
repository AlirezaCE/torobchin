"""data/requirements.json must cover every selectable workload: all games in
games.json, all demand tiers in game-tiers.json and all work types in apps.json
(the results-page RAM filter reads rec.ramGb from it)."""
from core.datafiles import read_data


def _ids() -> list[str]:
    return (
        [g["id"] for g in read_data("games.json")]
        + [t["id"] for t in read_data("game-tiers.json")]
        + [a["id"] for a in read_data("apps.json")["profiles"]]
    )


def test_every_game_tier_and_work_type_has_requirements():
    reqs = read_data("requirements.json")
    missing = [i for i in _ids() if i not in reqs]
    assert not missing, f"requirements.json has no entry for: {missing}"


def test_entries_are_well_formed():
    reqs = read_data("requirements.json")
    for wid, e in reqs.items():
        assert e.get("source"), wid
        assert e.get("fetchedAt"), wid
        assert e.get("min") or e.get("rec"), wid
        for tier in ("min", "rec"):
            t = e.get(tier)
            if t is None:
                continue
            assert {"cpu", "gpu", "ramGb", "storageGb"} <= set(t), (wid, tier)
            assert isinstance(t["ramGb"], int) and t["ramGb"] > 0, (wid, tier)
