"""Budget scale of the API, in MILLION toman.

Mirrors ``src/lib/budget.ts`` — keep both in sync.

Calibrated on real Torob prices (2026-11-24): the cheapest possible build is
about 154M (an RTX 3050 at 70M is the least expensive new GPU that has a
price) and a top build (RTX 5080 581M + Ryzen 9 + 32 GB DDR5 126M + ...) is
about 900M. With the old 20-400M scale every budget under 154M was "no
result" (the 80M default included) and the two fastest cards never fit.
"""

BUILD_BUDGET_MIN_M = 150
BUILD_BUDGET_MAX_M = 1000

# money for replacing parts on the upgrade page (a GPU step starts at ~70M)
UPGRADE_BUDGET_MIN_M = 5
UPGRADE_BUDGET_MAX_M = 1000

M = 1_000_000
