"""Port of src/lib/domain/generator.ts + phase-2 workload constraints/scoring.

Hard constraints (plan §8.2): ram_min covers the request (ram32/ramGb) and the
apps' minimum ram plus steam games' recommended ram (capped at 32); vram_min
and ssd_min come from the apps only (games keep the soft ×0.8 penalty);
gpuVendor mode "require" removes other vendors entirely.

Scoring (plan §8.3): games-only builds keep the exact old mean-FPS score.
When at least one app is selected the build score is the mean of Amdahl app
scores and 100-anchored game scores (scoreKind "index").

Speed (output unchanged): inside one generate_builds call the PSU pick is
memoised by required wattage and the case pick by (board form factor, GPU
length, cooler height or none) — exactly the inputs of the predicates, so the
first-match scan over the same price-sorted list returns the same product.
The CPU platforms (board + RAM + cooler per CPU) depend only on the catalog
and the RAM minimum, so they are memoised per catalog (identity of its
`byPrice` dict) and RAM minimum. No dominated-product pruning: it could change
which of two equal-score builds wins a tie, so it is left out.
"""
import threading
from core.domain.compat import cooler_fits_case, cooler_fits_cpu, gpu_fits_case, mobo_fits_case, needs_cooler
from core.domain.fps import mean_fps, overall_limiter, predict_game_fps
from core.domain.psu import required_psu_w
from core.domain.selection import cheapest, cheapest_platform, sorted_categories
from core.domain.workload_score import app_score, game_score


def hard_constraints(req: dict, games: list, apps: list, daily: bool = False) -> dict:
    """The request's hard limits (plan §8.2) — shared with the swap-a-part
    endpoints (core.domain.custom) so a swapped build keeps them."""
    if daily:
        return {
            "ramMinGb": max(16, req.get("ramGb") or 0, 32 if req.get("ram32") else 0),
            "vramMin": 0, "requiredVendor": None, "ssdMin": DAILY_SSD_TOLERANCE_GB,
        }
    ram_terms = [16]
    if req["ram32"]:
        ram_terms.append(32)
    if req.get("ramGb"):
        ram_terms.append(req["ramGb"])
    ram_terms += [a["ramGb"] for a in apps]
    if games:
        ram_terms.append(min(32, max((g.get("recRamGb") or 0) for g in games)))
    return {
        "ramMinGb": max(ram_terms),
        "vramMin": max([a.get("minVramGb") or 0 for a in apps], default=0),
        "requiredVendor": next(
            (a["gpuVendor"]["vendor"] for a in apps if (a.get("gpuVendor") or {}).get("mode") == "require"),
            None,
        ),
        "ssdMin": max([500] + [a.get("minSsdGb") or 0 for a in apps]),
    }


def selected_games_of(req: dict, games: list) -> list:
    games_by_id = {g["id"]: g for g in games}
    return [games_by_id[gid] for gid in req["games"] if gid in games_by_id]


def generate_builds(products: list, req: dict, games: list, apps: list, margin: float,
                    by_price_cat: dict | None = None) -> list:
    """`by_price_cat` = catalog["byPrice"] (priced products per category,
    cheapest first); computed from `products` when not given."""
    with_best = [p for p in products if p.get("best") is not None]
    cats = sorted_categories(products, by_price_cat)

    # --- hard constraints ---
    hc = hard_constraints(req, games, apps)
    ram_min_gb = hc["ramMinGb"]
    vram_min = hc["vramMin"]
    required_vendor = hc["requiredVendor"]
    ssd_min = hc["ssdMin"]

    # price-sorted (stable) — cheapest() is a first-match scan
    mobos = cats.get("motherboard", [])
    rams = cats.get("ram", [])
    psus = cats.get("psu", [])
    cases = cats.get("case", [])
    coolers = cats.get("cooler", [])
    ssds = cats.get("ssd", [])
    # GPUs / CPUs are iterated in catalog order (not by price)
    gpus = [
        p for p in with_best
        if p["category"] == "gpu" and p.get("gpuChip") and not p["gpuChip"]["legacy"]
        and (p["gpuChip"]["vramGb"] or 0) >= vram_min
        and (required_vendor is None or p["gpuChip"]["vendor"] == required_vendor)
    ]
    cpus = [p for p in with_best if p["category"] == "cpu" and p.get("cpuModel") and not p["cpuModel"]["legacy"]]

    ssd = cheapest(ssds, lambda p: (p.get("capacityGb") or 0) >= ssd_min)
    if ssd is None:
        return []

    selected_games = selected_games_of(req, games)

    platforms = _platforms(cpus, mobos, rams, coolers, ram_min_gb, by_price_cat)

    psu_for: dict = {}  # required watts -> cheapest PSU (or None)
    case_for: dict = {}  # (form factor, gpu length, cooler height | None) -> cheapest case (or None)
    builds: list[dict] = []
    for gpu in gpus:
        chip = gpu["gpuChip"]
        gpu_len = gpu.get("lengthMm") or 0
        for platform in platforms:
            cpu_model = platform["cpu"]["cpuModel"]
            need = required_psu_w(cpu_model["powerW"], chip["boardPowerW"])
            if need in psu_for:
                psu = psu_for[need]
            else:
                psu = psu_for[need] = cheapest(psus, lambda p: (p.get("watt") or 0) >= need)
            if psu is None:
                continue
            mobo, cooler = platform["mobo"], platform["cooler"]
            ckey = (mobo.get("formFactor") or "", gpu_len, None if cooler is None else (cooler.get("heightMm") or 0))
            if ckey in case_for:
                kase = case_for[ckey]
            else:
                kase = case_for[ckey] = cheapest(
                    cases,
                    lambda c: (
                        mobo_fits_case(mobo, c)
                        and gpu_fits_case(gpu, c)
                        and (cooler is None or cooler_fits_case(cooler, c))
                    ),
                )
            if kase is None:
                continue

            parts = {
                "cpu": platform["cpu"],
                "cooler": platform["cooler"],
                "mobo": platform["mobo"],
                "ram": platform["ram"],
                "gpu": gpu,
                "ssd": ssd,
                "psu": psu,
                "case": kase,
            }
            builds.append(score_build(
                parts, need, req, selected_games, apps, margin, f"{gpu['id']}|{platform['cpu']['id']}",
            ))
    return builds


