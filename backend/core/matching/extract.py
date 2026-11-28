"""Port of src/lib/match/extract.ts — regex extractors.

All regexes run on t = normalize_text(title). JavaScript `\\b` is replicated
exactly: JS \\w is ASCII-only, so Persian letters are NON-word characters and
`\\b` next to them behaves differently than Python's Unicode-aware \\b. JS_B
below is the exact two-way translation.
"""
import re

from core.matching.aliases import detect_brand, detect_model_line

# JS \b == boundary between [A-Za-z0-9_] and everything else
JS_B = r"(?:(?<=[A-Za-z0-9_])(?![A-Za-z0-9_])|(?<![A-Za-z0-9_])(?=[A-Za-z0-9_]))"

GPU_RE = re.compile(
    JS_B + r"(rtx|gtx)\s*-?\s*(\d{4})\s*(ti\s*super|ti|super)?" + JS_B
    + r"|" + JS_B + r"(rx)\s*-?\s*(\d{4})\s*(xtx|xt|gre)?" + JS_B
)
INTEL_RE = re.compile(JS_B + r"(i[3579])\s*-?\s*(\d{4,5})\s*(kf|ks|k|f)?" + JS_B)
AMD_RE = re.compile(JS_B + r"ryzen\s*([3579])\s*(\d{4})\s*(x3d|xt|x|f|g)?" + JS_B)
CHIPSET_RE = re.compile(
    JS_B + r"(a520|b450|b550|x570|a620|b650e?|x670e?|b840|b850|x870e?|h610|b660|b760|h770|z690|z790)(m)?" + JS_B
)
VRAM_RE = re.compile(r"(?:^|[^0-9])(\d{1,2})\s?(?:gb|g|گیگ)(?![a-z0-9])")
CAPACITY_GB_RE = re.compile(r"(\d{2,4})\s?(?:gb|گیگ)")
CAPACITY_TB_RE = re.compile(r"(\d)\s?(?:tb|ترا)")
# boundary only after the ASCII "w" branch: a JS \b after the Persian "وات"
# can never match (Persian letters are non-word chars in JS), so wattages
# like «پاور 650 وات» were silently never extracted.
WATT_RE = re.compile(r"(\d{3,4})\s?(?:w" + JS_B + r"|وات)")
SPEED_RE = re.compile(
    JS_B + r"(2133|2400|2666|3000|3200|3600|4000|4800|5200|5600|6000|6400|7200|8000)" + JS_B
)

_VRAM_VALUES = (4, 6, 8, 10, 12, 16, 20, 24, 32)


# ---------------------------------------------------------------------------
# GPU
# ---------------------------------------------------------------------------

def extract_gpu(t: str):
    m = GPU_RE.search(t)
    if not m:
        return None
    if m.group(1):
        family = f"{m.group(1)}-{m.group(2)}"
        if m.group(3):
            family += f"-{re.sub(r'\s+', '-', m.group(3))}"  # "ti super" -> "ti-super"
    else:
        family = f"rx-{m.group(5)}"
        if m.group(6):
            family += f"-{m.group(6)}"
    vram_gb = None
    vm = VRAM_RE.search(t)
    if vm:
        v = int(vm.group(1))
        if v in _VRAM_VALUES:
            vram_gb = v
    brand = detect_brand(t)
    model_line = detect_model_line(brand, t) if brand != "unknown" else None
    out = {"family": family}
    if vram_gb is not None:
        out["vramGb"] = vram_gb
    out["brand"] = brand
    if model_line:
        out["modelLine"] = model_line
    return out


def resolve_gpu_chip(parsed: dict, chips: list):
    candidates = [c for c in chips if c["family"] == parsed["family"] and not c["legacy"]]
    if parsed.get("vramGb") is not None:
        found = next((c for c in candidates if c["vramGb"] == parsed["vramGb"]), None)
        return found
    if len(candidates) == 1:
        return candidates[0]
    return None


# ---------------------------------------------------------------------------
# CPU
# ---------------------------------------------------------------------------

