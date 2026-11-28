"""Django models mirroring prisma/schema.prisma (Prisma optional relations
default to SetNull; required ones to Restrict -> PROTECT). Price columns are
BigInteger because prices approach 2e9 (the crawler rejects >= 2e9)."""
import uuid

from django.db import models
from django.utils import timezone


def _uuid_hex() -> str:
    return uuid.uuid4().hex


class Shop(models.Model):
    id = models.CharField(max_length=100, primary_key=True)
    name = models.CharField(max_length=200)
    city = models.CharField(max_length=100, default="تهران")
    base_url = models.CharField(max_length=500)
    is_sample = models.BooleanField(default=False)

    def __str__(self) -> str:
        return self.id


class GpuChip(models.Model):
    id = models.CharField(max_length=100, primary_key=True)
    family = models.CharField(max_length=100)
    vendor = models.CharField(max_length=50)
    name = models.CharField(max_length=200)
    vram_gb = models.IntegerField()
    board_power_w = models.IntegerField()
    perf_index = models.FloatField()
    # GPU compute/render index (Blender-class), RTX 4060 = 100; PLACEHOLDER until §14 data lands
    compute_index = models.FloatField(null=True, blank=True)
    default_length_mm = models.IntegerField()
    msrp_usd = models.IntegerField()
    legacy = models.BooleanField(default=False)
    verified = models.BooleanField(default=False)

    def __str__(self) -> str:
        return self.id


class CpuModel(models.Model):
    id = models.CharField(max_length=100, primary_key=True)
    brand = models.CharField(max_length=50)
    name = models.CharField(max_length=200)
    socket = models.CharField(max_length=50)
    # comma separated: "DDR4" | "DDR5" | "DDR4,DDR5" (kept as CSV for parity)
    memory_support = models.CharField(max_length=50)
    power_w = models.IntegerField()
    gaming_index = models.FloatField()
    # Cinebench-class indices, i5-12400F = 100; PLACEHOLDER until §14 data lands
    single_index = models.FloatField(null=True, blank=True)
    multi_index = models.FloatField(null=True, blank=True)
    cores = models.IntegerField(null=True, blank=True)
    threads = models.IntegerField(null=True, blank=True)
    # Intel iGPU hardware encode (non-F chips) — shown as a check for video-edit
    quick_sync = models.BooleanField(default=False)
    # has built-in graphics (video output without a graphics card) — the
    # "daily jobs" mode only builds around these CPUs
    igpu = models.BooleanField(default=False)
    box_includes_cooler = models.BooleanField()
    msrp_usd = models.IntegerField()
    legacy = models.BooleanField(default=False)
    verified = models.BooleanField(default=False)

    def __str__(self) -> str:
        return self.id


