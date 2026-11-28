"""Port of src/lib/domain/recommend.ts (select_cards is pure; run_build reads
the catalog via core.domain.catalog, imported lazily for Phase C).

run_build is deterministic for (catalog, data files, FPS margin, input,
resolved workloads), so its result is kept in a small per-process LRU
(BUILD_CACHE_SIZE entries, default 256; 0 = off). The key holds the
in-process catalog generation (a new one after every rebuild: version bump or
offer expiry), the data-file stamps, the margin, the canonical JSON of the
validated input and of the resolved games/apps (steam-<id> games come from
GameProfile rows). Nothing time-dependent is cached: the time-signed
explainToken is made by the view for every response.
"""
import json
import threading
from collections import OrderedDict

from core.datafiles import CACHED_FILES, data_stamp
from core.env import env_num
from core.domain.compat import compat_checklist
from core.domain.explain_template import (
    best_template, build_facts, stretch_template, target_template, value_template,
    best_template_index, stretch_template_index, value_template_index,
    best_template_daily, build_facts_daily, stretch_template_daily, value_template_daily,
    custom_template, custom_template_daily, custom_template_index,
)
from core.domain.filters import compute_filters
from core.domain.fps import fps_error_margin
from core.domain.frontier import pareto_frontier
from core.domain.generator import generate_builds, generate_daily_builds
from core.domain.workload_score import level_of
from core.domain.workloads import resolve_apps, resolve_games
from core.fa import fa
from core.format_fa import format_number_fa, js_round


