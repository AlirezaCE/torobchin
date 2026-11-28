"""Port of scripts/eval-matching.ts — accuracy over labeled-titles.json."""
import json
from datetime import datetime, timezone

from django.core.management.base import BaseCommand

from core.datafiles import data_path, read_data
from core.format_fa import js_round
from core.matching.detect import detect_category
from core.matching.extract import extract_cpu, extract_gpu, resolve_gpu_chip
from core.normalize import normalize_text


class Command(BaseCommand):
    help = "Evaluate category/chip/cpu detection accuracy (--llm for LLM fallback)."

    def add_arguments(self, parser) -> None:
        parser.add_argument("--llm", action="store_true")

    def handle(self, *args, **options) -> None:
        use_llm = options["llm"]
        chips = read_data("gpu-chips.json")
        cpus = read_data("cpus.json")
        labeled = read_data("labeled-titles.json")

        correct = 0
        per_category: dict[str, dict] = {}
        failures: list[str] = []

        for row in labeled:
            t = normalize_text(row["title"])
            expected = row["expected"]
            cat = detect_category(row["title"])
            ok = cat == expected["category"]
            if ok and expected.get("chipId"):
                parsed = extract_gpu(t)
                chip = resolve_gpu_chip(parsed, chips) if parsed else None
                ok = chip is not None and chip["id"] == expected["chipId"]
            if ok and expected.get("cpuId"):
                parsed = extract_cpu(t, cpus)
                ok = parsed is not None and parsed["cpuId"] == expected["cpuId"]
            if not ok and use_llm:
                from core.llm.extract import llm_extract

                res = llm_extract(row["title"])
                if res and res["category"] == expected["category"]:
                    ok = True
                    if expected.get("chipId"):
                        ok = res["chipId"] == expected["chipId"]
                    if ok and expected.get("cpuId"):
                        ok = res["cpuId"] == expected["cpuId"]
            stat = per_category.setdefault(expected["category"], {"total": 0, "correct": 0})
            stat["total"] += 1
            if ok:
                correct += 1
                stat["correct"] += 1
            else:
                failures.append(
                    f"{row['title']} → got {cat}, expected {expected['category']} {expected.get('chipId') or expected.get('cpuId') or ''}"
                )
            per_category[expected["category"]] = stat

        n = len(labeled)
        accuracy = js_round((correct / n) * 1000) / 10 if n else 0
        method = "rules+llm" if use_llm else "rules"
        self.stdout.write(f"matching accuracy: {accuracy}% on {n} labeled titles (method: {method})")
        for cat, s in per_category.items():
            self.stdout.write(f"  {cat}: {s['correct']}/{s['total']}")
        if failures:
            self.stdout.write("failures:")
            for f in failures:
                self.stdout.write(f"  - {f}")

        # merge into data/eval-results.json
        eval_path = data_path("eval-results.json")
        try:
            eval_results = json.loads(eval_path.read_text(encoding="utf-8"))
        except Exception:
            eval_results = {}
        eval_results["matching"] = {
            "accuracy": accuracy,
            "n": n,
            "date": datetime.now(timezone.utc).strftime("%Y-%m-%d"),
            "method": method,
        }
        eval_path.write_text(json.dumps(eval_results, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        self.stdout.write("written to data/eval-results.json")
