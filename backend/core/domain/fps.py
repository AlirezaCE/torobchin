"""Port of src/lib/domain/fps.ts."""
import math

from core.env import env_num
from core.format_fa import js_round


def fps_error_margin() -> float:
    v = env_num("FPS_ERROR_MARGIN", 0.15)
    # Number.isFinite(v) && v >= 0 ? v : 0.15
    return v if (math.isfinite(v) and v >= 0) else 0.15


def predict_game_fps(gpu: dict, cpu: dict, game: dict, res: str, margin: float) -> dict:
    gpu_fps = (game["gpuRefFps"][res] * gpu["perfIndex"]) / 100
    vram_short = gpu["vramGb"] < game["vramNeedGb"][res]
    if vram_short:
        gpu_fps *= 0.8
    cpu_fps = (game["cpuRefFps"][res] * cpu["gamingIndex"]) / 100
    fps = min(gpu_fps, cpu_fps)
    diff = abs(gpu_fps - cpu_fps) / max(gpu_fps, cpu_fps)
    limiter = "balanced" if diff <= 0.1 else ("gpu" if gpu_fps < cpu_fps else "cpu")
    return {
        "fps": js_round(fps),
        "low": js_round(fps * (1 - margin)),
        "high": js_round(fps * (1 + margin)),
        "gpuFps": js_round(gpu_fps),
        "cpuFps": js_round(cpu_fps),
        "limiter": limiter,
        "vramShort": vram_short,
    }


def mean_fps(fps_list: list) -> float:
    if not fps_list:
        return 0
    return sum(fps_list) / len(fps_list)


def overall_limiter(limiters: list) -> str:
    """Most frequent limiter; tie -> 'balanced'. Insertion order gpu/cpu/balanced
    matters for the stable sort, mirroring the TS object key order."""
    counts = {"gpu": 0, "cpu": 0, "balanced": 0}
    for l in limiters:
        counts[l] += 1
    entries = list(counts.items())
    entries.sort(key=lambda kv: -kv[1])  # stable
    if entries[0][1] == entries[1][1]:
        return "balanced"
    return entries[0][0]