class Product(models.Model):
    # gpu|cpu|motherboard|ram|psu|case|ssd|cooler
    CATEGORY_VALUES = [
        "gpu", "cpu", "motherboard", "ram", "psu", "case", "ssd", "cooler",
    ]

    id = models.CharField(max_length=200, primary_key=True)
    category = models.CharField(max_length=20)
    # lowercase latin key from brand-aliases, "generic", or "unknown"
    brand = models.CharField(max_length=100)
    name = models.CharField(max_length=300)
    is_generic = models.BooleanField(default=False)
    needs_review = models.BooleanField(default=False)
    gpu_chip = models.ForeignKey(
        GpuChip, null=True, blank=True, on_delete=models.SET_NULL, related_name="products"
    )
    model_line = models.CharField(max_length=100, null=True, blank=True)
    length_mm = models.IntegerField(null=True, blank=True)
    length_estimated = models.BooleanField(default=False)
    cpu_model = models.ForeignKey(
        CpuModel, null=True, blank=True, on_delete=models.SET_NULL, related_name="products"
    )
    packaging = models.CharField(max_length=10, null=True, blank=True)  # box|tray
    socket = models.CharField(max_length=50, null=True, blank=True)
    chipset = models.CharField(max_length=50, null=True, blank=True)
    memory_type = models.CharField(max_length=10, null=True, blank=True)  # DDR4|DDR5
    form_factor = models.CharField(max_length=10, null=True, blank=True)  # ATX|mATX|ITX
    capacity_gb = models.IntegerField(null=True, blank=True)  # ram, ssd
    speed_mhz = models.IntegerField(null=True, blank=True)
    watt = models.IntegerField(null=True, blank=True)
    rating = models.CharField(max_length=20, null=True, blank=True)
    supported_form_factors = models.CharField(max_length=50, null=True, blank=True)  # "ATX,mATX,ITX"
    max_gpu_length_mm = models.IntegerField(null=True, blank=True)
    max_cooler_height_mm = models.IntegerField(null=True, blank=True)
    dimensions_estimated = models.BooleanField(default=False)
    interface = models.CharField(max_length=10, null=True, blank=True)  # NVMe|SATA
    cooler_sockets = models.CharField(max_length=100, null=True, blank=True)  # "AM4,AM5,LGA1700"
    height_mm = models.IntegerField(null=True, blank=True)
    max_power_w = models.IntegerField(null=True, blank=True)
    msrp_usd = models.IntegerField(null=True, blank=True)

    class Meta:
        indexes = [models.Index(fields=["category"])]

    def __str__(self) -> str:
        return self.id


class Offer(models.Model):
    id = models.CharField(max_length=32, primary_key=True, default=_uuid_hex)
    url = models.CharField(max_length=1000, unique=True)
    shop = models.ForeignKey(Shop, on_delete=models.PROTECT, related_name="offers")
    product = models.ForeignKey(
        Product, null=True, blank=True, on_delete=models.SET_NULL, related_name="offers"
    )
    title = models.CharField(max_length=500)
    price_toman = models.BigIntegerField()
    in_stock = models.BooleanField()
    warranty = models.CharField(max_length=200, null=True, blank=True)
    # product photo URL from the shop page (JSON-LD "image" or og:image); may be empty
    image_url = models.CharField(max_length=1000, null=True, blank=True)
    # rule|llm|manual|none|ignored
    match_method = models.CharField(max_length=20, default="none")
    match_confidence = models.FloatField(default=0)
    first_seen_at = models.DateTimeField(default=timezone.now)
    last_seen_at = models.DateTimeField(default=timezone.now)

    class Meta:
        indexes = [
            models.Index(fields=["product"]),
            models.Index(fields=["shop"]),
        ]

    def __str__(self) -> str:
        return self.url


class PriceSnapshot(models.Model):
    """One observed price. Belongs to the PRODUCT it was a price of (the price
    history of the part page), and to the offer it came from while that offer
    exists: deleting an offer (a pruned or replaced Torob listing) keeps the
    history (offer -> NULL)."""

    id = models.CharField(max_length=32, primary_key=True, default=_uuid_hex)
    offer = models.ForeignKey(
        Offer, null=True, blank=True, on_delete=models.SET_NULL, related_name="snapshots"
    )
    product = models.ForeignKey(
        Product, null=True, blank=True, on_delete=models.CASCADE, related_name="snapshots"
    )
    price_toman = models.BigIntegerField()
    in_stock = models.BooleanField()
    taken_at = models.DateTimeField(default=timezone.now)

    class Meta:
        indexes = [
            models.Index(fields=["offer", "taken_at"]),
            models.Index(fields=["product", "taken_at"], name="core_snap_product_taken_idx"),
        ]

    def save(self, *args, **kwargs):
        # a snapshot records the price of the offer's product at that moment
        if self.product_id is None and self.offer_id is not None:
            cached_offer = self._state.fields_cache.get("offer")
            if cached_offer is not None:
                self.product_id = cached_offer.product_id
            else:
                self.product_id = Offer.objects.filter(pk=self.offer_id).values_list("product_id", flat=True).first()
        super().save(*args, **kwargs)

    def __str__(self) -> str:
        return f"{self.offer_id}@{self.taken_at}"


