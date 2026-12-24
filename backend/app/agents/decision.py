from __future__ import annotations

from typing import Any

from app.graph.state import CaseState, EmailDraft, Recommendation
from app.llm.mock import fake_llm_call


def run_decision(state: CaseState) -> dict[str, Any]:
    analysis = state.get("analysis") or {}
    scores = analysis.get("scores") or []
    sources = state.get("sources") or {}
    ranking = [s["supplier_name"] for s in scores]
    chosen = ranking[0] if ranking else "Unknown"
    top = scores[0] if scores else {}

    rationale_bits = [
        f"Ranked by weighted score; top pick is {chosen}",
        f"landed cost €{top.get('landed_cost_per_t', '?')}/t",
        f"composite score {top.get('score', '?')}",
    ]
    risks = []
    for name, profile in (state.get("suppliers") or {}).items():
        for flag in profile.get("risk_flags") or []:
            risks.append(f"{name}: {flag.get('text')}")

    source_ids = list(sources.keys())[:8]
    if len(ranking) > 1:
        rationale_bits.append(f"runner-up {ranking[1]}")

    rec = Recommendation(
        ranking=ranking,
        chosen=chosen,
        rationale="; ".join(rationale_bits) + ".",
        risks=risks[:6],
        source_ids=source_ids,
    )
    usage = fake_llm_call("decide", prompt_chars=700, out_chars=350)
    return {
        "recommendation": rec.model_dump(),
        "steps_used": int(state.get("steps_used") or 0) + 1,
        "tokens_in": int(state.get("tokens_in") or 0) + usage["tokens_in"],
        "tokens_out": int(state.get("tokens_out") or 0) + usage["tokens_out"],
        "cost_eur": round(float(state.get("cost_eur") or 0) + usage["cost_eur"], 6),
        "next_route": "approve_recommendation",
    }


def draft_email(state: CaseState) -> dict[str, Any]:
    rec = state.get("recommendation") or {}
    chosen = rec.get("chosen") or "Supplier"
    req = state.get("request") or {}
    to = f"sales@{chosen.lower().replace(' ', '').replace('.', '')}.example"
    # keep a readable demo address
    to = "sales@supplier.example"
    for name, profile in (state.get("suppliers") or {}).items():
        if name == chosen:
            # derive from fixture-ish name
            slug = "".join(ch for ch in name.lower() if ch.isalnum())
            to = f"sales@{slug}.example"
            break

    subject = f"RFQ follow-up — {req.get('material', 'material')} {req.get('qty_t', '')}t"
    body = (
        f"Dear {chosen} team,\n\n"
        f"We reviewed your quote for {req.get('qty_t')} t of {req.get('material')} "
        f"to {req.get('delivery_place')} by {req.get('delivery_by')}.\n\n"
        f"We are preparing an internal recommendation that currently ranks you first. "
        f"Could you please confirm capacity for the full volume and the validity of your offer?\n\n"
        f"Kind regards,\nProcurement\n"
    )
    draft = EmailDraft(to=to, subject=subject, body=body)
    usage = fake_llm_call("draft_email", prompt_chars=400, out_chars=250)
    return {
        "email_draft": draft.model_dump(),
        "steps_used": int(state.get("steps_used") or 0) + 1,
        "tokens_in": int(state.get("tokens_in") or 0) + usage["tokens_in"],
        "tokens_out": int(state.get("tokens_out") or 0) + usage["tokens_out"],
        "cost_eur": round(float(state.get("cost_eur") or 0) + usage["cost_eur"], 6),
        "next_route": "approve_email",
    }
