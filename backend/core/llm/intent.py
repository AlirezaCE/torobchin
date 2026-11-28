"""Port of src/lib/llm/intent.ts — the system prompt is BUILT FROM DATA
(games.json + game-tiers.json + apps.json) and rebuilt whenever one of those
files changes, so adding a game or a tier needs no prompt edit and no restart.
Unknown ids in the answer are dropped, never fatal (plan §6.2)."""
import copy
import hashlib
import logging
import math
import threading
from typing import Literal

from pydantic import BaseModel, ConfigDict

from core.budget import BUILD_BUDGET_MAX_M, BUILD_BUDGET_MIN_M, UPGRADE_BUDGET_MAX_M, UPGRADE_BUDGET_MIN_M
from core.datafiles import data_stamp, read_data
from core.format_fa import js_round
from core.domain.workloads import tier_ids
from core.llm.client import LLM_MODEL, chat_json, llm_enabled

logger = logging.getLogger(__name__)

MAX_TOTAL_GAMES = 3
MAX_TOTAL_APPS = 3
MAX_TITLE_CHARS = 80


def _build_system() -> str:
    games = read_data("games.json")
    tiers = read_data("game-tiers.json")
    apps = read_data("apps.json").get("profiles", [])
    game_lines = "\n".join(
        f'- {g["id"]}: {g.get("name", g["nameFa"])} ({g["nameFa"]})' for g in games
    )
    tier_lines = "\n".join(
        f'- {t["id"]}: {t["nameFa"]} — {t.get("descFa", "")}' for t in tiers
    )
    app_lines = "\n".join(
        f'- {a["id"]}: {a["nameFa"]} — مثل {a.get("examplesFa", "")}' for a in apps
    )
    return f"""You convert a Persian PC-building request into JSON. Output ONLY a JSON object, no prose.
Schema:
{{"budgetToman": integer|null, "games": [ids], "unknownGames": [{{"title": string, "tier": tier id}}], "apps": [ids], "resolution": "1080p"|"1440p"|null, "targetFps": integer|null, "ram32": boolean, "mode": "build"|"upgrade", "daily": boolean}}
Known game ids:
{game_lines}
Demand tiers — use for a game that is NOT in the list above:
{tier_lines}
Known app ids (graphics/software work):
{app_lines}
Rules:
- In Iranian speech "تومن" or "تومان" after a number below 2000 means MILLION toman for PC budgets. "۲۰۰ تومن" = 200000000.
- "2K", "دو کا", "QHD", "1440" => "1440p". "فول اچ دی", "1080", "FHD" => "1080p". Unknown => null.
- "games" may ONLY contain ids from the known list. Any other game goes in "unknownGames": official English "title" + the closest tier id. Never rename an unknown game to a known id and never leave it out.
- Never invent a game the user did not mention. At most {MAX_TOTAL_GAMES} games in total across "games" + "unknownGames".
- "apps" may ONLY contain ids from the known app list. «رندر» without a software name means render-cpu (3ds Max + Corona is the common case in Iran). Never invent software the user did not mention. At most 3.
- «کارت گرافیک» is a PC PART, not graphics work — a request about buying a card is not an app request.
- If the user talks about upgrading their current system (ارتقا, آپگرید, سیستم فعلیم) => mode "upgrade".
- "daily" is true ONLY when the user wants a system for everyday jobs (کارهای روزمره، اداری، وب‌گردی، فیلم، درس) and names no game and no software; such a system has no graphics card. Otherwise false.
- Never invent a budget. If no budget is mentioned => null."""


_PROMPT_FILES = ("games.json", "game-tiers.json", "apps.json")
_system_cache: dict = {"stamp": None, "text": ""}
_system_lock = threading.Lock()


def system_prompt() -> str:
    """The intent prompt, rebuilt only when a source data file changed."""
    stamp = data_stamp(*_PROMPT_FILES)
    if _system_cache["stamp"] == stamp:
        return _system_cache["text"]
    with _system_lock:
        if _system_cache["stamp"] != stamp:
            _system_cache["text"] = _build_system()
            _system_cache["stamp"] = stamp
        return _system_cache["text"]


# BuildRequest.targetFps accepts 30..360 (core.schemas)
TARGET_FPS_MIN = 30
TARGET_FPS_MAX = 360