def select_cards(builds: list, req: dict, diminishing: bool = True) -> dict:
    budget = req["budgetToman"]
    if not builds:
        return {
            "cards": [],
            "chart": {"points": [], "marks": [], "budgetToman": budget},
            "diminishingText": None,
            "noResult": {"cheapestTotal": None},
        }
    within = [b for b in builds if b["total"] <= budget]
    if not within:
        cheapest_total = min(b["total"] for b in builds)
        return {
            "cards": [],
            "chart": {"points": [], "marks": [], "budgetToman": budget},
            "diminishingText": None,
            "noResult": {"cheapestTotal": cheapest_total},
        }

    # best = argmax score over within (tie -> lower total)
    best = within[0]
    for b in within:
        if b["score"] > best["score"] or (b["score"] == best["score"] and b["total"] < best["total"]):
            best = b

    frontier = pareto_frontier(builds)

    # value = argmax fpsPerMillion over frontier ∩ within with score >= 0.8 * best.score (tie -> higher score)
    def argmax_fpm(lst):
        out = lst[0]
        for b in lst:
            if b["fpsPerMillion"] > out["fpsPerMillion"] or (b["fpsPerMillion"] == out["fpsPerMillion"] and b["score"] > out["score"]):
                out = b
        return out

    value_candidates = [b for b in frontier if b["total"] <= budget and b["score"] >= 0.8 * best["score"]]
    value = argmax_fpm(value_candidates) if value_candidates else None
    best_shows_both = False
    if value is not None and value["id"] == best["id"]:
        alts = [b for b in value_candidates if b["id"] != best["id"]]
        if alts:
            value = argmax_fpm(alts)
        else:
            value = None
            best_shows_both = True

    # stretch = argmax score over (budget, budget*1.15]; shown only if >= best.score * 1.15
    stretch_pool = [b for b in builds if budget < b["total"] <= budget * 1.15]
    stretch = None
    if stretch_pool:
        s = stretch_pool[0]
        for b in stretch_pool:
            if b["score"] > s["score"] or (b["score"] == s["score"] and b["total"] < s["total"]):
                s = b
        if s["score"] >= best["score"] * 1.15:
            stretch = s

    # target = cheapest build reaching targetFps in every selected game (tie -> higher score)
    target = None
    if req.get("targetFps"):
        target_fps = req["targetFps"]
        hits = [b for b in builds if all(pg["fps"] >= target_fps for pg in b["perGame"])]
        if hits:
            t = hits[0]
            for b in hits:
                if b["total"] < t["total"] or (b["total"] == t["total"] and b["score"] > t["score"]):
                    t = b
            target = t

    order = [
        ("value", value),
        ("best", best),
        ("stretch", stretch),
        ("target", target),
    ]
    cards: list[dict] = []
    seen: set[str] = set()
    for cid, build in order:
        if build is None:
            continue
        if build["id"] in seen:
            existing = next((c for c in cards if c["build"]["id"] == build["id"]), None)
            if existing:
                existing["badges"].append(cid)
            continue
        seen.add(build["id"])
        cards.append({
            "id": cid,
            "badges": ["value", "best"] if (best_shows_both and cid == "best") else [cid],
            "build": build,
            "extraToman": build["total"] - budget if cid == "stretch" else None,
            "gainPct": (
                (((build["score"] - best["score"]) / best["score"]) * 100 if best["score"] else 0.0)
                if cid == "stretch" else None
            ),
        })

    # chart: frontier up to budget * 1.5, at most 60 points (every k-th plus first and last)
    chart_points = [b for b in frontier if b["total"] <= budget * 1.5]
    if len(chart_points) > 60:
        k = -(-len(chart_points) // 60)  # ceil
        picked = [b for i, b in enumerate(chart_points) if i % k == 0]
        last = chart_points[-1]
        if picked[-1] is not last:
            picked.append(last)
        chart_points = picked
    marks = [{"cardId": c["id"], "totalToman": c["build"]["total"], "score": c["build"]["score"]} for c in cards]

    # diminishing returns sentence
    diminishing_text = None
    for i in range(len(frontier) - 1 if diminishing else 0):
        step = (frontier[i + 1]["total"] - frontier[i]["total"]) / 10_000_000
        if step == 0:
            continue  # same total twice: no slope
        slope = (frontier[i + 1]["score"] - frontier[i]["score"]) / step
        if slope < 3 and frontier[i]["total"] >= 0.5 * budget:
            diminishing_text = fa["build"]["diminishing"](format_number_fa(js_round(frontier[i]["total"] / 1_000_000)))
            break

    return {
        "cards": cards,
        "chart": {
            "points": [{"totalToman": b["total"], "score": b["score"]} for b in chart_points],
            "marks": marks,
            "budgetToman": budget,
        },
        "diminishingText": diminishing_text,
        "noResult": None,
    }


def part_row(category: str, p: dict) -> dict:
    best = p["best"]
    return {
        "category": category,
        "productId": p["id"],
        "name": p["name"],
        "shopName": best["shopName"],
        "shopCity": best["shopCity"],
        "priceToman": best["priceToman"],
        "url": best["url"],
        "warranty": best.get("warranty"),
        "isEstimated": best.get("shopId") == "estimated",
        # title of the chosen real listing; None for sample/estimated prices
        "offerTitle": best.get("title"),
        "lengthEstimated": p.get("lengthEstimated", False),
    }


def effective_input(products: list, input: dict, games: list, apps: list) -> tuple[dict, dict]:
    """(normalised copy of the request, compute_filters result). A request
    outside the filters is normalised (smallest allowed RAM, 1080p, no target)
    and the echoed input shows the effective values."""
    input = dict(input)
    flt = compute_filters(products, input, games, apps)
    eff = flt["effective"]
    current_ram = input.get("ramGb") or (32 if input.get("ram32") else 16)
    if eff["ramGb"] != current_ram:
        input["ramGb"] = eff["ramGb"]
        input["ram32"] = eff["ramGb"] >= 32
    if eff["resolution"] != input["resolution"]:
        input["resolution"] = eff["resolution"]
    if eff["targetFps"] != input.get("targetFps"):
        input["targetFps"] = eff["targetFps"]
    return input, flt


def input_echo(input: dict) -> dict:
    """parity: old requests never sent apps/ramGb/usage — echo the input without
    the new default-valued keys so games-only responses stay byte-identical"""
    return {
        k: v for k, v in input.items()
        if not (k == "apps" and not v) and not (k == "ramGb" and v is None) and not (k == "usage" and v is None)
    }


def build_is_sample(b: dict) -> bool:
    """True when a part's price comes from a sample shop (not the estimated one)."""
    for p in b["parts"].values():
        if p and p.get("best") and p["best"].get("shopIsSample") and p["best"].get("shopId") != "estimated":
            return True
    return False


_BUILD_FILES = tuple(sorted(CACHED_FILES))


class _Lru:
    """A tiny thread-safe LRU (OrderedDict + lock)."""

    def __init__(self):
        self._d: OrderedDict = OrderedDict()
        self._lock = threading.Lock()
        self.hits = 0
        self.misses = 0

    def get(self, key):
        with self._lock:
            v = self._d.get(key)
            if v is None:
                self.misses += 1
                return None
            self._d.move_to_end(key)
            self.hits += 1
            return v

    def put(self, key, value, maxsize: int) -> None:
        with self._lock:
            self._d[key] = value
            self._d.move_to_end(key)
            while len(self._d) > maxsize:
                self._d.popitem(last=False)

    def clear(self) -> None:
        with self._lock:
            self._d.clear()
            self.hits = self.misses = 0


_build_cache = _Lru()


def build_cache_size() -> int:
    v = env_num("BUILD_CACHE_SIZE", 256)
    return int(v) if (v == v and 0 <= v < 1_000_000) else 256


def _canon(obj) -> str:
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":"), default=str)


