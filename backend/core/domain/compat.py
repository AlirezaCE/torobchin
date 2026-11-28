"""Port of src/lib/domain/compat.ts (products are dicts with camelCase keys)."""
from core.fa import fa
from core.format_fa import to_fa_digits


def cpu_fits_mobo(cpu: dict, mobo: dict) -> bool:
    return cpu["socket"] == mobo["socket"] and mobo["memoryType"] in cpu["memorySupport"].split(",")


def ram_fits_mobo(ram: dict, mobo: dict) -> bool:
    return ram.get("memoryType") is not None and ram.get("memoryType") == mobo.get("memoryType")


def psu_enough(psu: dict, need: int) -> bool:
    return (psu.get("watt") or 0) >= need


def gpu_fits_case(gpu: dict, kase: dict) -> bool:
    return (gpu.get("lengthMm") or 0) <= (kase.get("maxGpuLengthMm") or 0)


def mobo_fits_case(mobo: dict, kase: dict) -> bool:
    return (kase.get("supportedFormFactors") or "").split(",").count(mobo.get("formFactor") or "") > 0


def cooler_fits_cpu(cooler: dict, cpu: dict) -> bool:
    return (
        cpu["socket"] in (cooler.get("coolerSockets") or "").split(",")
        and (cooler.get("maxPowerW") or 0) >= cpu["powerW"]
    )


def cooler_fits_case(cooler: dict, kase: dict) -> bool:
    return (cooler.get("heightMm") or 0) <= (kase.get("maxCoolerHeightMm") or 0)


def needs_cooler(cpu_product: dict, cpu_model: dict) -> bool:
    return not (cpu_product.get("packaging") == "box" and cpu_model.get("boxIncludesCooler"))


def compat_checklist(build: dict) -> list:
    cpu_model = build["cpuModel"]
    cpu_product = build["cpuProduct"]
    mobo = build["mobo"]
    ram = build["ram"]
    psu = build["psu"]
    psu_need_w = build["psuNeedW"]
    gpu = build["gpu"]
    kase = build["case"]
    cooler = build.get("cooler")

    mobo_typed = {"socket": mobo.get("socket") or "", "memoryType": mobo.get("memoryType") or ""}
    items = [
        {"ok": cpu_fits_mobo(cpu_model, mobo_typed), "text": fa["compat"]["socket"](mobo_typed["socket"])},
        {"ok": ram_fits_mobo(ram, mobo_typed), "text": fa["compat"]["memory"](mobo_typed["memoryType"])},
        {
            "ok": psu_enough(psu, psu_need_w),
            "text": fa["compat"]["psu"](to_fa_digits(psu.get("watt") or 0), to_fa_digits(psu_need_w)),
        },
    ]
    if gpu is not None:  # daily-jobs builds have no graphics card -> no GPU lines
        items.append({
            "ok": gpu_fits_case(gpu, kase),
            "text": fa["compat"]["gpuFits"](to_fa_digits(gpu.get("lengthMm") or 0), to_fa_digits(kase.get("maxGpuLengthMm") or 0)),
        })
    items.append({"ok": mobo_fits_case(mobo, kase), "text": fa["compat"]["moboFits"](mobo.get("formFactor") or "")})
    if cooler:
        items.append({
            "ok": cooler_fits_case(cooler, kase) and cooler_fits_cpu(cooler, cpu_model),
            "text": fa["compat"]["coolerFits"](to_fa_digits(cooler.get("heightMm") or 0), to_fa_digits(kase.get("maxCoolerHeightMm") or 0)),
        })
    elif cpu_product.get("packaging") == "box" and cpu_model.get("boxIncludesCooler"):
        items.append({"ok": True, "text": fa["compat"]["stockCooler"]})
    if gpu is not None and gpu.get("lengthEstimated"):
        items.append({"ok": False, "text": fa["compat"]["lengthEstimated"]})
    return items
