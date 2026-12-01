"""Port of scripts/eval-fps.ts — MAPE of the FPS model.

Rows marked `"calibration": true` in data/fps-validation.json are the
measurements the reference numbers in games.json were taken from (the RTX 4060
reference card). The model reproduces them by construction, so they are shown
but never counted: the reported error covers held-out cards only.
"""
import json
from datetime import datetime, timezone

from django.core.management.base import BaseCommand

from core.datafiles import data_path, read_data
from core.domain.fps import predict_game_fps
from core.domain.workloads import benchmarked_games
from core.env import env_num
from core.format_fa import js_round


def evaluate(rows: list[dict], chips: list[dict], cpus: list[dict], games: list[dict], margin: float):
    """Return (scored rows, calibration rows, skipped rows); each scored/calibration
    row is the input row plus `pred` and `ape`."""
    scored: list[dict] = []
    calibration: list[dict] = []
    skipped: list[dict] = []
    for row in rows:
        gpu = next((c for c in chips if c["id"] == row["gpuChipId"]), None)
        cpu = next((c for c in cpus if c["id"] == row["cpuId"]), None)
        game = next((g for g in games if g["id"] == row["gameId"]), None)
        if gpu is None or cpu is None or game is None:
            skipped.append(row)
            continue
        pred = predict_game_fps(gpu, cpu, game, row["resolution"], margin)["fps"]
        out = {**row, "pred": pred, "ape": abs(pred - row["measuredFps"]) / row["measuredFps"]}
        (calibration if row.get("calibration") else scored).append(out)
    return scored, calibration, skipped


class Command(BaseCommand):
    help = "Evaluate FPS model MAPE against the held-out rows of data/fps-validation.json."

    def handle(self, *args, **options) -> None:
        chips = read_data("gpu-chips.json")
        cpus = read_data("cpus.json")
        games = benchmarked_games()
        rows = [r for r in read_data("fps-validation.json") if r["measuredFps"] > 0]

        margin = env_num("FPS_ERROR_MARGIN", 0.15)
        if margin != margin:  # NaN fallback like Number("") -> handled by default
            margin = 0.15
        scored, calibration, skipped = evaluate(rows, chips, cpus, games, margin)

        for row in skipped:
            self.stdout.write(f"skipping row with unknown ids: {row['gameId']}/{row['gpuChipId']}/{row['cpuId']}")
        self.stdout.write("game\tres\tgpu\tcpu\tpred\tmeasured\terror%")
        for row in calibration + scored:
            tag = "\t(calibration, not counted)" if row.get("calibration") else ""
            self.stdout.write(
                f"{row['gameId']}\t{row['resolution']}\t{row['gpuChipId']}\t{row['cpuId']}\t{row['pred']}\t{row['measuredFps']}\t{row['ape'] * 100:.1f}{tag}"
            )

        if not scored:
            self.stdout.write("no held-out validation rows — add real benchmarks of other cards to data/fps-validation.json")
            return

        mape = js_round((sum(r["ape"] for r in scored) / len(scored)) * 1000) / 10
        self.stdout.write(
            f"\nFPS MAPE: {mape}% on {len(scored)} held-out real benchmarks ({len(calibration)} calibration rows excluded)"
        )

        eval_path = data_path("eval-results.json")
        try:
            eval_results = json.loads(eval_path.read_text(encoding="utf-8"))
        except Exception:
            eval_results = {}
        eval_results["fps"] = {
            "mape": mape,
            "n": len(scored),
            "calibrationExcluded": len(calibration),
            "date": datetime.now(timezone.utc).strftime("%Y-%m-%d"),
        }
        eval_path.write_text(json.dumps(eval_results, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        self.stdout.write("written to data/eval-results.json")
