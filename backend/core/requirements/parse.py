"""Parse Steam `pc_requirements` HTML into the fields GameProfile stores.

Deliberately separate from the shop-title matcher (core/matching/extract.py):
that regex only knows 4-digit models of current cards, while Steam
"recommended" sections name ten-year-old GPUs, Radeon R7/R9s, Vegas and Arcs.
Extending the shared matcher could break eval_matching; this parser owns its
own patterns.

Tier assignment (plan §7.4): perf = rec_gpu_perf (or min_gpu_perf × 1.6);
tier = first tier whose maxRecPerf is ABOVE perf; the last tier has no cap.
"""
import html as html_mod
import re

from bs4 import BeautifulSoup

from core.datafiles import read_data

_GPU_LINE_LABELS = re.compile(r"^(graphics|video card|video|gpu)\s*[:：]\s*(.+)$", re.I)
_CPU_LINE_LABELS = re.compile(r"^(processor|cpu)\s*[:：]\s*(.+)$", re.I)
_RAM_LINE_LABELS = re.compile(r"^(memory|ram)\s*[:：]\s*(.+)$", re.I)
_STORAGE_LINE_LABELS = re.compile(r"^(storage|hard drive|hard disk space)\s*[:：]\s*(.+)$", re.I)

# Steam separates alternative GPUs with " / ", " or ", "," or "|" (Cyberpunk uses "or").
_OPTION_SPLIT_RE = re.compile(r"\s*(?:/|,|\||\bor\b)\s*")

# Canonical family keys follow gpu-chips.json / gpu-perf-legacy.json ("gtx-1060", "rx-5700-xt").
_NVIDIA_RE = re.compile(r"\b(gtx|rtx|gt)\s*(\d{3,4})\s*(ti|super)?\b", re.I)
_AMD_RX_RE = re.compile(r"\brx\s*(\d{3,4})\s*(xt|xtx)?\b", re.I)
_AMD_RDNA0_RE = re.compile(r"\b(r[79])\s*(\d{3})x?\b", re.I)  # r7 370, r9 380X
_VEGA_RE = re.compile(r"\bvega\s*(\d+)\b", re.I)
_ARC_RE = re.compile(r"\barc\s*a(\d{3})\b", re.I)
_GB_RE = re.compile(r"(\d+(?:\.\d+)?)\s*(gb|gib)\b", re.I)

# ×1.6 lifts a "Minimum" GPU to roughly a "Recommended" one (plan §7.3).
MINIMUM_FACTOR = 1.6


def _html_to_lines(html: str) -> list[str]:
    """Steam requirements are <ul><li><strong>Label:</strong> value</li>… lists.
    Joining with a SPACE inside each li matters: a newline separator would put
    the label and its value on different lines."""
    if not html:
        return []
    soup = BeautifulSoup(html, "lxml")
    items = soup.find_all("li")
    if items:
        raw_lines = [li.get_text(" ", strip=True) for li in items]
    else:
        raw_lines = soup.get_text("\n", strip=True).split("\n")
    lines = []
    for raw in raw_lines:
        line = html_mod.unescape(raw).strip(" \t\r•-")
        if line:
            lines.append(line)
    return lines


def _find(lines: list[str], label_re: re.Pattern) -> str:
    for line in lines:
        m = label_re.match(line)
        if m:
            return m.group(2).strip()
    return ""


def _gpu_families(option: str) -> list[str]:
    """All canonical family keys mentioned in ONE alternative, longest first."""
    found: list[str] = []
    for m in _NVIDIA_RE.finditer(option):
        brand, model, suffix = m.group(1).lower(), m.group(2), (m.group(3) or "").lower()
        family = f"{brand}-{model}"
        if suffix:
            family += f"-{suffix}"
        found.append(family)
    for m in _AMD_RX_RE.finditer(option):
        model, suffix = m.group(1), (m.group(2) or "").lower()
        found.append(f"rx-{model}" + (f"-{suffix}" if suffix else ""))
    for m in _AMD_RDNA0_RE.finditer(option):
        found.append(f"{m.group(1).lower()}-{m.group(2)}")
    for m in _VEGA_RE.finditer(option):
        found.append(f"vega-{m.group(1)}")
    for m in _ARC_RE.finditer(option):
        found.append(f"arc-a{m.group(1)}")
    return found


def _perf_of(family: str) -> float | None:
    """Family -> perfIndex. gpu-chips.json wins over the legacy table."""
    for chip in read_data("gpu-chips.json"):
        if chip["family"] == family:
            return float(chip["perfIndex"])
    for row in read_data("gpu-perf-legacy.json"):
        if row["family"] == family:
            return float(row["perfIndex"])
    return None


def _gpu_options(line: str) -> list[str]:
    if not line:
        return []
    return [opt for opt in _OPTION_SPLIT_RE.split(line) if opt.strip()]


def assign_tier(rec_gpu_perf: float | None) -> str | None:
    if rec_gpu_perf is None:
        return None
    tiers = read_data("game-tiers.json")
    for t in tiers:
        cap = t.get("maxRecPerf")
        if cap is not None and rec_gpu_perf < cap:
            return t["id"]
    return tiers[-1]["id"] if tiers else None


def parse_requirements(pc_requirements: dict) -> dict:
    """Extract {status, tier, rec_*, storage_gb, used_minimum} from the
    pc_requirements dict of an appdetails response. status is "unparsed" when
    no known GPU could be matched (CS2 names no card at all)."""
    rec_html = (pc_requirements or {}).get("recommended") or ""
    min_html = (pc_requirements or {}).get("minimum") or ""
    used_minimum = bool(min_html) and not rec_html
    section = rec_html or min_html

    lines = _html_to_lines(section)
    gpu_line = _find(lines, _GPU_LINE_LABELS)
    cpu_line = _find(lines, _CPU_LINE_LABELS)
    ram_line = _find(lines, _RAM_LINE_LABELS)
    storage_line = _find(lines, _STORAGE_LINE_LABELS)

    perfs: list[float] = []
    vram_gb: int | None = None
    for option in _gpu_options(gpu_line):
        matched = False
        for family in _gpu_families(option):
            perf = _perf_of(family)
            if perf is not None:
                # mean over all mapped options evens out publisher Nvidia/AMD bias
                perfs.append(perf)
                matched = True
        if matched:
            for m in _GB_RE.finditer(option):
                vram_gb = max(vram_gb or 0, int(float(m.group(1))))

    rec_gpu_perf = None
    if perfs:
        rec_gpu_perf = sum(perfs) / len(perfs)
        if used_minimum:
            rec_gpu_perf = rec_gpu_perf * MINIMUM_FACTOR

    ram_gb = None
    if ram_line:
        m = _GB_RE.search(ram_line)
        if m:
            ram_gb = int(float(m.group(1)))
    storage_gb = None
    if storage_line:
        nums = re.findall(r"(\d+(?:\.\d+)?)\s*(gb|gib|mb)", storage_line, re.I)
        if nums:
            value = float(nums[-1][0])
            if nums[-1][1].lower() == "mb":
                value = value / 1024
            storage_gb = int(value)

    status = "ok" if perfs else "unparsed"
    return {
        "status": status,
        "tier": assign_tier(rec_gpu_perf),
        "rec_gpu_text": gpu_line[:300],
        "rec_cpu_text": cpu_line[:300],
        "rec_gpu_perf": rec_gpu_perf,
        "rec_ram_gb": ram_gb,
        "rec_vram_gb": vram_gb,
        "storage_gb": storage_gb,
        "used_minimum": used_minimum,
    }
