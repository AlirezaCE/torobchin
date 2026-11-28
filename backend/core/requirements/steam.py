"""Steam store queries for game requirements.

Two users:
  - fetch_game_reqs (offline crawl): no overall deadline, polite 1.5s spacing,
    5s/20s backoff on 429/403 like torob_prices._search.
  - resolve_unknown_game (live, intent path): at most 2 titles per request,
    ONE overall 3s wall-clock deadline per title that covers the pacing sleep,
    both HTTP calls and their reading (each call is also capped at 2.5s), NO
    retry, and a global cap of 20 live lookups per minute for the whole
    deployment (rl:steam:global in the shared counter table, one atomic
    statement). The 30-day GameSearchCache is checked first: a cache hit never
    counts against the cap, and a cached hit whose appdetails never arrived
    fetches only the details (no new search).
    STEAM_LIVE_LOOKUP=0 in .env disables the live path entirely.

Safety: hosts are fixed constants (no SSRF), titles are URL-encoded by httpx,
responses are size-capped WHILE streaming (a body over MAX_RESPONSE_BYTES is
abandoned, never buffered whole), and HTML is only ever parsed as text. The
user's raw text is never sent to Steam — only the LLM-validated English title.
"""
import json
import time
from datetime import timedelta

import httpx
from django.core.cache import cache
from django.utils import timezone

from core.env import env_str

MOST_PLAYED_URL = "https://api.steampowered.com/ISteamChartsService/GetMostPlayedGames/v1/"
STORESEARCH_URL = "https://store.steampowered.com/api/storesearch/"
APPDETAILS_URL = "https://store.steampowered.com/api/appdetails"

USER_AGENT = "Torobchin/1.0"
HEADERS = {"User-Agent": USER_AGENT}

LIVE_DEADLINE_S = 3.0
LIVE_TIMEOUT_S = 2.5
CRAWL_TIMEOUT_S = 10.0
MAX_RESPONSE_BYTES = 2_000_000
MIN_SPACING_S = 1.5
LIVE_PER_MINUTE = 20
SEARCH_CACHE_TTL_DAYS = 30
NEGATIVE_CACHE_TTL_DAYS = 7

_client: httpx.Client | None = None


def live_lookup_enabled() -> bool:
    return env_str("STEAM_LIVE_LOOKUP", "1") != "0"


def _get_client() -> httpx.Client:
    global _client
    if _client is None:
        _client = httpx.Client(headers=HEADERS, timeout=CRAWL_TIMEOUT_S, follow_redirects=True)
    return _client


class _TooLarge(Exception):
    pass


class _DeadlinePassed(Exception):
    pass


def _remaining(deadline: float | None) -> float | None:
    return None if deadline is None else deadline - time.monotonic()


def _pace(deadline: float | None = None) -> bool:
    """At most one Steam request per 1.5s across all workers (shared cache,
    wall-clock time). Returns False — without sleeping — when the wait would
    run past `deadline`."""
    key = "steam:pace"
    try:
        last = cache.get(key)
    except Exception:
        last = None
    now = time.time()
    wait = MIN_SPACING_S - (now - float(last)) if last is not None else 0.0
    if wait > 0:
        left = _remaining(deadline)
        if left is not None and wait >= left:
            return False
        time.sleep(wait)
    try:
        cache.set(key, time.time(), timeout=60)
    except Exception:
        pass
    return True


def _allow_live() -> bool:
    """Global cap for the LIVE path only (the crawl is meant to be slow). The
    counter is in the shared counter table, so the cap holds across workers.
    Only requests that will really call Steam are counted (cache hits are not)."""
    from core import counters

    try:
        count = counters.hit("rl:steam:global", 60)
    except Exception:
        return False  # no shared counter -> no live lookups (fail closed)
    return count <= LIVE_PER_MINUTE


