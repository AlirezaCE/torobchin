"""Port of src/lib/match/match.ts — deterministic product ids, rule extraction,
LLM fallback, offer matching, and candidate suggestion for /admin."""
import re

from core.datafiles import read_data
from core.models import Offer, Product
from core.normalize import normalize_text, slug, tokens
from core.matching.detect import detect_category
from core.matching.extract import (
    extract_case,
    extract_cooler,
    extract_cpu,
    extract_gpu,
    extract_mobo,
    extract_psu,
    extract_ram,
    extract_ssd,
    resolve_gpu_chip,
)
from core.matching.aliases import get_brand_aliases
from core.prng import fnv1a


# If a slug(...) part of an id is empty, use the first 8 hex chars of a simple
# FNV-1a hash of normalize_text(title) instead.
def fnv1a8(title: str) -> str:
    return f"{fnv1a(normalize_text(title)):08x}"[:8]


def slug_or_hash(part: str, title: str) -> str:
    return slug(part) or fnv1a8(title)


_CASE_WORDS = re.compile(r"کیس|میدتاور|فول ?تاور|mid ?tower|full ?tower")
_COOLER_WORDS = re.compile(r"خنک|کننده|کولر|فن|cooler|fan")


def descriptive_slug(t: str, category_words: re.Pattern) -> str:
    brands = get_brand_aliases()["brands"]
    alias_tokens: set[str] = set()
    for lst in brands.values():
        for alias in lst:
            for tok in normalize_text(alias).split(" "):
                alias_tokens.add(tok)
    cleaned = [tok for tok in category_words.sub(" ", t).split(" ") if tok and tok not in alias_tokens]
    return slug(" ".join(cleaned[:4]))


def _detect_rule_brand(t: str) -> str:
    brands = get_brand_aliases()["brands"]
    skip = {"amd", "nvidia", "intel"}
    for b, aliases in brands.items():
        if b in skip:
            continue
        for alias in aliases:
            if normalize_text(alias) in t:
                return b
    return "unknown"


def rule_extract(cat: str, t: str, title: str):
    """Returns (data: dict of Product fields, confidence, needs_review) or None."""
    chips = read_data("gpu-chips.json")
    cpus = read_data("cpus.json")
    name = title[:80]
    brand = _detect_rule_brand(t)

    if cat == "gpu":
        parsed = extract_gpu(t)
        if not parsed:
            return None
        chip = resolve_gpu_chip(parsed, chips)
        if not chip:
            return None  # a null chip counts as "extractor returned null"
        model_slug = slug(parsed["modelLine"]) if parsed.get("modelLine") else ""
        pid = f"gpu--{parsed['brand']}--{chip['id']}--{model_slug or 'standard'}"
        brand_cap = "" if parsed["brand"] == "unknown" else f"{parsed['brand'][0].upper()}{parsed['brand'][1:]} "
        gpu_name = f"{brand_cap}{chip['name']}{(' ' + parsed['modelLine']) if parsed.get('modelLine') else ''}".strip()
        confidence = 0.9 if (parsed["brand"] != "unknown" and parsed.get("vramGb") is not None) else 0.7
        return (
            {
                "id": pid, "category": "gpu", "brand": parsed["brand"], "name": gpu_name,
                "gpu_chip_id": chip["id"], "model_line": parsed.get("modelLine"),
                "length_mm": chip["defaultLengthMm"], "length_estimated": True,
            },
            confidence,
            confidence < 0.9,
        )
    if cat == "cpu":
        parsed = extract_cpu(t, cpus)
        if not parsed:
            return None
        cpu = next(c for c in cpus if c["id"] == parsed["cpuId"])
        return (
            {
                "id": f"cpu--{parsed['cpuId']}--{parsed['packaging']}",
                "category": "cpu", "brand": cpu["brand"],
                "name": f"{cpu['name']} ({'باکس' if parsed['packaging'] == 'box' else 'تری'})",
                "cpu_model_id": parsed["cpuId"], "packaging": parsed["packaging"],
                "socket": cpu["socket"],
            },
            0.7 if parsed["needsReview"] else 0.9,
            parsed["needsReview"],
        )
    if cat == "motherboard":
        parsed = extract_mobo(t)
        if not parsed:
            return None
        return (
            {
                "id": f"motherboard--{brand}--{parsed['chipset'].lower()}{'m' if parsed['formFactor'] == 'mATX' else ''}--{parsed['memoryType'].lower()}",
                "category": "motherboard", "brand": brand, "name": name,
                "socket": parsed["socket"], "chipset": parsed["chipset"],
                "memory_type": parsed["memoryType"], "form_factor": parsed["formFactor"],
            },
            0.7 if parsed["needsReview"] else 0.9,
            parsed["needsReview"],
        )
    if cat == "ram":
        parsed = extract_ram(t)
        if not parsed:
            return None
        return (
            {
                "id": f"ram--{brand}--{parsed['memoryType'].lower()}-{parsed['capacityGb']}-{parsed['speedMhz'] or 0}",
                "category": "ram", "brand": brand, "name": name,
                "memory_type": parsed["memoryType"], "capacity_gb": parsed["capacityGb"],
                "speed_mhz": parsed["speedMhz"],
            },
            0.9,
            False,
        )
    if cat == "psu":
        parsed = extract_psu(t)
        if not parsed:
            return None
        return (
            {
                "id": f"psu--{brand}--{parsed['watt']}-{parsed['rating'] or 'na'}",
                "category": "psu", "brand": brand, "name": name,
                "watt": parsed["watt"], "rating": parsed["rating"],
            },
            0.9,
            False,
        )
    if cat == "ssd":
        parsed = extract_ssd(t)
        if not parsed:
            return None
        return (
            {
                "id": f"ssd--{brand}--{parsed['interface'].lower()}-{parsed['capacityGb']}",
                "category": "ssd", "brand": brand, "name": name,
                "interface": parsed["interface"], "capacity_gb": parsed["capacityGb"],
            },
            0.7 if parsed["needsReview"] else 0.9,
            parsed["needsReview"],
        )
    if cat == "case":
        parsed = extract_case(t)
        return (
            {
                "id": f"case--{brand}--{slug_or_hash(descriptive_slug(t, _CASE_WORDS), title)}",
                "category": "case", "brand": brand, "name": name,
                "supported_form_factors": parsed["supportedFormFactors"],
                "max_gpu_length_mm": parsed["maxGpuLengthMm"],
                "max_cooler_height_mm": parsed["maxCoolerHeightMm"],
                "dimensions_estimated": parsed["dimensionsEstimated"],
            },
            0.7,
            parsed["needsReview"],
        )
    if cat == "cooler":
        parsed = extract_cooler(t)
        if not parsed:
            return None
        return (
            {
                "id": f"cooler--{brand}--{slug_or_hash(descriptive_slug(t, _COOLER_WORDS), title)}",
                "category": "cooler", "brand": brand, "name": name,
                "cooler_sockets": parsed["coolerSockets"], "height_mm": parsed["heightMm"],
                "max_power_w": parsed["maxPowerW"], "dimensions_estimated": parsed["dimensionsEstimated"],
            },
            0.7,
            parsed["needsReview"],
        )
    return None


