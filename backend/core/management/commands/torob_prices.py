"""Real prices from Torob's public search API for the whole catalog.

For each catalog item (GPU chips, CPU models box/tray, generic part tiers)
search Torob (api.torob.com/v4/base-product/search), validate every result
title with the same extractors used for shop offers, and set the product's
price basis to the cheapest NEW, priced Torob listing that matches exactly
(chip / CPU model / tier specs) AND is corroborated: at least one other valid
listing must sit within SUPPORT_RATIO above it, so an isolated click-bait
price never becomes the basis (see _robust_min). Sample-shop offers in the
processed categories are removed so Torob is the only price source (pass
--keep-sample to leave them). Stored offers whose listing is still returned
by the search but no longer passes the checks are pruned.

Validation is strict on purpose: an "RX 9070" result for an "RX 9070 XT"
query is rejected, a 650W-gold PSU never prices the 650W-bronze tier, a
2666 kit never prices the 3200 tier, used/open-box/external listings are
dropped, and laptops/bundles are dropped by detect_category.

crawl.py refuses to crawl torob.com (it is an aggregator, not a shop); this
command instead reads their public JSON search API politely: one query per
item, --delay-ms between queries, small --size.

Writes: every product keeps ONE Torob offer that is updated in place (url,
title, price) when the chosen listing changes, so its id and price history
stay. The whole write phase is one transaction; price snapshots also carry
the product, so even a deleted (pruned / superseded) offer leaves its history
behind. Afterwards the shared catalog version is bumped so every API worker
rebuilds its catalog.

Snapshots: one is written whenever the price (or listing) changes, and in any
case once per product per local day (Asia/Tehran), so the part page's 30-day
chart has a point every day even while the price stands still.

Exit code: 0 = done; 4 (FAILED_EXIT_CODE) = the run finished and wrote what it
found, but more than --max-failed searches (default 5) still failed after the
retries — backend/scripts/refresh_prices.ps1 and the `prices` service log it
and still prune; 5 (LOCKED_EXIT_CODE) = another run holds the run lock, this
one did nothing (no Torob request, no PriceRun row); 1 = crashed;
143 = stopped by SIGTERM.

Run lock: a session-level PostgreSQL advisory lock (pg_try_advisory_lock) is
taken before anything else, so the scheduled service, the Windows script and a
manual run can never hit Torob at the same time.

Run record: every run that got the lock (dry runs aside) writes one PriceRun
row — created at the start, completed in a `finally`, so a failed run is
recorded too (exit code + note). --trigger tells scheduled runs from manual ones."""
import re
import signal
import threading
import time
from contextlib import contextmanager
from datetime import datetime
from zoneinfo import ZoneInfo

import httpx
from django.core.management.base import BaseCommand, CommandError
from django.db import DatabaseError, connection, transaction
from django.utils import timezone

from core.datafiles import read_data
from core.domain.catalog import bump_catalog_version
from core.matching.detect import detect_category
from core.matching.extract import (
    extract_cpu,
    extract_cooler,
    extract_gpu,
    extract_mobo,
    extract_psu,
    extract_ram,
    extract_ssd,
    resolve_gpu_chip,
)
from core.models import CpuModel, Offer, PriceRun, PriceSnapshot, Product, Shop
from core.normalize import normalize_text

SEARCH_URL = "https://api.torob.com/v4/base-product/search/"
TOROB_HOME = "https://torob.com"
SHOP_ID = "torob"
FAILED_EXIT_CODE = 4
LOCKED_EXIT_CODE = 5
SIGTERM_EXIT_CODE = 143
# pg_try_advisory_lock key (a fixed bigint, "torob" in ASCII): one run at a time
RUN_LOCK_KEY = 0x746F726F62
LOCAL_TZ = ZoneInfo("Asia/Tehran")


@contextmanager
def run_lock():
    """Session-level advisory lock on this process's database connection.
    Yields True when it was taken (released on exit), False when another
    session holds it. If the connection dies, PostgreSQL drops the lock."""
    with connection.cursor() as cur:
        cur.execute("SELECT pg_try_advisory_lock(%s)", [RUN_LOCK_KEY])
        got = bool(cur.fetchone()[0])
    try:
        yield got
    finally:
        if got:
            try:
                with connection.cursor() as cur:
                    cur.execute("SELECT pg_advisory_unlock(%s)", [RUN_LOCK_KEY])
            except DatabaseError:
                pass  # connection gone -> the lock went with it


def _raise_sigterm(signum, frame):
    raise SystemExit(SIGTERM_EXIT_CODE)


def local_day_start(now: datetime) -> datetime:
    """Start (00:00 Asia/Tehran) of the local day `now` falls in, as an aware datetime."""
    return now.astimezone(LOCAL_TZ).replace(hour=0, minute=0, second=0, microsecond=0)

ALL_CATEGORIES = ("gpu", "cpu", "motherboard", "ram", "psu", "case", "ssd", "cooler")
PART_CATEGORIES = ("motherboard", "ram", "psu", "case", "ssd", "cooler")

# price sanity windows in toman: below the floor it is scam/placeholder,
# at/above MAX the BigInteger column overflows (crawler rejects >= 2e9 too).
PRICE_FLOOR = {
    "gpu": 5_000_000,
    "cpu": 5_000_000,
    "motherboard": 3_000_000,
    "ram": 1_500_000,
    "psu": 2_000_000,
    "case": 1_500_000,
    "ssd": 1_500_000,
    "cooler": 800_000,
}
MAX_PRICE = 2_000_000_000