def _fetch_json(url: str, params: dict, timeout_s: float, deadline: float | None):
    """Stream one response: abort past MAX_RESPONSE_BYTES or the deadline."""
    with _get_client().stream("GET", url, params=params, timeout=timeout_s) as res:
        status = res.status_code
        if status in (429, 403):
            raise httpx.HTTPStatusError("soft-blocked", request=res.request, response=res)
        res.raise_for_status()
        declared = res.headers.get("content-length")
        if declared and declared.isdigit() and int(declared) > MAX_RESPONSE_BYTES:
            raise _TooLarge()
        body = bytearray()
        for chunk in res.iter_bytes():
            body += chunk
            if len(body) > MAX_RESPONSE_BYTES:
                raise _TooLarge()
            if deadline is not None and time.monotonic() > deadline:
                raise _DeadlinePassed()
    return json.loads(bytes(body))


def _get(url: str, params: dict, timeout_s: float, retries: int, backoffs: tuple = (5.0, 20.0),
         deadline: float | None = None):
    """One GET with `retries` repeats on 429/403/network errors (Steam
    soft-blocks bursts). With a `deadline` (monotonic time) the pacing sleep,
    the request, reading the body and any back-off all have to fit before it.
    Returns (json, None) or (None, error_note)."""
    if not _pace(deadline):
        return None, "deadline"
    status = None
    for attempt in range(retries + 1):
        per_call = timeout_s
        left = _remaining(deadline)
        if left is not None:
            if left <= 0:
                return None, "deadline"
            per_call = min(timeout_s, left)
        try:
            return _fetch_json(url, params, per_call, deadline), None
        except _TooLarge:
            return None, "response too large"
        except _DeadlinePassed:
            return None, "deadline"
        except Exception as e:
            if isinstance(e, httpx.HTTPStatusError):
                status = e.response.status_code
            if attempt >= retries:
                break
            pause = backoffs[min(attempt, len(backoffs) - 1)]
            left = _remaining(deadline)
            if left is not None and pause >= left:
                return None, "deadline"
            time.sleep(pause)
    return None, f"http {status}" if status else "network error"


def fetch_most_played(limit: int = 100) -> list[int]:
    """Appids of the current top most-played games (newest first is not
    guaranteed; ranks come as ints)."""
    data, err = _get(MOST_PLAYED_URL, {}, CRAWL_TIMEOUT_S, retries=2)
    if err or not isinstance(data, dict):
        return []
    ranks = (data.get("response") or {}).get("ranks") or []
    return [int(r["appid"]) for r in ranks[:limit] if isinstance(r.get("appid"), int)]


def storesearch(term: str, deadline: float | None = None, retries: int = 0):
    """Live search for ONE validated English title. Returns the raw items or None."""
    if deadline is not None and time.monotonic() >= deadline:
        return None
    data, _err = _get(
        STORESEARCH_URL,
        {"term": term, "l": "english", "cc": "us"},
        timeout_s=LIVE_TIMEOUT_S if deadline is not None else CRAWL_TIMEOUT_S,
        retries=retries,
        deadline=deadline,
    )
    if not isinstance(data, dict):
        return None
    items = data.get("items") or []
    return [i for i in items if isinstance(i, dict) and "id" in i][:10]


def appdetails(appid: int, deadline: float | None = None, retries: int = 0):
    """Requirements-bearing details of one app. Returns the inner data dict or None."""
    if deadline is not None and time.monotonic() >= deadline:
        return None
    data, _err = _get(
        APPDETAILS_URL,
        {"appids": str(int(appid)), "l": "english", "cc": "us", "filters": "basic"},
        timeout_s=LIVE_TIMEOUT_S if deadline is not None else CRAWL_TIMEOUT_S,
        retries=retries,
        deadline=deadline,
    )
    if not isinstance(data, dict):
        return None
    entry = data.get(str(int(appid))) or {}
    if not entry.get("success"):
        return None
    inner = entry.get("data")
    return inner if isinstance(inner, dict) else None


def _norm(s: str) -> str:
    return " ".join(s.lower().split())


def search_appid_for_title(title: str, items: list[dict]) -> int | None:
    """Pick the storesearch hit for an LLM-validated title: exact normalized
    name, then prefix match, then the first app-type hit."""
    want = _norm(title)
    for it in items:
        if _norm(it.get("name") or "") == want:
            return int(it["id"])
    for it in items:
        name = _norm(it.get("name") or "")
        if name.startswith(want) or want.startswith(name):
            return int(it["id"])
    for it in items:
        if it.get("type") == "app":
            return int(it["id"])
    return None


