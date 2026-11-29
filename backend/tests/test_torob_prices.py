"""Tests for the torob_prices command: search-result validation and DB effects."""
import io

import pytest
from django.core.management import call_command

from core.management.commands import torob_prices
from core.models import CpuModel, GpuChip, Offer, PriceSnapshot, Product, Shop

M = 1_000_000

# minimal chips list mirroring the relevant gpu-chips.json / cpus.json entries
CHIPS_JSON = [
    {"id": "rtx-4060", "family": "rtx-4060", "vramGb": 8, "legacy": False},
    {"id": "rtx-4060-ti-8g", "family": "rtx-4060-ti", "vramGb": 8, "legacy": False},
    {"id": "rx-9070", "family": "rx-9070", "vramGb": 16, "legacy": False},
    {"id": "rx-9070-xt", "family": "rx-9070-xt", "vramGb": 16, "legacy": False},
]
CPUS_JSON = [
    {"id": "i5-12400f", "name": "Core i5-12400F", "legacy": False},
    {"id": "i5-12400", "name": "Core i5-12400", "legacy": False},
]


def _result(name1, price, rk, name2="", stock=""):
    return {
        "name1": name1, "name2": name2, "price": price, "stock_status": stock,
        "random_key": rk, "image_url": "https://image.torob.com/x.jpg",
        "web_client_absolute_url": f"/p/{rk}/slug",
    }


class FakeClient:
    def __init__(self, responses):
        self.responses = responses

    def get(self, url, params=None):
        payload = self.responses[params["q"]]

        class _R:
            status_code = 200

            def raise_for_status(self):
                return None

            def json(self):
                return payload

        return _R()

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


def _chip(db, cid):
    specs = {
        "rtx-4060": ("rtx-4060", "nvidia", "RTX 4060", 8),
        "rx-9070-xt": ("rx-9070-xt", "amd", "RX 9070 XT", 16),
    }
    family, vendor, name, vram = specs[cid]
    return GpuChip.objects.create(
        id=cid, family=family, vendor=vendor, name=name, vram_gb=vram,
        board_power_w=115, perf_index=100, default_length_mm=240, msrp_usd=299,
    )


def _gpu_product(chip):
    return Product.objects.create(
        id=f"gpu--generic--{chip.id}--reference", category="gpu", brand="generic",
        name=chip.name, is_generic=True, gpu_chip=chip,
        length_mm=240, length_estimated=True, msrp_usd=299,
    )


RTX_4060_RESULTS = {
    "results": [
        # used listing — must be rejected even though cheapest-looking
        _result("کارت گرافیک ایسوس Dual RTX 4060 OC 8GB استوک", 90 * M, "used-1", stock="کارکرده"),
        # laptop — detect_category -> other
        _result("لپ تاپ ایسوس ROG Strix RTX 4060 8GB", 120 * M, "laptop-1"),
        # wrong chip: Ti variant
        _result("کارت گرافیک ایسوس Dual RTX 4060 Ti OC حافظه 8 گیگابایت", 118 * M, "ti-1"),
        # external GPU enclosure — excluded marker
        _result("کارت گرافیک خارجی RTX 4060 Mini", 150 * M, "egpu-1"),
        # scam-priced — outside the sanity window
        _result("کارت گرافیک RTX 4060", 1 * M, "scam-1"),
        # valid, pricier
        _result("کارت گرافیک زوتک RTX 4060 Twin Edge حافظه 8 گیگابایت", 129 * M, "rk-2"),
        # valid, cheapest — the expected basis
        _result("کارت گرافیک ایسوس مدل Dual RTX 4060 OC حافظه 8 گیگابایت", 100 * M, "rk-1"),
    ]
}


# ---------------------------------------------------------------------------
# pickers (pure)
# ---------------------------------------------------------------------------