# used / open-box / external-enclosure / rental / spare-part listings must
# not set the price basis of a new part ("خارجی" = eGPU boxes, "سرور" =
# dedicated-server rentals, "پنل شیشه‌ای" = replacement glass panels).
EXCLUDED_MARKERS = (
    "کارکرده", "استوک", "اپن باک", "open box", "خارجی", "سرور", "کیس باز",
    "پنل شیشه‌ای", "پنل جانبی", "فن کیس",
)

# Tiers know an MSRP (exact model for gpu/cpu, class average for parts), so
# a listing implying an absurd toman-per-dollar rate (bait/typo prices, or a
# wrong-class premium product on a fuzzy tier) is rejected. Observed Iranian
# market: gpus/cpus cluster at 130k-500k toman per MSRP-USD. Parts used to have
# a much looser floor (40k) which let click-bait listings through (an H610M at
# 3.6M, a 1TB NVMe at 2.9M, 16GB DDR4 at 3M) — every real listing sits well
# above 100k, so parts now share the gpu/cpu floor. The cap is loose on
# purpose: DRAM prices in 2026 run at ~1.3-1.4M toman per MSRP-USD.
RATE_FLOOR = 100_000        # gpu/cpu: toman per 1 USD of exact-model MSRP
PART_RATE_FLOOR = 100_000   # part tiers: toman per 1 USD of tier MSRP
RATE_CAP = 2_500_000

# Torob reports the lowest price advertised for a product, and a handful of
# listings are stale / click-bait: isolated far below every other listing of
# the same thing. The price basis is therefore the cheapest listing that has at
# least one other (distinct) valid listing within this factor above it.
SUPPORT_RATIO = 1.5
# A pick backed by fewer distinct listings than MIN_VALID is re-searched up to
# EXTRA_ATTEMPTS times (results are merged) — see the search loop.
MIN_VALID = 3
EXTRA_ATTEMPTS = 2
_PAIR_TITLE_RE = re.compile(r"^\d+ عدد: ")  # title of a «buy N modules» RAM offer

_AIRFLOW_RE = re.compile(r"(ایرفلو|air\s*flow|mesh|پنل مش)")
# compact needs an explicit form-factor token; a bare "کوچک" also matches
# tool boxes ("جعبه ... کوچک" with an English "case" in name2).
_COMPACT_RE = re.compile(r"(mini|itx|m-?atx|matx|micro\s*atx)")
# mid needs a tower keyword — titles without any shape token are rejected,
# so a "case"-tagged tool box can never price the mid-tower tier.
_MIDTOWER_RE = re.compile(r"(مید\s*تاور|میان\s*تاور|mid\s*tower|فول\s*تاور|full\s*tower)")

# CPU cooler titles on Torob. The generic extractor flags "dual" anywhere, which
# also matches liquid coolers ("Dual Chamber" pumps), and knows no Persian word
# for liquid — that is how a 62M AIO once priced the dual-tower tier.
_COOLER_LIQUID_RE = re.compile(
    r"(مایع|masterliquid|waterforce|levante|trinity|coreliquid|kraken)", re.IGNORECASE
)
_COOLER_DUAL_RE = re.compile(
    r"(دو\s?برج|dual[-\s]?tower|twin[-\s]?tower|(?<![a-z])(?:ag|ak)\s?-?6\d{2}(?!\d)|(?<![a-z])t\s?620(?!\d)"
    r"|nh\s?-?d1[05]|dark\s?rock\s?pro|assassin\s?(?:iv|140)|peerless\s?assassin\s?140|phantom\s?spirit"
    r"|hyper\s?6[22]0|fs\s?140)",
    re.IGNORECASE,
)
# stock / low-profile fans: an OEM Intel/AMD fan, a tiny 80-105mm cooler or a
# "CPU fan" — fine for a 65W box but not what the tower tier stands for
_COOLER_SMALL_RE = re.compile(
    r"(فن\s?(?:خنک\s?کننده\s?)?پردازنده\s?(?:اینتل|ام\s?دی|amd)|tiny|mini|low[-\s]?profile|کم\s?ارتفاع"
    r"|(?:^|\s)(?:[89]\d|10\d|11\d)\s?(?:mm|میلیمتر)(?!\d)|av-?(?:[89]\d\d?|1[01]\d)(?!\d)"
    r"|ice\s?edge|notus\s?(?:95|100)|(?<![a-z])ag\s?200(?!\d)|استوک)",
    re.IGNORECASE,
)
_COOLER_TOWER_RE = re.compile(
    r"(تاور|tower|(?<![a-z])(?:ag|ak)\s?-?[3-5]\d{2}(?!\d)|hyper\s?\d{3}|masterair|gammaxx|assassin|peerless"
    r"|phantom|freezer|(?<![a-z])se\s?-?\s?2\d\d|frost|(?<!\d)1[2-5]0\s?(?:mm|میلیمتر)|(?<![a-z])as\s?[45]\d{2}(?!\d)"
    r"|heat\s?pipe|پایه\s?حرارتی|هیت\s?پایپ)",
    re.IGNORECASE,
)


def _make_client() -> httpx.Client:
    return httpx.Client(timeout=20.0, follow_redirects=True)


# ---------------------------------------------------------------------------
# search
# ---------------------------------------------------------------------------

