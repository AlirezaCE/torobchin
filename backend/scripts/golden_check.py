"""Compare core.prng golden values against the TS capture (scripts/_prng_golden.ts)."""
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from core.prng import fnv1a, mulberry32  # noqa: E402

INPUTS = [
    "",
    "a",
    "gpu--generic--rtx-4060--referencesample-1",
    "cpu--i5-12400f--boxsample-2",
    "سلام دنیا ۴۰۶۰",
]

for s in INPUTS:
    rng = mulberry32(fnv1a(s))
    print(json.dumps(
        {"input": s, "seed": fnv1a(s), "seq": [rng() for _ in range(8)]},
        ensure_ascii=False,
    ))