def test_pick_gpu_rejects_used_laptop_wrong_chip_and_outliers():
    best = torob_prices._pick_gpu(RTX_4060_RESULTS["results"], "rtx-4060", CHIPS_JSON)
    assert best is not None
    assert best["price"] == 100 * M
    assert "Dual RTX 4060" in best["title"]
    assert best["url"] == "https://torob.com/p/rk-1/slug"


def test_pick_gpu_non_xt_does_not_set_xt_basis():
    payload = [
        _result("کارت گرافیک ایسوس Prime RX 9070 حافظه 16 گیگابایت", 223 * M, "non-xt"),
        _result("کارت گرافیک ایسوس Prime RX 9070 XT حافظه 16 گیگابایت", 257 * M, "xt"),
    ]
    best = torob_prices._pick_gpu(payload, "rx-9070-xt", CHIPS_JSON)
    assert best is not None
    assert best["price"] == 257 * M
    assert best["url"].endswith("/xt/slug")


def test_pick_cpu_buckets_by_packaging_and_exact_model():
    payload = [
        _result("پردازنده اینتل Core i5-12400F استوک", 12 * M, "used-1", stock="کارکرده"),
        _result("پردازنده اینتل Core i5-12400 بدون گرافیک", 13 * M, "wrong-1"),  # i5-12400 != i5-12400f
        _result("پردازنده اینتل Core i5-12400F باکس", 18 * M, "box-1"),
        _result("پردازنده اینتل Core i5-12400F", 15 * M, "tray-1"),  # packaging unspecified -> tray
    ]
    best = torob_prices._pick_cpu(payload, "i5-12400f", CPUS_JSON)
    assert best["box"]["price"] == 18 * M
    assert best["box"]["url"].endswith("/box-1/slug")
    assert best["tray"]["price"] == 15 * M


def test_pick_mobo_ram_psu_require_exact_tier_specs():
    mobo = [
        _result("مادربرد ایسوس PRIME H610M DDR4", 9 * M, "m-ok"),
        _result("مادربرد گیگابایت H610M DDR5", 10 * M, "m-ddr5"),   # wrong memory
        _result("مادربرد ایسوس H610 DDR4", 11 * M, "m-atx"),        # ATX form factor
    ]
    assert torob_prices._pick_mobo(mobo, "H610", "DDR4", "mATX", 80)["url"].endswith("/m-ok/slug")

    ram = [
        _result("رم کینگستون DDR4 16GB 2666", 9 * M, "r-slow"),         # wrong speed
        _result("رم کینگستون fury 2x8GB DDR4 3200", 10.5 * M, "r-kit"),  # kit -> 16GB
        _result("رم DDR5 16GB 5600", 12 * M, "r-ddr5"),                  # wrong type
    ]
    assert torob_prices._pick_ram(ram, "DDR4", 16, 3200, 40)["price"] == 10.5 * M

    psu = [
        _result("پاور 650 وات Gold", 15 * M, "p-gold"),     # wrong rating
        _result("پاور 650 وات", 9 * M, "p-norating"),       # rating missing
        _result("پاور 750 وات برنز", 12 * M, "p-750"),      # wrong watt
        _result("پاور 650 وات برنز", 13.5 * M, "p-ok"),
    ]
    assert torob_prices._pick_psu(psu, 650, "bronze", 60)["url"].endswith("/p-ok/slug")


