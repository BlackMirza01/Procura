"""Fake web search — reads local suppliers.json so we never hit a paid API."""

from __future__ import annotations

import json
from functools import lru_cache
from typing import Any

from app.config import FIXTURES_DIR


@lru_cache
def _load_suppliers() -> list[dict[str, Any]]:
    path = FIXTURES_DIR / "suppliers.json"
    return json.loads(path.read_text(encoding="utf-8"))


def search_suppliers(query: str, limit: int = 5) -> list[dict[str, Any]]:
    """Return supplier hits whose name/material tags match the query words."""
    q = query.lower()
    hits: list[dict[str, Any]] = []
    for row in _load_suppliers():
        hay = " ".join(
            [
                row.get("name", ""),
                row.get("location", ""),
                " ".join(row.get("materials", [])),
                " ".join(row.get("tags", [])),
            ]
        ).lower()
        if any(tok in hay for tok in q.split() if len(tok) > 2):
            hits.append(row)
    if not hits:
        # fall back to everything tagged film/lldpe so the agent still has something
        hits = [r for r in _load_suppliers() if "lldpe" in " ".join(r.get("materials", [])).lower()]
    return hits[:limit]
