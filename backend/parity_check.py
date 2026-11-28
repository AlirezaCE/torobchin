"""Phase-1 parity gate: 20 fixed /api/build requests that use ONLY the five
benchmarked game ids must return the same JSON before and after the workload
change (like the Django-migration side-by-side gate).

Usage (server must be running, dev DB untouched between runs):
    python parity_check.py capture parity-baseline.json
    python parity_check.py compare parity-baseline.json
    python parity_check.py compare parity-baseline.json --no-regression
    python parity_check.py compare parity-baseline.json --strip-new

--strip-new drops the keys added on 2026-11-25 (top-level `filters`, every
card's `specs`) from the CURRENT responses before comparing, so a baseline
captured before that change still compares key-for-key.

--no-regression is for after catalog additions (new CPUs/ram): responses may
legitimately differ, but games-only results must not get worse.

`explainToken` is stripped before comparing: it is signed with the current
time and is therefore different on every response by design. Everything else
must match key-for-key. Compare exits non-zero on any diff.
"""
import json
import os
import sys
import urllib.request

BASE = os.environ.get("FY_API", "http://127.0.0.1:8000")
M = 1_000_000

# games-only requests over the five benchmarked games (parity scope), covering
# value/best/stretch/target cards, both resolutions, ram32 on/off, noResult.
REQUESTS = [
    {"budgetToman": 200 * M, "games": ["warzone"], "resolution": "1080p", "ram32": False, "targetFps": None},
    {"budgetToman": 180 * M, "games": ["cs2"], "resolution": "1080p", "ram32": False, "targetFps": None},
    {"budgetToman": 300 * M, "games": ["cyberpunk"], "resolution": "1440p", "ram32": False, "targetFps": None},
    {"budgetToman": 240 * M, "games": ["warzone", "cs2"], "resolution": "1080p", "ram32": True, "targetFps": None},
    {"budgetToman": 320 * M, "games": ["gta5", "eafc"], "resolution": "1440p", "ram32": False, "targetFps": None},
    {"budgetToman": 170 * M, "games": ["eafc"], "resolution": "1080p", "ram32": False, "targetFps": 60},
    {"budgetToman": 420 * M, "games": ["cyberpunk"], "resolution": "1440p", "ram32": False, "targetFps": 60},
    {"budgetToman": 520 * M, "games": ["warzone", "cyberpunk"], "resolution": "1440p", "ram32": True, "targetFps": None},
    {"budgetToman": 160 * M, "games": ["cs2"], "resolution": "1080p", "ram32": False, "targetFps": None},
    {"budgetToman": 650 * M, "games": ["cs2", "warzone", "eafc"], "resolution": "1440p", "ram32": True, "targetFps": None},
    {"budgetToman": 150 * M, "games": ["eafc"], "resolution": "1080p", "ram32": False, "targetFps": None},
    {"budgetToman": 380 * M, "games": ["gta5"], "resolution": "1440p", "ram32": False, "targetFps": 144},
    {"budgetToman": 220 * M, "games": ["warzone", "eafc", "gta5"], "resolution": "1080p", "ram32": False, "targetFps": None},
    {"budgetToman": 300 * M, "games": ["cs2", "gta5"], "resolution": "1440p", "ram32": True, "targetFps": 144},
    {"budgetToman": 180 * M, "games": ["cyberpunk"], "resolution": "1080p", "ram32": False, "targetFps": None},
    {"budgetToman": 1000 * M, "games": ["cyberpunk", "warzone", "cs2"], "resolution": "1440p", "ram32": True, "targetFps": 240},
    {"budgetToman": 150 * M, "games": ["cs2"], "resolution": "1080p", "ram32": False, "targetFps": None},
    {"budgetToman": 260 * M, "games": ["gta5", "cs2"], "resolution": "1080p", "ram32": False, "targetFps": None},
    {"budgetToman": 340 * M, "games": ["eafc", "warzone"], "resolution": "1440p", "ram32": False, "targetFps": 144},
    {"budgetToman": 165 * M, "games": ["warzone"], "resolution": "1080p", "ram32": True, "targetFps": 60},
]