def _clamp_int(v, lo: int, hi: int):
    """Round to a whole number and clamp into [lo, hi]; NaN/inf -> None."""
    if v is None or not math.isfinite(v):
        return None
    return int(min(max(js_round(v), lo), hi))


class UnknownGame(BaseModel):
    model_config = ConfigDict(strict=True)

    title: str
    tier: str


class LlmIntent(BaseModel):
    model_config = ConfigDict(strict=True)

    budgetToman: float | None
    games: list[str]
    unknownGames: list[UnknownGame] = []
    apps: list[str] = []
    resolution: Literal["1080p", "1440p"] | None
    targetFps: float | None
    ram32: bool
    mode: Literal["build", "upgrade"]
    daily: bool = False


def _sanitize(v: LlmIntent) -> dict:
    known = [g["id"] for g in read_data("games.json")]
    tiers = set(tier_ids())
    known_apps = [a["id"] for a in read_data("apps.json").get("profiles", [])]
    # unknown game/app ids are DROPPED (dynamic ids; never reject the whole answer)
    seen: set[str] = set()
    games: list[str] = []
    for gid in v.games:
        if gid in known and gid not in seen:
            seen.add(gid)
            games.append(gid)
    unknown: list[dict] = []
    seen_titles: set[str] = set()
    for u in v.unknownGames:
        title = " ".join(u.title.split())[:MAX_TITLE_CHARS]
        key = title.lower()
        if not title or key in seen_titles or u.tier not in tiers:
            continue
        seen_titles.add(key)
        unknown.append({"title": title, "tier": u.tier})
    room = MAX_TOTAL_GAMES - len(games)
    if room < 0:
        games = games[:MAX_TOTAL_GAMES]
        room = 0
    apps: list[str] = []
    for aid in v.apps:
        if aid in known_apps and aid not in apps:
            apps.append(aid)
    data = v.model_dump()
    data["games"] = games
    data["unknownGames"] = unknown[:room]
    data["apps"] = apps[:MAX_TOTAL_APPS]
    return data


# LLM intent answers are cached for 1 day in the shared cache (temperature 0:
# the same text and prompt give the same answer). The key covers the
# normalised text, the prompt's source files and the model.
INTENT_CACHE_SECONDS = 60 * 60 * 24


def intent_cache_key(text: str) -> str:
    norm = " ".join(text.split()).casefold()
    stamp = repr((data_stamp(*_PROMPT_FILES), LLM_MODEL))
    return "intent:" + hashlib.sha256(f"{stamp}|{norm}".encode("utf-8")).hexdigest()


def llm_parse_intent_cached(text: str) -> dict | None:
    """llm_parse_intent() through the shared cache. Only real answers are
    cached (a failed/timed-out call is not, so the next request tries again).
    A cache error never breaks intent parsing."""
    from django.core.cache import cache

    try:
        key = intent_cache_key(text)
        hit = cache.get(key)
    except Exception:
        logger.warning("intent cache unavailable", exc_info=True)
        key, hit = None, None
    if hit is not None:
        return copy.deepcopy(hit)
    data = llm_parse_intent(text)
    if data is not None and key is not None:
        try:
            cache.set(key, data, INTENT_CACHE_SECONDS)
        except Exception:
            logger.warning("intent cache write failed", exc_info=True)
    return data


def llm_parse_intent(text: str) -> dict | None:
    if not llm_enabled:
        return None
    raw = chat_json(system_prompt(), text)
    try:
        v = LlmIntent.model_validate(raw)
    except Exception:
        return None
    data = _sanitize(v)
    # clamp budget (the build/upgrade request schema rejects anything outside)
    if data["mode"] == "upgrade":
        min_m, max_m = UPGRADE_BUDGET_MIN_M, UPGRADE_BUDGET_MAX_M
    else:
        min_m, max_m = BUILD_BUDGET_MIN_M, BUILD_BUDGET_MAX_M
    # whole toman inside the range the build/upgrade schema accepts
    data["budgetToman"] = _clamp_int(data["budgetToman"], min_m * 1_000_000, max_m * 1_000_000)
    data["targetFps"] = _clamp_int(data["targetFps"], TARGET_FPS_MIN, TARGET_FPS_MAX)
    return data
