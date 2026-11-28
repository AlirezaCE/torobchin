"""Port of src/lib/catalog.ts — catalog cache (60s TTL + shared version number),
parts browse query, filter options, part detail. Products are dicts with the
same camelCase keys as the TS CatalogProduct (so JSON responses match
shape-for-shape).

Offer validity (one rule everywhere): in stock, price > 0 and seen within
OFFER_MAX_AGE_HOURS — for EVERY shop, sample shops included. The only
exception is the "estimated" pseudo-shop of `seed_sample_offers
--only-generic`: its prices are synthesized on purpose from the MSRP for
generic parts that have no real listing, are never refreshed by a crawl, and
are flagged `isEstimated` in every response, so they do not expire.
"""
import logging
import threading
import time
from datetime import datetime, timedelta, timezone

from django.core.cache import cache
from django.db.models import Count, F, FloatField, Func, Max, Min, OuterRef, Prefetch, Q, Subquery, Value
from django.db.models.functions import Cast

from core.domain.selection import priced_by_category
from core.env import env_num
from core.fa import fa
from core.format_fa import js_round, to_fa_digits
from core.models import GpuChip, CpuModel, Offer, PriceSnapshot, Product

logger = logging.getLogger(__name__)

CACHE_TTL_S = 60.0
# How often a worker asks the shared cache whether the catalog changed
# (torob_prices / seed / admin match bump `catalog:version`).
VERSION_CHECK_S = 5.0
VERSION_KEY = "catalog:version"

_cache: dict = {"at": 0.0, "data": None, "version": None, "checked": 0.0}
# Only one thread rebuilds the catalog. While it does, the other threads keep
# serving the previous catalog (only the very first build makes them wait).
_cache_lock = threading.Lock()

ESTIMATED_SHOP_ID = "estimated"

RES_LIST = ["1080p", "1440p"]

PARTS_SORTS = ("price_asc", "price_desc", "value", "shops")

PARTS_Q_MAX = 80
# Persian/Arabic digits -> ASCII, Arabic yeh/alef maksura/kaf -> Persian (same
# as core.normalize). Used on both sides of the parts name search.
_Q_FROM = "۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩يىك"
_Q_TO = "01234567890123456789ییک"
_Q_TABLE = str.maketrans(_Q_FROM, _Q_TO)


def offer_max_age_hours() -> float:
    v = env_num("OFFER_MAX_AGE_HOURS", 72)
    return v if (v == v and v != float("inf") and v > 0) else 72  # Number.isFinite && > 0


def offer_cutoff() -> datetime:
    return datetime.now(timezone.utc) - timedelta(hours=offer_max_age_hours())


def is_valid_offer(o: Offer, cutoff: datetime) -> bool:
    return (
        o.in_stock and o.price_toman > 0
        and (o.shop_id == ESTIMATED_SHOP_ID or o.last_seen_at >= cutoff)
    )


def is_fresh_offer(o: Offer, cutoff: datetime) -> bool:
    """Not expired (stock state aside)."""
    return o.shop_id == ESTIMATED_SHOP_ID or o.last_seen_at >= cutoff


def newest_real_price() -> tuple[datetime | None, float | None]:
    """(last time a real — non-sample — offer was seen, its age in hours).
    One aggregate query; used by /api/health and `manage.py price_age`."""
    newest = Offer.objects.filter(shop__is_sample=False).aggregate(m=Max("last_seen_at"))["m"]
    if newest is None:
        return None, None
    return newest, round((datetime.now(timezone.utc) - newest).total_seconds() / 3600, 1)


def iso_z(dt: datetime) -> str:
    """JS new Date().toISOString() format: YYYY-MM-DDTHH:MM:SS.sssZ (UTC)."""
    dt = dt.astimezone(timezone.utc)
    return dt.strftime("%Y-%m-%dT%H:%M:%S") + f".{dt.microsecond // 1000:03d}Z"