def test_pick_ssd_case_cooler_by_class():
    ssd = [
        _result("حافظه SSD اکسترنال 512GB", 12 * M, "s-ext"),        # external rejected by extractor
        _result("SSD NVMe 512GB", 15 * M, "s-ok"),
        _result("SSD SATA 512GB", 13.5 * M, "s-sata"),               # wrong interface
        _result("حافظه SSD NVMe ظرفیت 480 گیگابایت", 10.5 * M, "s-480"),  # market capacity ~= 512
    ]
    assert torob_prices._pick_ssd(ssd, "NVMe", 512, 40)["url"].endswith("/s-480/slug")

    cases = [
        _result("کیس گیمینگ میدتاور", 9 * M, "c-mid"),
        _result("کیس گیمینگ ایرفلو پنل مش", 12 * M, "c-air"),
        _result("کیس کوچک ITX", 7.5 * M, "c-mini"),
        # a tool box whose name2 says "case" — must not price any case tier
        _result("جعبه پلاستیکی دریل و فرز مهر کوچک", 5.1 * M, "c-tool", "Small Parts Drill Case"),
    ]
    assert torob_prices._pick_case(cases, "mid", 55)["url"].endswith("/c-mid/slug")
    assert torob_prices._pick_case(cases, "airflow", 80)["url"].endswith("/c-air/slug")
    assert torob_prices._pick_case(cases, "compact", 35)["url"].endswith("/c-mini/slug")
    # a 127M super-tower "compact" listing is a wrong-class product, not a deal
    assert torob_prices._pick_case(
        [_result("کیس کامپیوتر MECHANIC MASTER مدل C+M mATX", 127 * M, "c-huge")], "compact", 35
    ) is None

    coolers = [
        _result("خنک کننده پردازنده تاور", 2.5 * M, "k-single"),
        _result("خنک کننده دو برج پردازنده", 5 * M, "k-dual"),
        _result("واترکولینگ AIO 240", 6 * M, "k-aio"),  # AIO unsupported
    ]
    assert torob_prices._pick_cooler(coolers, False, 20)["url"].endswith("/k-single/slug")
    assert torob_prices._pick_cooler(coolers, True, 50)["url"].endswith("/k-dual/slug")


def test_pick_excludes_server_rentals_and_open_box():
    cpus = [
        # dedicated-server rental that mentions the CPU model
        _result("سرور اختصاصی OVH GAME-1 | AMD RYZEN 7 9800X3D", 84 * M, "srv-1"),
        _result("پردازنده AMD Ryzen 7 9800X3D باکس", 110 * M, "cpu-1"),
    ]
    best = torob_prices._pick_cpu(cpus, "r7-9800x3d", [{"id": "r7-9800x3d", "legacy": False}])
    assert best["box"]["price"] == 110 * M

    cases = [
        _result("کیس باز DALAIBUKESI آلومینیومی مدل ITX", 25 * M, "c-openbox"),
        # spare glass panel sold separately, not a case
        _result("پنل شیشه‌ای Lian Li کیس A3-mATX مشکی", 77 * M, "c-panel"),
    ]
    assert torob_prices._pick_case(cases, "compact") is None


def test_pick_cooler_single_tier_requires_tower_keyword():
    coolers = [
        _result("خنک کننده پردازنده گرین TinyCool 90 EVO", 1.9 * M, "k-low"),
        _result("خنک کننده پردازنده تاور فاطر", 2.4 * M, "k-tower"),
    ]
    assert torob_prices._pick_cooler(coolers, False)["url"].endswith("/k-tower/slug")


def test_pick_gpu_rejects_bait_prices_below_msrp_band():
    chips = [{"id": "rtx-5080", "family": "rtx-5080", "vramGb": 16, "legacy": False, "msrpUsd": 999}]
    payload = [
        _result("کارت گرافیک MSI RTX 5080 16G", 5 * M, "bait"),    # ~5k toman per MSRP-USD: bait
        _result("کارت گرافیک MSI RTX 5080 16G", 240 * M, "real"),  # ~240k: market price
    ]
    assert torob_prices._pick_gpu(payload, "rtx-5080", chips)["price"] == 240 * M


def _c(title, price):
    return {"title": title, "price": price, "url": f"https://t/{title}/{price}"}


