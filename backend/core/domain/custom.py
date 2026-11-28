"""Swap one part inside a recommended build.

POST /api/build/alternatives lists the parts of one category that can replace
the current one while the rest of the build stays compatible; POST
/api/build/custom turns a complete part set into a «سیستم شخصی‌سازی‌شده» card
(same shape as the /api/build cards).

Everything reuses the build engine: compatibility = the core.domain.compat
predicates (the same ones the generator and the compat checklist use), the
request's hard limits = generator.hard_constraints, scoring =
generator.score_build / score_daily_build, the card = recommend.build_card.
Only priced products of the current catalog are used (`best` is the cheapest
VALID offer: in stock, price > 0, not stale — see catalog.is_valid_offer).

The motherboard is never swapped on its own: the engine models no board
features (it only checks socket, memory type and form factor), so a different
board of the same platform would only cost more. It follows the CPU: a CPU of
another platform brings the cheapest compatible board (and RAM of the board's
type when the type changes) — reported in the item's `changes`.
"""
from core.domain.compat import (
    cooler_fits_case, cooler_fits_cpu, cpu_fits_mobo, gpu_fits_case, mobo_fits_case, needs_cooler, psu_enough,
    ram_fits_mobo,
)
from core.domain.fps import fps_error_margin
from core.domain.generator import hard_constraints, score_build, score_daily_build, selected_games_of
from core.domain.psu import required_psu_w
from core.domain.recommend import build_card, build_is_sample, effective_input, input_echo
from core.domain.selection import cheapest, price_of
from core.domain.workloads import resolve_apps, resolve_games
from core.format_fa import js_round

# API part keys -> build dict keys (generator order: the card lists parts in it)
PART_KEYS = {
    "cpu": "cpu", "cooler": "cooler", "motherboard": "mobo", "ram": "ram",
    "gpu": "gpu", "ssd": "ssd", "psu": "psu", "case": "case",
}
SWAPPABLE = ("gpu", "cpu", "ram", "ssd", "psu", "case", "cooler")
# categories whose swap changes FPS / scores (others only change the price)
PERF_CATEGORIES = ("gpu", "cpu")
MAX_ITEMS = 40


# incompatibility() rule -> the category the API names as the culprit
_RULE_PART = {"platform": "motherboard", "psu": "psu", "cooler": "cooler", "case": "case"}


class InvalidParts(Exception):
    """A part set the swap endpoints cannot use (-> 400 invalid). `reason`:
      unknown       - no such product, or not of that category
      unpriced      - the product has no valid offer now
      unusable      - legacy CPU/GPU, a CPU without graphics in daily mode, or
                      a graphics card in daily mode
      missing       - a required part is absent (incl. no GPU outside daily mode)
      below-limits  - under the request's hard limits (RAM / VRAM / SSD / GPU vendor)
      incompatible  - the parts do not fit together (`part` = the one that breaks it)
    `part` = the API category concerned (None when not tied to one)."""

    def __init__(self, reason: str, part: str | None = None):
        super().__init__(f"{reason}: {part}")
        self.reason = reason
        self.part = part


def _context(request: dict) -> dict:
    from core.domain.catalog import get_catalog

    catalog = get_catalog()
    daily = request.get("usage") == "daily"
    games = resolve_games(request["games"])
    apps = resolve_apps(request.get("apps") or [])
    # same normalisation as /api/build (RAM / monitor / target filters)
    input, _flt = effective_input(catalog["products"], request, games, apps)
    return {
        "catalog": catalog,
        "input": input,
        "daily": daily,
        "apps": apps,
        "selectedGames": selected_games_of(input, games),
        "limits": hard_constraints(input, games, apps, daily=daily),
        "byId": catalog["byId"],  # every product (unpriced ones have best=None)
        "byPrice": catalog["byPrice"],
        "margin": fps_error_margin(),
    }


def _usable(ctx: dict, p: dict) -> bool:
    """The product pools of the generator: no legacy CPU/GPU, daily = CPUs
    with built-in graphics only."""
    if p["category"] == "cpu":
        model = p.get("cpuModel")
        return bool(model) and not model["legacy"] and (not ctx["daily"] or bool(model.get("igpu")))
    if p["category"] == "gpu":
        return not ctx["daily"] and bool(p.get("gpuChip")) and not p["gpuChip"]["legacy"]
    return True


def _meets_limits(ctx: dict, p: dict) -> bool:
    """The request's hard limits (RAM / VRAM / vendor / SSD) for one candidate."""
    lim = ctx["limits"]
    cat = p["category"]
    if cat == "gpu":
        chip = p["gpuChip"]
        return (chip["vramGb"] or 0) >= lim["vramMin"] and (
            lim["requiredVendor"] is None or chip["vendor"] == lim["requiredVendor"]
        )
    if cat == "ram":
        return (p.get("capacityGb") or 0) >= lim["ramMinGb"]
    if cat == "ssd":
        return (p.get("capacityGb") or 0) >= lim["ssdMin"]
    return True


def psu_need_w(parts: dict) -> int:
    gpu = parts["gpu"]
    return required_psu_w(parts["cpu"]["cpuModel"]["powerW"], gpu["gpuChip"]["boardPowerW"] if gpu else 0)


