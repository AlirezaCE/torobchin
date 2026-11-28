"""Phase-2 scoring (plan §8.3): reference system = 100 for every profile,
weights sum to 1, limiter, vendor factor, quicksync label, GPU index choice and
floor, game anchor. Expectations are derived from each profile's own fields, so the
formula is tested independently of the current data values."""
import pytest

from core.domain.workload_score import app_score, game_score, gpu_index, level_of
from core.domain.workloads import app_levels, app_profiles, resolve_app

REF_GPU = {"vendor": "nvidia", "perfIndex": 100.0, "computeIndex": 100.0}
REF_CPU = {"singleIndex": 100.0, "multiIndex": 100.0, "quickSync": False}


def _app(app_id):
    return resolve_app(app_id)


def _expected(app, single=100.0, multi=100.0, gpu=100.0, bonus=1.0):
    w = app["weights"]
    t = w["cpuSingle"] * 100 / single + w["cpuMulti"] * 100 / multi + w["gpuCompute"] * 100 / gpu
    return 100 * bonus / t


def _vendor_factor(app):
    pref = app.get("gpuVendor") or {}
    return float(pref.get("factor", 1.0)) if pref.get("mode") == "prefer" else 1.0


@pytest.mark.parametrize("app", app_profiles(), ids=[a["id"] for a in app_profiles()])
def test_reference_system_scores_exactly_100(app):
    out = app_score(app, REF_GPU, REF_CPU)
    assert out["score"] == pytest.approx(100.0)
    assert out["limiter"] in ("cpu", "gpu")


def test_all_profile_weights_sum_to_one():
    for app in app_profiles():
        w = app["weights"]
        assert w["cpuSingle"] + w["cpuMulti"] + w["gpuCompute"] == pytest.approx(1.0), app["id"]
        assert all(v >= 0 for v in w.values()), app["id"]


def test_limiter_cpu_for_cpu_render_on_reference():
    assert app_score(_app("render-cpu"), REF_GPU, REF_CPU)["limiter"] == "cpu"


def test_limiter_gpu_for_gpu_render_on_reference():
    assert app_score(_app("render-gpu"), REF_GPU, REF_CPU)["limiter"] == "gpu"


def test_strong_multi_cpu_raises_cpu_render_score():
    app = _app("render-cpu")
    cpu = {**REF_CPU, "multiIndex": 250.0}
    out = app_score(app, REF_GPU, cpu)
    assert out["score"] == pytest.approx(_expected(app, multi=250.0))
    assert out["score"] > 100.0


def test_amd_penalized_for_gpu_render_prefer_nvidia():
    app = _app("render-gpu")
    nvidia = app_score(app, REF_GPU, REF_CPU)["score"]
    amd_chip = {"vendor": "amd", "computeIndex": 100.0}
    amd = app_score(app, amd_chip, REF_CPU)["score"]
    assert amd < nvidia
    assert amd == pytest.approx(_expected(app, gpu=100.0 * _vendor_factor(app)))


def test_quicksync_is_an_informational_label():
    """Puget's public results show no measurable QuickSync gain in current
    Premiere Pro / Resolve, so the bonus must stay neutral: the check is reported,
    the score is not changed."""
    app = _app("video-edit")
    feature = app.get("cpuFeature") or {}
    assert feature.get("kind") == "quicksync"
    assert float(feature.get("bonus", 1.0)) == pytest.approx(1.0)
    plain = app_score(app, REF_GPU, REF_CPU)
    with_qs = app_score(app, REF_GPU, {**REF_CPU, "quickSync": True})
    assert with_qs["score"] == pytest.approx(plain["score"])
    assert {"kind": "quicksync", "ok": False} in plain["checks"]
    assert {"kind": "quicksync", "ok": True} in with_qs["checks"]


def test_configured_bonus_would_apply():
    app = {**_app("video-edit"), "cpuFeature": {"kind": "quicksync", "bonus": 1.2}}
    plain = app_score(app, REF_GPU, REF_CPU)
    with_qs = app_score(app, REF_GPU, {**REF_CPU, "quickSync": True})
    assert with_qs["score"] == pytest.approx(plain["score"] * 1.2)


def _no_floor(app):
    return {k: v for k, v in app.items() if k != "gpuIndexFloor"}


def test_gpu_index_defaults_to_compute_index():
    app = _no_floor(_app("design"))
    chip = {"vendor": "nvidia", "perfIndex": 215.0, "computeIndex": 31.0}
    assert gpu_index(app, chip) == pytest.approx(31.0)
    assert app_score(app, chip, REF_CPU)["score"] == pytest.approx(_expected(app, gpu=31.0))