_TRAY_RE = re.compile(r"(" + JS_B + r"tray" + JS_B + r"|(^| )تری( |$)|بدون جعبه|بدون باکس)")
_BOX_RE = re.compile(r"(" + JS_B + r"box" + JS_B + r"|باکس|جعبه)")


def extract_cpu(t: str, cpus: list):
    cpu_id = None
    im = INTEL_RE.search(t)
    if im:
        cpu_id = f"{im.group(1)}-{im.group(2)}{im.group(3) or ''}"
    else:
        am = AMD_RE.search(t)
        if am:
            cpu_id = f"r{am.group(1)}-{am.group(2)}{am.group(3) or ''}"
    if not cpu_id:
        return None
    cpu = next((c for c in cpus if c["id"] == cpu_id and not c["legacy"]), None)
    if not cpu:
        return None
    packaging = "tray"
    needs_review = False
    if _TRAY_RE.search(t):
        packaging = "tray"
    elif _BOX_RE.search(t):
        packaging = "box"
    else:
        needs_review = True
    return {"cpuId": cpu_id, "packaging": packaging, "needsReview": needs_review}


# ---------------------------------------------------------------------------
# Motherboard
# ---------------------------------------------------------------------------

SOCKET_BY_CHIPSET = {
    "A520": "AM4", "B450": "AM4", "B550": "AM4", "X570": "AM4",
    "A620": "AM5", "B650": "AM5", "B650E": "AM5", "X670": "AM5", "X670E": "AM5", "B840": "AM5", "B850": "AM5", "X870": "AM5", "X870E": "AM5",
    "H610": "LGA1700", "B660": "LGA1700", "B760": "LGA1700", "H770": "LGA1700", "Z690": "LGA1700", "Z790": "LGA1700",
}

_DDR5_RE = re.compile(r"ddr ?5|" + JS_B + r"d5" + JS_B)
_DDR4_RE = re.compile(r"ddr ?4|" + JS_B + r"d4" + JS_B)
_ITX_RE = re.compile(r"mini-?itx|" + JS_B + r"itx" + JS_B)
_MATX_RE = re.compile(r"m-?atx|micro ?atx|matx")


def extract_mobo(t: str):
    m = CHIPSET_RE.search(t)
    if not m:
        return None
    chipset = m.group(1).upper()
    socket = SOCKET_BY_CHIPSET.get(chipset, "")
    needs_review = False
    if _DDR5_RE.search(t):
        memory_type = "DDR5"
    elif _DDR4_RE.search(t):
        memory_type = "DDR4"
    elif socket == "AM4":
        memory_type = "DDR4"
    elif socket == "AM5":
        memory_type = "DDR5"
    else:
        memory_type = "DDR5"
        needs_review = True
    form_factor = "ATX"
    if _ITX_RE.search(t):
        form_factor = "ITX"
    elif m.group(2) == "m" or _MATX_RE.search(t):
        form_factor = "mATX"
    return {
        "chipset": chipset,
        "socket": socket,
        "formFactor": form_factor,
        "memoryType": memory_type,
        "needsReview": needs_review,
    }


# ---------------------------------------------------------------------------
# RAM
# ---------------------------------------------------------------------------

_RAM_LAPTOP_RE = re.compile(r"(so-?dimm|لپ ?تاپ|laptop|نوت ?بوک)")
_RAM_TYPE_RE = re.compile(r"ddr ?([45])")
_KIT1_RE = re.compile(r"(\d)\s?[x×]\s?(\d{1,2})\s?(?:gb|g)")
_KIT2_RE = re.compile(r"(\d{1,2})\s?(?:gb|g)\s?[x×]\s?(\d)")


