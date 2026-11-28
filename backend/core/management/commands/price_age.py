"""Print how old the newest real price is; exit 1 when it is older than
--max-hours (default 48) or there is no real price at all.

backend/scripts/refresh_prices.ps1 runs it after every refresh and logs a
`STALE PRICES` line when it fails; /api/health reports the same numbers."""
import sys

from django.core.management.base import BaseCommand

from core.domain.catalog import iso_z, newest_real_price


class Command(BaseCommand):
    help = "Age of the newest real (non-sample) offer; exit code 1 when stale."

    def add_arguments(self, parser) -> None:
        parser.add_argument("--max-hours", type=float, default=48.0)

    def handle(self, *args, **options) -> None:
        max_hours = options["max_hours"]
        newest, age = newest_real_price()
        if newest is None:
            self.stdout.write(f"STALE PRICES: no real price stored (limit {max_hours:g}h)")
            sys.exit(1)
        if age > max_hours:
            self.stdout.write(f"STALE PRICES: newest real price {iso_z(newest)} is {age:g}h old (limit {max_hours:g}h)")
            sys.exit(1)
        self.stdout.write(f"prices ok: newest real price {iso_z(newest)} is {age:g}h old (limit {max_hours:g}h)")
