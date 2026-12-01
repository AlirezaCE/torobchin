from core.datafiles import read_data
from core.matching.detect import detect_category


def test_matches_every_expected_category():
    labeled = read_data("labeled-titles.json")
    assert len(labeled) > 0
    for row in labeled:
        assert detect_category(row["title"]) == row["expected"]["category"], row["title"]


def test_resolves_the_labeled_gpu_and_cpu_models():
    # null = a model that is not in the catalog (RX 6600 XT next to RX 6600,
    # RX 6600M, RX 9060 non-XT, legacy chips): it must not resolve to any id.
    from core.matching.extract import extract_cpu, extract_gpu, resolve_gpu_chip
    from core.normalize import normalize_text

    chips, cpus = read_data("gpu-chips.json"), read_data("cpus.json")
    for row in read_data("labeled-titles.json"):
        expected, t = row["expected"], normalize_text(row["title"])
        if "chipId" in expected:
            parsed = extract_gpu(t)
            chip = resolve_gpu_chip(parsed, chips) if parsed else None
            assert (chip["id"] if chip else None) == expected["chipId"], row["title"]
        if "cpuId" in expected:
            parsed = extract_cpu(t, cpus)
            assert (parsed["cpuId"] if parsed else None) == expected["cpuId"], row["title"]