def resolve_unknown_game(title: str):
    """Live lookup for one unknown title (plan §7.5).

    Order: GameSearchCache (30d) -> GameProfile -> storesearch -> appdetails
    -> parse -> persist. Returns a dict for the intent response:
      {"gameId": "steam-<appid>", "tier": "tier-..." , "source": "steam"}
    or None when the title cannot be resolved in time (caller falls back to
    the LLM tier guess). Never raises.
    """
    from core.models import GameProfile, GameSearchCache
    from core.requirements.parse import parse_requirements

    if not live_lookup_enabled():
        return None

    query = _norm(title)[:120]
    now = timezone.now()

    # 1. negative/positive search cache — answered WITHOUT spending live quota
    cached = None
    try:
        cached = GameSearchCache.objects.get(pk=query)
    except GameSearchCache.DoesNotExist:
        pass
    appid = None
    if cached is not None:
        ttl = NEGATIVE_CACHE_TTL_DAYS if cached.steam_appid is None else SEARCH_CACHE_TTL_DAYS
        if now - cached.fetched_at < timedelta(days=ttl):
            if cached.steam_appid is None:
                return None  # negative cache: stop asking Steam for a week
            profile = _profile_for(cached.steam_appid)
            if profile is not None:
                # parsed (tier) or known unparsed / not a game (None) — final either way
                return {"gameId": profile.id, "tier": profile.tier, "source": "steam"} if profile.tier else None
            # the search hit is cached but its appdetails never arrived (e.g. the
            # earlier lookup ran out of time): fetch the details now
            appid = cached.steam_appid

    if not _allow_live():
        return None
    deadline = time.monotonic() + LIVE_DEADLINE_S

    if appid is None:
        # 2-3. live search
        items = storesearch(title, deadline=deadline)
        if items is None:
            return None  # deadline/soft-block hit before searching: try nothing, cache nothing
        appid = search_appid_for_title(title, items)
        GameSearchCache.objects.update_or_create(
            pk=query,
            defaults={"steam_appid": appid, "fetched_at": now},
        )
        if appid is None:
            return None  # stored as a negative cache entry

        profile = _profile_for(appid)
        if profile is not None and profile.tier:
            return {"gameId": profile.id, "tier": profile.tier, "source": "steam"}

    # 4. details
    details = appdetails(appid, deadline=deadline)
    if details is None:
        return None
    profile = upsert_game_profile(details)
    if profile is not None and profile.tier:
        return {"gameId": profile.id, "tier": profile.tier, "source": "steam"}
    return None  # unparsed (CS2-style) or not_game -> LLM tier fallback


def _profile_for(appid: int):
    from core.models import GameProfile

    try:
        return GameProfile.objects.get(steam_appid=appid)
    except GameProfile.DoesNotExist:
        return None


def upsert_game_profile(details: dict, most_played_rank: int | None = None):
    """appdetails data dict -> parsed GameProfile row (or None for non-games)."""
    from core.models import GameProfile
    from core.requirements.parse import parse_requirements

    appid = details.get("id") or details.get("steam_appid")
    name = details.get("name") or ""
    if not isinstance(appid, int) or not name:
        return None
    if details.get("type") != "game":
        GameProfile.objects.update_or_create(
            pk=f"steam-{appid}",
            defaults={
                "steam_appid": appid, "name": name[:200], "tier": None,
                "status": "not_game", "most_played_rank": most_played_rank,
                "fetched_at": timezone.now(),
            },
        )
        return None
    parsed = parse_requirements(details.get("pc_requirements") or {})
    profile, _ = GameProfile.objects.update_or_create(
        pk=f"steam-{appid}",
        defaults={
            "steam_appid": appid, "name": name[:200],
            "tier": parsed["tier"],
            "rec_gpu_text": parsed["rec_gpu_text"],
            "rec_cpu_text": parsed["rec_cpu_text"],
            "rec_gpu_perf": parsed["rec_gpu_perf"],
            "rec_ram_gb": parsed["rec_ram_gb"],
            "rec_vram_gb": parsed["rec_vram_gb"],
            "storage_gb": parsed["storage_gb"],
            "used_minimum": parsed["used_minimum"],
            "status": parsed["status"],
            "most_played_rank": most_played_rank,
            "fetched_at": timezone.now(),
        },
    )
    return profile
