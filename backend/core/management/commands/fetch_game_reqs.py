"""Offline crawl of Steam game requirements into GameProfile (plan §7.2).

    py -3.14 backend/manage.py fetch_game_reqs
    py -3.14 backend/manage.py fetch_game_reqs --appid 578080
    py -3.14 backend/manage.py fetch_game_reqs --refresh-days 30 --top 100

Collects appids from the current most-played chart plus the steamAppIds in
data/games.json, skips profiles fetched more recently than --refresh-days,
fetches appdetails politely (1.5s spacing, backoff on 429/403), parses the
requirements and upserts. Ends with a report: ok / unparsed / not_game / failed.
"""
from datetime import timedelta

from django.core.management.base import BaseCommand
from django.utils import timezone

from core.datafiles import read_data
from core.models import GameProfile
from core.requirements.steam import appdetails, fetch_most_played, upsert_game_profile


class Command(BaseCommand):
    help = "Fetch Steam recommended requirements into core.GameProfile (offline crawl)."

    def add_arguments(self, parser):
        parser.add_argument("--appid", type=int, default=None, help="fetch a single Steam appid")
        parser.add_argument("--refresh-days", type=int, default=30, help="skip profiles newer than this")
        parser.add_argument("--top", type=int, default=100, help="how many most-played ranks to take")

    def handle(self, *args, **options) -> None:
        refresh_days = options["refresh_days"]
        cutoff = timezone.now() - timedelta(days=refresh_days)

        if options["appid"] is not None:
            appids = [(None, options["appid"])]
        else:
            appids = []
            for rank, appid in enumerate(fetch_most_played(limit=options["top"]), start=1):
                appids.append((rank, appid))
            curated = [g["steamAppId"] for g in read_data("games.json") if g.get("steamAppId")]
            known = {a for _, a in appids}
            appids = appids + [(None, a) for a in curated if a not in known]

        stats = {"ok": 0, "unparsed": 0, "not_game": 0, "failed": 0, "skipped": 0}
        for rank, appid in appids:
            profile = GameProfile.objects.filter(steam_appid=appid).first()
            if profile is not None and profile.fetched_at >= cutoff and profile.status != "not_game":
                stats["skipped"] += 1
                continue
            details = appdetails(appid, retries=2)
            if details is None:
                stats["failed"] += 1
                self.stdout.write(f"  failed: {appid}")
                continue
            saved = upsert_game_profile(details, most_played_rank=rank)
            if saved is None:
                stats["not_game"] += 1
                self.stdout.write(f"  not_game: {appid}")
            elif saved.status == "ok":
                stats["ok"] += 1
                self.stdout.write(
                    f"  ok: {saved.name[:40]} -> {saved.tier} "
                    f"(rec perf {saved.rec_gpu_perf}, vram {saved.rec_vram_gb}GB, "
                    f"ram {saved.rec_ram_gb}GB{', min×1.6' if saved.used_minimum else ''})"
                )
            else:
                stats["unparsed"] += 1
                self.stdout.write(f"  unparsed: {saved.name[:40]} (gpu text: {saved.rec_gpu_text[:60]})")

        self.stdout.write(
            f"\nfetch_game_reqs: ok={stats['ok']} unparsed={stats['unparsed']} "
            f"not_game={stats['not_game']} failed={stats['failed']} skipped={stats['skipped']}"
        )
