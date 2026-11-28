"""I4 (2026-11-28): price-change data — `/api/parts/<id>` priceChange
(d7 / d30 against the daily minima of PriceSnapshot, local Tehran days) and
`/api/parts` list items `change30Pct` + `offerTitle` (constant query count)."""
from datetime import timedelta

from django.test import Client
from django.utils import timezone

from core.domain import catalog as catalog_mod
from core.models import Offer, PriceSnapshot, Product, Shop
from test_api_smoke import M, _fresh_cache, seeded  # noqa: F401  (pytest fixtures)

GPU = "gpu--generic--rtx-4060--reference"


def _snap(pid, price, days_ago, in_stock=True, hours=0):
    PriceSnapshot.objects.create(
        product_id=pid, price_toman=price, in_stock=in_stock,
        taken_at=timezone.now() - timedelta(days=days_ago, hours=hours),
    )


def test_part_detail_price_change_values(seeded):
    # current cheapest valid price of the GPU: the 10M sample offer
    _snap(GPU, 12 * M, 8)            # before the 7-day mark -> d7 basis
    _snap(GPU, 11 * M, 8, hours=2)   # same local day? only if not across midnight: min of the day wins
    _snap(GPU, 13 * M, 31)           # d30 basis
    _snap(GPU, 9 * M, 31, in_stock=False)  # out of stock: never a basis
    _snap(GPU, 20 * M, 45)           # older, ignored (a newer day exists)
    body = Client().get(f"/api/parts/{GPU}").json()
    pc = body["priceChange"]
    assert set(pc) == {"d7", "d30"}
    assert pc["d30"] == {"fromToman": 13 * M, "pct": -23.1}  # (10-13)/13
    assert pc["d7"]["fromToman"] in (11 * M, 12 * M)
    assert pc["d7"]["pct"] == round((10 - pc["d7"]["fromToman"] / M) * 100 / (pc["d7"]["fromToman"] / M), 1)


def test_part_detail_takes_the_daily_minimum(seeded):
    # three snapshots at the same instant-ish on one day 10 days ago
    for price in (15 * M, 12 * M, 14 * M):
        _snap(GPU, price, 10)
    pc = Client().get(f"/api/parts/{GPU}").json()["priceChange"]
    assert pc["d7"] == {"fromToman": 12 * M, "pct": -16.7}
    assert pc["d30"] is None  # nothing that old


def test_part_detail_price_change_nulls(seeded):
    # only today's snapshots (the fixture's) -> nothing 7 / 30 days old
    body = Client().get(f"/api/parts/{GPU}").json()
    assert body["priceChange"] == {"d7": None, "d30": None}
    # no current price at all -> both null even with old history
    p = Product.objects.create(id="gpu--x", category="gpu", brand="x", name="x")
    _snap(p.id, 10 * M, 40)
    assert Client().get("/api/parts/gpu--x").json()["priceChange"] == {"d7": None, "d30": None}


def test_price_change_math():
    assert catalog_mod.price_change(None, 10) is None
    assert catalog_mod.price_change(10, None) is None
    assert catalog_mod.price_change(90, 100) == {"fromToman": 100, "pct": -10.0}
    assert catalog_mod.price_change(100, 100) == {"fromToman": 100, "pct": 0.0}
    assert catalog_mod.price_change(105, 99) == {"fromToman": 99, "pct": 6.1}


def test_parts_list_change30_and_offer_title(seeded):
    real = Shop.objects.get(id="shop-1")
    # a real listing becomes the cheapest valid offer of the GPU
    Offer.objects.create(
        url="https://a.example/gpu-real", shop=real, product_id=GPU, title="کارت گرافیک ASUS DUAL RTX 4060 8GB",
        price_toman=9 * M, in_stock=True, match_method="manual", match_confidence=1,
    )
    catalog_mod.bump_catalog_version()
    _snap(GPU, 12 * M, 35)
    body = Client().get("/api/parts?category=gpu").json()
    item = body["items"][0]
    assert item["id"] == GPU
    assert item["priceToman"] == 9 * M
    assert item["offerTitle"] == "کارت گرافیک ASUS DUAL RTX 4060 8GB"
    assert item["change30Pct"] == -25.0
    # sample prices have no listing title, no history -> null
    cpu = Client().get("/api/parts?category=cpu").json()["items"][0]
    assert cpu["offerTitle"] is None and cpu["change30Pct"] is None


def test_parts_list_query_count_is_constant(seeded, django_assert_num_queries, monkeypatch):
    # many products with history: the list still costs the same number of queries
    real = Shop.objects.get(id="shop-1")
    for i in range(30):
        p = Product.objects.create(id=f"psu--extra-{i}", category="psu", brand="b", name=f"PSU {i}", watt=650)
        Offer.objects.create(url=f"https://a.example/psu-{i}", shop=real, product=p, title=f"PSU listing {i}",
                             price_toman=(20 + i) * M, in_stock=True)
        _snap(p.id, (22 + i) * M, 31)
    catalog_mod.bump_catalog_version()
    c = Client()
    c.get("/api/parts?category=psu")  # warms the catalog (built once, then cached)
    # no catalog-version peek inside the measured requests (it runs every 5 s)
    monkeypatch.setattr(catalog_mod, "VERSION_CHECK_S", 3600.0)
    with django_assert_num_queries(3):  # count + page + one history query for the page
        res = c.get("/api/parts?category=psu&page=1")
    assert res.status_code == 200
    items = res.json()["items"]
    assert len(items) == 24
    assert all(it["change30Pct"] is not None for it in items if it["id"].startswith("psu--extra"))
    assert all(it["offerTitle"].startswith("PSU listing") for it in items if it["id"].startswith("psu--extra"))
    # a page with one item costs the same
    with django_assert_num_queries(3):
        assert len(c.get("/api/parts?category=gpu").json()["items"]) == 1
