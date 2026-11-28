"""Keep the price history small.

  - snapshots older than --delete-days (365) are deleted;
  - snapshots older than --keep-days (30) are downsampled to ONE row per
    product (or per offer, for a snapshot without a product) per local day
    (Asia/Tehran — the same day the part-page history and torob_prices'
    one-snapshot-a-day rule use): the day's lowest in-stock price is kept (the
    part page plots the daily minimum, so it does not change);
  - snapshots that belong to neither a product nor an offer are deleted.

No catalog-version bump: snapshots are not part of the cached catalog (the
part page reads its history straight from the table).

`--dry-run` only prints what would be deleted. Run by
backend/scripts/refresh_prices.ps1 after a successful torob_prices.
"""
from datetime import timedelta

from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from core.domain.catalog import LOCAL_TZ
from core.models import PriceSnapshot

BATCH = 1000


class Command(BaseCommand):
    help = "Downsample old price snapshots to one per product per day and delete very old ones."

    def add_arguments(self, parser) -> None:
        parser.add_argument("--keep-days", type=int, default=30, help="full resolution for this many days")
        parser.add_argument("--delete-days", type=int, default=365, help="delete everything older")
        parser.add_argument("--dry-run", action="store_true")

    def handle(self, *args, **options) -> None:
        keep_days = max(1, options["keep_days"])
        delete_days = max(keep_days, options["delete_days"])
        dry_run = options["dry_run"]
        now = timezone.now()
        delete_before = now - timedelta(days=delete_days)
        downsample_before = now - timedelta(days=keep_days)

        too_old = PriceSnapshot.objects.filter(taken_at__lt=delete_before)
        orphans = PriceSnapshot.objects.filter(product__isnull=True, offer__isnull=True)

        # rows between delete_before and downsample_before: keep one per (owner, day)
        rows = (
            PriceSnapshot.objects
            .filter(taken_at__lt=downsample_before, taken_at__gte=delete_before)
            .exclude(product__isnull=True, offer__isnull=True)
            .values_list("id", "product_id", "offer_id", "price_toman", "in_stock", "taken_at")
            .order_by("taken_at", "id")
        )
        best: dict[tuple, tuple] = {}  # (owner, day) -> (sort key, id)
        drop: list[str] = []
        for sid, product_id, offer_id, price, in_stock, taken_at in rows.iterator(chunk_size=BATCH):
            owner = ("p", product_id) if product_id is not None else ("o", offer_id)
            day = taken_at.astimezone(LOCAL_TZ).date()  # same local day as the part-page history
            key = (owner, day)
            rank = (not in_stock, price, taken_at, sid)  # in stock first, then the cheapest, then the earliest
            kept = best.get(key)
            if kept is None:
                best[key] = (rank, sid)
            elif rank < kept[0]:
                drop.append(kept[1])
                best[key] = (rank, sid)
            else:
                drop.append(sid)

        n_old = too_old.count()
        n_orphans = orphans.count()
        if dry_run:
            self.stdout.write(
                f"prune_snapshots (dry-run): would delete {n_old} older than {delete_days} days, "
                f"{len(drop)} by daily downsampling (older than {keep_days} days), {n_orphans} orphans"
            )
            return
        with transaction.atomic():
            deleted_old, _ = too_old.delete()
            deleted_orphans, _ = orphans.delete()
            deleted_down = 0
            for i in range(0, len(drop), BATCH):
                n, _ = PriceSnapshot.objects.filter(id__in=drop[i:i + BATCH]).delete()
                deleted_down += n
        self.stdout.write(
            f"prune_snapshots: deleted {deleted_old} older than {delete_days} days, "
            f"{deleted_down} by daily downsampling (older than {keep_days} days), {deleted_orphans} orphans; "
            f"{PriceSnapshot.objects.count()} snapshots left"
        )
