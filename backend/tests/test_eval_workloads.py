"""eval_workloads command (plan §11 phase 3): anchor sanity + MAPE report."""
from io import StringIO

from django.core.management import call_command

from core.datafiles import data_path


def test_eval_workloads_anchor_and_mape():
    import json

    results_path = data_path("eval-results.json")
    original = results_path.read_text(encoding="utf-8")
    try:
        out = StringIO()
        call_command("eval_workloads", stdout=out)
        text = out.getvalue()
        assert "anchor ok" in text  # reference system = 100 on all 7 profiles
        validation = json.loads(data_path("workload-validation.json").read_text(encoding="utf-8"))
        measured = [r for r in validation if r["measuredScore"] != 100.0]
        assert len(measured) >= 40  # real benchmark rows (Blender Open Data + Puget Bench), not just the anchors
        assert "only reference rows" not in text
        # eval-results.json got the workload section: one line per resolvable row
        results = json.loads(results_path.read_text(encoding="utf-8"))
        assert results["workloads"]["n"] == len(validation)
        # loose accuracy guard: the model must stay close to the measured scores
        assert 0 < results["workloads"]["mape"] < 15
    finally:
        results_path.write_text(original, encoding="utf-8")  # don't dirty the repo data


def test_eval_workloads_reports_bad_rows(db, tmp_path, monkeypatch):
    # a row with a wrong prediction must show up in the MAPE
    import json

    validation = data_path("workload-validation.json")
    original = validation.read_text(encoding="utf-8")
    rows = json.loads(original)
    rows.append({"appId": "render-gpu", "gpuChipId": "rtx-5080", "cpuId": "i5-12400f", "measuredScore": 500.0})
    validation.write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8")
    try:
        out = StringIO()
        call_command("eval_workloads", stdout=out)
        text = out.getvalue()
        assert "rtx-5080" in text
        assert "workload MAPE:" in text and "0.0%" not in text.split("MAPE:")[1][:8]
    finally:
        validation.write_text(original, encoding="utf-8")
