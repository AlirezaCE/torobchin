"""Workload registry — the ONE reader of data/games.json and data/game-tiers.json
(apps.json arrives in phase 2). Everything that used to read games.json directly
resolves ids through here, so tiered records (which carry no gpuRefFps of their
own) can never reach code that expects benchmark numbers.

resolve_game(id) accepts four kinds of id:
  - benchmarked game   ("warzone")     -> the record itself, approx=False
  - curated tiered game ("pubg")       -> tier numbers + the game's nameFa, approx=True
       A tiered record may carry measured `gpuRefFps` / `cpuRefFps` for some
       resolutions (see games.json "source" fields); those override the tier
       number for that game, everything else still comes from the tier.
  - tier id            ("tier-aaa")    -> the tier record itself, approx=True
  - steam id           ("steam-578080")-> GameProfile -> tier numbers, approx=True
    (None when the profile is missing or its requirements were unparsed)
The returned dict always has the shape predict_game_fps expects:
{id, nameFa, gpuRefFps, cpuRefFps, vramNeedGb, approx}.
"""
from core.datafiles import read_data


def game_records() -> list[dict]:
    return read_data("games.json")


def game_tiers() -> list[dict]:
    return read_data("game-tiers.json")


def benchmarked_games() -> list[dict]:
    """Only records with their own complete benchmark numbers (build_game_fps,
    eval_fps). A tiered record may carry per-game overrides for SOME numbers
    (a measured FPS for that game); it still gets the rest from its tier, so
    it is not "benchmarked"."""
    return [g for g in game_records() if "gpuRefFps" in g and "tier" not in g]


def tier_ids() -> list[str]:
    return [t["id"] for t in game_tiers()]


def _tier_record(tier_id):
    if tier_id is None:
        return None
    return next((t for t in game_tiers() if t["id"] == tier_id), None)


def _merge_vram(base: dict, override: dict | None) -> dict:
    out = dict(base)
    if override:
        for res, gb in override.items():
            out[res] = max(out.get(res, gb), gb)
    return out


def _merge_fps(base: dict, override: dict | None) -> dict:
    """Per-resolution override: a game may carry a measured FPS for 1080p only
    and keep the tier's number for 1440p."""
    return {res: (override or {}).get(res, fps) for res, fps in base.items()}


def _tier_numbers(game_id: str, name_fa: str, tier_rec: dict, vram_override: dict | None,
                  game_rec: dict | None = None) -> dict:
    game_rec = game_rec or {}
    return {
        "id": game_id,
        "nameFa": name_fa,
        "gpuRefFps": _merge_fps(tier_rec["gpuRefFps"], game_rec.get("gpuRefFps")),
        "cpuRefFps": _merge_fps(tier_rec["cpuRefFps"], game_rec.get("cpuRefFps")),
        "vramNeedGb": _merge_vram(tier_rec["vramNeedGb"], vram_override),
        "tier": tier_rec["id"],
        "approx": True,
    }


def _resolve_steam(gid: str) -> dict | None:
    from core.models import GameProfile

    try:
        profile = GameProfile.objects.get(pk=gid)
    except GameProfile.DoesNotExist:
        return None
    tier_rec = _tier_record(profile.tier)
    if tier_rec is None:
        return None  # unparsed requirements (e.g. CS2-style) -> caller falls back
    vram = {"1080p": profile.rec_vram_gb, "1440p": profile.rec_vram_gb} if profile.rec_vram_gb else None
    out = _tier_numbers(gid, profile.name, tier_rec, vram)
    if profile.rec_ram_gb:
        # the generator caps recommended ram at 32 GB for game-only requests
        out["recRamGb"] = profile.rec_ram_gb
    return out


def resolve_game(gid: str) -> dict | None:
    if gid.startswith("steam-"):
        return _resolve_steam(gid)
    rec = next((g for g in game_records() if g["id"] == gid), None)
    if rec is not None:
        if "gpuRefFps" in rec and "tier" not in rec:
            out = dict(rec)
            out["approx"] = False
            return out
        tier_rec = _tier_record(rec.get("tier"))
        if tier_rec is None:
            return None  # tiered record pointing at an unknown tier (bad data)
        return _tier_numbers(rec["id"], rec["nameFa"], tier_rec, rec.get("vramNeedGb"), rec)
    tier_rec = _tier_record(gid)
    if tier_rec is not None:
        return _tier_numbers(tier_rec["id"], tier_rec["nameFa"], tier_rec, None)
    return None


def resolve_games(gids: list[str]) -> list[dict]:
    """Resolve and keep order; unresolvable ids are dropped (the schema layer
    has already rejected them — this is defense in depth)."""
    out = []
    for gid in gids:
        rec = resolve_game(gid)
        if rec is not None:
            out.append(rec)
    return out


def meta() -> dict:
    """Games + tiers + apps for GET /api/meta and the LLM prompt builder. Only
    the fields consumers need — full records (keywords, ref FPS) stay
    server-side."""
    games = []
    for g in game_records():
        row = {"id": g["id"], "nameFa": g["nameFa"], "popularIr": bool(g.get("popularIr"))}
        if "tier" in g:
            row["tier"] = g["tier"]
        games.append(row)
    tiers = [{"id": t["id"], "nameFa": t["nameFa"], "descFa": t.get("descFa", "")} for t in game_tiers()]
    apps_meta = {
        "apps": [
            {"id": a["id"], "nameFa": a["nameFa"], "examplesFa": a.get("examplesFa", "")}
            for a in app_profiles()
        ],
        "appLevels": app_levels(),
    }
    return {"games": games, "gameTiers": tiers, **apps_meta}


# ---------------------------------------------------------------------------
# Graphics-software profiles (apps.json, phase 2)
# ---------------------------------------------------------------------------

def _apps_data() -> dict:
    return read_data("apps.json")


def app_profiles() -> list[dict]:
    return _apps_data()["profiles"]


def app_levels(app: dict | None = None) -> list[dict]:
    """[{id, nameFa, max}] — score bands for «پایه / مناسب / حرفه‌ای». A profile
    may carry its own `levels` (the single-thread-bound design work never reaches
    the global «حرفه‌ای» band, video work passes it easily); otherwise the root
    `levels` of apps.json apply."""
    data = _apps_data()
    if app and app.get("levels"):
        return app["levels"]
    return data.get("levels", [])


def generic_keywords() -> dict:
    return _apps_data().get("genericKeywords", {})


def resolve_app(aid: str) -> dict | None:
    rec = next((a for a in app_profiles() if a["id"] == aid), None)
    return dict(rec) if rec is not None else None


def resolve_apps(aids: list[str]) -> list[dict]:
    out = []
    for aid in aids:
        rec = resolve_app(aid)
        if rec is not None:
            out.append(rec)
    return out
