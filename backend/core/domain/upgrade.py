"""Port of src/lib/domain/upgrade.ts."""
from core.datafiles import read_data
from core.domain.compat import cooler_fits_cpu, needs_cooler
from core.domain.explain_template import upgrade_facts, upgrade_template
from core.domain.fps import fps_error_margin, mean_fps, overall_limiter, predict_game_fps
from core.domain.generator import hard_constraints
from core.domain.psu import required_psu_w
from core.domain.recommend import part_row
from core.domain.selection import cheapest, sorted_categories
from core.domain.workload_score import app_score, game_score
from core.domain.workloads import resolve_apps, resolve_games
from core.fa import fa
from core.format_fa import js_round, to_fa_digits


# Internal warning codes. Warnings travel as (code, text) pairs inside this
# module so the "both" option can drop its parts' own PSU warnings by CODE
# (not by the Persian wording); the response still carries only the texts.
W_PSU_ADDED = "psu-added"
W_PSU_ASSUMED = "psu-assumed"
W_CASE_UNKNOWN = "case-unknown"
W_BIOS = "bios"
W_COOLER = "cooler"
W_RAM_REPLACED = "ram-replaced"
W_RAM_LOW = "ram-low"


def _texts(warnings: list[tuple[str, str]]) -> list[str]:
    return [text for _code, text in warnings]


def gpu_meets_app_limits(chip: dict, limits: dict) -> bool:
    """The apps' hard GPU limits (generator.hard_constraints: min VRAM, a
    required vendor) — the same rule the build generator applies."""
    return (chip.get("vramGb") or 0) >= limits["vramMin"] and (
        limits["requiredVendor"] is None or chip.get("vendor") == limits["requiredVendor"]
    )


class UnknownPartId(ValueError):
    """cpuId / gpuChipId not in cpus.json / gpu-chips.json (the request schema
    rejects these first; this is defence in depth -> 400, never a fallback)."""