def incompatibility(parts: dict) -> str | None:
    """The first broken compat rule of the checklist, or None:
    "platform" (CPU socket / memory type vs board, RAM vs board), "psu"
    (wattage), "case" (board form factor, GPU length, cooler height) or
    "cooler" (cooler vs CPU socket/power, or no cooler where the CPU box has none)."""
    cpu, cpu_model = parts["cpu"], parts["cpu"]["cpuModel"]
    mobo, ram, kase, gpu, cooler = parts["mobo"], parts["ram"], parts["case"], parts["gpu"], parts["cooler"]
    if not (cpu_fits_mobo(cpu_model, mobo) and ram_fits_mobo(ram, mobo)):
        return "platform"
    if not psu_enough(parts["psu"], psu_need_w(parts)):
        return "psu"
    if cooler is None and needs_cooler(cpu, cpu_model):
        return "cooler"
    if cooler is not None and not cooler_fits_cpu(cooler, cpu_model):
        return "cooler"
    if not mobo_fits_case(mobo, kase) or (gpu is not None and not gpu_fits_case(gpu, kase)):
        return "case"
    if cooler is not None and not cooler_fits_case(cooler, kase):
        return "case"
    return None


def resolve_parts(ctx: dict, ids: dict) -> dict:
    """{api key: product id | None} -> build parts dict, or InvalidParts."""
    parts: dict = {}
    for api_key, key in PART_KEYS.items():
        pid = ids.get(api_key)
        if pid is None:
            parts[key] = None
            continue
        p = ctx["byId"].get(pid)
        if p is None or p["category"] != api_key:
            raise InvalidParts("unknown", api_key)
        if p.get("best") is None:
            raise InvalidParts("unpriced", api_key)
        if not _usable(ctx, p):
            raise InvalidParts("unusable", api_key)
        parts[key] = p
    for api_key, key in PART_KEYS.items():
        if key in ("cpu", "mobo", "ram", "ssd", "psu", "case") and parts[key] is None:
            raise InvalidParts("missing", api_key)
    if parts["gpu"] is None and not ctx["daily"]:
        raise InvalidParts("missing", "gpu")
    if parts["gpu"] is not None and ctx["daily"]:
        raise InvalidParts("unusable", "gpu")  # daily systems have no graphics card
    # the request's hard limits, like the generator and the alternatives list
    for api_key, key in PART_KEYS.items():
        if parts[key] is not None and not _meets_limits(ctx, parts[key]):
            raise InvalidParts("below-limits", api_key)
    rule = incompatibility(parts)
    if rule is not None:
        raise InvalidParts("incompatible", _RULE_PART[rule])
    return parts


def evaluate(ctx: dict, parts: dict, build_id: str = "custom") -> dict:
    need = psu_need_w(parts)
    if ctx["daily"]:
        return score_daily_build(parts, need, build_id)
    return score_build(parts, need, ctx["input"], ctx["selectedGames"], ctx["apps"], ctx["margin"], build_id)


def part_ids(parts: dict) -> dict:
    return {api_key: parts[key]["id"] for api_key, key in PART_KEYS.items() if parts[key] is not None}


def run_custom(request: dict, ids: dict) -> dict:
    ctx = _context(request)
    b = evaluate(ctx, resolve_parts(ctx, ids))
    sel = {"id": "custom", "badges": ["custom"], "build": b, "extraToman": None, "gainPct": None}
    return {
        "input": input_echo(ctx["input"]),
        "dataStatus": {**ctx["catalog"]["dataStatus"], "isSample": build_is_sample(b)},
        "card": build_card(sel, ctx["input"], ctx["apps"]),
    }


# ---------------------------------------------------------------------------
# alternatives
# ---------------------------------------------------------------------------

def _change(category: str, old: dict | None, new: dict | None) -> dict:
    return {
        "category": category,
        "fromName": old["name"] if old else None,
        "toName": new["name"] if new else None,
        "productId": new["id"] if new else None,
    }


def _platform_for(ctx: dict, cpu_model: dict, parts: dict):
    """Cheapest board (+ RAM when its type changes, same capacity or more) for
    a CPU that does not fit the current board. (board, ram) or None."""
    ram_now = parts["ram"]
    ram_min = max(ctx["limits"]["ramMinGb"], ram_now.get("capacityGb") or 0)
    best = None
    for mem_type in cpu_model["memorySupport"].split(","):
        mobo = cheapest(
            ctx["byPrice"].get("motherboard", []),
            lambda m: m.get("memoryType") == mem_type and cpu_fits_mobo(cpu_model, m) and mobo_fits_case(m, parts["case"]),
        )
        if mobo is None:
            continue
        ram = ram_now if ram_now.get("memoryType") == mem_type else cheapest(
            ctx["byPrice"].get("ram", []),
            lambda r: r.get("memoryType") == mem_type and (r.get("capacityGb") or 0) >= ram_min,
        )
        if ram is None:
            continue
        cost = price_of(mobo) + price_of(ram)
        if best is None or cost < best[2]:
            best = (mobo, ram, cost)
    return None if best is None else best[:2]


