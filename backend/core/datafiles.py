"""Read data/*.json.

The registry files the request path reads many times per build (games, tiers,
apps, requirements, cpus, gpu-chips, ...) are parsed ONCE per file change: the
parsed object is cached per process and keyed by the file's (mtime, size), so
editing a JSON file is picked up on the next read without a restart.

The cached objects are SHARED — callers must treat them as read-only (copy
before changing anything). Files that a command rewrites after mutating the
parsed object (eval-results.json) are always read fresh.
"""
import json
import os
import threading
from pathlib import Path
from typing import Any

from django.conf import settings

# Read-only registry/reference files: safe to share between callers.
CACHED_FILES = frozenset({
    "apps.json",
    "games.json",
    "game-tiers.json",
    "requirements.json",
    "cpus.json",
    "gpu-chips.json",
    "gpu-perf-legacy.json",
    "brand-aliases.json",
})

_cache: dict[str, tuple[tuple[int, int], Any]] = {}
_lock = threading.Lock()


def data_path(name: str) -> Path:
    return Path(settings.BASE_DIR) / "data" / name


def _load(path: Path) -> Any:
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def read_data(name: str) -> Any:
    path = data_path(name)
    if name not in CACHED_FILES:
        return _load(path)
    st = os.stat(path)
    stamp = (st.st_mtime_ns, st.st_size)
    hit = _cache.get(name)
    if hit is not None and hit[0] == stamp:
        return hit[1]
    with _lock:
        hit = _cache.get(name)
        if hit is not None and hit[0] == stamp:
            return hit[1]
        data = _load(path)
        _cache[name] = (stamp, data)
        return data


def data_stamp(*names: str) -> tuple:
    """(mtime, size) of each file — lets a caller cache something DERIVED from
    the data files (e.g. the LLM intent prompt) and rebuild it on change."""
    out = []
    for name in names:
        st = os.stat(data_path(name))
        out.append((name, st.st_mtime_ns, st.st_size))
    return tuple(out)
