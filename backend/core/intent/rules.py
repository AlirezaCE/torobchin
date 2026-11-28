"""Port of src/lib/intent/rules.ts — Persian rules parser. Game and tier
keywords are read from data (games.json / game-tiers.json), not hardcoded."""
import re

from core.datafiles import read_data
from core.normalize import normalize_text

_BUDGET_RE = re.compile(r"(\d+(?:\.\d+)?)\s*(میلیون|ملیون|میلیونی|تومن|تومان|م(?=\s|$)|m(?=\s|$))?")
_REST_RE = re.compile(r"^(فریم|fps|hz|هرتز|گیگ|gb|اینچ|k)(?=\s|$)")
_RES_1440_RE = re.compile(r"1440|2k|دو کا|دوکا|qhd")
_RES_1080_RE = re.compile(r"1080|فول اچ دی|full ?hd|fhd")
_FPS_RE = re.compile(r"(\d{2,3})\s*(فریم|fps|هرتز|hz)")
_RAM32_RE = re.compile(r"32\s*(گیگ|gb)")
_MODE_RE = re.compile(r"(ارتقا|آپگرید|upgrade|سیستم فعلیم|سیستمم)")
# "daily jobs" (no graphics card): office work, browsing, films, study
_DAILY_RE = re.compile(
    r"(روزمره|روزانه|اداری|وب ?گردی|اینترنت گردی|آفیس|office|کار(?:ها|های|ای)? ساده|دانشجویی|"
    r"بدون (?:کارت )?گرافیک|گرافیک (?:داخلی|آنبرد)|آنبرد)"
)


def parse_intent_rules(text: str) -> dict:
    t = normalize_text(text)

    # --- budget ---
    with_unit: list[float] = []
    candidates: list[dict] = []
    for m in _BUDGET_RE.finditer(t):
        value = float(m.group(1))
        if value != value or value in (float("inf"), float("-inf")):  # Number.isFinite
            continue
        rest = t[m.end():].lstrip()
        if m.group(2) is not None:
            with_unit.append(value)
        candidates.append({"value": value, "rest": rest})
    chosen = None
    if with_unit:
        chosen = max(with_unit)
    else:
        for c in candidates:
            if (
                5 <= c["value"] <= 2000
                and c["value"] != 1080
                and c["value"] != 1440
                and not _REST_RE.search(c["rest"])
            ):
                chosen = max(chosen or 0, c["value"])
    budget_toman = None
    if chosen is not None:
        budget_toman = chosen * 1_000_000 if chosen <= 2000 else (chosen if chosen >= 1_000_000 else None)

    # --- games --- (specific game records win entirely over generic tier
    # keywords: «فورتنایت شوتر» is fortnite, not fortnite + tier-online)
    games: list[str] = []
    for rec in read_data("games.json"):
        if any(k in t for k in rec.get("keywords", [])) and rec["id"] not in games:
            games.append(rec["id"])
    if not games:
        for tier in read_data("game-tiers.json"):
            if any(k in t for k in tier.get("keywords", [])) and tier["id"] not in games:
                games.append(tier["id"])

    # --- apps --- («کارت گرافیک» is a PART, not graphics work: strip it before
    # searching the generic phrases so «کارت گرافیک ۴۰۶۰» never becomes «design»)
    t_work = re.sub(r"(کارت گرافیک|گرافیک کارت)", " ", t)
    apps_data = read_data("apps.json")
    apps: list[str] = []
    for rec in apps_data.get("profiles", []):
        if any(normalize_text(k) in t_work for k in rec.get("keywords", [])) and rec["id"] not in apps:
            apps.append(rec["id"])
    if not apps:
        for phrase, aid in apps_data.get("genericKeywords", {}).items():
            if normalize_text(phrase) in t_work and aid not in apps:
                apps.append(aid)

    # --- resolution ---
    resolution = "1440p" if _RES_1440_RE.search(t) else ("1080p" if _RES_1080_RE.search(t) else None)

    # --- target fps ---
    fps_match = _FPS_RE.search(t)
    fps_value = float(fps_match.group(1)) if fps_match else None
    target_fps = int(fps_value) if fps_value is not None and 30 <= fps_value <= 360 else None

    # --- ram ---
    ram32 = bool(_RAM32_RE.search(t))

    # --- mode ---
    mode = "upgrade" if _MODE_RE.search(t) else "build"

    # --- usage --- daily only when no game or software was named
    usage = "daily" if (not games and not apps and _DAILY_RE.search(t)) else None

    return {
        "usage": usage,
        "budgetToman": budget_toman,
        "games": games[:3],
        "apps": apps[:3],
        "resolution": resolution,
        "targetFps": target_fps,
        "ram32": ram32,
        "mode": mode,
    }
