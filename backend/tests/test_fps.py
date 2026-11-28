from core.domain.fps import predict_game_fps

WARZONE = {
    "gpuRefFps": {"1080p": 110, "1440p": 80},
    "cpuRefFps": {"1080p": 150, "1440p": 150},
    "vramNeedGb": {"1080p": 8, "1440p": 10},
}
CS2 = {
    "gpuRefFps": {"1080p": 250, "1440p": 180},
    "cpuRefFps": {"1080p": 280, "1440p": 280},
    "vramNeedGb": {"1080p": 4, "1440p": 6},
}


def test_reference_gpu_and_cpu_in_warzone_1080p():
    r = predict_game_fps({"perfIndex": 100, "vramGb": 8}, {"gamingIndex": 100}, WARZONE, "1080p", 0.15)
    assert r["fps"] == 110
    assert r["gpuFps"] == 110
    assert r["cpuFps"] == 150
    assert r["limiter"] == "gpu"


def test_strong_gpu_with_reference_cpu_in_cs2_1080p_cpu_limited():
    r = predict_game_fps({"perfIndex": 260, "vramGb": 8}, {"gamingIndex": 100}, CS2, "1080p", 0.15)
    assert r["gpuFps"] == 650
    assert r["cpuFps"] == 280
    assert r["fps"] == 280
    assert r["limiter"] == "cpu"


def test_vram_short_multiplies_gpu_ceiling_by_08():
    r = predict_game_fps({"perfIndex": 100, "vramGb": 8}, {"gamingIndex": 100}, WARZONE, "1440p", 0.15)
    assert r["vramShort"] is True
    assert r["gpuFps"] == 64  # 80 x 0.8
