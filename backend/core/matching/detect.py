"""Port of src/lib/match/detect.ts — category detection."""
import re

from core.matching.extract import AMD_RE, CAPACITY_GB_RE, CHIPSET_RE, GPU_RE, INTEL_RE, JS_B
from core.normalize import normalize_text, tokens

EXCLUDED = re.compile(
    r"(کابل|cable|رایزر|riser|براکت|bracket|خمیر|thermal paste|پد حرارتی|استیکر|sticker|کاور|لپ ?تاپ|laptop|نوت ?بوک|notebook|کنسول|console|کیس اسمبل|سیستم اسمبل|اسمبل شده|all in one|آل این وان|باندل|bundle|water ?block|واتر ?بلاک|backplate|بک ?پلیت"
    # spare fans sold for a graphics card, and pre-built desktops that name their GPU
    # (both seen in real Torob results for "RX 6600"; data/labeled-titles.json)
    r"|فن کارت گرافیک|gpu fan|کامپیوتر دسکتاپ|desktop pc)"
)

_DDR_RE = re.compile(r"ddr ?[45]")
# boundary only after the ASCII "w" branch (same reason as extract.WATT_RE)
_PATTERN_WATT_RE = re.compile(r"(\d{3,4}) ?(?:w" + JS_B + r"|وات)")
_NVME_RE = re.compile(r"(nvme|m\.2|m2)")

_GPU_EXPLICIT_RE = re.compile(r"(کارت گرافیک|graphics card|vga|geforce|radeon)")
_CPU_EXPLICIT_RE = re.compile(r"(پردازنده|processor|" + JS_B + r"cpu" + JS_B + r"|سی پی یو)")
_CPU_COOLER_RE = re.compile(r"(خنک کننده|کولر|cooler|فن)")
_MOBO_EXPLICIT_RE = re.compile(r"(مادربرد|motherboard|mainboard)")
_RAM_EXPLICIT_RE = re.compile(JS_B + r"ram" + JS_B + r"|" + JS_B + r"memory" + JS_B)
_PSU_EXPLICIT_RE = re.compile(r"(منبع تغذیه|power supply|" + JS_B + r"psu" + JS_B + r")")
_SSD_EXPLICIT_RE = re.compile(r"(" + JS_B + r"ssd" + JS_B + r"|اس اس دی)")
_CASE_EXPLICIT_RE = re.compile(JS_B + r"(case|chassis)" + JS_B)
_COOLER_EXPLICIT_RE = re.compile(r"(خنک کننده|cpu cooler|فن پردازنده|کولر پردازنده|air cooler)")


def pattern_category(t: str):
    if GPU_RE.search(t):
        return "gpu"
    if INTEL_RE.search(t) or AMD_RE.search(t):
        return "cpu"
    if CHIPSET_RE.search(t):
        return "motherboard"
    if _DDR_RE.search(t) and CAPACITY_GB_RE.search(t):
        return "ram"
    watt = _PATTERN_WATT_RE.search(t)
    if watt:
        v = int(watt.group(1))
        if 300 <= v <= 1600:
            return "psu"
    if _NVME_RE.search(t) and CAPACITY_GB_RE.search(t):
        return "ssd"
    return None


def detect_category(title: str) -> str:
    t = normalize_text(title)
    tk = tokens(title)

    # Step 1 — exclusions
    if EXCLUDED.search(t):
        return "other"

    # Step 2 — explicit keywords
    explicit: set[str] = set()
    if _GPU_EXPLICIT_RE.search(t):
        explicit.add("gpu")
    if _CPU_EXPLICIT_RE.search(t) and not _CPU_COOLER_RE.search(t):
        explicit.add("cpu")
    if _MOBO_EXPLICIT_RE.search(t):
        explicit.add("motherboard")
    if ("رم" in tk or _RAM_EXPLICIT_RE.search(t)) and _DDR_RE.search(t):
        explicit.add("ram")
    if "پاور" in tk or _PSU_EXPLICIT_RE.search(t):
        explicit.add("psu")
    if _SSD_EXPLICIT_RE.search(t):
        explicit.add("ssd")
    if "کیس" in tk or _CASE_EXPLICIT_RE.search(t):
        explicit.add("case")
    if _COOLER_EXPLICIT_RE.search(t):
        explicit.add("cooler")

    if len(explicit) == 1:
        return next(iter(explicit))

    # Step 3 — pattern fallback
    if len(explicit) > 1:
        p = pattern_category(t)
        return p if (p is not None and p in explicit) else "other"
    return pattern_category(t) or "other"