def llm_fallback(cat: str, title: str, t: str):
    from core.llm.client import llm_enabled  # lazy: Phase E wiring
    from core.llm.extract import llm_extract

    res = llm_extract(title)
    if not res or res["category"] != cat:
        return None
    chips = read_data("gpu-chips.json")
    cpus = read_data("cpus.json")
    name = title[:80]
    if cat == "gpu" and res["chipId"]:
        chip = next((c for c in chips if c["id"] == res["chipId"] and not c["legacy"]), None)
        if chip:
            brand = res["brand"] or "unknown"
            return (
                {
                    "id": f"gpu--{brand}--{chip['id']}--{slug(brand) or 'standard'}",
                    "category": "gpu", "brand": brand, "name": name,
                    "gpu_chip_id": chip["id"], "length_mm": chip["defaultLengthMm"],
                    "length_estimated": True,
                },
                0.6,
                True,
            )
    if cat == "cpu" and res["cpuId"]:
        cpu = next((c for c in cpus if c["id"] == res["cpuId"] and not c["legacy"]), None)
        if cpu:
            packaging = res["packaging"] or "tray"
            return (
                {
                    "id": f"cpu--{res['cpuId']}--{packaging}",
                    "category": "cpu", "brand": cpu["brand"],
                    "name": f"{cpu['name']} ({'باکس' if packaging == 'box' else 'تری'})",
                    "cpu_model_id": res["cpuId"], "packaging": packaging,
                    "socket": cpu["socket"],
                },
                0.6,
                True,
            )
    return None


def match_offer(offer: dict, llm_count: dict) -> dict:
    from core.env import env_num
    from core.llm.client import llm_enabled

    title = offer["title"]
    t = normalize_text(title)
    cat = detect_category(title)
    if cat == "other":
        Offer.objects.filter(id=offer["id"]).update(product=None, match_method="ignored")
        return {"category": "other", "method": "ignored"}

    extraction = rule_extract(cat, t, title)
    method = "rule"
    limit = env_num("LLM_MATCH_LIMIT", 200)
    if extraction is None and llm_enabled and llm_count["n"] < limit:
        llm_count["n"] += 1
        extraction = llm_fallback(cat, title, t)
        method = "llm"

    if extraction is None:
        Offer.objects.filter(id=offer["id"]).update(product=None, match_method="none")
        return {"category": cat, "method": "none"}

    data, confidence, needs_review = extraction
    defaults = {k: v for k, v in data.items() if k != "id"}
    obj, _ = Product.objects.get_or_create(id=data["id"], defaults=defaults)
    if needs_review:
        # prisma upsert update: needsReview ? {needsReview: true} : {}
        Product.objects.filter(id=data["id"]).update(needs_review=True)
    Offer.objects.filter(id=offer["id"]).update(
        product_id=data["id"], match_method=method, match_confidence=confidence,
    )
    return {"category": cat, "method": method}


def suggest_candidates(title: str, category: str, limit: int = 5, products: list | None = None) -> list:
    """Candidate suggestion for /admin: Jaccard similarity of tokens(title) vs
    tokens(product.name) over products of the detected category; top 5.
    `products` = the category's [{id, name}] rows in pk order, when the caller
    already loaded them (the admin list scores many offers per category)."""
    if category == "other":
        return []
    if products is None:
        products = list(Product.objects.filter(category=category).values("id", "name").order_by("pk"))
    title_set = set(tokens(title))
    scored = []
    for p in products:
        ps = set(tokens(p["name"]))
        inter = sum(1 for tok in title_set if tok in ps)
        union = len(title_set | ps)
        scored.append({"id": p["id"], "name": p["name"], "score": (inter / union) if union else 0})
    scored = [s for s in scored if s["score"] > 0]
    scored.sort(key=lambda s: -s["score"])
    return scored[:limit]
