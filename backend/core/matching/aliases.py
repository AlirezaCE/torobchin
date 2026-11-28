"""Port of src/lib/match/aliases.ts — brand aliases from brand-aliases.json
(re-read from disk on every call, like the TS readData)."""
from core.datafiles import read_data
from core.normalize import normalize_text

_SKIP_BRANDS = {"amd", "nvidia", "intel"}


def get_brand_aliases() -> dict:
    return read_data("brand-aliases.json")


def detect_brand(normalized_title: str) -> str:
    brands = get_brand_aliases()["brands"]
    for brand, aliases in brands.items():
        if brand in _SKIP_BRANDS:
            continue
        for alias in aliases:
            if normalize_text(alias) in normalized_title:
                return brand
    return "unknown"


def detect_model_line(brand: str, normalized_title: str):
    lines = get_brand_aliases()["gpuModelLines"].get(brand)
    if not lines:
        return None
    for line in lines:
        if normalize_text(line) in normalized_title:
            return line
    return None