def _swap(ctx: dict, parts: dict, category: str, cand: dict):
    """(new parts, auto changes, None) or (None, None, reason) when the rest
    cannot stay compatible (reason: see incompatibility())."""
    new = {**parts, PART_KEYS[category]: cand}
    changes: list[dict] = []
    if category == "cpu":
        cpu_model = cand["cpuModel"]
        if not (cpu_fits_mobo(cpu_model, new["mobo"]) and ram_fits_mobo(new["ram"], new["mobo"])):
            platform = _platform_for(ctx, cpu_model, new)
            if platform is None:
                return None, None, "platform"
            mobo, ram = platform
            changes.append(_change("motherboard", parts["mobo"], mobo))
            if ram is not parts["ram"]:
                changes.append(_change("ram", parts["ram"], ram))
            new["mobo"], new["ram"] = mobo, ram
        # keep the cooler while it fits; else the cheapest one that fits the
        # CPU and the case, or none when the CPU box has a cooler
        cooler = new["cooler"] if new["cooler"] is not None and cooler_fits_cpu(new["cooler"], cpu_model) else None
        if cooler is None and needs_cooler(cand, cpu_model):
            cooler = cheapest(
                ctx["byPrice"].get("cooler", []),
                lambda c: cooler_fits_cpu(c, cpu_model) and cooler_fits_case(c, new["case"]),
            )
            if cooler is None:
                return None, None, "cooler"
        if cooler is not parts["cooler"]:
            changes.append(_change("cooler", parts["cooler"], cooler))
        new["cooler"] = cooler
    reason = incompatibility(new)
    if reason is not None:
        return None, None, reason
    return new, changes, None


def _round1(v: float) -> float:
    return js_round(v * 10) / 10


def _item(cand: dict, b: dict, base: dict, new_parts: dict, changes: list, perf: bool) -> dict:
    item = {
        "productId": cand["id"],
        "name": cand["name"],
        "offerTitle": cand["best"].get("title"),
        "priceToman": price_of(cand),
        "isEstimated": cand["best"].get("shopId") == "estimated",
        "totalToman": b["total"],
        "priceDeltaToman": b["total"] - base["total"],
        "score": _round1(b["score"]),
        "scoreDelta": _round1(b["score"] - base["score"]),
        "fpsPerMillion": b["fpsPerMillion"],
        "parts": part_ids(new_parts),
        "changes": changes,
    }
    if perf:
        base_games = {pg["gameId"]: pg for pg in base["perGame"]}
        item["perGame"] = [
            {
                "gameId": pg["gameId"], "nameFa": pg["nameFa"], "fps": js_round(pg["fps"]),
                "fpsDelta": js_round(pg["fps"]) - js_round(base_games[pg["gameId"]]["fps"]),
            }
            for pg in b["perGame"]
        ]
        base_apps = {pa["appId"]: pa for pa in base.get("perApp", [])}
        item["perApp"] = [
            {
                "appId": pa["appId"], "nameFa": pa["nameFa"], "score": _round1(pa["score"]),
                "scoreDelta": _round1(pa["score"] - base_apps[pa["appId"]]["score"]),
            }
            for pa in b.get("perApp", [])
        ]
    return item


def run_alternatives(request: dict, ids: dict, category: str) -> dict:
    ctx = _context(request)
    parts = resolve_parts(ctx, ids)
    key = PART_KEYS[category]
    current = parts[key]
    if current is None:  # no graphics card in daily mode / stock cooler: nothing to swap
        raise InvalidParts("missing", category)
    base = evaluate(ctx, parts)
    perf = category in PERF_CATEGORIES
    items: list[dict] = []
    excluded: dict[str, int] = {}
    for cand in ctx["byPrice"].get(category, []):
        if cand["id"] == current["id"] or not _usable(ctx, cand):
            continue
        new_parts, changes, reason = (
            _swap(ctx, parts, category, cand) if _meets_limits(ctx, cand) else (None, None, "request")
        )
        if new_parts is None:
            excluded[reason] = excluded.get(reason, 0) + 1
            continue
        items.append(_item(cand, evaluate(ctx, new_parts), base, new_parts, changes, perf))
    if perf:
        # best value first: performance per million toman of the whole build
        items.sort(key=lambda it: (-it["fpsPerMillion"], it["totalToman"]))
    else:
        items.sort(key=lambda it: it["priceDeltaToman"])  # stable: catalog price order on ties
    return {
        "category": category,
        "scoreKind": "daily" if ctx["daily"] else ("index" if ctx["apps"] else "fps"),
        "current": {
            "productId": current["id"],
            "name": current["name"],
            "priceToman": price_of(current),
            "totalToman": base["total"],
            "score": _round1(base["score"]),
        },
        "items": items[:MAX_ITEMS],
        # parts not listed, by reason ("request" = below the request's RAM /
        # VRAM / SSD needs or another GPU vendor): the UI says e.g. «needs a
        # stronger PSU — swap the PSU first»
        "excludedCount": sum(excluded.values()),
        "excluded": excluded,
    }
