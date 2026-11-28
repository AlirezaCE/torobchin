"""Python-side engine output capture for Gate C (mirrors scripts/_parity_ts.ts)."""
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")

import django  # noqa: E402

django.setup()

from core.domain.recommend import run_build  # noqa: E402
from core.domain.upgrade import run_upgrade  # noqa: E402

CASES = [
    ("build-80m", lambda: run_build({"budgetToman": 80000000, "games": ["warzone"], "resolution": "1080p", "ram32": False, "targetFps": None})),
    ("build-120m", lambda: run_build({"budgetToman": 120000000, "games": ["cs2", "cyberpunk"], "resolution": "1440p", "ram32": True, "targetFps": 240})),
    ("build-20m", lambda: run_build({"budgetToman": 20000000, "games": ["warzone"], "resolution": "1080p", "ram32": False, "targetFps": None})),
    ("upgrade-1", lambda: run_upgrade({"cpuId": "i5-12400f", "gpuChipId": "rtx-4060", "ramType": "DDR4", "ramGb": 16, "psuW": 600, "caseMaxGpuMm": 330, "budgetToman": 60000000, "games": ["warzone"], "resolution": "1080p"})),
    ("upgrade-2", lambda: run_upgrade({"cpuId": "r5-7500f", "gpuChipId": "rx-9060-xt-16g", "ramType": "DDR5", "ramGb": 32, "psuW": None, "caseMaxGpuMm": None, "budgetToman": 90000000, "games": ["cs2"], "resolution": "1440p"})),
]

for name, fn in CASES:
    print(name + " " + json.dumps(fn(), ensure_ascii=False))
