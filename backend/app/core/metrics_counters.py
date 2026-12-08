"""In-process operational counters for RAG/agent quality signals."""

from __future__ import annotations

import threading
from collections import defaultdict
from typing import Any

_lock = threading.Lock()
_counters: dict[str, int] = defaultdict(int)

ONTOLOGY_COUNTER_NAMES = (
    "ontology_enrich_calls",
    "ontology_entity_link_hits",
    "ontology_scaffold_hits",
    "ontology_contrast_hits",
    "ontology_enrich_errors",
    "ontology_invalidation_runs",
)


def incr(name: str, amount: int = 1) -> None:
    with _lock:
        _counters[name] += amount


def snapshot() -> dict[str, int]:
    with _lock:
        return {name: _counters.get(name, 0) for name in ONTOLOGY_COUNTER_NAMES} | {
            name: value for name, value in _counters.items() if name not in ONTOLOGY_COUNTER_NAMES
        }


def reset_for_tests() -> None:
    with _lock:
        _counters.clear()