def test_robust_min_skips_isolated_low_outliers():
    # 3M is far below everything else: click-bait, not a price basis
    best = torob_prices._robust_min([_c("a", 22 * M), _c("bait", 3 * M), _c("b", 26 * M), _c("c", 40 * M)])
    assert best["title"] == "a"
    assert best["validPrices"] == [3 * M, 22 * M, 26 * M, 40 * M]
    # two Torob entries of the same product do not corroborate each other
    best = torob_prices._robust_min([_c("Same Product", 3 * M), _c("same product", 3.5 * M), _c("other", 30 * M), _c("more", 33 * M)])
    assert best["title"] == "other"
    # a lone listing is taken as is
    assert torob_prices._robust_min([_c("only", 12 * M)])["price"] == 12 * M
    # nothing near anything else: the median, never the cheapest or the dearest
    assert torob_prices._robust_min([_c("x", 10 * M), _c("y", 20 * M), _c("z", 60 * M)])["price"] == 20 * M
    # two listings that disagree widely: the cheap side is the bait (an RX 6600
    # listed at 28M next to a 95M one must not become the price basis)
    assert torob_prices._robust_min([_c("bait", 28 * M), _c("other", 95 * M)])["price"] == 95 * M
    assert torob_prices._robust_min([]) is None


def test_part_tiers_share_the_gpu_cpu_rate_floor():
    # real listings sit above 100k toman per MSRP-USD; the old 40k floor let
    # an H610M at 3.6M, 16GB DDR4 at 3M and a 1TB NVMe at 2.9M become price bases
    payload = [
        _result("مادربرد ام اس آی PRO H610M-G DDR4", 3.6 * M, "bait"),
        _result("مادربرد گیگابایت مدل H610M-H V2 DDR4", 13.4 * M, "gigabyte"),
        _result("مادربرد ایسوس PRIME H610M-K DDR4", 18.5 * M, "asus"),
    ]
    best = torob_prices._pick_mobo(payload, "H610", "DDR4", "mATX", 80)
    assert best["price"] == 13.4 * M
    assert torob_prices.PART_RATE_FLOOR == torob_prices.RATE_FLOOR


def test_pick_cooler_ignores_liquid_coolers_and_stock_fans():
    payload = [
        _result("فن خنک کننده پردازنده اینتل مدل LGA1700", 2.3 * M, "k-stock"),
        _result("خنک کننده پردازنده اوست مدل GT-AV905 FRGB", 2.6 * M, "k-small"),
        _result("فن پردازنده کولر مستر مدل Hyper 212 Spectrum V3 ARGB", 6.1 * M, "k-212"),
        _result("خنک کننده پردازنده دیپ کول مدل GAMMAXX AG300", 6.2 * M, "k-ag300"),
        # "Dual" here is the pump of a liquid cooler, not a second tower
        _result("خنک کننده مایع پردازنده دیپ کول مدل LE720 ARGB Dual Chamber", 15 * M, "k-aio-dual"),
        _result("خنک کننده پردازنده هانت کی مدل Fan Huntkey Dual-Tower T620 ARGB", 13.3 * M, "k-t620"),
        _result("خنک کننده پردازنده دیپ کول مدل AG620", 15.2 * M, "k-ag620"),
    ]
    single = torob_prices._pick_cooler(payload, False, 20)
    assert single["url"].endswith("/k-212/slug")
    assert single["price"] == 6.1 * M
    dual = torob_prices._pick_cooler(payload, True, 50)
    assert dual["url"].endswith("/k-t620/slug")
    assert dual["price"] == 13.3 * M


# ---------------------------------------------------------------------------
# command (DB)
# ---------------------------------------------------------------------------

@pytest.fixture
def seeded(db):
    chip4060 = _chip(db, "rtx-4060")
    chip9070 = _chip(db, "rx-9070-xt")
    gpu1 = _gpu_product(chip4060)
    gpu2 = _gpu_product(chip9070)
    sample_shop = Shop.objects.create(
        id="sample-1", name="فروشگاه نمونه ۱", city="تهران",
        base_url="https://example.com", is_sample=True,
    )
    sample_gpu_offer = Offer.objects.create(
        url="https://example.com/sample-1/gpu1", shop=sample_shop, product=gpu1,
        title="نمونه", price_toman=30 * M, in_stock=True, match_method="manual",
    )
    cpu_product = Product.objects.create(
        id="cpu--i5-12400f--box", category="cpu", brand="intel",
        name="Core i5-12400F (باکس)", packaging="box", msrp_usd=150,
    )
    sample_cpu_offer = Offer.objects.create(
        url="https://example.com/sample-1/cpu1", shop=sample_shop, product=cpu_product,
        title="نمونه", price_toman=18 * M, in_stock=True, match_method="manual",
    )
    return {
        "gpu1": gpu1, "gpu2": gpu2,
        "sample_gpu_offer": sample_gpu_offer, "sample_cpu_offer": sample_cpu_offer,
    }