# (catalog byPrice dict, {ram_min_gb: platforms}) — only for the catalog's own
# lists (callers that pass no `by_price_cat` build theirs per call)
_platform_memo: tuple = (None, {})
_platform_lock = threading.Lock()


def _platforms(cpus: list, mobos: list, rams: list, coolers: list, ram_min_gb: int,
               by_price_cat: dict | None) -> list[dict]:
    """[{cpu, mobo, ram, cooler}] — the cheapest board + RAM (+ cooler when the
    box has none) per CPU, in CPU order; CPUs without one are skipped."""
    if by_price_cat is not None:
        memo_src, memo = _platform_memo
        if memo_src is by_price_cat and ram_min_gb in memo:
            return memo[ram_min_gb]
    platforms: list[dict] = []
    for cpu in cpus:
        cpu_model = cpu["cpuModel"]
        best_option = cheapest_platform(cpu_model, mobos, rams, ram_min_gb)
        if best_option is None:
            continue  # no compatible mobo+ram -> skip CPU
        cooler = None
        if needs_cooler(cpu, cpu_model):
            cooler = cheapest(coolers, lambda c: cooler_fits_cpu(c, cpu_model))
            if cooler is None:
                continue  # cooler needed but none -> skip CPU
        platforms.append({"cpu": cpu, "mobo": best_option["mobo"], "ram": best_option["ram"], "cooler": cooler})
    if by_price_cat is not None:
        _remember_platforms(by_price_cat, ram_min_gb, platforms)
    return platforms


def _remember_platforms(by_price_cat: dict, ram_min_gb: int, platforms: list) -> None:
    global _platform_memo
    with _platform_lock:
        src, memo = _platform_memo
        if src is not by_price_cat:
            memo = {}
            _platform_memo = (by_price_cat, memo)
        memo[ram_min_gb] = platforms


def score_build(parts: dict, need: int, req: dict, selected_games: list, apps: list, margin: float,
                build_id: str) -> dict:
    """Total, per-game FPS, per-app scores, score and limiter of one complete
    gaming/work build (`parts` keys: cpu cooler mobo ram gpu ssd psu case)."""
    chip = parts["gpu"]["gpuChip"]
    cpu_model = parts["cpu"]["cpuModel"]
    use_index = bool(apps)
    part_list = [parts["cpu"], parts["cooler"], parts["mobo"], parts["ram"], parts["gpu"], parts["ssd"], parts["psu"], parts["case"]]
    total = sum(p["best"]["priceToman"] for p in part_list if p)
    per_game = []
    for g in selected_games:
        row = {"gameId": g["id"], "nameFa": g["nameFa"], **predict_game_fps(chip, cpu_model, g, req["resolution"], margin)}
        if g.get("approx"):
            # tier-estimated game — marked «تقریبی» in the UI. Only sent
            # when true so games-only responses stay byte-identical.
            row["approx"] = True
        per_game.append(row)

    per_app = []
    for a in apps:
        scored = app_score(a, chip, cpu_model)
        checks = [
            {"kind": "ram", "need": a["ramGb"], "have": parts["ram"].get("capacityGb"), "ok": (parts["ram"].get("capacityGb") or 0) >= a["ramGb"]},
            {"kind": "vram", "need": a.get("minVramGb"), "have": chip["vramGb"], "ok": chip["vramGb"] >= (a.get("minVramGb") or 0)},
            {"kind": "ssd", "need": a.get("minSsdGb"), "have": parts["ssd"].get("capacityGb"), "ok": (parts["ssd"].get("capacityGb") or 0) >= (a.get("minSsdGb") or 0)},
            *scored["checks"],
        ]
        per_app.append({
            "appId": a["id"],
            "nameFa": a["nameFa"],
            "score": scored["score"],
            "limiter": scored["limiter"],
            "checks": checks,
        })

    if use_index:
        scores = [pa["score"] for pa in per_app]
        for pg, g in zip(per_game, selected_games):
            scores.append(game_score(g, pg["fps"], req["resolution"]))
        score = sum(scores) / len(scores)
        limiter = overall_limiter([pg["limiter"] for pg in per_game] + [pa["limiter"] for pa in per_app])
    else:
        score = mean_fps([pg["fps"] for pg in per_game])
        limiter = overall_limiter([pg["limiter"] for pg in per_game])

    fps_per_million = score / (total / 1_000_000) if total > 0 else 0.0
    build = {
        "id": build_id,
        "parts": parts,
        "total": total,
        "perGame": per_game,
        "score": score,
        "fpsPerMillion": fps_per_million,
        "limiter": limiter,
        "psuNeedW": need,
    }
    if use_index:
        build["perApp"] = per_app
    return build


