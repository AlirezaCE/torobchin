from core.datafiles import read_data
from core.matching.detect import detect_category


def test_matches_every_expected_category():
    labeled = read_data("labeled-titles.json")
    assert len(labeled) > 0
    for row in labeled:
        assert detect_category(row["title"]) == row["expected"]["category"], row["title"]