def _run(monkeypatch, responses, *extra):
    monkeypatch.setattr(torob_prices, "_make_client", lambda: FakeClient(responses))
    out = io.StringIO()
    call_command("torob_prices", "--delay-ms", "0", *extra, stdout=out)
    return out.getvalue()


def test_command_creates_real_offers_and_drops_sample_gpu_offers(db, seeded, monkeypatch):
    responses = {
        "RTX 4060": RTX_4060_RESULTS,
        "RX 9070 XT": {"results": [_result("کارت گرافیک سافایر PULSE RX 9070 XT 16GB", 263 * M, "rk-9070")]},
    }
    _run(monkeypatch, responses)

    torob_shop = Shop.objects.get(id="torob")
    assert torob_shop.is_sample is False

    offer = Offer.objects.get(product=seeded["gpu1"], shop_id="torob")
    assert offer.price_toman == 100 * M
    assert offer.in_stock is True
    assert offer.match_method == "manual"
    assert "torob.com" in offer.url
    assert PriceSnapshot.objects.filter(offer=offer).count() == 1

    offer2 = Offer.objects.get(product=seeded["gpu2"], shop_id="torob")
    assert offer2.price_toman == 263 * M

    # torob is the only gpu price source: sample gpu offer removed, cpu sample kept
    # (cpu was not searched — no CpuModel rows in this fixture)
    assert not Offer.objects.filter(id=seeded["sample_gpu_offer"].id).exists()
    assert Offer.objects.filter(id=seeded["sample_cpu_offer"].id).exists()
    assert Offer.objects.filter(product=seeded["gpu1"]).count() == 1


def test_command_prices_cpu_box_and_tray(db, monkeypatch):
    CpuModel.objects.create(
        id="i5-12400f", brand="intel", name="Core i5-12400F", socket="LGA1700",
        memory_support="DDR4,DDR5", power_w=90, gaming_index=100,
        box_includes_cooler=True, msrp_usd=110,
    )
    Product.objects.create(
        id="cpu--i5-12400f--box", category="cpu", brand="intel",
        name="Core i5-12400F (باکس)", cpu_model_id="i5-12400f", packaging="box", msrp_usd=110,
    )
    tray = Product.objects.create(
        id="cpu--i5-12400f--tray", category="cpu", brand="intel",
        name="Core i5-12400F (تری)", cpu_model_id="i5-12400f", packaging="tray", msrp_usd=102,
    )
    sample_shop = Shop.objects.create(
        id="sample-1", name="فروشگاه نمونه ۱", city="تهران",
        base_url="https://example.com", is_sample=True,
    )
    sample_cpu = Offer.objects.create(
        url="https://example.com/sample-1/cpu-tray", shop=sample_shop, product=tray,
        title="نمونه", price_toman=18 * M, in_stock=True, match_method="manual",
    )
    responses = {
        "Core i5-12400F": {"results": [
            _result("پردازنده اینتل Core i5-12400F باکس", 18 * M, "box-1"),
            _result("پردازنده اینتل Core i5-12400F", 15 * M, "tray-1"),
        ]},
    }
    out = _run(monkeypatch, responses, "--categories", "cpu")
    assert "missed=0" in out

    box_offer = Offer.objects.get(product_id="cpu--i5-12400f--box", shop_id="torob")
    tray_offer = Offer.objects.get(product_id="cpu--i5-12400f--tray", shop_id="torob")
    assert box_offer.price_toman == 18 * M
    assert tray_offer.price_toman == 15 * M
    # cpu was searched -> cpu sample offer removed
    assert not Offer.objects.filter(id=sample_cpu.id).exists()