def run_one(body: dict) -> dict:
    req = urllib.request.Request(
        f"{BASE}/api/build",
        data=json.dumps(body).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=60) as res:
        data = json.loads(res.read().decode("utf-8"))
    data.pop("explainToken", None)  # time-signed by design
    return data


NEW_KEYS_2026_11_25 = ("filters",)
NEW_CARD_KEYS_2026_11_25 = ("specs",)


def strip_new(data: dict) -> dict:
    for k in NEW_KEYS_2026_11_25:
        data.pop(k, None)
    for c in data.get("cards", []):
        for k in NEW_CARD_KEYS_2026_11_25:
            c.pop(k, None)
    return data


def canon(data) -> str:
    return json.dumps(data, ensure_ascii=False, separators=(",", ":"))


def _no_regression(baseline_row, current_row, idx: int) -> list[str]:
    """Catalog additions (new CPUs/ram) legitimately change picks — what must
    NOT happen is games-only results getting WORSE (plan §11 phase 2)."""
    problems = []
    old, new = baseline_row, current_row
    old_cards = {c["id"]: c for c in old.get("cards", [])}
    new_cards = {c["id"]: c for c in new.get("cards", [])}
    for cid, old_card in old_cards.items():
        new_card = new_cards.get(cid)
        if new_card is None:
            problems.append(f"#{idx}: card '{cid}' disappeared")
            continue
        if new_card["score"] + 0.05 < old_card["score"]:
            problems.append(
                f"#{idx}: card '{cid}' score dropped {old_card['score']} -> {new_card['score']}"
            )
    old_no = old.get("noResult") or {}
    new_no = new.get("noResult") or {}
    old_cheapest, new_cheapest = old_no.get("cheapestTotal"), new_no.get("cheapestTotal")
    if old_cheapest is not None and new_cheapest is not None and new_cheapest > old_cheapest:
        problems.append(f"#{idx}: cheapestTotal rose {old_cheapest} -> {new_cheapest}")
    if old_cheapest is None and new_cheapest is not None:
        problems.append(f"#{idx}: had cards before, noResult now")
    return problems


def main() -> int:
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    no_regression = "--no-regression" in sys.argv
    if len(args) != 2 or args[0] not in ("capture", "compare"):
        print(__doc__)
        return 2
    mode, path = args
    strip = "--strip-new" in sys.argv
    current = [canon(strip_new(run_one(b)) if strip else run_one(b)) for b in REQUESTS]
    if mode == "capture":
        with open(path, "w", encoding="utf-8") as f:
            json.dump(current, f, ensure_ascii=False, indent=1)
        print(f"captured {len(current)} responses to {path}")
        return 0
    with open(path, encoding="utf-8") as f:
        baseline = json.load(f)
    if no_regression:
        problems = []
        for i in range(len(REQUESTS)):
            problems += _no_regression(json.loads(baseline[i]), json.loads(current[i]), i)
        if problems:
            for p in problems:
                print(p)
            print(f"NO-REGRESSION FAILED: {len(problems)} problem(s)")
            return 1
        print(f"NO-REGRESSION OK: games-only results did not get worse ({len(REQUESTS)} requests)")
        return 0
    diffs = [i for i in range(len(REQUESTS)) if baseline[i] != current[i]]
    if diffs:
        for i in diffs:
            print(f"DIFF #{i}: {json.dumps(REQUESTS[i], ensure_ascii=False)}")
            print(f"  base: {baseline[i][:400]}...")
            print(f"  now : {current[i][:400]}...")
        print(f"PARITY FAILED: {len(diffs)}/{len(REQUESTS)} responses differ")
        return 1
    print(f"PARITY OK: {len(REQUESTS)}/{len(REQUESTS)} responses identical")
    return 0


if __name__ == "__main__":
    sys.exit(main())
