"""Results-page filters (RAM / monitor quality / frame goal) — the server is
the source of truth for which options a selection may offer.

    filters = {"ram": [16, 32, 64], "res": ["1080p", "1440p"], "target": [0, 60, 144]}

  ram     capacities at or above the highest RECOMMENDED system RAM of the
          selected games / work types (data/requirements.json `rec.ramGb`;
          an entry without a recommended tier falls back to its minimum).
          Steam games resolved live (steam-<id>) use their stored recRamGb.
  res     gaming only (empty for work-only and daily requests, where the
          monitor does not change the result). 1440p is offered only when a
          graphics card in the catalog has the VRAM every selected game needs
          at 1440p.
  target  gaming only. 0 = «بدون هدف» is always first; 60/144/240 only when at
          least one CPU + GPU pair in the catalog reaches that FPS in EVERY
          selected game at the effective resolution.

normalize_request() rewrites a request whose ram/res/target is not allowed:
smallest allowed RAM, 1080p, no target.
"""
from core.datafiles import read_data
from core.domain.fps import predict_game_fps

RAM_OPTIONS = (16, 32, 64)
RES_OPTIONS = ("1080p", "1440p")
TARGET_OPTIONS = (60, 144, 240)


def requirements() -> dict:
    return read_data("requirements.json")


def rec_ram_gb(entry: dict | None) -> int:
    """The RAM number the filter uses: recommended tier, else minimum."""
    if not entry:
        return 0
    tier = entry.get("rec") or entry.get("min") or {}
    return int(tier.get("ramGb") or 0)


def ram_need_gb(games: list[dict], apps: list[dict]) -> tuple[int, list[str]]:
    """Highest recommended RAM over the selection and the ids that set it."""
    reqs = requirements()
    need = 0
    by: list[str] = []
    for w in [*games, *apps]:
        wid = w["id"]
        gb = rec_ram_gb(reqs.get(wid))
        if not gb and w.get("recRamGb"):
            gb = int(w["recRamGb"])  # steam-<id> games: stored Steam recommendation
        if w.get("ramGb") and w.get("weights"):
            # work profiles: the generator never builds below apps.json ramGb,
            # so a lower option would be ignored — never offer it
            gb = max(gb, int(w["ramGb"]))
        if gb > need:
            need, by = gb, [wid]
        elif gb == need and gb:
            by.append(wid)
    return need, by


def allowed_ram(need_gb: int) -> list[int]:
    out = [r for r in RAM_OPTIONS if r >= need_gb]
    return out or [RAM_OPTIONS[-1]]


# (products list, its pairs): the catalog's products list is replaced, never
# changed in place, so its identity is a safe key. Filled when the catalog is
# built (core.domain.catalog) instead of being rebuilt twice per request.
_pairs_memo: tuple = (None, None)


def catalog_pairs(products: list) -> tuple[list[dict], list[dict]]:
    global _pairs_memo
    memo = _pairs_memo
    if memo[0] is products:
        return memo[1]
    pairs = _catalog_pairs(products)
    _pairs_memo = (products, pairs)
    return pairs


def _catalog_pairs(products: list) -> tuple[list[dict], list[dict]]:
    chips: dict[str, dict] = {}
    cpus: dict[str, dict] = {}
    for p in products:
        if p.get("best") is None:
            continue
        if p["category"] == "gpu" and p.get("gpuChip") and not p["gpuChip"]["legacy"]:
            chips[p["gpuChip"]["id"]] = p["gpuChip"]
        elif p["category"] == "cpu" and p.get("cpuModel") and not p["cpuModel"]["legacy"]:
            cpus[p["cpuModel"]["id"]] = p["cpuModel"]
    return list(chips.values()), list(cpus.values())


def allowed_res(products: list, games: list[dict]) -> list[str]:
    if not games:
        return []
    chips, _ = catalog_pairs(products)
    need = max(g["vramNeedGb"]["1440p"] for g in games)
    out = ["1080p"]
    if any((c.get("vramGb") or 0) >= need for c in chips):
        out.append("1440p")
    return out


def best_reachable_fps(products: list, games: list[dict], res: str) -> int:
    """max over catalog CPU+GPU pairs of (min FPS over the selected games)."""
    chips, cpus = catalog_pairs(products)
    best = 0
    for chip in chips:
        for cpu in cpus:
            worst = min(predict_game_fps(chip, cpu, g, res, 0.0)["fps"] for g in games)
            best = max(best, worst)
    return best


def allowed_targets(products: list, games: list[dict], res: str) -> tuple[list[int], int]:
    if not games:
        return [], 0
    reach = best_reachable_fps(products, games, res)
    return [0, *[t for t in TARGET_OPTIONS if t <= reach]], reach


def compute_filters(products: list, req: dict, games: list[dict], apps: list[dict]) -> dict:
    """Filters for the request plus the effective (normalised) values.

    Returns {"filters": {...}, "ramNeedGb": int, "ramNeedBy": [ids],
             "effective": {"ramGb", "resolution", "targetFps"}}.
    """
    daily = req.get("usage") == "daily"
    if daily:
        need, by = 0, []
    else:
        need, by = ram_need_gb(games, apps)
    ram = allowed_ram(need)

    res = [] if daily else allowed_res(products, games)
    eff_res = req["resolution"] if req["resolution"] in (res or ["1080p"]) else "1080p"

    if daily:
        targets, reach = [], 0
    else:
        targets, reach = allowed_targets(products, games, eff_res)
    target = req.get("targetFps")
    if target and (not games or target > reach):
        target = None

    current_ram = req.get("ramGb") or (32 if req.get("ram32") else 16)
    eff_ram = current_ram if current_ram in ram else ram[0]
    return {
        "filters": {"ram": ram, "res": res, "target": targets},
        "ramNeedGb": need,
        "ramNeedBy": by,
        "effective": {"ramGb": eff_ram, "resolution": eff_res, "targetFps": target},
    }
