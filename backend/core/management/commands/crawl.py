"""Port of scripts/crawl.ts — polite price crawler."""
from django.core.management.base import BaseCommand
from django.utils import timezone

from core.crawler.discover import discover_product_urls
from core.crawler.fetcher import fetch_page, sleep
from core.crawler.jsonld import parse_product_page
from core.crawler.parse_price import parse_price
from core.crawler.robots import load_robots
from core.datafiles import read_data
from core.domain.catalog import bump_catalog_version
from core.models import Offer, PriceSnapshot, Shop


class Command(BaseCommand):
    help = "Crawl configured shops (data/shops.json): --shop <id> --limit <n>."

    def add_arguments(self, parser) -> None:
        parser.add_argument("--shop", type=str)
        parser.add_argument("--limit", type=int)

    def handle(self, *args, **options) -> None:
        shops: list[dict] = read_data("shops.json")
        only_shop = options.get("shop")
        limit_arg = options.get("limit")

        selected = [s for s in shops if s["id"] == only_shop] if only_shop else [s for s in shops if s.get("enabled") is True]
        if not selected:
            self.stdout.write("no shops to crawl (enable shops in data/shops.json or pass --shop <id>)")
            return

        for shop in selected:
            # 1. Refuse torob.com — never crawl it.
            if "torob.com" in shop["baseUrl"].lower():
                self.stdout.write(f"[{shop['id']}] refusing to crawl torob.com")
                continue
            # 2. Upsert the Shop row.
            Shop.objects.update_or_create(
                id=shop["id"],
                defaults={
                    "name": shop["name"], "city": shop["city"],
                    "base_url": shop["baseUrl"], "is_sample": False,
                },
            )

            # 3. robots.txt
            robots = load_robots(shop["baseUrl"])
            delay_ms = max(shop["delayMs"], robots["crawl_delay_ms"])
            self.stdout.write(f"[{shop['id']}] robots loaded (delay {delay_ms}ms, crawl-delay {robots['crawl_delay_ms']}ms)")

            # 4. Discovery
            limit = limit_arg if limit_arg is not None else shop["maxProducts"]
            urls = discover_product_urls(shop, limit)
            self.stdout.write(f"[{shop['id']}] discovered {len(urls)} product urls")

            fetched = 0
            parsed = 0
            failed = 0
            new_offers = 0
            price_changes = 0
            skipped_robots = 0

            # 5-8. Fetch + parse + upsert (sequential, concurrency 1)
            for url in urls:
                if not robots["is_allowed"](url):
                    skipped_robots += 1
                    continue
                html = fetch_page(url)
                fetched += 1
                sleep(delay_ms)  # wait between ALL requests to the same shop
                if html is None:
                    failed += 1
                    continue
                page = parse_product_page(html, shop)
                if page is None:
                    failed += 1
                    continue
                parsed += 1
                price_toman = parse_price(page["price"], page["currency"], shop["currency"])
                existing = Offer.objects.filter(url=url).first()
                if price_toman is None:
                    # unavailable: inStock = false, keep previous price if exists; skip if new
                    if existing:
                        existing.in_stock = False
                        existing.title = page["title"] or existing.title
                        existing.last_seen_at = timezone.now()
                        existing.save(update_fields=["in_stock", "title", "last_seen_at"])
                    continue
                if existing:
                    changed = existing.price_toman != price_toman or existing.in_stock != page["inStock"]
                    existing.title = page["title"] or existing.title
                    existing.price_toman = price_toman
                    existing.in_stock = page["inStock"]
                    existing.warranty = page["warranty"]
                    existing.image_url = page["image"] or existing.image_url
                    existing.last_seen_at = timezone.now()
                    # Do not touch productId / matchMethod of existing offers.
                    existing.save(update_fields=["title", "price_toman", "in_stock", "warranty", "image_url", "last_seen_at"])
                    if changed:
                        price_changes += 1
                        PriceSnapshot.objects.create(offer=existing, price_toman=price_toman, in_stock=page["inStock"])
                else:
                    offer = Offer.objects.create(
                        url=url,
                        shop_id=shop["id"],
                        title=page["title"] or url,
                        price_toman=price_toman,
                        in_stock=page["inStock"],
                        warranty=page["warranty"],
                        image_url=page["image"],
                    )
                    new_offers += 1
                    PriceSnapshot.objects.create(offer=offer, price_toman=price_toman, in_stock=page["inStock"])

            # 9. Log per shop
            self.stdout.write(
                f"[{shop['id']}] done: discovered={len(urls)} fetched={fetched} parsed={parsed} failed={failed} "
                f"newOffers={new_offers} priceChanges={price_changes} skippedByRobots={skipped_robots}"
            )
            # offers changed: every API worker rebuilds its catalog (its TTL is long)
            bump_catalog_version()
