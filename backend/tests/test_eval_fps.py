"""eval_fps: the error is measured on held-out cards only."""
import json
from io import StringIO

from django.core.management import call_command

from core.datafiles import data_path, read_data
from core.domain.workloads import benchmarked_games
from core.management.commands.eval_fps import evaluate


def _inputs():
    return read_data("gpu-chips.json"), read_data("cpus.json"), benchmarked_games()


def test_calibration_rows_are_not_counted():
    chips, cpus, games = _inputs()
    rows = read_data("fps-validation.json")
    scored, calibration, skipped = evaluate(rows, chips, cpus, games, 0.15)
    assert not skipped  # every row resolves against the catalog
    assert calibration and all(r["gpuChipId"] == "rtx-4060" for r in calibration)
    assert all(not r.get("calibration") for r in scored)
    # held-out rows are other cards, so the error is a real measurement
    assert len(scored) >= 20
    assert {r["gpuChipId"] for r in scored}.isdisjoint({"rtx-4060"})


def test_a_wrong_held_out_row_moves_the_error():
    chips, cpus, games = _inputs()
    row = {"gameId": "cyberpunk", "resolution": "1080p", "gpuChipId": "rtx-3060-12g", "cpuId": "r7-9800x3d", "measuredFps": 500.0}
    scored, _, _ = evaluate([row], chips, cpus, games, 0.15)
    assert scored[0]["ape"] > 0.8


def test_command_writes_held_out_error():
    results_path = data_path("eval-results.json")
    original = results_path.read_text(encoding="utf-8")
    try:
        out = StringIO()
        call_command("eval_fps", stdout=out)
        text = out.getvalue()
        assert "calibration, not counted" in text
        fps = json.loads(results_path.read_text(encoding="utf-8"))["fps"]
        assert fps["calibrationExcluded"] == 3
        assert fps["n"] >= 20
        assert 0 < fps["mape"] < 20
    finally:
        results_path.write_text(original, encoding="utf-8")