def _chip_dict(chip: GpuChip | None) -> dict | None:
    if chip is None:
        return None
    return {
        "id": chip.id, "family": chip.family, "vendor": chip.vendor, "name": chip.name,
        "vramGb": chip.vram_gb, "boardPowerW": chip.board_power_w, "perfIndex": chip.perf_index,
        "computeIndex": chip.compute_index,
        "defaultLengthMm": chip.default_length_mm, "msrpUsd": chip.msrp_usd,
        "legacy": chip.legacy, "verified": chip.verified,
    }


def _cpu_dict(cpu: CpuModel | None) -> dict | None:
    if cpu is None:
        return None
    return {
        "id": cpu.id, "brand": cpu.brand, "name": cpu.name, "socket": cpu.socket,
        "memorySupport": cpu.memory_support, "powerW": cpu.power_w, "gamingIndex": cpu.gaming_index,
        "singleIndex": cpu.single_index, "multiIndex": cpu.multi_index,
        "cores": cpu.cores, "threads": cpu.threads, "quickSync": cpu.quick_sync, "igpu": cpu.igpu,
        "boxIncludesCooler": cpu.box_includes_cooler, "msrpUsd": cpu.msrp_usd,
        "legacy": cpu.legacy, "verified": cpu.verified,
    }


def _to_product(row: Product, valid: list, fallback_image: str | None = None) -> dict:
    """`valid` = the row's valid offers (shop loaded). `fallback_image` = an
    image from any other offer of the product, used when no valid one has one."""
    valid = list(valid)
    # price asc, then lastSeen desc (JS: a.price-b.price || b.lastSeen-a.lastSeen)
    valid.sort(key=lambda o: (o.price_toman, -o.last_seen_at.timestamp()))
    best = valid[0] if valid else None
    cpu_model = _cpu_dict(row.cpu_model) if row.cpu_model_id else None
    product = {
        "id": row.id,
        "category": row.category,
        "brand": row.brand,
        "name": row.name,
        "isGeneric": row.is_generic,
        "needsReview": row.needs_review,
        "gpuChipId": row.gpu_chip_id,
        "gpuChip": _chip_dict(row.gpu_chip) if row.gpu_chip_id else None,
        "modelLine": row.model_line,
        "lengthMm": row.length_mm,
        "lengthEstimated": row.length_estimated,
        "cpuModelId": row.cpu_model_id,
        "cpuModel": cpu_model,
        "packaging": row.packaging,
        "socket": row.socket if row.socket is not None else (cpu_model or {}).get("socket"),
        "chipset": row.chipset,
        "memoryType": row.memory_type,
        "formFactor": row.form_factor,
        "capacityGb": row.capacity_gb,
        "speedMhz": row.speed_mhz,
        "watt": row.watt,
        "rating": row.rating,
        "supportedFormFactors": row.supported_form_factors,
        "maxGpuLengthMm": row.max_gpu_length_mm,
        "maxCoolerHeightMm": row.max_cooler_height_mm,
        "dimensionsEstimated": row.dimensions_estimated,
        "interface": row.interface,
        "coolerSockets": row.cooler_sockets,
        "heightMm": row.height_mm,
        "maxPowerW": row.max_power_w,
        "msrpUsd": row.msrp_usd,
        "best": {
            "id": best.id,
            "shopId": best.shop_id,
            "shopName": best.shop.name,
            "shopCity": best.shop.city,
            "shopIsSample": best.shop.is_sample,
            "priceToman": best.price_toman,
            "url": best.url,
            "warranty": best.warranty,
            "inStock": best.in_stock,
            "lastSeenAt": iso_z(best.last_seen_at),
            # the real listing title (Torob/shop); sample and estimated
            # offers only repeat the product name, so they have none
            "title": None if best.shop.is_sample else best.title,
        } if best else None,
        "offerCount": len(valid),
        # first image found: cheapest valid offer first, then any other offer
        "imageUrl": next((o.image_url for o in valid if o.image_url), None) or fallback_image or None,
    }
    last_seen = None
    for o in valid:
        if last_seen is None or o.last_seen_at > last_seen:
            last_seen = o.last_seen_at
    return {
        "product": product,
        "validOfferCount": len(valid),
        "shopIds": [o.shop_id for o in valid],
        "lastSeen": last_seen,
    }