THROTTLED = 490
# consecutive throttled searches after which the rest of a pass is skipped
THROTTLE_BREAKER = 3


def _search(client, query: str, size: int, log=None, retries: int = 2, state: dict | None = None):
    """Run one Torob search. Returns the results list, or None when the
    request itself failed (rate limit / network) after retries. `state`, when
    given, receives the last HTTP status under "status"."""
    status = None
    for attempt in range(retries + 1):
        status = None
        try:
            res = client.get(SEARCH_URL, params={"q": query, "size": size})
            status = res.status_code
            res.raise_for_status()
            if state is not None:
                state["status"] = status
            return (res.json() or {}).get("results", [])
        except Exception:
            # HTTP 490 is Torob's burst limit, and its quota spans about an
            # hour: a retry seconds later only spends more of it (2026-11-29:
            # each throttled search sent 3 requests and the IP never recovered
            # in a 62-search pass). Leave it to the pass-level cool-down.
            if attempt >= retries or status == THROTTLED:
                break
            # other soft blocks (429/403) and network errors: wait, then retry
            time.sleep(5.0 if attempt == 0 else 20.0)
    if state is not None:
        state["status"] = status
    if log is not None:
        log(f"search failed for {query!r} (status {status})")
    return None


def _msrp_bounds(msrp_usd, category: str, rate_floor: int = RATE_FLOOR) -> tuple[int | None, int | None]:
    """Optional (floor, cap) derived from an MSRP; None when no MSRP."""
    if not msrp_usd or msrp_usd <= 0:
        return None, None
    return (
        max(PRICE_FLOOR.get(category, 1_000_000), msrp_usd * rate_floor),
        min(MAX_PRICE, msrp_usd * RATE_CAP),
    )


def _result_url(item: dict) -> str | None:
    path = item.get("web_client_absolute_url")
    rk = item.get("random_key")
    url = TOROB_HOME + path if path else (f"{TOROB_HOME}/p/{rk}/" if rk else None)
    return url[:1000] if url else None


def _iter_candidates(results: list, category: str, floor: int | None = None, cap: int | None = None):
    """Yield (cand, title) for results passing the generic checks."""
    floor = floor if floor is not None else PRICE_FLOOR.get(category, 1_000_000)
    cap = cap if cap is not None else MAX_PRICE
    for item in results:
        price = item.get("price")
        if isinstance(price, bool) or not isinstance(price, (int, float)) or not float(price).is_integer():
            continue
        price = int(price)
        if not (floor <= price < cap):
            continue
        name1 = item.get("name1") or ""
        name2 = item.get("name2") or ""
        title = f"{name1} {name2}".strip()
        if (item.get("stock_status") or "") == "کارکرده" or any(m in title for m in EXCLUDED_MARKERS):
            continue
        url = _result_url(item)
        if not url:
            continue
        yield {
            "price": price,
            "title": (name1 or name2)[:500],
            "url": url,
            "image": (item.get("image_url") or "")[:1000],
        }, title