def test_command_prices_part_tier_with_query(db, monkeypatch):
    psu = Product.objects.create(
        id="psu--generic--650-bronze", category="psu", brand="generic",
        name="پاور ۶۵۰ وات برنز", is_generic=True, watt=650, rating="bronze", msrp_usd=60,
    )
    sample_shop = Shop.objects.create(
        id="estimated", name="قیمت تخمینی", city="—",
        base_url="https://example.com", is_sample=True,
    )
    est = Offer.objects.create(
        url="https://example.com/estimated/psu", shop=sample_shop, product=psu,
        title="تخمینی", price_toman=6 * M, in_stock=True, match_method="manual",
    )
    responses = {
        "پاور 650 وات برنز": {"results": [
            _result("پاور 650 وات گیمینگ برنز", 13.5 * M, "psu-1"),
            _result("پاور 650 وات Gold", 15 * M, "psu-2"),
        ]},
    }
    out = _run(monkeypatch, responses, "--categories", "psu")
    assert "missed=0" in out

    offer = Offer.objects.get(product=psu, shop_id="torob")
    assert offer.price_toman == 13.5 * M
    assert not Offer.objects.filter(id=est.id).exists()  # estimated offer dropped too


def test_command_rerun_updates_price_and_replaces_superseded_offer(db, seeded, monkeypatch):
    first = {
        "RTX 4060": RTX_4060_RESULTS,
        "RX 9070 XT": {"results": [_result("کارت گرافیک سافایر PULSE RX 9070 XT 16GB", 263 * M, "rk-9070")]},
    }
    _run(monkeypatch, first)
    first_offer_id = Offer.objects.get(product=seeded["gpu1"], shop_id="torob").id

    # next run: a cheaper listing appears for RTX 4060
    cheaper = {"results": RTX_4060_RESULTS["results"] + [_result("کارت گرافیک پالیت RTX 4060 8GB", 97 * M, "rk-new")]}
    _run(monkeypatch, {"RTX 4060": cheaper, "RX 9070 XT": first["RX 9070 XT"]})

    offers = Offer.objects.filter(product=seeded["gpu1"], shop_id="torob")
    assert offers.count() == 1
    assert offers.first().price_toman == 97 * M
    assert offers.first().url.endswith("/rk-new/slug")
    # the offer row was moved to the new listing (same id), so its price history
    # holds both prices
    assert offers.first().id == first_offer_id
    assert list(
        PriceSnapshot.objects.filter(product=seeded["gpu1"]).order_by("taken_at").values_list("price_toman", flat=True)
    ) == [100 * M, 97 * M]