def _shared_version():
    """The catalog version in the shared cache (None if the cache is down)."""
    try:
        return cache.get(VERSION_KEY, 0)
    except Exception:
        logger.warning("catalog version check failed", exc_info=True)
        return None


def bump_catalog_version() -> None:
    """Tell every worker that products/offers changed (call AFTER the commit).
    Also drops this process's copy right away."""
    try:
        cache.add(VERSION_KEY, 0, timeout=None)
        cache.incr(VERSION_KEY)
    except ValueError:
        cache.set(VERSION_KEY, 1, timeout=None)
    except Exception:
        logger.warning("catalog version bump failed", exc_info=True)
    reset_catalog_cache()


def _needs_rebuild(now: float) -> bool:
    if now - _cache["at"] >= CACHE_TTL_S:
        return True
    if now - _cache["checked"] >= VERSION_CHECK_S:
        _cache["checked"] = now
        version = _shared_version()
        if version is not None and version != _cache["version"]:
            return True
    return False


def _rebuild() -> dict:
    version = _shared_version()  # read BEFORE building: a bump during the build triggers another
    data = _build_catalog()
    now = time.monotonic()
    _cache.update(data=data, at=now, checked=now, version=version)
    return data


def get_catalog() -> dict:
    data = _cache["data"]
    if data is not None:
        if not _needs_rebuild(time.monotonic()):
            return data
        # stale: one thread rebuilds, every other thread keeps the old catalog
        if not _cache_lock.acquire(blocking=False):
            return data
        try:
            return _rebuild()
        except Exception:
            logger.exception("catalog rebuild failed; serving the previous catalog")
            _cache["at"] = time.monotonic()  # retry after the next TTL, not on every request
            return data
        finally:
            _cache_lock.release()
    with _cache_lock:
        # nothing to serve yet: wait for the first build (another thread may have done it)
        if _cache["data"] is not None:
            return _cache["data"]
        return _rebuild()


def _build_catalog() -> dict:
    cutoff = offer_cutoff()
    valid_offers = (
        Offer.objects
        .filter(in_stock=True, price_toman__gt=0)
        .filter(Q(shop_id=ESTIMATED_SHOP_ID) | Q(last_seen_at__gte=cutoff))
        .select_related("shop")
        .order_by("pk")
    )
    rows = (
        Product.objects
        .select_related("gpu_chip", "cpu_model")
        .prefetch_related(Prefetch("offers", queryset=valid_offers, to_attr="valid_offers"))
        .order_by("pk")
    )
    # one image per product from ANY offer (used when no valid offer has one)
    images = dict(
        Offer.objects
        .filter(product_id__isnull=False, image_url__isnull=False)
        .exclude(image_url="")
        .order_by("product_id", "-last_seen_at", "pk")
        .distinct("product_id")
        .values_list("product_id", "image_url")
    )
    products: list[dict] = []
    shop_ids: set[str] = set()
    offers_count = 0
    updated_at: datetime | None = None
    for row in rows:
        out = _to_product(row, row.valid_offers, images.get(row.pk))
        products.append(out["product"])
        if out["validOfferCount"] > 0:
            offers_count += out["validOfferCount"]
            shop_ids.update(out["shopIds"])
            if out["lastSeen"] and (updated_at is None or out["lastSeen"] > updated_at):
                updated_at = out["lastSeen"]
    data = {
        "products": products,
        "dataStatus": {
            "shops": len(shop_ids),
            "offers": offers_count,
            "updatedAt": iso_z(updated_at) if updated_at else None,
        },
        # priced products per category, cheapest first — sorted once here
        # instead of inside every generator/upgrade loop
        "byPrice": priced_by_category(products),
    }
    return data


def reset_catalog_cache() -> None:
    _cache["data"] = None


# ---------------------------------------------------------------------------
# Parts browse query (shared by /api/parts and /parts/[category])
# ---------------------------------------------------------------------------

