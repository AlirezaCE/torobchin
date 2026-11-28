"""Print how old the newest real price is and how much of the catalog has a
valid real price; exit 1 when the newest price is older than --max-hours
(default 48), there is no real price at all, or the coverage is below
--min-coverage (default PRICE_COVERAGE_MIN = 0.75).

Output lines start with `prices ok`, `STALE PRICES:` or `LOW PRICE COVERAGE:`
(backend/scripts/refresh_prices.ps1 logs them); /api/health reports the same
numbers."""
import sys

from django.core.management.base import BaseCommand

from core.domain.catalog import iso_z, newest_real_price, price_coverage, price_coverage_min


class Command(BaseCommand):
    help = "Age of the newest real (non-sample) offer + price coverage; exit code 1 when stale or low."

    def add_arguments(self, parser) -> None:
        parser.add_argument("--max-hours", type=float, default=48.0)
        parser.add_argument("--min-coverage", type=float, default=None,
                            help="fraction of the catalog that must have a valid real price (default PRICE_COVERAGE_MIN)")

    def handle(self, *args, **options) -> None:
        max_hours = options["max_hours"]
        min_cov = options["min_coverage"] if options["min_coverage"] is not None else price_coverage_min()
        newest, age = newest_real_price()
        cov = price_coverage()
        oldest = (
            f"oldest valid real price {iso_z(cov['oldest'])} ({cov['oldestAgeHours']:g}h)"
            if cov["oldest"] else "no valid real price"
        )
        coverage = f"coverage {cov['priced']}/{cov['total']} = {cov['coverage']:.0%} (min {min_cov:.0%}), {oldest}"
        failed = False
        if newest is None:
            self.stdout.write(f"STALE PRICES: no real price stored (limit {max_hours:g}h); {coverage}")
            failed = True
        elif age > max_hours:
            self.stdout.write(
                f"STALE PRICES: newest real price {iso_z(newest)} is {age:g}h old (limit {max_hours:g}h); {coverage}"
            )
            failed = True
        if cov["coverage"] < min_cov:
            self.stdout.write(f"LOW PRICE COVERAGE: {coverage}")
            failed = True
        if failed:
            sys.exit(1)
        self.stdout.write(
            f"prices ok: newest real price {iso_z(newest)} is {age:g}h old (limit {max_hours:g}h); {coverage}"
        )