def test_command_repeats_a_throttled_search_after_the_cooldown(db, seeded, monkeypatch):
    """Torob limits bursts with HTTP 490, and the quota depends on what the IP
    did lately: a scheduled daily run started right after a manual one lost 28
    of its 65 searches. Without --retries those products keep their old price;
    with --retries the failed searches are simply repeated after the cool-down."""
    monkeypatch.setattr(torob_prices.time, "sleep", lambda seconds: None)  # skip the back-off and cool-down

    class ThrottledClient(FakeClient):
        """Answers the first request for a query with HTTP 490 (_search does
        not repeat a 490 on its own; the pass-level retry does)."""

        def __init__(self, responses, throttled):
            super().__init__(responses)
            self.throttled = {query: 1 for query in throttled}

        def get(self, url, params=None):
            left = self.throttled.get(params["q"], 0)
            if left:
                self.throttled[params["q"]] = left - 1

                class _Throttled:
                    status_code = 490

                    def raise_for_status(self):
                        raise torob_prices.httpx.HTTPError("490 Too Many Requests")

                    def json(self):
                        return {}

                return _Throttled()
            return super().get(url, params)

    responses = {
        "RTX 4060": RTX_4060_RESULTS,
        "RX 9070 XT": {"results": [_result("کارت گرافیک سافایر PULSE RX 9070 XT 16GB", 263 * M, "rk-9070")]},
    }
    monkeypatch.setattr(torob_prices, "_make_client", lambda: ThrottledClient(responses, ["RX 9070 XT"]))
    out = io.StringIO()

    call_command("torob_prices", "--delay-ms", "0", stdout=out)
    assert "searchFailed=1 gpu:rx-9070-xt" in out.getvalue()
    assert not Offer.objects.filter(product=seeded["gpu2"], shop_id="torob").exists()

    call_command("torob_prices", "--delay-ms", "0", "--retries", "2", "--retry-wait-min", "0", stdout=out)
    text = out.getvalue()
    assert "retry 1/2: 1 of 2 searches failed" in text
    assert text.rstrip().endswith("searchFailed=0 staleOffersPruned=0 sampleOffersDeleted=0 (categories: gpu)")
    assert Offer.objects.get(product=seeded["gpu2"], shop_id="torob").price_toman == 263 * M


def test_throttled_search_is_not_repeated_inline_and_a_streak_ends_the_pass(db, seeded, monkeypatch):
    """2026-11-29: once the IP was over Torob's quota, every search sent three
    requests (two quick retries) and the 62-search pass kept the block alive.
    A 490 is now not retried inline, and THROTTLE_BREAKER throttled searches in
    a row skip the rest of the pass until the cool-down."""
    monkeypatch.setattr(torob_prices.time, "sleep", lambda seconds: None)
    monkeypatch.setattr(torob_prices, "THROTTLE_BREAKER", 1)
    requests: list[str] = []

    class AlwaysThrottled:
        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

        def get(self, url, params=None):
            requests.append(params["q"])

            class _Throttled:
                status_code = 490

                def raise_for_status(self):
                    raise torob_prices.httpx.HTTPError("490 Too Many Requests")

                def json(self):
                    return {}

            return _Throttled()

    monkeypatch.setattr(torob_prices, "_make_client", lambda: AlwaysThrottled())
    out = io.StringIO()
    call_command("torob_prices", "--delay-ms", "0", "--retries", "1", "--retry-wait-min", "0", stdout=out)
    # two searches per pass, but the first 490 ends each pass: one request per pass
    assert len(requests) == 2
    text = out.getvalue()
    assert "1 searches in a row throttled (HTTP 490) — skipping the other 1 until the cool-down" in text
    assert "searchFailed=2" in text


def test_command_dry_run_and_keep_sample(db, seeded, monkeypatch):
    responses = {
        "RTX 4060": RTX_4060_RESULTS,
        "RX 9070 XT": {"results": [_result("کارت گرافیک سافایر PULSE RX 9070 XT 16GB", 263 * M, "rk-9070")]},
    }
    _run(monkeypatch, responses, "--dry-run")
    assert not Shop.objects.filter(id="torob").exists()
    assert not Offer.objects.filter(shop_id="torob").exists()
    assert Offer.objects.filter(id=seeded["sample_gpu_offer"].id).exists()

    _run(monkeypatch, responses, "--keep-sample")
    assert Offer.objects.filter(id=seeded["sample_gpu_offer"].id).exists()
    assert Offer.objects.filter(product=seeded["gpu1"], shop_id="torob").count() == 1


def _tier(product_id, name, **specs):
    return Product.objects.create(id=product_id, category="psu", brand="generic", name=name, is_generic=True, **specs)