class GameProfile(models.Model):
    """Requirements of a Steam game, collected OFFLINE by fetch_game_reqs (or
    by the single live lookup for an unknown title). Everything the workload
    engine needs to place a game in a demand tier."""

    id = models.CharField(max_length=40, primary_key=True)  # "steam-578080"
    steam_appid = models.IntegerField(unique=True)
    name = models.CharField(max_length=200)
    tier = models.CharField(max_length=30, null=True, blank=True)  # null = unparsed
    rec_gpu_text = models.CharField(max_length=300, blank=True, default="")
    rec_cpu_text = models.CharField(max_length=300, blank=True, default="")
    rec_gpu_perf = models.FloatField(null=True, blank=True)
    rec_ram_gb = models.IntegerField(null=True, blank=True)
    rec_vram_gb = models.IntegerField(null=True, blank=True)
    storage_gb = models.IntegerField(null=True, blank=True)
    used_minimum = models.BooleanField(default=False)  # recommended section was missing
    status = models.CharField(max_length=20)  # ok | unparsed | not_game
    most_played_rank = models.IntegerField(null=True, blank=True)
    fetched_at = models.DateTimeField(default=timezone.now)

    def __str__(self) -> str:
        return self.id


class GameSearchCache(models.Model):
    """Normalized English title -> Steam appid. steam_appid null is a NEGATIVE
    cache entry (title not found), so we stop asking Steam for it for a week."""

    query = models.CharField(max_length=120, primary_key=True)
    steam_appid = models.IntegerField(null=True, blank=True)
    fetched_at = models.DateTimeField(default=timezone.now)

    def __str__(self) -> str:
        return self.query


class SharedCounter(models.Model):
    """Small counters shared by every worker, each updated by ONE atomic SQL
    statement (core.counters): the per-IP rate-limit windows, the Steam
    live-lookup cap and the catalog version. `expires` NULL = never expires
    (the catalog version); expired window rows are deleted now and then."""

    key = models.CharField(max_length=200, primary_key=True)
    n = models.BigIntegerField(default=0)
    expires = models.DateTimeField(null=True, blank=True)

    class Meta:
        indexes = [models.Index(fields=["expires"], name="core_counter_expires_idx")]

    def __str__(self) -> str:
        return f"{self.key}={self.n}"


class PriceRun(models.Model):
    """One `torob_prices` run (written even when the run fails). `exit_code`
    NULL + no `finished_at` = still running (or the process was killed hard).
    Codes: 0 ok, 4 too many failed searches (prices found were written),
    1 crashed (see `note`), 143 stopped by SIGTERM. A run refused because
    another one holds the lock (code 5) writes no row."""

    TRIGGERS = [("schedule", "schedule"), ("manual", "manual")]

    started_at = models.DateTimeField(default=timezone.now)
    finished_at = models.DateTimeField(null=True, blank=True)
    trigger = models.CharField(max_length=10, choices=TRIGGERS, default="manual")
    searches = models.IntegerField(default=0)
    failed = models.IntegerField(default=0)
    missed = models.IntegerField(default=0)
    created = models.IntegerField(default=0)
    updated = models.IntegerField(default=0)
    pruned = models.IntegerField(default=0)
    exit_code = models.IntegerField(null=True, blank=True)
    note = models.CharField(max_length=500, blank=True, default="")

    class Meta:
        indexes = [models.Index(fields=["-started_at"], name="core_pricerun_started_idx")]

    def __str__(self) -> str:
        return f"run@{self.started_at} exit={self.exit_code}"


class UnknownGameTitle(models.Model):
    """Counter of LLM unknown-titles that could NOT be resolved via Steam and
    fell back to a tier guess — so frequent ones can be curated by hand. Only
    the (LLM-validated, English) title and a count are stored: no IP, no raw
    user text (plan §11 phase 3)."""

    title = models.CharField(max_length=120, primary_key=True)
    count = models.IntegerField(default=1)
    last_seen_at = models.DateTimeField(default=timezone.now)

    def __str__(self) -> str:
        return self.title