# ---------------------------------------------------------------------------
# "Daily jobs" mode (usage="daily"): no graphics card at all
# ---------------------------------------------------------------------------

DAILY_SSD_GB = 512
DAILY_SSD_TOLERANCE_GB = 500  # 480/500 GB listings count as the 512 GB tier


def daily_score(cpu_model: dict) -> float:
    """Daily-use index (i5-12400F = 100): office/browsing work is mostly
    single-thread bound, with some multi-thread work (updates, zip, video calls)."""
    return 0.6 * (cpu_model.get("singleIndex") or 0) + 0.4 * (cpu_model.get("multiIndex") or 0)


def generate_daily_builds(products: list, req: dict, by_price_cat: dict | None = None) -> list:
    """CPU with built-in graphics + cheapest compatible motherboard and RAM
    (at least the chosen RAM) + 512 GB SSD + a PSU sized for the CPU alone +
    the stock cooler where the CPU ships with one. Score = daily_score."""
    with_best = [p for p in products if p.get("best") is not None]
    cats = sorted_categories(products, by_price_cat)

    ram_min_gb = hard_constraints(req, [], [], daily=True)["ramMinGb"]
    mobos = cats.get("motherboard", [])
    rams = cats.get("ram", [])
    psus = cats.get("psu", [])
    cases = cats.get("case", [])
    coolers = cats.get("cooler", [])
    ssds = cats.get("ssd", [])
    cpus = [
        p for p in with_best
        if p["category"] == "cpu" and p.get("cpuModel") and not p["cpuModel"]["legacy"] and p["cpuModel"].get("igpu")
    ]
    ssd = cheapest(ssds, lambda p: (p.get("capacityGb") or 0) >= DAILY_SSD_TOLERANCE_GB)
    if ssd is None:
        return []

    builds: list[dict] = []
    for cpu in cpus:
        cpu_model = cpu["cpuModel"]
        best_option = cheapest_platform(cpu_model, mobos, rams, ram_min_gb)
        if best_option is None:
            continue
        cooler = None
        if needs_cooler(cpu, cpu_model):
            cooler = cheapest(coolers, lambda c: cooler_fits_cpu(c, cpu_model))
            if cooler is None:
                continue
        need = required_psu_w(cpu_model["powerW"], 0)
        psu = cheapest(psus, lambda p: (p.get("watt") or 0) >= need)
        if psu is None:
            continue
        kase = cheapest(
            cases,
            lambda c: mobo_fits_case(best_option["mobo"], c) and (cooler is None or cooler_fits_case(cooler, c)),
        )
        if kase is None:
            continue
        parts = {
            "cpu": cpu, "cooler": cooler, "mobo": best_option["mobo"], "ram": best_option["ram"],
            "gpu": None, "ssd": ssd, "psu": psu, "case": kase,
        }
        builds.append(score_daily_build(parts, need, f"igpu|{cpu['id']}"))
    return builds


def score_daily_build(parts: dict, need: int, build_id: str) -> dict:
    """Total and daily score of one complete build without a graphics card."""
    total = sum(p["best"]["priceToman"] for p in parts.values() if p)
    score = daily_score(parts["cpu"]["cpuModel"])
    return {
        "id": build_id,
        "parts": parts,
        "total": total,
        "perGame": [],
        "score": score,
        "fpsPerMillion": score / (total / 1_000_000) if total > 0 else 0.0,
        "limiter": None,
        "psuNeedW": need,
    }
