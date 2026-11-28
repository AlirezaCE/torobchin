"""Port of scripts/seed-sample-offers.ts — deterministic sample offers via
mulberry32 + FNV-1a (same PRNG stream as the TS version, same prices)."""
from datetime import timedelta

from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from core.domain.catalog import bump_catalog_version
from core.env import env_num
from core.format_fa import round_to
from core.models import Offer, PriceSnapshot, Product, Shop
from core.prng import fnv1a, mulberry32

WARRANTIES = ["گارانتی ۱۸ ماهه", "گارانتی ۳۶ ماهه", None]

SAMPLE_SHOPS = [
    {"id": "sample-1", "name": "فروشگاه نمونه ۱", "city": "تهران"},
    {"id": "sample-2", "name": "فروشگاه نمونه ۲", "city": "اصفهان"},
    {"id": "sample-3", "name": "فروشگاه نمونه ۳", "city": "مشهد"},
]


class Command(BaseCommand):
    help = "Seed deterministic sample offers (sample mode) or estimated-price offers (--only-generic)."

    def add_arguments(self, parser) -> None:
        parser.add_argument("--only-generic", action="store_true")

    def handle(self, *args, **options) -> None:
        with transaction.atomic():
            self._seed(options)
        bump_catalog_version()  # after the commit: every API worker rebuilds its catalog

    def _seed(self, options) -> None:
        only_generic = options["only_generic"]
        usd_to_toman = env_num("USD_TO_TOMAN", 100000)

        if not only_generic:
            # "sample mode": 3 pseudo shops, offers for every product with msrpUsd > 0
            for s in SAMPLE_SHOPS:
                Shop.objects.update_or_create(
                    id=s["id"],
                    defaults={
                        "name": s["name"], "city": s["city"],
                        "base_url": "https://example.com", "is_sample": True,
                    },
                )
            # their snapshots are made up too: delete them with the offers
            # (an offer delete alone keeps snapshots as product history)
            old = Offer.objects.filter(shop_id__in=[s["id"] for s in SAMPLE_SHOPS])
            PriceSnapshot.objects.filter(offer__in=old).delete()
            old.delete()

            products = list(Product.objects.filter(msrp_usd__gt=0))
            now = timezone.now()
            created = 0
            for product in products:
                for shop in SAMPLE_SHOPS:
                    rng = mulberry32(fnv1a(f"{product.id}{shop['id']}"))
                    if rng() > 0.85:  # probability 0.85 to create an offer
                        continue
                    factor = 0.95 + rng() * 0.17  # uniform [0.95, 1.12]
                    price_toman = round_to(product.msrp_usd * usd_to_toman * factor, 10000)
                    in_stock = rng() < 0.9
                    w = rng()
                    warranty = WARRANTIES[0] if w < 1 / 3 else WARRANTIES[1] if w < 2 / 3 else WARRANTIES[2]
                    offer = Offer.objects.create(
                        url=f"https://example.com/{shop['id']}/{product.id}",
                        shop_id=shop["id"],
                        product_id=product.id,
                        title=product.name,
                        price_toman=price_toman,
                        in_stock=in_stock,
                        warranty=warranty,
                        match_method="manual",
                        match_confidence=1,
                    )
                    created += 1
                    # 10 price snapshots over the last 30 days (every 3 days)
                    for i in range(10):
                        snap_price = round_to(price_toman * (0.97 + rng() * 0.08), 10000)
                        PriceSnapshot.objects.create(
                            offer=offer,
                            price_toman=snap_price,
                            in_stock=in_stock,
                            taken_at=now - timedelta(days=27 - i * 3),
                        )
            self.stdout.write(
                f"seed-sample-offers (sample mode): created {created} offers "
                f"from {len(products)} priced products"
            )
        else:
            # "estimated mode": one pseudo shop, one in-stock offer per generic non-GPU/CPU product
            shop_id = "estimated"
            Shop.objects.update_or_create(
                id=shop_id,
                defaults={
                    "name": "قیمت تخمینی", "city": "—",
                    "base_url": "https://example.com", "is_sample": True,
                },
            )
            old = Offer.objects.filter(shop_id=shop_id)
            PriceSnapshot.objects.filter(offer__in=old).delete()
            old.delete()
            products = list(
                Product.objects.filter(
                    is_generic=True,
                    category__in=["motherboard", "ram", "psu", "case", "ssd", "cooler"],
                    msrp_usd__gt=0,
                )
            )
            created = 0
            for product in products:
                Offer.objects.create(
                    url=f"https://example.com/{shop_id}/{product.id}",
                    shop_id=shop_id,
                    product_id=product.id,
                    title=product.name,
                    price_toman=round_to(product.msrp_usd * usd_to_toman * 1.0, 10000),
                    in_stock=True,
                    warranty=None,
                    match_method="manual",
                    match_confidence=1,
                )
                created += 1
            self.stdout.write(
                f"seed-sample-offers (estimated mode): created {created} offers "
                f"for {len(products)} generic products"
            )