def parse_parts_query(category: str, sp: dict) -> dict:
    def one(k):
        v = sp.get(k)
        s = v[0] if isinstance(v, list) else v
        return s if s not in ("", None) else None

    def num(k):
        s = one(k)
        if s is None:
            return None
        try:
            n = float(s)
        except ValueError:
            return None
        return n if n == n and n not in (float("inf"), float("-inf")) else None

    def lst(k):
        s = one(k)
        return [x for x in s.split(",") if x] if s else None

    def num_list(k):
        l = lst(k)
        if not l:
            return None
        nums = []
        for x in l:
            try:
                f = float(x)
            except ValueError:
                continue
            if f == f and f not in (float("inf"), float("-inf")):
                nums.append(f)
        return nums or None

    page_raw = num("page") or 1
    page = max(1, int(page_raw))  # Math.trunc
    return {
        "category": category,
        "q": normalize_parts_q(one("q")),
        "min": num("min"),
        "max": num("max"),
        "brands": lst("brand"),
        "chips": lst("chip"),
        "socket": one("socket"),
        "memoryType": one("memoryType"),
        "formFactor": one("formFactor"),
        "vram": num_list("vram"),
        "capacity": num_list("capacity"),
        "wattMin": num("watt"),
        "stockOnly": one("stock") == "1",
        "sort": one("sort"),
        "page": page,
        "perPage": 24,
    }


def normalize_parts_q(raw) -> str | None:
    """`q` of /api/parts: trimmed, max 80 chars, Persian/Arabic digits -> ASCII,
    ي/ى -> ی, ك -> ک. Empty -> None (no filter)."""
    if not raw or not isinstance(raw, str):
        return None
    q = raw.strip()[:PARTS_Q_MAX].translate(_Q_TABLE).strip()
    return q or None


def _valid_offer_q() -> Q:
    """Same rule as is_valid_offer(), written as a database filter on Product.offers:
    in stock AND price > 0 AND (estimated pseudo-shop OR seen within OFFER_MAX_AGE_HOURS)."""
    cutoff = offer_cutoff()
    return (
        Q(offers__in_stock=True)
        & Q(offers__price_toman__gt=0)
        & (Q(offers__shop_id=ESTIMATED_SHOP_ID) | Q(offers__last_seen_at__gte=cutoff))
    )


def _whole_numbers(values: list) -> list[int]:
    """[8.0, 12.0, 8.5] -> [8, 12]. Integer DB columns can only equal whole numbers."""
    return [int(v) for v in values if float(v).is_integer()]


