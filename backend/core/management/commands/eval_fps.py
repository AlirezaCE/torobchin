"""Port of scripts/eval-fps.ts — MAPE of the FPS model."""
import json
from datetime import datetime, timezone

from django.core.management.base import BaseCommand

from core.datafiles import data_path, read_data
from core.domain.fps import predict_game_fps
from core.domain.workloads import benchmarked_games
from core.env import env_num
from core.format_fa import js_round


class Command(BaseCommand):
    help = "Evaluate FPS model MAPE against data/fps-validation.json."

    def handle(self, *args, **options) -> None:
        chips = read_data("gpu-chips.json")
        cpus = read_data("cpus.json")
        games = benchmarked_games()
        rows = [r for r in read_data("fps-validation.json") if r["measuredFps"] > 0]

        if not rows:
            self.stdout.write("no validation rows with measuredFps > 0 — add real benchmarks to data/fps-validation.json")
            return

        margin = env_num("FPS_ERROR_MARGIN", 0.15)
        if margin != margin:  # NaN fallback like Number("") -> handled by default
            margin = 0.15
        ape_sum = 0.0
        self.stdout.write("game\tres\tgpu\tcpu\tpred\tmeasured\terror%")
        for row in rows:
            gpu = next((c for c in chips if c["id"] == row["gpuChipId"]), None)
            cpu = next((c for c in cpus if c["id"] == row["cpuId"]), None)
            game = next((g for g in games if g["id"] == row["gameId"]), None)
            if gpu is None or cpu is None or game is None:
                self.stdout.write(f"skipping row with unknown ids: {row['gameId']}/{row['gpuChipId']}/{row['cpuId']}")
                continue
            pred = predict_game_fps(gpu, cpu, game, row["resolution"], margin)
            ape = abs(pred["fps"] - row["measuredFps"]) / row["measuredFps"]
            ape_sum += ape
            self.stdout.write(
                f"{row['gameId']}\t{row['resolution']}\t{row['gpuChipId']}\t{row['cpuId']}\t{pred['fps']}\t{row['measuredFps']}\t{ape * 100:.1f}"
            )

        mape = js_round((ape_sum / len(rows)) * 1000) / 10
        self.stdout.write(f"\nFPS MAPE: {mape}% on {len(rows)} real benchmarks")

        eval_path = data_path("eval-results.json")
        try:
            eval_results = json.loads(eval_path.read_text(encoding="utf-8"))
        except Exception:
            eval_results = {}
        eval_results["fps"] = {
            "mape": mape,
            "n": len(rows),
            "date": datetime.now(timezone.utc).strftime("%Y-%m-%d"),
        }
        eval_path.write_text(json.dumps(eval_results, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        self.stdout.write("written to data/eval-results.json")
