"""No paid APIs — we just bump fake token/cost counters so the UI has numbers."""

from __future__ import annotations

from typing import Any

from app.config import get_settings


def fake_llm_call(node: str, prompt_chars: int = 400, out_chars: int = 200) -> dict[str, Any]:
    settings = get_settings()
    # rough: ~4 chars per token
    tokens_in = max(16, prompt_chars // 4)
    tokens_out = max(8, out_chars // 4)
    cost = ((tokens_in + tokens_out) / 1000.0) * settings.fake_token_price_per_1k
    return {
        "node": node,
        "tokens_in": tokens_in,
        "tokens_out": tokens_out,
        "cost_eur": round(cost, 6),
        "model": "mock-heuristic-v1",
        "prompt_version": "fixture-1",
    }
