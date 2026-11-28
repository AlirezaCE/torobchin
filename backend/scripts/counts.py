"""Django-side count/price capture for Gate A comparison against the TS DB."""
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")

import django  # noqa: E402

django.setup()

from core.models import CpuModel, GpuChip, Offer, PriceSnapshot, Product, Shop  # noqa: E402

out = {
    "chips": GpuChip.objects.count(),
    "cpus": CpuModel.objects.count(),
    "products": Product.objects.count(),
    "shops": Shop.objects.count(),
    "offers": Offer.objects.count(),
    "snapshots": PriceSnapshot.objects.count(),
    "samples": [
        list(o)
        for o in Offer.objects.filter(url__contains="rtx-4060--reference")
        .order_by("url")
        .values_list("url", "price_toman", "in_stock")
    ],
}
print(json.dumps(out, ensure_ascii=False))