def _robust_min(valid: list[dict]) -> dict | None:
    """Cheapest of the valid listings that is not an isolated low outlier.

    `valid` is every listing that passed the exact-match checks, in search
    order. Listings are de-duplicated by product name first (Torob carries the
    same product as several entries), then the cheapest one that has another
    listing within SUPPORT_RATIO above it is returned. When no two listings
    cands are that close, the upper median-priced listing is used (for a widely
    disagreeing pair that is the dearer one: a bait listing is always the cheap
    side). The result carries the sorted prices of all valid listings as
    `validPrices` (for the log only)."""
    if not valid:
        return None
    by_name: dict[str, dict] = {}
    for cand in valid:
        key = normalize_text(cand["title"])
        if key not in by_name or cand["price"] < by_name[key]["price"]:
            by_name[key] = cand
    cands = sorted(by_name.values(), key=lambda c: c["price"])
    chosen = None
    for i in range(len(cands) - 1):
        if cands[i + 1]["price"] <= cands[i]["price"] * SUPPORT_RATIO:
            chosen = cands[i]
            break
    if chosen is None:
        # no two listings near each other. Torob shuffles its results between
        # runs, so this can be a pair that disagrees widely — and a bait listing
        # is always the cheap side of such a pair. Take the upper median.
        chosen = cands[len(cands) // 2]
    return {**chosen, "validPrices": [c["price"] for c in cands]}


def _valid_counts(picked) -> list[int]:
    """How many distinct listings stand behind each pick (0 for a miss)."""
    if isinstance(picked, dict) and "box" in picked and "tray" in picked:  # _pick_cpu
        return [len(b.get("validPrices", [])) if b else 0 for b in picked.values()]
    return [len(picked.get("validPrices", []))] if picked else [0]


def _band_floor(product) -> int:
    """Lower bound of the MSRP band for a stored product (see _msrp_bounds)."""
    rate = RATE_FLOOR if product.category in ("gpu", "cpu") else PART_RATE_FLOOR
    floor, _ = _msrp_bounds(product.msrp_usd, product.category, rate)
    return floor if floor is not None else PRICE_FLOOR.get(product.category, 1_000_000)


# ---------------------------------------------------------------------------
# per-category pickers (pure: results + target specs -> best listing(s))
# ---------------------------------------------------------------------------

def _pick_gpu(results: list, chip_id: str, chips_json: list):
    chip = next((c for c in chips_json if c["id"] == chip_id), None)
    floor, cap = _msrp_bounds((chip or {}).get("msrpUsd"), "gpu")
    valid = []
    for cand, title in _iter_candidates(results, "gpu", floor, cap):
        if detect_category(title) != "gpu":
            continue
        parsed = extract_gpu(normalize_text(title))
        if not parsed:
            continue
        resolved = resolve_gpu_chip(parsed, chips_json)
        if not resolved or resolved["id"] != chip_id:
            continue
        valid.append(cand)
    return _robust_min(valid)


def _pick_cpu(results: list, cpu_id: str, cpus_json: list):
    """Cheapest corroborated listing per packaging bucket: {"box": ..., "tray": ...}."""
    cpu = next((c for c in cpus_json if c["id"] == cpu_id), None)
    floor, cap = _msrp_bounds((cpu or {}).get("msrpUsd"), "cpu")
    valid: dict[str, list[dict]] = {"box": [], "tray": []}
    for cand, title in _iter_candidates(results, "cpu", floor, cap):
        if detect_category(title) != "cpu":
            continue
        parsed = extract_cpu(normalize_text(title), cpus_json)
        if not parsed or parsed["cpuId"] != cpu_id:
            continue
        valid[parsed["packaging"]].append(cand)
    return {pack: _robust_min(cands) for pack, cands in valid.items()}


def _pick_mobo(results: list, chipset: str, memory_type: str, form_factor: str, msrp_usd=0):
    floor, cap = _msrp_bounds(msrp_usd, "motherboard", PART_RATE_FLOOR)
    valid = []
    for cand, title in _iter_candidates(results, "motherboard", floor, cap):
        if detect_category(title) != "motherboard":
            continue
        parsed = extract_mobo(normalize_text(title))
        if not parsed:
            continue
        if (parsed["chipset"] != chipset or parsed["memoryType"] != memory_type
                or parsed["formFactor"] != form_factor):
            continue
        valid.append(cand)
    return _robust_min(valid)


def _pick_ram(results: list, memory_type: str, capacity_gb: int, speed_mhz: int, msrp_usd=0):
    floor, cap = _msrp_bounds(msrp_usd, "ram", PART_RATE_FLOOR)
    valid = []
    for cand, title in _iter_candidates(results, "ram", floor, cap):
        if detect_category(title) != "ram":
            continue
        parsed = extract_ram(normalize_text(title))
        if not parsed:
            continue
        if (parsed["memoryType"] != memory_type or parsed["capacityGb"] != capacity_gb
                or parsed["speedMhz"] != speed_mhz):
            continue
        valid.append(cand)
    return _robust_min(valid)


def _pick_psu(results: list, watt: int, rating: str, msrp_usd=0):
    floor, cap = _msrp_bounds(msrp_usd, "psu", PART_RATE_FLOOR)
    valid = []
    for cand, title in _iter_candidates(results, "psu", floor, cap):
        if detect_category(title) != "psu":
            continue
        parsed = extract_psu(normalize_text(title))
        if not parsed or parsed["watt"] != watt or parsed["rating"] != rating:
            continue
        valid.append(cand)
    return _robust_min(valid)


def _pick_ssd(results: list, interface: str, capacity_gb: int, msrp_usd=0):
    # market capacities differ slightly from the tier (480/500GB vs 512,
    # 960GB vs 1000): accept within 7%.
    tol = capacity_gb * 0.07
    floor, cap = _msrp_bounds(msrp_usd, "ssd", PART_RATE_FLOOR)
    valid = []
    for cand, title in _iter_candidates(results, "ssd", floor, cap):
        if detect_category(title) != "ssd":
            continue
        parsed = extract_ssd(normalize_text(title))
        if not parsed or parsed["interface"] != interface or abs(parsed["capacityGb"] - capacity_gb) > tol:
            continue
        valid.append(cand)
    return _robust_min(valid)


def _pick_case(results: list, kind: str, msrp_usd=0):
    """kind: 'compact' (mATX/ITX) | 'mid' (plain ATX mid-tower) | 'airflow'."""
    floor, cap = _msrp_bounds(msrp_usd, "case", PART_RATE_FLOOR)
    valid = []
    for cand, title in _iter_candidates(results, "case", floor, cap):
        if detect_category(title) != "case":
            continue
        if _case_kind(title) != kind:
            continue
        valid.append(cand)
    return _robust_min(valid)


def _pick_cooler(results: list, dual: bool, msrp_usd=0):
    """Air cooler for one of the two catalog tiers:
    dual=False -> a real tower cooler (stock / low-profile fans are not enough
    for the 150W the tier promises), dual=True -> a dual-tower cooler."""
    floor, cap = _msrp_bounds(msrp_usd, "cooler", PART_RATE_FLOOR)
    valid = []
    for cand, title in _iter_candidates(results, "cooler", floor, cap):
        if detect_category(title) != "cooler":
            continue
        t = normalize_text(title)
        parsed = extract_cooler(t)
        if not parsed:
            continue  # AIO water coolers are not supported by the catalog
        if _COOLER_LIQUID_RE.search(t):
            continue  # «مایع» = liquid cooler; the extractor only knows the English words
        if bool(_COOLER_DUAL_RE.search(t)) != dual:
            continue
        if not dual and (_COOLER_SMALL_RE.search(t) or not _COOLER_TOWER_RE.search(t)):
            continue
        valid.append(cand)
    return _robust_min(valid)


def _case_kind(title: str) -> str | None:
    """Map a case title to the generic tier shape: compact|mid|airflow|None."""
    t = normalize_text(title)
    if _AIRFLOW_RE.search(t):
        return "airflow"
    if _COMPACT_RE.search(t):
        return "compact"
    if _MIDTOWER_RE.search(t):
        return "mid"
    return None


# ---------------------------------------------------------------------------
# command
# ---------------------------------------------------------------------------

class Command(BaseCommand):
    help = (
        "Set price bases from Torob: search each catalog product on Torob's public "
        "API and store the cheapest corroborated NEW listing as a real (non-sample) offer. "
        "Covers gpu, cpu (box/tray) and the generic part tiers."
    )

    def add_arguments(self, parser) -> None:
        parser.add_argument("--delay-ms", type=int, default=1500)
        # the more listings come back, the better the cheapest one can be
        # corroborated (Torob shuffles results between runs; 48 once left an
        # RX 6600 with a single 28M bait listing and nothing to compare it with)
        parser.add_argument("--size", type=int, default=100)
        parser.add_argument(
            "--categories", type=str, default="all",
            help="comma-separated subset of: gpu,cpu,motherboard,ram,psu,case,ssd,cooler (or 'all')",
        )
        parser.add_argument("--dry-run", action="store_true", help="fetch only; do not touch the database")
        parser.add_argument("--keep-sample", action="store_true", help="keep sample-shop offers")
        parser.add_argument(
            "--retries", type=int, default=0,
            help="how many times searches that failed (Torob HTTP 490 / network) are repeated after a cool-down",
        )
        parser.add_argument("--retry-wait-min", type=int, default=20, help="cool-down before each retry, in minutes")
        parser.add_argument(
            "--max-failed", type=int, default=5,
            help=f"exit with code {FAILED_EXIT_CODE} when more searches than this still failed after the retries",
        )
        parser.add_argument(
            "--trigger", choices=["schedule", "manual"], default="manual",
            help="recorded in the PriceRun row (the prices service passes 'schedule')",
        )

    def handle(self, *args, **options) -> None:
        cats_arg = options["categories"]
        categories = list(ALL_CATEGORIES) if cats_arg == "all" else [c.strip() for c in cats_arg.split(",") if c.strip()]
        bad = [c for c in categories if c not in ALL_CATEGORIES]
        if bad:
            self.stderr.write(f"unknown categories: {','.join(bad)}")
            return

        with run_lock() as got:
            if not got:
                # checked before any Torob request: two runs from one IP get throttled
                raise CommandError(
                    "ANOTHER RUN IS IN PROGRESS: torob_prices already holds the run lock "
                    "(prices service, scripts/refresh_prices.ps1 or a manual run) — nothing was fetched",
                    returncode=LOCKED_EXIT_CODE,
                )
            self._stats = {"searches": 0, "failed": 0, "missed": 0, "created": 0, "updated": 0, "pruned": 0, "note": ""}
            if options["dry_run"]:
                self._refresh(options, categories)  # touches no table, writes no PriceRun
                return
            run = PriceRun.objects.create(trigger=options["trigger"], started_at=timezone.now())
            code, note = 1, ""
            # `docker compose stop` sends SIGTERM: record the run as stopped
            # instead of leaving a row that looks like it is still running
            prev = None
            if threading.current_thread() is threading.main_thread():
                prev = signal.signal(signal.SIGTERM, _raise_sigterm)
            try:
                self._refresh(options, categories)
                code, note = 0, self._stats["note"]
            except CommandError as e:
                code, note = e.returncode, str(e)
                raise
            except SystemExit as e:
                code = e.code if isinstance(e.code, int) else 1
                note = "stopped (SIGTERM)" if code == SIGTERM_EXIT_CODE else f"SystemExit({e.code})"
                raise
            except BaseException as e:
                code, note = 1, f"{type(e).__name__}: {e}"
                raise
            finally:
                if prev is not None:
                    signal.signal(signal.SIGTERM, prev)
                self._finish_run(run, code, note)

    def _finish_run(self, run: PriceRun, code: int, note: str) -> None:
        s = self._stats
        run.finished_at = timezone.now()
        run.exit_code = code
        run.note = (note or "")[:500]
        for k in ("searches", "failed", "missed", "created", "updated", "pruned"):
            setattr(run, k, s[k])
        try:
            run.save()
        except DatabaseError as e:
            self.stderr.write(f"could not record the run ({type(e).__name__})")

    def _refresh(self, options, categories: list[str]) -> None:
        delay_ms = options["delay_ms"]
        size = options["size"]
        dry_run = options["dry_run"]
        retries = max(0, options["retries"])
        retry_wait_min = max(0, options["retry_wait_min"])
        stats = self._stats

        chips_json = read_data("gpu-chips.json")
        cpus_json = read_data("cpus.json")

        # fetch units: (category, label, query, picker, picker args, product ids)
        units: list[tuple] = []

        if "gpu" in categories:
            for p in (
                Product.objects
                .filter(category="gpu", is_generic=True, gpu_chip__isnull=False)
                .select_related("gpu_chip").order_by("pk")
            ):
                units.append(("gpu", p.gpu_chip_id, p.gpu_chip.name, _pick_gpu, (p.gpu_chip_id, chips_json), [p.id]))

        if "cpu" in categories:
            for m in CpuModel.objects.filter(legacy=False).order_by("pk"):
                units.append(("cpu", m.id, m.name, _pick_cpu, (m.id, cpus_json), [f"cpu--{m.id}--box", f"cpu--{m.id}--tray"]))

        part_cats = [c for c in PART_CATEGORIES if c in categories]
        if part_cats:
            for p in Product.objects.filter(category__in=part_cats, is_generic=True).order_by("pk"):
                q = self._part_query(p)
                picker, picker_args = self._part_picker(p)
                if q and picker:
                    units.append((p.category, p.id, q, picker, picker_args, [p.id]))

        if not units:
            self.stdout.write("nothing to fetch for the selected categories (run: py -3.14 backend/manage.py seed)")
            stats["note"] = "nothing to fetch (catalog not seeded?)"
            return
        stats["searches"] = len(units)

        self.stdout.write(
            f"torob: {len(units)} searches across {sorted({u[0] for u in units})} "
            f"(delay {delay_ms}ms, size {size}{', dry-run' if dry_run else ''})"
        )

        fetched: list[tuple[str, dict]] = []  # (product id, best listing)
        missed: list[str] = []
        searched: set[str] = set()
        unchecked: list[tuple[str, set]] = []  # (product id, listing urls of its search) — products with no pick

        # Torob answers bursts with HTTP 490 and the quota depends on what this IP
        # did in the last hour or so, not only on the delay: a daily run started
        # right after a manual one got 37 of 65 searches through and lost the
        # rest. A failed search is simply repeated after a cool-down.
        todo = list(units)
        with _make_client() as client:
            for attempt in range(retries + 1):
                if attempt:
                    self.stdout.write(
                        f"retry {attempt}/{retries}: {len(todo)} of {len(units)} searches failed "
                        f"(Torob limit?) — waiting {retry_wait_min} min"
                    )
                    time.sleep(retry_wait_min * 60)
                still_failed = []
                throttled_in_row = 0
                for i, unit in enumerate(todo):
                    if throttled_in_row >= THROTTLE_BREAKER:
                        # the IP is over its quota: further requests only extend
                        # the block, so keep the rest for the next pass
                        self.stdout.write(
                            f"{throttled_in_row} searches in a row throttled (HTTP {THROTTLED}) — "
                            f"skipping the other {len(todo) - i} until the cool-down"
                        )
                        still_failed.extend(todo[i:])
                        break
                    self._search_state = {}
                    if self._search_unit(client, unit, size, delay_ms, fetched, missed, searched, unchecked, pause=i < len(todo) - 1):
                        throttled_in_row = 0
                    else:
                        still_failed.append(unit)
                        throttled = self._search_state.get("status") == THROTTLED
                        throttled_in_row = throttled_in_row + 1 if throttled else 0
                todo = still_failed
                if not todo or dry_run:
                    break
        failed = [f"{unit[0]}:{unit[1]}" for unit in todo]
        stats["failed"], stats["missed"] = len(failed), len(missed)
        stats["note"] = "; ".join(
            part for part in (
                f"failed: {','.join(failed)}" if failed else "",
                f"missed: {','.join(missed)}" if missed else "",
            ) if part
        )

        self._pair_cheaper_ram(fetched)

        if dry_run:
            self.stdout.write(
                f"dry-run: {len(fetched)} listings found, {len(missed)} missed, "
                f"{len(failed)} search failures — nothing written"
            )
            self._check_failed(failed, options["max_failed"])
            return

        counts = {"created": 0, "updated": 0, "snapshots": 0, "pruned": 0, "sample": 0, "skipped": 0}
        # One transaction for the whole write phase: the API never sees half a
        # run, and a crash leaves yesterday's prices untouched.
        with transaction.atomic():
            self._write(fetched, unchecked, searched, options["keep_sample"], counts)
        stats["created"], stats["updated"], stats["pruned"] = counts["created"], counts["updated"], counts["pruned"]
        bump_catalog_version()  # after the commit: every worker rebuilds its catalog
        self.stdout.write(
            f"torob done: created={counts['created']} updated={counts['updated']} snapshots={counts['snapshots']} "
            f"missed={len(missed)}{(' ' + ','.join(missed)) if missed else ''} "
            f"searchFailed={len(failed)}{(' ' + ','.join(failed)) if failed else ''} "
            f"staleOffersPruned={counts['pruned']} "
            f"sampleOffersDeleted={counts['sample']} (categories: {','.join(sorted(searched))})"
            + (f" writeSkipped={counts['skipped']}" if counts["skipped"] else "")
        )
        self._check_failed(failed, options["max_failed"])

    def _check_failed(self, failed: list, max_failed: int) -> None:
        if len(failed) > max(0, max_failed):
            raise CommandError(
                f"TOO MANY FAILED SEARCHES: {len(failed)} > --max-failed {max_failed} "
                "(Torob limit / network); the rest was written",
                returncode=FAILED_EXIT_CODE,
            )

    def _write(self, fetched, unchecked, searched, keep_sample: bool, counts: dict) -> None:
        # A stored Torob offer must not outlive its validity: if its listing is
        # still in the search results but is no longer picked (stricter checks),
        # or its price now falls below the MSRP band, it is removed. Listings
        # that simply did not come back in this run's results are left alone.
        # Its snapshots stay (they carry the product).
        for pid, urls in unchecked:
            offer = Offer.objects.filter(shop_id=SHOP_ID, product_id=pid).select_related("product").first()
            if offer is not None and (offer.url in urls or offer.price_toman < _band_floor(offer.product)):
                offer.delete()
                counts["pruned"] += 1

        Shop.objects.update_or_create(
            id=SHOP_ID,
            defaults={
                "name": "ترب", "city": "تهران",
                "base_url": TOROB_HOME + "/", "is_sample": False,
            },
        )

        now = timezone.now()
        for pid, best in fetched:
            try:
                with transaction.atomic():  # savepoint: one bad row never aborts the run
                    self._write_pick(pid, best, now, counts)
            except DatabaseError as e:
                counts["skipped"] += 1
                self.stdout.write(f"  [{pid}] write failed ({type(e).__name__}) — kept the previous offer")

        # torob is the only price source: remove sample offers of the categories
        # searched (their made-up snapshots go with them; real history stays)
        if not keep_sample and searched:
            sample = Offer.objects.filter(shop__is_sample=True, product__category__in=list(searched))
            PriceSnapshot.objects.filter(offer__in=sample).delete()
            counts["sample"], _ = sample.delete()

    def _write_pick(self, pid: str, best: dict, now, counts: dict) -> None:
        url = best["url"]
        holder = Offer.objects.filter(url=url).first()
        if "count" in best:
            # a «buy N» pair shares its listing page with the smaller tier's
            # offer: it is found by (product, url), never re-pointed
            holder = Offer.objects.filter(shop_id=SHOP_ID, product_id=pid, url=url).first()
        elif holder is not None and _PAIR_TITLE_RE.match(holder.title or ""):
            holder = None
        if holder is not None:
            # the listing is already stored: it becomes this product's offer
            target = holder
        else:
            # a new listing: move this product's current Torob offer to it (same
            # offer row -> same id and price history) instead of delete + create
            target = (
                Offer.objects.filter(shop_id=SHOP_ID, product_id=pid)
                .order_by("first_seen_at", "pk").first()
            )
            if target is not None and Offer.objects.filter(url=url).exclude(pk=target.pk).exists():
                # url taken by a row we must not re-point (an old pair offer)
                counts["skipped"] += 1
                self.stdout.write(f"  [{pid}] listing url already used by another offer — kept the previous offer")
                return
        if target is None:
            target = Offer.objects.create(
                url=url, shop_id=SHOP_ID, product_id=pid,
                title=best["title"], price_toman=best["price"], in_stock=True,
                warranty=None, image_url=best["image"] or None,
                match_method="manual", match_confidence=1.0,
                first_seen_at=now, last_seen_at=now,
            )
            counts["created"] += 1
            PriceSnapshot.objects.create(offer=target, product_id=pid, price_toman=best["price"], in_stock=True, taken_at=now)
            counts["snapshots"] += 1
        else:
            changed = (
                target.price_toman != best["price"] or not target.in_stock
                or target.url != url or target.product_id != pid
            )
            target.url = url
            target.product_id = pid
            target.title = best["title"]
            target.price_toman = best["price"]
            target.in_stock = True
            target.image_url = best["image"] or target.image_url
            target.last_seen_at = now
            target.save(update_fields=["url", "product", "title", "price_toman", "in_stock", "image_url", "last_seen_at"])
            counts["updated"] += 1
            # an unchanged price still gets its one snapshot of the (local) day,
            # so the 30-day chart is never empty while a price stands still
            if changed or not PriceSnapshot.objects.filter(
                product_id=pid, taken_at__gte=local_day_start(now), taken_at__lte=now,
            ).exists():
                PriceSnapshot.objects.create(offer=target, product_id=pid, price_toman=best["price"], in_stock=True, taken_at=now)
                counts["snapshots"] += 1
        # one price basis per product: drop its other torob offers (history stays)
        Offer.objects.filter(shop_id=SHOP_ID, product_id=pid).exclude(pk=target.pk).delete()

    def _search_unit(self, client, unit, size, delay_ms, fetched, missed, searched, unchecked, pause: bool) -> bool:
        """Search one catalog unit and record its pick(s). Returns False when
        the search itself failed (nothing recorded), so the caller can repeat it."""
        cat, label, query, picker, picker_args, product_ids = unit
        searched.add(cat)
        results = _search(client, query, size, log=self.stdout.write, state=getattr(self, "_search_state", None))
        if results is None:
            self.stdout.write(f"  [{cat}:{label}] SEARCH FAILED")
            if pause:
                time.sleep(delay_ms / 1000)
            return False
        # Torob shuffles its result list between requests, so one request can
        # miss the listings that would corroborate (or refute) the cheapest
        # one. When few distinct listings pass the checks, ask again and merge,
        # so the basis is stable.
        for _ in range(EXTRA_ATTEMPTS):
            if max(_valid_counts(picker(results, *picker_args))) >= MIN_VALID:
                break
            time.sleep(delay_ms / 1000)
            more = _search(client, query, size, log=self.stdout.write)
            if not more:
                break
            seen = {item.get("random_key") or item.get("web_client_absolute_url") for item in results}
            results += [item for item in more if (item.get("random_key") or item.get("web_client_absolute_url")) not in seen]
        picked = picker(results, *picker_args)
        if picker is _pick_cpu:  # {"box": best|None, "tray": best|None}
            picks = [(f"cpu--{label}--{pack}", best, f" ({pack})") for pack, best in picked.items()]
        else:
            picks = [(product_ids[0], picked, "")] if picked is not None else []
        found = 0
        for pid, best, pack_tag in picks:
            if best is None:
                continue
            if not Product.objects.filter(id=pid).exists():
                continue
            fetched.append((pid, best))
            found += 1
            others = ", ".join(f"{p / 1_000_000:g}M" for p in best.get("validPrices", [])[:4])
            self.stdout.write(
                f"  [{cat}:{label}{pack_tag}] {best['price']:,} toman — {best['title'][:50]}"
                f"  (valid: {others or '?'})"
            )
        if not found:
            missed.append(f"{cat}:{label}")
            self.stdout.write(f"  [{cat}:{label}] no valid torob listing")
        picked_pids = {pid for pid, best, _ in picks if best is not None}
        unchecked.extend(
            (pid, {u for u in (_result_url(item) for item in results) if u})
            for pid in product_ids if pid not in picked_pids
        )
        if pause:
            time.sleep(delay_ms / 1000)
        return True

    # -- query/picker builders for the generic part tiers --------------------

    @staticmethod
    def _ram_pair(half: dict) -> dict:
        """«buy N of the smaller module» offer, derived from the pick of the
        half-capacity tier (which may itself be a pair -> four modules).
        Offer.url is unique, so the pair gets its own url: the module page plus
        a fragment (#x2 / #x4), which opens the same Torob page."""
        base = half.get("base") or half
        count = 2 * half.get("count", 1)
        return {
            **base,
            "url": f"{base['url']}#x{count}",
            "price": base["price"] * count,
            "title": f"{count} عدد: {base['title']}"[:500],
            "base": base,
            "count": count,
        }

    def _pair_cheaper_ram(self, fetched: list[tuple[str, dict]]) -> None:
        """RAM tiers are kits («32GB (2x16)»). The cheapest single product that has
        the full capacity can be one big module that costs more than two of the
        half-capacity tier (a lone 32GB DDR4 stick at 64M vs two 16GB at 22M). In
        that case the tier is priced — and linked — as the pair. Same type and
        speed only; works up the capacity ladder (64GB = 2 x the 32GB basis).
        Rewrites `fetched` in place."""
        products = Product.objects.in_bulk([pid for pid, _ in fetched])
        picks = dict(fetched)
        tiers = sorted(
            (p for p in products.values() if p.category == "ram" and p.id in picks),
            key=lambda p: p.capacity_gb or 0,
        )
        for tier in tiers:
            half = next(
                (
                    other for other in tiers
                    if (other.capacity_gb or 0) * 2 == (tier.capacity_gb or 0)
                    and other.memory_type == tier.memory_type and other.speed_mhz == tier.speed_mhz
                ),
                None,
            )
            pair = self._ram_pair(picks[half.id]) if half else None
            if pair and pair["price"] < picks[tier.id]["price"]:
                single = picks[tier.id]["price"]
                picks[tier.id] = pair
                self.stdout.write(
                    f"  [ram:{tier.id}] {pair['price']:,} toman — {pair['title'][:50]}"
                    f"  (pair is cheaper than one product: {single:,})"
                )
        fetched[:] = [(pid, picks[pid]) for pid, _ in fetched]

    @staticmethod
    def _case_kind_of(p: Product) -> str:
        if p.id.startswith("case--generic--matx") or "کوچک" in p.name:
            return "compact"
        if "airflow" in p.id or "ایرفلو" in p.name:
            return "airflow"
        return "mid"

    @staticmethod
    def _part_query(p: Product) -> str | None:
        if p.category == "motherboard":
            m = "M" if p.form_factor == "mATX" else ""
            return f"مادربرد {p.chipset}{m} {p.memory_type}"
        if p.category == "ram":
            return f"رم {p.memory_type} {p.capacity_gb} گیگ {p.speed_mhz}"
        if p.category == "psu":
            rating_fa = {"bronze": "برنز", "gold": "گلد"}.get(p.rating or "", p.rating or "")
            return f"پاور {p.watt} وات {rating_fa}".strip()
        if p.category == "ssd":
            cap = f"{p.capacity_gb // 1000}TB" if p.capacity_gb >= 1000 and p.capacity_gb % 1000 == 0 else f"{p.capacity_gb}GB"
            return f"SSD {p.interface} {cap}"
        if p.category == "case":
            return {
                "compact": "کیس mATX",
                "airflow": "کیس گیمینگ ایرفلو میدتاور",
                "mid": "کیس میدتاور",
            }[Command._case_kind_of(p)]
        if p.category == "cooler":
            # one query for both tiers — «خنک کننده دو برج» alone returns industrial
            # cooling-tower nozzles («برج خنک کننده»); the picker tells the tiers apart
            return "خنک کننده پردازنده تاور"
        return None

    @staticmethod
    def _part_picker(p: Product):
        msrp = p.msrp_usd or 0
        if p.category == "motherboard":
            return _pick_mobo, (p.chipset, p.memory_type, p.form_factor, msrp)
        if p.category == "ram":
            return _pick_ram, (p.memory_type, p.capacity_gb, p.speed_mhz, msrp)
        if p.category == "psu":
            return _pick_psu, (p.watt, p.rating, msrp)
        if p.category == "ssd":
            return _pick_ssd, (p.interface, p.capacity_gb, msrp)
        if p.category == "case":
            return _pick_case, (Command._case_kind_of(p), msrp)
        if p.category == "cooler":
            return _pick_cooler, ("dual-tower" in p.id or "دو برج" in p.name, msrp)
        return None, None
