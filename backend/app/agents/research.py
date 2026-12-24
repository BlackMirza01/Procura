from __future__ import annotations

from typing import Any

from app.graph.state import CaseState, Fact, Source, SupplierProfile
from app.llm.mock import fake_llm_call
from app.tools.search import search_suppliers


def run_research(state: CaseState) -> dict[str, Any]:
    req = state.get("request") or {}
    material = req.get("material", "LLDPE")
    plan = state.get("plan") or {}
    names = plan.get("suppliers_to_research") or []
    query = f"{material} {' '.join(names)}" if names else material
    hits = search_suppliers(query, limit=5)

    sources = dict(state.get("sources") or {})
    suppliers: dict[str, Any] = dict(state.get("suppliers") or {})

    for hit in hits:
        sid = f"src-web-{hit['id']}"
        sources[sid] = Source(
            id=sid,
            kind="url",
            url=hit["url"],
            label=hit["name"],
        ).model_dump()
        profile = SupplierProfile(
            name=hit["name"],
            location=hit.get("location", ""),
            capacity_t_year=hit.get("capacity_t_year"),
            certifications=hit.get("certifications", []),
            recent_news=[
                Fact(text=n, source_ids=[sid]) for n in hit.get("recent_news", [])
            ],
            risk_flags=[
                Fact(text=r, source_ids=[sid]) for r in hit.get("risk_flags", [])
            ],
            source_ids=[sid],
        )
        suppliers[hit["name"]] = profile.model_dump()

    usage = fake_llm_call("research", prompt_chars=600 + len(query) * 4, out_chars=500)
    return {
        "suppliers": suppliers,
        "sources": sources,
        "steps_used": int(state.get("steps_used") or 0) + 1,
        "tokens_in": int(state.get("tokens_in") or 0) + usage["tokens_in"],
        "tokens_out": int(state.get("tokens_out") or 0) + usage["tokens_out"],
        "cost_eur": round(float(state.get("cost_eur") or 0) + usage["cost_eur"], 6),
        "next_route": "documents",
    }
