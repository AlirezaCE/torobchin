"""Phase-3 eval: MAPE of the workload (app) score model against
data/workload-validation.json.

Rows: {"appId", "gpuChipId", "cpuId", "measuredScore"} where measuredScore is
a real benchmark result (PugetBench / Blender Open Data) normalized so the
reference system (i5-12400F + RTX 4060) = 100. The seven reference rows are
100 by construction, so they are checked by the anchor test below and NOT
counted in the error; the MAPE covers the other systems only. The command
also verifies the reference anchor from the live data files — every profile
must score exactly 100 on the reference system.
"""
import json
from datetime import datetime, timezone

from django.core.management.base import BaseCommand

from core.datafiles import data_path, read_data
from core.domain.workload_score import app_score
from core.domain.workloads import app_profiles
from core.format_fa import js_round


class Command(BaseCommand):
    help = "Evaluate workload app-score MAPE against data/workload-validation.json."

    def handle(self, *args, **options) -> None:
        chips = {c["id"]: c for c in read_data("gpu-chips.json")}
        cpus = {c["id"]: c for c in read_data("cpus.json")}
        profiles = {a["id"]: a for a in app_profiles()}

        # 1. anchor sanity: reference system scores exactly 100 on every profile
        ref_gpu, ref_cpu = chips.get("rtx-4060"), cpus.get("i5-12400f")
        anchor_bad = []
        if ref_gpu is None or ref_cpu is None:
            anchor_bad.append("reference rows missing from gpu-chips.json / cpus.json")
        else:
            for app_id, app in profiles.items():
                got = app_score(app, ref_gpu, ref_cpu)["score"]
                if abs(got - 100.0) > 1e-6:
                    anchor_bad.append(f"{app_id}: reference scores {got}")
        if anchor_bad:
            for line in anchor_bad:
                self.stdout.write(f"ANCHOR FAIL {line}")
        else:
            self.stdout.write("anchor ok: reference system (RTX 4060 + i5-12400F) = 100.0 on all profiles")

        # 2. MAPE over the validation rows
        rows = read_data("workload-validation.json")
        self.stdout.write("app\tgpu\tcpu\tpred\tmeasured\terror%")
        ape_sum = 0.0
        n = 0
        reference = 0
        for row in rows:
            app = profiles.get(row["appId"])
            gpu = chips.get(row["gpuChipId"])
            cpu = cpus.get(row["cpuId"])
            if app is None or gpu is None or cpu is None:
                self.stdout.write(f"skipping row with unknown ids: {row['appId']}/{row['gpuChipId']}/{row['cpuId']}")
                continue
            pred = app_score(app, gpu, cpu)["score"]
            ape = abs(pred - row["measuredScore"]) / row["measuredScore"]
            is_reference = row["gpuChipId"] == "rtx-4060" and row["cpuId"] == "i5-12400f"
            if is_reference:
                reference += 1
            else:
                ape_sum += ape
                n += 1
            self.stdout.write(
                f"{row['appId']}\t{row['gpuChipId']}\t{row['cpuId']}\t{round(pred, 1)}\t{row['measuredScore']}\t{ape * 100:.1f}"
                + ("\t(reference, not counted)" if is_reference else "")
            )
        mape = js_round((ape_sum / n) * 1000) / 10 if n else None
        if mape is None:
            self.stdout.write("only reference rows so far — add real benchmarks to data/workload-validation.json")
            return
        self.stdout.write(f"\nworkload MAPE: {mape}% on {n} rows ({reference} reference rows excluded)")

        eval_path = data_path("eval-results.json")
        try:
            eval_results = json.loads(eval_path.read_text(encoding="utf-8"))
        except Exception:
            eval_results = {}
        eval_results["workloads"] = {
            "mape": mape,
            "n": n,
            "referenceExcluded": reference,
            "date": datetime.now(timezone.utc).strftime("%Y-%m-%d"),
        }
        eval_path.write_text(json.dumps(eval_results, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        self.stdout.write("written to data/eval-results.json")