def query_products(q: dict) -> dict:
    """Parts browse page. Filtering, sorting and pagination run in PostgreSQL
    (not in Python), so this stays fast when there are many products/offers."""
    per_page = q["perPage"]
    empty = {"items": [], "total": 0, "page": 1, "pages": 1}

    valid = _valid_offer_q()
    image_sq = (
        Offer.objects
        .filter(product=OuterRef("pk"), image_url__isnull=False)
        .exclude(image_url="")
        .order_by("price_toman")
        .values("image_url")[:1]
    )
    qs = (
        Product.objects
        .filter(category=q["category"])
        .select_related("gpu_chip", "cpu_model")
        .annotate(
            best_price=Min("offers__price_toman", filter=valid),
            offer_count=Count("offers", filter=valid, distinct=True),
            image=Subquery(image_sq),
        )
        .filter(best_price__isnull=False)  # products without a valid offer are not listed
    )

    if q.get("q"):
        # case-insensitive substring of the name, digits/ی/ک normalised on both sides
        qs = qs.annotate(
            name_norm=Func(F("name"), Value(_Q_FROM), Value(_Q_TO), function="TRANSLATE")
        ).filter(name_norm__icontains=q["q"])
    if q.get("brands"):
        qs = qs.filter(brand__in=q["brands"])
    if q.get("chips"):
        qs = qs.filter(gpu_chip_id__in=q["chips"])
    if q.get("socket"):
        # a CPU product may have no own socket; then its CPU model's socket counts
        qs = qs.filter(Q(socket=q["socket"]) | Q(socket__isnull=True, cpu_model__socket=q["socket"]))
    if q.get("memoryType"):
        qs = qs.filter(memory_type=q["memoryType"])
    if q.get("formFactor"):
        qs = qs.filter(form_factor=q["formFactor"])
    if q.get("vram"):
        qs = qs.filter(gpu_chip__vram_gb__in=_whole_numbers(q["vram"]))
    if q.get("capacity"):
        qs = qs.filter(capacity_gb__in=_whole_numbers(q["capacity"]))
    if q.get("wattMin") is not None and q["wattMin"] > 0:
        qs = qs.filter(watt__gte=q["wattMin"])
    if q.get("min") is not None:
        qs = qs.filter(best_price__gte=q["min"])
    if q.get("max") is not None:
        qs = qs.filter(best_price__lte=q["max"])

    sort = q.get("sort")
    if sort == "price_desc":
        qs = qs.order_by("-best_price", "pk")
    elif sort == "value":
        # «عملکرد به قیمت»: performance index per toman, BEST value first.
        if q["category"] == "gpu":
            perf_field = "gpu_chip__perf_index"
        elif q["category"] == "cpu":
            perf_field = "cpu_model__gaming_index"
        else:
            return empty  # only gpu/cpu have a performance index
        qs = (
            qs.filter(**{f"{perf_field}__isnull": False})
            .annotate(value_score=Cast(F(perf_field), FloatField()) / Cast(F("best_price"), FloatField()))
            .order_by("-value_score", "pk")
        )
    elif sort == "shops":
        qs = qs.order_by("-offer_count", "best_price", "pk")
    else:  # price_asc / default
        qs = qs.order_by("best_price", "pk")

    total = qs.count()
    pages = max(1, -(-total // per_page))
    page = min(q["page"], pages)
    start = (page - 1) * per_page

    def perf_of(row: Product):
        if row.category == "gpu" and row.gpu_chip is not None:
            return row.gpu_chip.perf_index
        if row.category == "cpu" and row.cpu_model is not None:
            return row.cpu_model.gaming_index
        return None

    items = [
        {
            "id": row.id,
            "category": row.category,
            "brand": row.brand,
            "name": row.name,
            "priceToman": row.best_price,
            "offerCount": row.offer_count,
            "perfIndex": perf_of(row),
            "imageUrl": row.image,
        }
        for row in qs[start:start + per_page]
    ]
    return {"items": items, "total": total, "page": page, "pages": pages}


def get_filter_options(category: str) -> dict:
    cat = get_catalog()
    lst = [p for p in cat["products"] if p["category"] == category]

    def uniq_sorted(vs):
        return sorted(set(vs))

    chips = []
    for cid in uniq_sorted(p["gpuChip"]["id"] for p in lst if p["gpuChip"]):
        chip = next(p["gpuChip"] for p in lst if (p.get("gpuChip") or {}).get("id") == cid)
        chips.append({"id": cid, "name": chip["name"]})
    return {
        "brands": uniq_sorted(p["brand"] for p in lst),
        "chips": chips,
        "vram": uniq_sorted(p["gpuChip"]["vramGb"] for p in lst if p["gpuChip"]),
        "sockets": uniq_sorted(p["socket"] for p in lst if p["socket"] is not None),
        "memoryTypes": uniq_sorted(p["memoryType"] for p in lst if p["memoryType"] is not None),
        "formFactors": uniq_sorted(p["formFactor"] for p in lst if p["formFactor"] is not None),
        "capacities": sorted(set(p["capacityGb"] for p in lst if p["capacityGb"] is not None)),
        "watts": sorted(set(p["watt"] for p in lst if p["watt"] is not None)),
    }


# ---------------------------------------------------------------------------
# Part detail (product page + /api/parts/[id])
# ---------------------------------------------------------------------------

def _capacity_text(gb: int) -> str:
    if gb >= 1000 and gb % 1000 == 0:
        return f"{to_fa_digits(gb / 1000)} ترابایت"
    return f"{to_fa_digits(gb)} گیگابایت"


def build_specs(p: dict) -> list:
    spec = fa["part"]["spec"]
    rows: list[dict] = []

    def add(key, value):
        if value is None or value == "":
            return
        rows.append({"key": key, "value": str(value)})

    cat = p["category"]
    if cat == "gpu":
        chip = p.get("gpuChip")
        add(spec["chip"], (chip or {}).get("name"))
        add(spec["vram"], f"{to_fa_digits(chip['vramGb'])} {fa['common']['gb']}" if chip else None)
        add(spec["power"], f"{to_fa_digits(chip['boardPowerW'])} {fa['common']['watt']}" if chip else None)
        add(spec["length"], f"{to_fa_digits(p['lengthMm'])} {fa['common']['mm']}{' (تخمینی)' if p['lengthEstimated'] else ''}" if p["lengthMm"] is not None else None)
    elif cat == "cpu":
        cpu = p.get("cpuModel")
        add(spec["socket"], (cpu or {}).get("socket"))
        add(spec["packaging"], spec.get(p["packaging"]) if p.get("packaging") else None)
        add(spec["cooler"], spec["yes"] if (cpu and p.get("packaging") == "box" and cpu["boxIncludesCooler"]) else spec["no"])
        add(spec["power"], f"{to_fa_digits(cpu['powerW'])} {fa['common']['watt']}" if cpu else None)
    elif cat == "motherboard":
        add(spec["chipset"], p["chipset"])
        add(spec["socket"], p["socket"])
        add(spec["memoryType"], p["memoryType"])
        add(spec["formFactor"], p["formFactor"])
    elif cat == "ram":
        add(spec["memoryType"], p["memoryType"])
        add(spec["capacity"], _capacity_text(p["capacityGb"]) if p["capacityGb"] is not None else None)
        add(spec["speed"], f"{to_fa_digits(p['speedMhz'])} مگاهرتز" if p["speedMhz"] is not None else None)
    elif cat == "psu":
        add(spec["watt"], f"{to_fa_digits(p['watt'])} {fa['common']['watt']}" if p["watt"] is not None else None)
        add(spec["rating"], p["rating"])
    elif cat == "case":
        add(spec["formFactor"], p["supportedFormFactors"])
        add(spec["maxGpu"], f"{to_fa_digits(p['maxGpuLengthMm'])} {fa['common']['mm']}" if p["maxGpuLengthMm"] is not None else None)
        add(spec["maxCooler"], f"{to_fa_digits(p['maxCoolerHeightMm'])} {fa['common']['mm']}" if p["maxCoolerHeightMm"] is not None else None)
    elif cat == "ssd":
        add(spec["iface"], p["interface"])
        add(spec["capacity"], _capacity_text(p["capacityGb"]) if p["capacityGb"] is not None else None)
    elif cat == "cooler":
        add(spec["socket"], p["coolerSockets"])
        add(spec["height"], f"{to_fa_digits(p['heightMm'])} {fa['common']['mm']}" if p["heightMm"] is not None else None)
        add(spec["power"], f"{to_fa_digits(p['maxPowerW'])} {fa['common']['watt']}" if p["maxPowerW"] is not None else None)
    return rows


def build_badges(p: dict) -> list:
    cat = p["category"]
    if cat == "gpu":
        chip = p.get("gpuChip")
        return [
            x for x in (
                f"حافظه {to_fa_digits(chip['vramGb'])} گیگ" if chip else "",
                f"{to_fa_digits(chip['boardPowerW'])} وات" if chip else "",
                f"طول {to_fa_digits(p['lengthMm'])} میلی‌متر" if p["lengthMm"] is not None else "",
            ) if x
        ]
    if cat == "cpu":
        cpu = p.get("cpuModel") or {}
        return [x for x in (cpu.get("socket") or "", fa["part"]["spec"].get(p["packaging"], "") if p.get("packaging") else "") if x]
    if cat == "motherboard":
        return [x for x in (p["chipset"] or "", p["memoryType"] or "", p["formFactor"] or "") if x]
    if cat == "ram":
        return [x for x in (p["memoryType"] or "", _capacity_text(p["capacityGb"]) if p["capacityGb"] is not None else "") if x]
    if cat == "psu":
        return [x for x in (f"{to_fa_digits(p['watt'])} وات" if p["watt"] is not None else "", p["rating"] or "") if x]
    if cat == "ssd":
        return [x for x in (p["interface"] or "", _capacity_text(p["capacityGb"]) if p["capacityGb"] is not None else "") if x]
    if cat == "case":
        return [f"کارت تا {to_fa_digits(p['maxGpuLengthMm'])} میلی‌متر"] if p["maxGpuLengthMm"] is not None else []
    if cat == "cooler":
        return [f"ارتفاع {to_fa_digits(p['heightMm'])} میلی‌متر"] if p["heightMm"] is not None else []
    return []


def build_game_fps(p: dict):
    from core.domain.workloads import benchmarked_games

    games = benchmarked_games()
    if p["category"] == "gpu" and p.get("gpuChip"):
        chip = p["gpuChip"]
        return [
            {
                "gameId": g["id"],
                "nameFa": g["nameFa"],
                "fps": {
                    res: js_round(
                        (g["gpuRefFps"][res] * chip["perfIndex"]) / 100
                        * (0.8 if chip["vramGb"] < g["vramNeedGb"][res] else 1)
                    )
                    for res in RES_LIST
                },
            }
            for g in games
        ]
    if p["category"] == "cpu" and p.get("cpuModel"):
        cpu = p["cpuModel"]
        return [
            {
                "gameId": g["id"],
                "nameFa": g["nameFa"],
                "fps": {res: js_round((g["cpuRefFps"][res] * cpu["gamingIndex"]) / 100) for res in RES_LIST},
            }
            for g in games
        ]
    return None


def get_part_detail(pid: str):
    row = (
        Product.objects
        .select_related("gpu_chip", "cpu_model")
        .prefetch_related("offers__shop")
        .filter(id=pid)
        .first()
    )
    if row is None:
        return None
    cutoff_valid = offer_cutoff()
    all_offers = list(row.offers.all())
    valid = [o for o in all_offers if is_valid_offer(o, cutoff_valid)]
    fallback_image = next((o.image_url for o in all_offers if o.image_url), None)
    product = _to_product(row, valid, fallback_image)["product"]
    # expired offers (not seen within OFFER_MAX_AGE_HOURS) are not listed: an old
    # price must never show up as the cheapest seller. Out-of-stock but fresh
    # offers stay (last, marked inStock=false).
    offers = sorted(
        (o for o in all_offers if is_fresh_offer(o, cutoff_valid)),
        key=lambda o: (not o.in_stock, o.price_toman),  # inStock desc, price asc
    )
    offer_rows = [
        {
            "id": o.id,
            "shopName": o.shop.name,
            "shopCity": o.shop.city,
            "title": o.title,
            "desc": o.warranty,
            "warranty": o.warranty,
            "estimated": o.shop_id == ESTIMATED_SHOP_ID,
            "priceToman": o.price_toman,
            "inStock": o.in_stock,
            "url": o.url,
            "lastSeenAt": iso_z(o.last_seen_at),
        }
        for o in offers
    ]
    cutoff = datetime.now(timezone.utc) - timedelta(days=30)
    # history belongs to the product (it survives replaced/pruned offers);
    # snapshots without a product fall back to their offer's current product
    snapshots = (
        PriceSnapshot.objects
        .filter(Q(product_id=pid) | Q(product_id__isnull=True, offer__product_id=pid))
        .filter(in_stock=True, taken_at__gte=cutoff)
        .order_by("taken_at")
    )
    by_day: dict[str, int] = {}
    for s in snapshots:
        day = iso_z(s.taken_at)[:10]
        prev = by_day.get(day)
        if prev is None or s.price_toman < prev:
            by_day[day] = s.price_toman
    history = [{"date": d, "minPrice": m} for d, m in sorted(by_day.items())]
    return {
        "product": product,
        "offers": offer_rows,
        "history": history,
        "specs": build_specs(product),
        "gameFps": build_game_fps(product),
    }