def test_gpu_index_perf_uses_the_raster_index():
    app = {**_no_floor(_app("design")), "gpuIndex": "perf"}
    chip = {"vendor": "amd", "perfIndex": 215.0, "computeIndex": 31.0}
    assert gpu_index(app, chip) == pytest.approx(215.0)
    assert app_score(app, chip, REF_CPU)["score"] == pytest.approx(_expected(app, gpu=215.0))


def test_gpu_index_floor_only_lifts_weak_cards():
    app = {**_app("design"), "gpuIndexFloor": 40}
    weak, mid = {"vendor": "nvidia", "computeIndex": 7.0}, {"vendor": "nvidia", "computeIndex": 88.0}
    assert gpu_index(app, weak) == pytest.approx(40.0)
    assert gpu_index(app, mid) == pytest.approx(88.0)
    floored = app_score(app, weak, REF_CPU)["score"]
    raw = app_score(_no_floor(app), weak, REF_CPU)["score"]
    assert floored == pytest.approx(_expected(app, gpu=40.0))
    assert raw == pytest.approx(_expected(app, gpu=7.0))
    assert raw < floored  # without the floor the weak card loses most of its score


def test_missing_gpu_index_falls_back_to_reference():
    assert gpu_index(_app("realtime-arch"), {"vendor": "nvidia", "computeIndex": 100.0}) == pytest.approx(100.0)
    assert app_score(_app("realtime-arch"), {"vendor": "nvidia"}, REF_CPU)["score"] == pytest.approx(100.0)


def test_profile_data_contract_for_gpu_index():
    """Viewport-type work is raster bound -> raster index; rendering follows the
    Cycles index with no floor (the scaling there is measured down to 6.5)."""
    by_id = {a["id"]: a for a in app_profiles()}
    for app_id in ("realtime-arch", "cad"):
        assert by_id[app_id].get("gpuIndex") == "perf", app_id
        assert "gpuIndexFloor" not in by_id[app_id], app_id
    for app_id in ("render-gpu", "render-cpu"):
        assert "gpuIndex" not in by_id[app_id], app_id
    assert "gpuIndexFloor" not in by_id["render-gpu"]
    # the Puget-fitted profiles were validated down to an index of ~40 only
    for app_id in ("design", "video-edit", "motion"):
        assert by_id[app_id].get("gpuIndexFloor") == 40, app_id


def test_game_score_anchored_to_reference():
    game = {"gpuRefFps": {"1080p": 110, "1440p": 80}, "cpuRefFps": {"1080p": 150, "1440p": 150},
            "vramNeedGb": {"1080p": 8, "1440p": 10}}
    # reference fps at 1080p = min(110, 150) = 110 (8GB vram is enough)
    assert game_score(game, 110, "1080p") == pytest.approx(100.0)
    assert game_score(game, 220, "1080p") == pytest.approx(200.0)
    # 1440p needs 10GB > reference 8GB -> ×0.8: ref = min(80·0.8, 150) = 64
    assert game_score(game, 64, "1440p") == pytest.approx(100.0)


def test_level_bands():
    assert level_of(79)["id"] == "basic"
    assert level_of(80)["id"] == "suitable"
    assert level_of(159)["id"] == "suitable"
    assert level_of(160)["id"] == "pro"


def test_level_bands_per_profile():
    """With the global 80/160 bands «حرفه‌ای» was unreachable for the
    single-thread-bound design work (1% of real Photoshop systems) and trivial
    for video (38-44%). The three Puget-fitted profiles carry bands calibrated
    on the public results; every other profile keeps the global bands."""
    assert level_of(135)["nameFa"] == "مناسب"                       # global bands
    assert level_of(135, _app("design"))["nameFa"] == "مناسب"       # design: pro starts at 140
    assert level_of(145, _app("design"))["nameFa"] == "حرفه‌ای"
    assert level_of(84, _app("design"))["nameFa"] == "پایه"
    assert level_of(145)["nameFa"] == "مناسب"
    assert level_of(170)["nameFa"] == "حرفه‌ای"
    assert level_of(170, _app("video-edit"))["nameFa"] == "مناسب"
    assert level_of(92, _app("motion"))["nameFa"] == "مناسب"
    assert level_of(85, _app("motion"))["nameFa"] == "پایه"       # motion: basic below 90 …
    assert level_of(85)["nameFa"] == "مناسب"                      # … but global bands call it suitable
    assert level_of(150, _app("render-gpu"))["nameFa"] == "مناسب"  # no own bands -> global
    for app in app_profiles():
        levels = app_levels(app)
        assert [lv["id"] for lv in levels] == ["basic", "suitable", "pro"]
        assert levels[-1]["max"] is None and levels[0]["max"] < levels[1]["max"]
        assert levels == (app["levels"] if app.get("levels") else app_levels())
