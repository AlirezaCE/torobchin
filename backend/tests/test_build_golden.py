"""/api/build must stay byte-identical (the swap-a-part feature refactored the
generator/recommend code it shares with /api/build).

The catalog is the real one from data/*.json (`seed`) with deterministic sample
prices (`seed_sample_offers`, mulberry32 — same prices on every run). The
golden file holds the raw response bytes of each request with only two values
replaced: `explainToken` (signed with the current time; its facts are the
cards' `facts`, which are compared byte-for-byte) and `dataStatus.updatedAt`
(the time the test seeded its offers).

Regenerate ONLY after a deliberate change of the engine or of data/*.json:
    set UPDATE_BUILD_GOLDEN=1 && .venv\\Scripts\\python -m pytest tests/test_build_golden.py
"""
import io
import json
import os
import re
from pathlib import Path

import pytest
from django.core.cache import cache
from django.core.management import call_command
from django.test import Client

from core.domain.catalog import reset_catalog_cache

M = 1_000_000
GOLDEN = Path(__file__).parent / "fixtures" / "build_golden.json"
TOKEN_RE = re.compile(rb'"explainToken": "[^"]*"')
# dataStatus.updatedAt = the seeding time (sample offers are "seen" now)
UPDATED_RE = re.compile(rb'"updatedAt": "[^"]*"')

REQUESTS = [
    {"budgetToman": 200 * M, "games": ["warzone"], "resolution": "1080p", "ram32": False, "targetFps": None},
    {"budgetToman": 300 * M, "games": ["cyberpunk"], "resolution": "1440p", "ram32": False, "targetFps": 60},
    {"budgetToman": 240 * M, "games": ["warzone", "cs2"], "resolution": "1080p", "ram32": True, "targetFps": None},
    {"budgetToman": 150 * M, "games": ["cs2"], "resolution": "1080p", "ram32": False, "targetFps": None},
    {"budgetToman": 350 * M, "usage": "gaming", "games": ["tier-aaa", "valorant"], "resolution": "1080p",
     "ram32": False, "ramGb": 32, "targetFps": None},
    {"budgetToman": 400 * M, "usage": "work", "games": [], "apps": ["video-edit"], "resolution": "1080p",
     "ram32": False, "ramGb": 32, "targetFps": None},
    {"budgetToman": 300 * M, "games": ["warzone"], "apps": ["design"], "resolution": "1080p", "ram32": False,
     "targetFps": None},
    {"budgetToman": 200 * M, "usage": "daily", "games": [], "apps": [], "resolution": "1080p", "ram32": False,
     "ramGb": 16, "targetFps": None},
]


@pytest.fixture
def seeded_catalog(db, monkeypatch):
    """The full data/*.json catalog with deterministic sample prices."""
    for name in ("USD_TO_TOMAN", "FPS_ERROR_MARGIN", "OFFER_MAX_AGE_HOURS"):
        monkeypatch.delenv(name, raising=False)
    call_command("seed", stdout=io.StringIO())
    call_command("seed_sample_offers", stdout=io.StringIO())
    reset_catalog_cache()
    cache.clear()


def _raw_build(body: dict) -> bytes:
    res = Client().post("/api/build", data=body, content_type="application/json")
    assert res.status_code == 200, res.content[:200]
    return UPDATED_RE.sub(b'"updatedAt": "T"', TOKEN_RE.sub(b'"explainToken": "X"', res.content))


def test_build_responses_byte_identical(seeded_catalog, settings):
    settings.BUILD_RATE_LIMIT_PER_MINUTE = 1000
    current = [_raw_build(body).decode("utf-8") for body in REQUESTS]
    if os.environ.get("UPDATE_BUILD_GOLDEN") == "1":
        GOLDEN.write_text(json.dumps(current, ensure_ascii=False, indent=0), encoding="utf-8")
        pytest.skip("golden file rewritten")
    golden = json.loads(GOLDEN.read_text(encoding="utf-8"))
    assert len(golden) == len(REQUESTS)
    for i, (want, got) in enumerate(zip(golden, current)):
        assert got == want, f"/api/build response #{i} changed"
    # the sample is not trivial: cards of every kind are covered
    kinds = {c["id"] for raw in current for c in json.loads(raw)["cards"]}
    assert {"value", "best"} <= kinds
