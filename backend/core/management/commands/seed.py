"""Port of scripts/seed.ts: upsert GpuChip/CpuModel rows, generic GPU products,
canonical CPU products (box/tray), the generic parts catalog, and enabled shops."""
import re

from django.core.management.base import BaseCommand
from django.db import transaction

from core.datafiles import read_data
from core.domain.catalog import bump_catalog_version
from core.format_fa import js_round
from core.models import CpuModel, GpuChip, Product, Shop

_CAMEL = re.compile(r"(?<!^)(?=[A-Z])")


def _snake(key: str) -> str:
    return _CAMEL.sub("_", key).lower()


# Product model fields settable from parts-generic.json rows (beyond id/category/name)
_PART_FIELDS = {
    "socket", "chipset", "memory_type", "form_factor", "msrp_usd", "capacity_gb",
    "speed_mhz", "watt", "rating", "supported_form_factors", "max_gpu_length_mm",
    "max_cooler_height_mm", "interface", "cooler_sockets", "height_mm", "max_power_w",
}


class Command(BaseCommand):
    help = "Seed the catalog from data/*.json (idempotent upserts)."

    def handle(self, *args, **options) -> None:
        with transaction.atomic():
            self._seed()
        bump_catalog_version()  # after the commit: every API worker rebuilds its catalog

    def _seed(self) -> None:
        chips: list[dict] = read_data("gpu-chips.json")
        cpus: list[dict] = read_data("cpus.json")
        parts_generic: list[dict] = read_data("parts-generic.json")
        shops: list[dict] = read_data("shops.json")

        # 1. GpuChip rows
        for c in chips:
            GpuChip.objects.update_or_create(
                id=c["id"],
                defaults={
                    "family": c["family"], "vendor": c["vendor"], "name": c["name"],
                    "vram_gb": c["vramGb"], "board_power_w": c["boardPowerW"],
                    "perf_index": c["perfIndex"], "default_length_mm": c["defaultLengthMm"],
                    "compute_index": c.get("computeIndex"),
                    "msrp_usd": c["msrpUsd"], "legacy": c["legacy"], "verified": c["verified"],
                },
            )

        # 2. CpuModel rows (memorySupport joined by ",")
        for c in cpus:
            CpuModel.objects.update_or_create(
                id=c["id"],
                defaults={
                    "brand": c["brand"], "name": c["name"], "socket": c["socket"],
                    "memory_support": ",".join(c["memorySupport"]),
                    "power_w": c["powerW"], "gaming_index": c["gamingIndex"],
                    "single_index": c.get("singleIndex"), "multi_index": c.get("multiIndex"),
                    "cores": c.get("cores"), "threads": c.get("threads"),
                    "quick_sync": c.get("quickSync", False),
                    "igpu": c.get("igpu", False),
                    "box_includes_cooler": c["boxIncludesCooler"],
                    "msrp_usd": c["msrpUsd"], "legacy": c["legacy"], "verified": c["verified"],
                },
            )

        # 3. Generic GPU products (non-legacy chips only)
        for c in [c for c in chips if not c["legacy"]]:
            pid = f"gpu--generic--{c['id']}--reference"
            Product.objects.update_or_create(
                id=pid,
                defaults={
                    "category": "gpu", "brand": "generic",
                    "name": c["name"],
                    "is_generic": True, "gpu_chip_id": c["id"],
                    "length_mm": c["defaultLengthMm"], "length_estimated": True,
                    "msrp_usd": c["msrpUsd"],
                },
            )

        # 4. Canonical CPU products (non-legacy CPUs; box + tray)
        for c in [c for c in cpus if not c["legacy"]]:
            for packaging in ("box", "tray"):
                pid = f"cpu--{c['id']}--{packaging}"
                Product.objects.update_or_create(
                    id=pid,
                    defaults={
                        "category": "cpu", "brand": c["brand"],
                        "name": f"{c['name']} ({'باکس' if packaging == 'box' else 'تری'})",
                        "is_generic": False, "cpu_model_id": c["id"],
                        "packaging": packaging, "socket": c["socket"],
                        "msrp_usd": c["msrpUsd"] if packaging == "box" else js_round(c["msrpUsd"] * 0.93),
                    },
                )

        # 5. Generic parts catalog
        for part in parts_generic:
            rest = {
                _snake(k): v for k, v in part.items()
                if k not in ("id", "category", "name") and _snake(k) in _PART_FIELDS
            }
            Product.objects.update_or_create(
                id=part["id"],
                defaults={
                    "category": part["category"], "brand": "generic",
                    "name": part["name"], "is_generic": True, **rest,
                },
            )

        # 6. Enabled real shops
        for s in [s for s in shops if s.get("enabled") is True]:
            Shop.objects.update_or_create(
                id=s["id"],
                defaults={
                    "name": s["name"], "city": s["city"],
                    "base_url": s["baseUrl"], "is_sample": False,
                },
            )

        self.stdout.write(
            f"seed done: {GpuChip.objects.count()} gpu chips, {CpuModel.objects.count()} cpus, "
            f"{Product.objects.count()} products, {Shop.objects.count()} shops"
        )
