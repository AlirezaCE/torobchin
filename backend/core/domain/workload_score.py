"""Software-workload scoring (plan §8.3).

App score uses the Amdahl-style harmonic form so a weak part is properly
penalized (it shows up as the limiter) instead of being averaged away:

    t        = w_single·(100/singleIndex) + w_multi·(100/multiIndex)
             + w_gpu·(100/(gpuIndex · vendorFactor))
    appScore = 100 / t            (× cpuFeature bonus, e.g. QuickSync)

The reference system (i5-12400F + RTX 4060, all indices = 100) scores exactly
100 for every profile. Game score in combined mode is 100 · fps / fpsRef,
where fpsRef is predict_game_fps on the reference system (vram of the
reference 4060 = 8 GB, so the vram penalty applies there too).

Optional profile fields (both default to "off"):
  gpuIndex      "perf" scores the GPU term against perfIndex (raster / gaming
                index, RTX 4060 = 100) instead of computeIndex (Cycles render
                index). Viewport-type work (real-time archviz, CAD) is raster
                bound, and the two indices diverge by 2x+ on AMD cards.
  gpuIndexFloor caps how weak a GPU may look to the formula. The weights of the
                Puget-fitted profiles were validated on cards down to an index
                of ~40; below that real apps saturate (they barely use the GPU)
                while 1/index keeps growing, which would e.g. halve a Photoshop
                score for a GTX 1050 Ti. Render profiles set no floor: there the
                scaling is real down to the weakest card in Blender Open Data.
"""
from core.domain.fps import predict_game_fps
from core.domain.workloads import app_levels

REFERENCE_GPU = {"perfIndex": 100.0, "computeIndex": 100.0, "vramGb": 8}
REFERENCE_CPU = {"gamingIndex": 100.0}
REF_MARGIN = 0.15  # margin only affects low/high, never the fps itself


def _vendor_factor(app: dict, chip: dict) -> float:
    pref = app.get("gpuVendor")
    if not pref:
        return 1.0
    if pref.get("mode") == "prefer" and chip.get("vendor") != pref["vendor"]:
        return float(pref.get("factor", 1.0))
    return 1.0


def gpu_index(app: dict, chip: dict) -> float:
    """GPU index a profile is scored against (see module docstring). Missing
    indices fall back to the reference (100) like the CPU indices do."""
    key = "perfIndex" if app.get("gpuIndex") == "perf" else "computeIndex"
    value = float(chip.get(key) or 100.0)
    floor = app.get("gpuIndexFloor")
    return max(value, float(floor)) if floor else value


def app_score(app: dict, chip: dict, cpu: dict) -> dict:
    """{score, limiter, checks} for one app profile on one build.

    Checks restate the hard constraints the generator already enforced (ram is
    checked by the caller, which knows the picked ram) plus informational ones
    like quicksync. Missing indices fall back to the reference (100) so a
    half-filled catalog degrades gracefully instead of crashing."""
    w = app["weights"]
    single = cpu.get("singleIndex") or 100.0
    multi = cpu.get("multiIndex") or 100.0
    compute = gpu_index(app, chip) * _vendor_factor(app, chip)

    t_single = w["cpuSingle"] * 100.0 / single
    t_multi = w["cpuMulti"] * 100.0 / multi
    t_gpu = w["gpuCompute"] * 100.0 / compute
    t = t_single + t_multi + t_gpu

    bonus = 1.0
    feature = app.get("cpuFeature")
    checks: list[dict] = []
    if feature and feature.get("kind") == "quicksync":
        has_it = bool(cpu.get("quickSync"))
        bonus = float(feature.get("bonus", 1.0)) if has_it else 1.0
        checks.append({"kind": "quicksync", "ok": has_it})

    score = (100.0 / t) * bonus
    limiter = "cpu" if (t_single + t_multi) > t_gpu else "gpu"
    return {"score": score, "limiter": limiter, "checks": checks}


def game_reference_fps(game: dict, res: str) -> float:
    """predict_game_fps on the reference system — the 100-point anchor for
    game scores in combined mode. Margin does not change fps."""
    predicted = predict_game_fps(REFERENCE_GPU, REFERENCE_CPU, game, res, REF_MARGIN)
    return predicted["fps"]


def game_score(game: dict, fps: float, res: str) -> float:
    ref = game_reference_fps(game, res)
    return 100.0 * fps / ref if ref > 0 else 0.0


def level_of(score: float, app: dict | None = None) -> dict | None:
    """«پایه / مناسب / حرفه‌ای» band for an app score. `app` = the profile the
    score belongs to (it may define its own bands); None = the global bands,
    also used for an average over several workloads."""
    for level in app_levels(app):
        cap = level.get("max")
        if cap is None or score < cap:
            return level
    return None
