"""Port of src/lib/llm/extract.ts."""
from typing import Literal

from pydantic import BaseModel, ConfigDict

from core.datafiles import read_data
from core.llm.client import chat_json, llm_enabled


class LlmExtract(BaseModel):
    model_config = ConfigDict(strict=True)

    category: Literal["gpu", "cpu", "motherboard", "ram", "psu", "case", "ssd", "cooler", "other"]
    chipId: str | None
    cpuId: str | None
    brand: str | None
    packaging: Literal["box", "tray"] | None


def llm_extract(title: str) -> dict | None:
    if not llm_enabled:
        return None
    chip_ids = [c["id"] for c in read_data("gpu-chips.json") if not c["legacy"]]
    cpu_ids = [c["id"] for c in read_data("cpus.json") if not c["legacy"]]
    system = (
        "Classify a computer-part product title from an Iranian shop. Output ONLY JSON:\n"
        '{"category":"gpu"|"cpu"|"motherboard"|"ram"|"psu"|"case"|"ssd"|"cooler"|"other","chipId":string|null,"cpuId":string|null,"brand":string|null,"packaging":"box"|"tray"|null}\n'
        f"chipId must be one of: {','.join(chip_ids)}. cpuId must be one of: {','.join(cpu_ids)}.\n"
        'If the title is an accessory, laptop, prebuilt system or bundle, category is "other". If unsure, use null.'
    )
    raw = chat_json(system, title)
    try:
        parsed = LlmExtract.model_validate(raw)
    except Exception:
        return None
    v = parsed.model_dump()
    # Validate ids against the catalog; reject anything else.
    if v["chipId"] is not None and v["chipId"] not in chip_ids:
        v["chipId"] = None
    if v["cpuId"] is not None and v["cpuId"] not in cpu_ids:
        v["cpuId"] = None
    return v
