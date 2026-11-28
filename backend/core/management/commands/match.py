"""Port of scripts/match.ts — re-match offers via match_offer."""
from django.core.management.base import BaseCommand
from django.db.models import Q

from core.domain.catalog import bump_catalog_version
from core.matching.match import match_offer
from core.models import Offer


class Command(BaseCommand):
    help = "Match offers to products (--all = everything not manual; default = pending only)."

    def add_arguments(self, parser) -> None:
        parser.add_argument("--all", action="store_true", dest="all_offers")

    def handle(self, *args, **options) -> None:
        if options["all_offers"]:
            offers = Offer.objects.exclude(match_method="manual")
        else:
            offers = Offer.objects.filter(
                Q(match_method="none") | (Q(product_id__isnull=True) & ~Q(match_method="ignored"))
            )
        offers = list(offers.values("id", "title"))
        self.stdout.write(f"matching {len(offers)} offers ({'--all' if options['all_offers'] else 'pending only'})")

        llm_count = {"n": 0}
        by_category: dict[str, int] = {}
        by_method: dict[str, int] = {}
        for offer in offers:
            result = match_offer(offer, llm_count)
            by_category[result["category"]] = by_category.get(result["category"], 0) + 1
            by_method[result["method"]] = by_method.get(result["method"], 0) + 1

        self.stdout.write(f"per category: {by_category}")
        self.stdout.write(f"per method: {by_method}")
        self.stdout.write(f"llm calls: {llm_count['n']}")
        if offers:
            bump_catalog_version()  # matches changed: every API worker rebuilds its catalog