def test_command_prunes_stale_offers_that_no_longer_pass(db, monkeypatch):
    Shop.objects.create(id="torob", name="ترب", city="تهران", base_url="https://torob.com/", is_sample=False)
    bait = _tier("psu--generic--650-bronze", "پاور ۶۵۰ وات برنز", watt=650, rating="bronze", msrp_usd=60)
    gone = _tier("psu--generic--750-gold", "پاور ۷۵۰ وات گلد", watt=750, rating="gold", msrp_usd=90)
    # stored on an earlier run: a click-bait listing that the 100k floor now rejects ...
    stale = Offer.objects.create(
        url="https://torob.com/p/old-bait/slug", shop_id="torob", product=bait,
        title="پاور 650 وات برنز", price_toman=4.5 * M, in_stock=True, match_method="manual",
    )
    stale_snap = PriceSnapshot.objects.create(offer=stale, price_toman=4.5 * M, in_stock=True)
    # ... and a fine offer whose listing simply did not come back in this run
    keep = Offer.objects.create(
        url="https://torob.com/p/not-returned/slug", shop_id="torob", product=gone,
        title="پاور 750 وات گلد", price_toman=16 * M, in_stock=True, match_method="manual",
    )
    responses = {
        "پاور 650 وات برنز": {"results": [_result("پاور 650 وات گیمینگ برنز", 4.5 * M, "old-bait")]},
        "پاور 750 وات گلد": {"results": []},
    }
    out = _run(monkeypatch, responses, "--categories", "psu")
    assert "staleOffersPruned=1" in out
    assert not Offer.objects.filter(id=stale.id).exists()
    # the pruned offer's price history stays with its product
    stale_snap.refresh_from_db()
    assert stale_snap.offer_id is None and stale_snap.product_id == bait.id
    assert Offer.objects.filter(id=keep.id).exists()


def test_command_prices_a_ram_tier_as_a_pair_when_that_is_cheaper(db, monkeypatch):
    for cap in (16, 32, 64):
        Product.objects.create(
            id=f"ram--generic--ddr4-{cap}-3200", category="ram", brand="generic",
            name=f"رم DDR4 {cap} گیگ 3200", is_generic=True,
            memory_type="DDR4", capacity_gb=cap, speed_mhz=3200, msrp_usd=40 * cap // 16,
        )

    def ram(cap, price, rk):
        return _result(f"رم کروشیال تک کاناله مدل CT{cap} ظرفیت {cap} گیگابایت DDR4-3200", price, rk)

    responses = {
        "رم DDR4 16 گیگ 3200": {"results": [ram(16, 22 * M, "r16a")]},
        "رم DDR4 32 گیگ 3200": {"results": [ram(32, 64 * M, "r32a")]},   # one big module
        "رم DDR4 64 گیگ 3200": {"results": [ram(64, 185 * M, "r64a")]},
    }
    _run(monkeypatch, responses, "--categories", "ram")

    pair = Offer.objects.get(product_id="ram--generic--ddr4-32-3200", shop_id="torob")
    assert pair.price_toman == 44 * M                      # two 16GB modules, not the 64M stick
    assert pair.title.startswith("2 عدد: ")
    assert pair.url.endswith("/r16a/slug#x2")
    quad = Offer.objects.get(product_id="ram--generic--ddr4-64-3200", shop_id="torob")
    assert quad.price_toman == 88 * M and quad.url.endswith("#x4")
    single = Offer.objects.get(product_id="ram--generic--ddr4-16-3200", shop_id="torob")
    assert single.price_toman == 22 * M                    # still its own offer

    # a real 32GB kit shows up below the pair price -> back to one product; the
    # 16GB offer shares the listing page and must not be re-pointed or dropped
    responses["رم DDR4 32 گیگ 3200"] = {"results": [ram(32, 40 * M, "r32kit")]}
    _run(monkeypatch, responses, "--categories", "ram")
    again = Offer.objects.get(product_id="ram--generic--ddr4-32-3200", shop_id="torob")
    assert again.price_toman == 40 * M and again.url.endswith("/r32kit/slug")
    assert Offer.objects.get(product_id="ram--generic--ddr4-16-3200", shop_id="torob").price_toman == 22 * M