def extract_ram(t: str):
    if _RAM_LAPTOP_RE.search(t):
        return None
    mm = _RAM_TYPE_RE.search(t)
    if not mm:
        return None
    capacity = None
    km = _KIT1_RE.search(t)
    if km:
        capacity = int(km.group(1)) * int(km.group(2))
    else:
        km2 = _KIT2_RE.search(t)
        if km2:
            # TS bug fixed: Number(km2[3]) was NaN (group 3 does not exist); intent is kit1 * kit2
            capacity = int(km2.group(1)) * int(km2.group(2))
        else:
            cm = CAPACITY_GB_RE.search(t)
            if cm:
                v = int(cm.group(1))
                if 8 <= v <= 128:
                    capacity = v
    if capacity is None:
        return None
    sm = SPEED_RE.search(t)
    return {
        "memoryType": "DDR4" if mm.group(1) == "4" else "DDR5",
        "capacityGb": capacity,
        "speedMhz": int(sm.group(1)) if sm else None,
    }


# ---------------------------------------------------------------------------
# PSU
# ---------------------------------------------------------------------------

def extract_psu(t: str):
    wm = WATT_RE.search(t)
    if not wm:
        return None
    watt = int(wm.group(1))
    if watt < 300 or watt > 1600:
        return None
    rating = None
    if re.search(r"titanium", t):
        rating = "titanium"
    elif re.search(r"(platinum|پلاتینیوم)", t):
        rating = "platinum"
    elif re.search(r"(gold|گلد|طلا)", t):
        rating = "gold"
    elif re.search(r"(bronze|برنز)", t):
        rating = "bronze"
    elif re.search(r"(white|وایت)", t):
        rating = "white"
    return {"watt": watt, "rating": rating}


# ---------------------------------------------------------------------------
# SSD
# ---------------------------------------------------------------------------

_SSD_EXTERNAL_RE = re.compile(r"(اکسترنال|external|portable|پرتابل|" + JS_B + r"usb" + JS_B + r")")
_SSD_NVME_RE = re.compile(r"(nvme|m\.2|m2|pcie)")
_SSD_SATA_RE = re.compile(r"(sata|2\.5)")


def extract_ssd(t: str):
    if _SSD_EXTERNAL_RE.search(t):
        return None
    capacity = None
    tm = CAPACITY_TB_RE.search(t)
    if tm:
        capacity = int(tm.group(1)) * 1000
    else:
        gm = CAPACITY_GB_RE.search(t)
        if gm:
            v = int(gm.group(1))
            if 120 <= v <= 8000:
                capacity = v
    if capacity is None:
        return None
    needs_review = False
    if _SSD_NVME_RE.search(t):
        iface = "NVMe"
    elif _SSD_SATA_RE.search(t):
        iface = "SATA"
    else:
        iface = "NVMe"
        needs_review = True
    return {"capacityGb": capacity, "interface": iface, "needsReview": needs_review}


# ---------------------------------------------------------------------------
# Case
# ---------------------------------------------------------------------------

_CASE_MINI_RE = re.compile(r"(mini|itx|کوچک)")


def extract_case(t: str):
    if _CASE_MINI_RE.search(t):
        return {
            "supportedFormFactors": "mATX,ITX", "maxGpuLengthMm": 300, "maxCoolerHeightMm": 155,
            "dimensionsEstimated": True, "needsReview": True,
        }
    return {
        "supportedFormFactors": "ATX,mATX,ITX", "maxGpuLengthMm": 360, "maxCoolerHeightMm": 165,
        "dimensionsEstimated": True, "needsReview": True,
    }


# ---------------------------------------------------------------------------
# Cooler (AIO not supported — decision)
# ---------------------------------------------------------------------------

_COOLER_AIO_RE = re.compile(r"(aio|واترکول|water ?cool|liquid)")
_COOLER_DUAL_RE = re.compile(r"(dual|دو ?برج|twin tower)")


def extract_cooler(t: str):
    if _COOLER_AIO_RE.search(t):
        return None
    dual = bool(_COOLER_DUAL_RE.search(t))
    return {
        "coolerSockets": "AM4,AM5,LGA1700",
        "heightMm": 160 if dual else 155,
        "maxPowerW": 250 if dual else 150,
        "dimensionsEstimated": True,
        "needsReview": True,
    }