def run_upgrade(req: dict) -> dict:
    from core.domain.catalog import get_catalog

    catalog = get_catalog()
    chips = read_data("gpu-chips.json")
    cpus = [{**c, "memorySupport": ",".join(c["memorySupport"])} for c in read_data("cpus.json")]
    margin = fps_error_margin()
    selected_games = resolve_games(req["games"])
    selected_apps = resolve_apps(req.get("apps") or [])
    use_apps = bool(selected_apps)

    current_cpu = next((c for c in cpus if c["id"] == req["cpuId"]), None)
    current_gpu = next((c for c in chips if c["id"] == req["gpuChipId"]), None)
    if current_cpu is None or current_gpu is None:
        raise UnknownPartId(f"unknown cpuId/gpuChipId: {req['cpuId']!r}/{req['gpuChipId']!r}")

    psu_w = req["psuW"] if req["psuW"] is not None else 450
    psu_assumed = req["psuW"] is None
    base_warnings: list[tuple[str, str]] = [(W_PSU_ASSUMED, fa["upgrade"]["warn"]["psuAssumed"])] if psu_assumed else []
    # the apps' hard limits (min VRAM / required GPU vendor) filter the GPU
    # candidates like they filter build GPUs; games add no hard GPU limit
    # (vramMin 0, no vendor), so games-only upgrades are unchanged
    limits = hard_constraints({"ram32": False, "ramGb": None}, [], selected_apps)
    ram_need = max((a.get("ramGb") or 0 for a in selected_apps), default=0)
    if ram_need and req["ramGb"] < ram_need:
        need_app = next(a for a in selected_apps if (a.get("ramGb") or 0) == ram_need)
        base_warnings.append((W_RAM_LOW, fa["upgrade"]["warn"]["ramLow"](
            to_fa_digits(req["ramGb"]), need_app["nameFa"], to_fa_digits(ram_need),
        )))

    def predict(gpu: dict, cpu: dict) -> list:
        return [
            {"gameId": g["id"], "nameFa": g["nameFa"], **predict_game_fps(gpu, cpu, g, req["resolution"], margin)}
            for g in selected_games
        ]

    def app_rows(gpu: dict, cpu: dict) -> list:
        return [
            {"appId": a["id"], "nameFa": a["nameFa"], **app_score(a, gpu, cpu)}
            for a in selected_apps
        ]

    def score_of(gpu: dict, cpu: dict):
        """(per_game, per_app, score, limiter) for one gpu+cpu pair. Games-only
        keeps the exact old mean-FPS score; with apps the score is the mean of
        Amdahl app scores + 100-anchored game scores (index scale)."""
        per_game = predict(gpu, cpu)
        per_app = app_rows(gpu, cpu)
        if use_apps:
            parts = [pa["score"] for pa in per_app] + [
                game_score(g, pg["fps"], req["resolution"])
                for g, pg in zip(selected_games, per_game)
            ]
            score = sum(parts) / len(parts) if parts else 0
        else:
            score = mean_fps([p["fps"] for p in per_game])
        limiter = overall_limiter([p["limiter"] for p in per_game] + [pa["limiter"] for pa in per_app])
        return per_game, per_app, score, limiter

    old_per_game, old_per_app, old_score, old_limiter = score_of(current_gpu, current_cpu)
    old_app_by_id = {pa["appId"]: pa for pa in old_per_app}

    with_best = [p for p in catalog["products"] if p.get("best") is not None]
    # price-sorted (stable) per category — cheapest() is a first-match scan
    cats = sorted_categories(catalog["products"], catalog.get("byPrice"))
    mobos = cats.get("motherboard", [])
    rams = cats.get("ram", [])
    psus = cats.get("psu", [])
    coolers = cats.get("cooler", [])
    gpu_products = [p for p in with_best if p["category"] == "gpu" and p.get("gpuChip") and not p["gpuChip"]["legacy"]]
    cpu_products = [p for p in with_best if p["category"] == "cpu" and p.get("cpuModel") and not p["cpuModel"]["legacy"]]

    def metrics(cost: float, new_score: float) -> dict:
        # guards: a zero current score or a zero cost would divide by zero
        gain_pct = (new_score - old_score) / old_score * 100 if old_score > 0 else 0.0
        return {"gainPct": gain_pct, "gainPerMillion": gain_pct / (cost / 1_000_000) if cost > 0 else 0.0}

    candidates: list[dict] = []

    # --- A: GPU only ---
    a_candidates: list[dict] = []
    for gpu in gpu_products:
        chip = gpu["gpuChip"]
        if chip["perfIndex"] <= current_gpu["perfIndex"]:
            continue
        if not gpu_meets_app_limits(chip, limits):
            continue
        if req["caseMaxGpuMm"] is not None and (gpu.get("lengthMm") or 0) > req["caseMaxGpuMm"]:
            continue
        warnings: list[tuple[str, str]] = []
        if req["caseMaxGpuMm"] is None and (gpu.get("lengthMm") or 0) > 300:
            warnings.append((W_CASE_UNKNOWN, fa["upgrade"]["warn"]["caseUnknown"](to_fa_digits(gpu.get("lengthMm") or 0))))
        need = required_psu_w(current_cpu["powerW"], chip["boardPowerW"])
        psu = None
        if need > psu_w:
            psu = cheapest(psus, lambda p: (p.get("watt") or 0) >= need)
            if psu is None:
                continue
            warnings.append((W_PSU_ADDED, fa["upgrade"]["warn"]["psuAdded"](to_fa_digits(need))))
        parts = [p for p in (gpu, psu) if p is not None]
        cost = sum(p["best"]["priceToman"] for p in parts)
        _, _, new_score, _ = score_of(chip, current_cpu)
        m = metrics(cost, new_score)
        a_candidates.append({
            "kind": "gpu", "gpuProduct": gpu, "cpuProduct": None, "mobo": None, "ram": None,
            "cooler": None, "psu": psu, "warnings": warnings, "cost": cost, **m,
        })

    # --- B: CPU (drop-in or platform) ---
    b_candidates: list[dict] = []
    for cpu in cpu_products:
        cpu_model = cpu["cpuModel"]
        if cpu_model["gamingIndex"] <= current_cpu["gamingIndex"]:
            continue
        warnings: list[tuple[str, str]] = []
        mobo = None
        ram = None
        cooler = None
        if cpu_model["socket"] == current_cpu["socket"] and req["ramType"] in cpu_model["memorySupport"].split(","):
            if cpu_model["socket"] == "AM4":
                warnings.append((W_BIOS, fa["upgrade"]["warn"]["bios"]))
            if cpu_model["powerW"] > 125:
                warnings.append((W_COOLER, fa["upgrade"]["warn"]["cooler"]))
        else:
            # platform upgrade
            matx = cheapest(
                mobos,
                lambda m: m.get("socket") == cpu_model["socket"] and m.get("memoryType") == req["ramType"] and m.get("formFactor") == "mATX",
            )
            mobo = matx or cheapest(mobos, lambda m: m.get("socket") == cpu_model["socket"] and m.get("memoryType") == req["ramType"])
            if mobo is None:
                mobo = cheapest(mobos, lambda m: m.get("socket") == cpu_model["socket"])
                if mobo is not None:
                    ram = cheapest(rams, lambda r: r.get("memoryType") == mobo.get("memoryType") and (r.get("capacityGb") or 0) >= max(16, req["ramGb"]))
                    warnings.append((W_RAM_REPLACED, fa["upgrade"]["warn"]["ramReplaced"]))
            if mobo is None:
                continue
            if ram is None and mobo.get("memoryType") != req["ramType"]:
                # socket exists but not with the user's ram type and no fallback found
                continue
        if needs_cooler(cpu, cpu_model):
            cooler = cheapest(coolers, lambda c: cooler_fits_cpu(c, cpu_model))
            if cooler is None:
                continue
        need = required_psu_w(cpu_model["powerW"], current_gpu["boardPowerW"])
        psu = None
        if need > psu_w:
            psu = cheapest(psus, lambda p: (p.get("watt") or 0) >= need)
            if psu is None:
                continue
            warnings.append((W_PSU_ADDED, fa["upgrade"]["warn"]["psuAdded"](to_fa_digits(need))))
        kind = "platform" if mobo else "cpu"
        parts = [p for p in (cpu, mobo, ram, cooler, psu) if p is not None]
        cost = sum(p["best"]["priceToman"] for p in parts)
        _, _, new_score, _ = score_of(current_gpu, cpu_model)
        m = metrics(cost, new_score)
        b_candidates.append({
            "kind": kind, "gpuProduct": None, "cpuProduct": cpu, "mobo": mobo, "ram": ram,
            "cooler": cooler, "psu": psu, "warnings": warnings, "cost": cost, **m,
        })

    # --- C: both (top 8 of A x top 8 of B by gainPerMillion) ---
    top_a = sorted(a_candidates, key=lambda c: -c["gainPerMillion"])[:8]
    top_b = sorted(b_candidates, key=lambda c: -c["gainPerMillion"])[:8]
    c_candidates: list[dict] = []
    for a in top_a:
        for b in top_b:
            new_gpu = a["gpuProduct"]
            new_cpu = b["cpuProduct"]
            # each part's own PSU warning is replaced by the pair's PSU check below
            warnings = (
                [w for w in a["warnings"] if w[0] != W_PSU_ADDED]
                + [w for w in b["warnings"] if w[0] != W_PSU_ADDED]
            )
            need = required_psu_w(new_cpu["cpuModel"]["powerW"], new_gpu["gpuChip"]["boardPowerW"])
            psu = None
            if need > psu_w:
                psu = cheapest(psus, lambda p: (p.get("watt") or 0) >= need)
                if psu is None:
                    continue
                warnings.append((W_PSU_ADDED, fa["upgrade"]["warn"]["psuAdded"](to_fa_digits(need))))
            parts = [p for p in (new_gpu, new_cpu, b["mobo"], b["ram"], b["cooler"], psu) if p is not None]
            cost = sum(p["best"]["priceToman"] for p in parts)
            _, _, new_score, _ = score_of(new_gpu["gpuChip"], new_cpu["cpuModel"])
            m = metrics(cost, new_score)
            c_candidates.append({
                "kind": "both", "gpuProduct": new_gpu, "cpuProduct": new_cpu, "mobo": b["mobo"],
                "ram": b["ram"], "cooler": b["cooler"], "psu": psu, "warnings": warnings, "cost": cost, **m,
            })

    candidates += a_candidates + b_candidates + c_candidates

    # --- filter by budget + meaningful gain ---
    kept = [c for c in candidates if c["cost"] <= req["budgetToman"] and c["gainPct"] >= 10]

    # results = top 3 by gainPerMillion + the max-gain candidate (if not already included)
    sorted_kept = sorted(kept, key=lambda c: -c["gainPerMillion"])
    top = sorted_kept[:3]
    max_gain = sorted(kept, key=lambda c: -c["gainPct"])[0] if kept else None
    selected = list(top)
    has_max_gain = False
    if max_gain is not None:
        if not any(x is max_gain for x in top):
            selected.append(max_gain)
        has_max_gain = any(x is max_gain for x in selected)

    is_sample = False
    results: list[dict] = []
    for i, c in enumerate(selected):
        gpu = c["gpuProduct"]
        cpu = c["cpuProduct"]
        new_gpu_spec = gpu["gpuChip"] if gpu else current_gpu
        new_cpu_spec = cpu["cpuModel"] if cpu else current_cpu
        new_per_game, new_per_app, new_score, _ = score_of(new_gpu_spec, new_cpu_spec)
        parts = []
        if gpu:
            parts.append(part_row("gpu", gpu))
        if cpu:
            parts.append(part_row("cpu", cpu))
        if c["mobo"]:
            parts.append(part_row("motherboard", c["mobo"]))
        if c["ram"]:
            parts.append(part_row("ram", c["ram"]))
        if c["cooler"]:
            parts.append(part_row("cooler", c["cooler"]))
        if c["psu"]:
            parts.append(part_row("psu", c["psu"]))
        for p in (gpu, cpu, c["mobo"], c["ram"], c["cooler"], c["psu"]):
            if p and p.get("best") and p["best"].get("shopIsSample") and p["best"].get("shopId") != "estimated":
                is_sample = True
        gpu_name = ((gpu.get("gpuChip") or {}).get("name") or gpu["name"]) if gpu else None
        cpu_name = ((cpu.get("cpuModel") or {}).get("name") or cpu["name"]) if cpu else None
        if c["kind"] == "gpu" and gpu_name:
            title = f"{fa['upgrade']['kind']['gpu']} → {gpu_name}"
        elif c["kind"] in ("cpu", "platform") and cpu_name:
            title = f"{fa['upgrade']['kind'][c['kind']]} → {cpu_name}"
        else:
            title = f"{fa['upgrade']['kind']['both']} → {gpu_name} + {cpu_name}"
        is_max = has_max_gain and c is max_gain
        per_app_rows = [
            {
                "appId": pa["appId"], "nameFa": pa["nameFa"],
                "oldScore": js_round(old_app_by_id[pa["appId"]]["score"] * 10) / 10 if pa["appId"] in old_app_by_id else None,
                "newScore": js_round(pa["score"] * 10) / 10,
                "limiter": pa["limiter"],
            }
            for pa in new_per_app
        ]
        app_names = "، ".join(pa["nameFa"] for pa in new_per_app)
        facts = {
            "cardId": f"upgrade-{c['kind']}-{i}",
            **upgrade_facts({
                "kind": c["kind"],
                "costToman": c["cost"],
                "gpu": gpu_name,
                "cpu": cpu_name,
                "games": [
                    {"name": pg["nameFa"], "oldFps": old_per_game[j]["fps"], "newFps": pg["fps"]}
                    for j, pg in enumerate(new_per_game)
                ],
                "apps": (
                    [{"name": pa["nameFa"], "oldScore": pa["oldScore"], "newScore": pa["newScore"]} for pa in per_app_rows]
                    if use_apps
                    else None
                ),
                "oldAvgFps": old_score,
                "newAvgFps": new_score,
                "gainPct": c["gainPct"],
                "gainPerMillion": c["gainPerMillion"],
                "oldLimiter": old_limiter,
            }),
        }
        explanation = upgrade_template({
            "costToman": c["cost"],
            "games": new_per_game,
            "appNames": app_names,
            "gainPct": c["gainPct"],
            "oldAvgFps": old_score,
            "newAvgFps": new_score,
            "oldLimiter": old_limiter,
            "kind": c["kind"],
        })
        results.append({
            "id": f"upgrade-{c['kind']}-{i}",
            "kind": c["kind"],
            "title": title,
            "costToman": c["cost"],
            "gainPct": c["gainPct"],
            "gainPerMillion": c["gainPerMillion"],
            "perGame": [
                {
                    **({"approx": True} if pg.get("approx") else {}),
                    "gameId": pg["gameId"], "nameFa": pg["nameFa"],
                    "oldFps": old_per_game[j]["fps"], "newFps": pg["fps"],
                    "limiter": pg["limiter"], "vramShort": pg["vramShort"],
                }
                for j, pg in enumerate(new_per_game)
            ],
            **({"perApp": per_app_rows} if use_apps else {}),
            "parts": parts,
            "warnings": _texts([*base_warnings, *c["warnings"]]),
            "explanation": explanation,
            "facts": facts,
            "maxGain": is_max,
        })

    return {
        "input": req,
        "dataStatus": {**catalog["dataStatus"], "isSample": is_sample},
        "current": {
            "perGame": old_per_game,
            **({"perApp": [
                {"appId": pa["appId"], "nameFa": pa["nameFa"], "score": js_round(pa["score"] * 10) / 10}
                for pa in old_per_app
            ]} if use_apps else {}),
            "score": js_round(old_score * 10) / 10,
            "limiter": old_limiter,
        },
        "results": results,
    }