def run_build(input: dict) -> dict:
    """The /api/build payload (without explainToken). Returns a NEW top-level
    dict every time (callers add keys to it); the nested values may be shared
    with the cache and must be treated as read-only."""
    from core.domain.catalog import get_catalog

    catalog = get_catalog()
    games = resolve_games(input["games"])
    apps = resolve_apps(input.get("apps") or [])
    size = build_cache_size()
    if size <= 0 or catalog.get("gen") is None:
        return _run_build(catalog, input, games, apps)
    margin = fps_error_margin()
    key = (catalog.get("gen"), data_stamp(*_BUILD_FILES), margin, _canon(input), _canon(games), _canon(apps))
    hit = _build_cache.get(key)
    if hit is not None:
        return dict(hit)
    data = _run_build(catalog, input, games, apps)
    _build_cache.put(key, data, size)
    return dict(data)


def _run_build(catalog: dict, input: dict, games: list, apps: list) -> dict:
    daily = input.get("usage") == "daily"

    # filters: which RAM / monitor / frame-goal options this selection allows.
    input, flt = effective_input(catalog["products"], input, games, apps)

    if daily:
        builds = generate_daily_builds(catalog["products"], input, catalog.get("byPrice"))
    else:
        builds = generate_builds(
            catalog["products"], input, games, apps, fps_error_margin(), by_price_cat=catalog.get("byPrice"),
        )
    selection = select_cards(builds, input, diminishing=not daily)

    is_sample = False
    cards: list[dict] = []
    for sel in selection["cards"]:
        if build_is_sample(sel["build"]):
            is_sample = True
        cards.append(build_card(sel, input, apps))

    data_status = {**catalog["dataStatus"], "isSample": is_sample}
    return {
        "input": input_echo(input),
        "dataStatus": data_status,
        "cards": cards,
        "chart": selection["chart"],
        "diminishingText": selection["diminishingText"],
        "noResult": selection["noResult"],
        "filters": flt["filters"],
    }


def build_card(sel: dict, input: dict, apps: list) -> dict:
    """One result card. `sel` = {id, badges, build, extraToman, gainPct}
    (a select_cards entry, or the swap-a-part «custom» card)."""
    daily = input.get("usage") == "daily"
    use_index = bool(apps)
    app_by_id = {a["id"]: a for a in apps}  # per-app level bands (see workloads.app_levels)
    b = sel["build"]
    parts = [part_row("cpu", b["parts"]["cpu"])]
    if b["parts"]["cooler"]:
        parts.append(part_row("cooler", b["parts"]["cooler"]))
    parts += [
        part_row("motherboard", b["parts"]["mobo"]),
        part_row("ram", b["parts"]["ram"]),
        *([part_row("gpu", b["parts"]["gpu"])] if b["parts"]["gpu"] else []),
        part_row("ssd", b["parts"]["ssd"]),
        part_row("psu", b["parts"]["psu"]),
        part_row("case", b["parts"]["case"]),
    ]
    compat = compat_checklist({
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
    gpu_name = (
        ((b["parts"]["gpu"].get("gpuChip") or {}).get("name") or b["parts"]["gpu"]["name"])
        if b["parts"]["gpu"] else None
    )
    cpu_name = (b["parts"]["cpu"].get("cpuModel") or {}).get("name") or b["parts"]["cpu"]["name"]
    card_title = fa["build"]["cardTitlesDaily" if daily else "cardTitles"].get(sel["id"], sel["id"])
    specs = card_specs(b["parts"])

    if daily:
        return _daily_card(sel, b, input, parts, compat, cpu_name, card_title, specs)

    # index mode extras: average app score -> «x برابر سیستم مرجع» + level
    app_avg = None
    app_level = None
    app_names = ""
    if use_index and b.get("perApp"):
        app_avg = sum(pa["score"] for pa in b["perApp"]) / len(b["perApp"])
        # one app -> its own bands; an average over several workloads -> global bands
        app_level = level_of(app_avg, apps[0] if len(apps) == 1 else None)
        app_names = "، ".join(pa["nameFa"] for pa in b["perApp"])

    template_args = {
        "totalToman": b["total"],
        "games": b["perGame"],
        "avgFps": b["score"],
        "fpsPerMillion": b["fpsPerMillion"],
        "limiter": b["limiter"],
        "budgetToman": input["budgetToman"],
    }
    index_args = {
        "totalToman": b["total"],
        "budgetToman": input["budgetToman"],
        "appNames": app_names,
        "appScore": app_avg or 0,
        "x": (app_avg or 0) / 100.0,
        "levelNameFa": app_level["nameFa"] if app_level else "",
        "fpsPerMillion": b["fpsPerMillion"],
        "limiter": b["limiter"],
    }
    if sel["id"] == "value":
        explanation = value_template_index(index_args) if use_index else value_template(template_args)
    elif sel["id"] == "stretch":
        explanation = (
            stretch_template_index({
                **index_args,
                "extraToman": sel["extraToman"] or 0,
                "gainPct": sel["gainPct"] or 0,
            })
            if use_index
            else stretch_template({
                "extraToman": sel["extraToman"] or 0,
                "gainPct": sel["gainPct"] or 0,
                "limiter": b["limiter"],
            })
        )
    elif sel["id"] == "custom":
        explanation = custom_template_index(index_args) if use_index else custom_template(template_args)
    elif sel["id"] == "target":
        # target is game-based even in combined mode (plan §8.4)
        explanation = target_template({"targetFps": input.get("targetFps") or 0, "limiter": b["limiter"]})
    else:
        explanation = best_template_index(index_args) if use_index else best_template(template_args)
    facts = build_facts({
        "cardId": sel["id"],
        "cardTitle": card_title,
        "budgetToman": input["budgetToman"],
        "totalToman": b["total"],
        "gpu": gpu_name,
        "cpu": cpu_name,
        "games": [{"name": pg["nameFa"], "fps": pg["fps"], "limiter": pg["limiter"]} for pg in b["perGame"]],
        "avgFps": b["score"],
        "fpsPerMillion": b["fpsPerMillion"],
        "limiter": b["limiter"],
        "stretchExtraToman": sel["extraToman"],
        "stretchGainPct": None if sel["gainPct"] is None else js_round(sel["gainPct"]),
        "targetFps": input.get("targetFps"),
        "apps": (
            [
                {
                    "name": pa["nameFa"],
                    "x": round(pa["score"] / 100.0, 2),
                    "level": (level_of(pa["score"], app_by_id.get(pa["appId"])) or {}).get("nameFa", ""),
                    "limiter": pa["limiter"],
                }
                for pa in b.get("perApp", [])
            ]
            if use_index
            else None
        ),
    })
    return {
        "id": sel["id"],
        "badges": sel["badges"],
        "totalToman": b["total"],
        "score": js_round(b["score"] * 10) / 10,
        "fpsPerMillion": b["fpsPerMillion"],
        "limiter": b["limiter"],
        **({"scoreKind": "index"} if use_index else {}),
        **({
            "perApp": [
                {
                    "appId": pa["appId"], "nameFa": pa["nameFa"],
                    "score": js_round(pa["score"] * 10) / 10,
                    "level": (lambda lv: {"id": lv["id"], "nameFa": lv["nameFa"]} if lv else None)(level_of(pa["score"], app_by_id.get(pa["appId"]))),
                    "limiter": pa["limiter"], "checks": pa["checks"],
                }
                for pa in b["perApp"]
            ],
        } if use_index else {}),
        "perGame": [
            {
                **({"approx": True} if pg.get("approx") else {}),  # «تقریبی» rows only — parity keeps clean
                "gameId": pg["gameId"], "nameFa": pg["nameFa"], "fps": pg["fps"],
                "low": pg["low"], "high": pg["high"], "limiter": pg["limiter"], "vramShort": pg["vramShort"],
            }
            for pg in b["perGame"]
        ],
        "gpuName": gpu_name,
        "cpuName": cpu_name,
        "parts": parts,
        "compat": compat,
        "explanation": explanation,
        "facts": facts,
        "extraToman": sel["extraToman"],
        "gainPct": None if sel["gainPct"] is None else js_round(sel["gainPct"]),
        "specs": specs,
    }


def card_specs(parts: dict) -> dict:
    """What each part IS (not its price), from product fields — the result
    card shows these four rows instead of FPS bars."""
    ram, ssd, cpu, gpu = parts["ram"], parts["ssd"], parts["cpu"], parts.get("gpu")
    return {
        "ram": {"type": ram.get("memoryType"), "capacityGb": ram.get("capacityGb")},
        "storage": {"type": ssd.get("interface"), "capacityGb": ssd.get("capacityGb")},
        "cpu": (cpu.get("cpuModel") or {}).get("name") or cpu["name"],
        "gpu": ((gpu.get("gpuChip") or {}).get("name") or gpu["name"]) if gpu else None,
    }


def _daily_card(sel: dict, b: dict, input: dict, parts: list, compat: list,
                cpu_name: str, card_title: str, specs: dict) -> dict:
    """A card of the daily-jobs mode: no FPS, no limiter, no app scores."""
    args = {
        "cpu": cpu_name,
        "x": b["score"] / 100.0,
        "totalToman": b["total"],
        "budgetToman": input["budgetToman"],
        "scorePerMillion": b["fpsPerMillion"],
        "extraToman": sel["extraToman"] or 0,
        "gainPct": sel["gainPct"] or 0,
    }
    if sel["id"] == "value":
        explanation = value_template_daily(args)
    elif sel["id"] == "stretch":
        explanation = stretch_template_daily(args)
    elif sel["id"] == "custom":
        explanation = custom_template_daily(args)
    else:
        explanation = best_template_daily(args)
    facts = build_facts_daily({
        "cardId": sel["id"],
        "cardTitle": card_title,
        "budgetToman": input["budgetToman"],
        "totalToman": b["total"],
        "cpu": cpu_name,
        "ramGb": b["parts"]["ram"].get("capacityGb"),
        "ssdGb": b["parts"]["ssd"].get("capacityGb"),
        "score": b["score"],
        "scorePerMillion": b["fpsPerMillion"],
        "stretchExtraToman": sel["extraToman"],
        "stretchGainPct": None if sel["gainPct"] is None else js_round(sel["gainPct"]),
    })
    return {
        "id": sel["id"],
        "badges": sel["badges"],
        "totalToman": b["total"],
        "score": js_round(b["score"] * 10) / 10,
        "fpsPerMillion": b["fpsPerMillion"],
        "limiter": None,
        "scoreKind": "daily",
        "perGame": [],
        "gpuName": None,
        "cpuName": cpu_name,
        "parts": parts,
        "compat": compat,
        "explanation": explanation,
        "facts": facts,
        "extraToman": sel["extraToman"],
        "gainPct": None if sel["gainPct"] is None else js_round(sel["gainPct"]),
        "specs": specs,
    }
