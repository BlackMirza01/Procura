from __future__ import annotations

from typing import Any

from app.graph.state import Analysis, CaseState, SupplierScore
from app.llm.mock import fake_llm_call


def _incoterm_freight_factor(incoterm: str, freight: float) -> float:
    """Rough landed-cost add-on when the quote isn't already DDP/CIF to us."""
    t = (incoterm or "").upper()
    if t.startswith("DDP") or t.startswith("CIF") or t.startswith("CFR"):
        return 0.0
    if t.startswith("FOB") or t.startswith("FCA"):
        return freight
    if t.startswith("EXW"):
        return freight * 1.8
    if t.startswith("DAP"):
        return freight * 0.3
    return freight


def _payment_score(terms: str) -> float:
    t = (terms or "").lower()
    if "60" in t or "net 60" in t:
        return 1.0
    if "45" in t:
        return 0.85
    if "30" in t:
        return 0.7
    if "lc" in t or "letter of credit" in t:
        return 0.4
    if "advance" in t or "100%" in t or "prepay" in t:
        return 0.2
    return 0.5


def _incoterm_score(incoterm: str) -> float:
    t = (incoterm or "").upper()
    if t.startswith("DDP"):
        return 1.0
    if t.startswith("CIF") or t.startswith("CFR"):
        return 0.85
    if t.startswith("DAP"):
        return 0.75
    if t.startswith("FOB") or t.startswith("FCA"):
        return 0.5
    if t.startswith("EXW"):
        return 0.3
    return 0.4


def run_analysis(state: CaseState) -> dict[str, Any]:
    req = state.get("request") or {}
    freight = float(req.get("freight_eur_per_t") or 40.0)
    duty_pct = float(req.get("duty_pct") or 0.0)
    quotes = state.get("quotes") or []
    suppliers = state.get("suppliers") or {}
    weights = {
        "price": 0.45,
        "lead_time": 0.2,
        "payment": 0.15,
        "incoterm": 0.1,
        "risk": 0.1,
    }

    scores: list[SupplierScore] = []
    missing_global: list[str] = []
    landeds: list[float] = []
    leads: list[int] = []

    parsed: list[dict[str, Any]] = []
    for q in quotes:
        name = q.get("supplier_name") or "Unknown"
        price = (q.get("price_per_t") or {}).get("value")
        currency = (q.get("currency") or {}).get("value") or "EUR"
        incoterm = (q.get("incoterm") or {}).get("value") or ""
        payment = (q.get("payment_terms") or {}).get("value") or ""
        lead = (q.get("lead_time_days") or {}).get("value")
        missing = []
        if price is None:
            missing.append(f"{name}: price")
        if not incoterm:
            missing.append(f"{name}: incoterm")
        if lead is None:
            missing.append(f"{name}: lead_time")
        if not payment:
            missing.append(f"{name}: payment_terms")

        # FX stub — demo quotes are EUR
        unit = float(price) if price is not None else 0.0
        if str(currency).upper() == "USD":
            unit *= 0.92

        add_freight = _incoterm_freight_factor(incoterm, freight)
        landed = unit * (1 + duty_pct / 100.0) + add_freight
        landeds.append(landed if price is not None else 0.0)
        leads.append(int(lead) if lead is not None else 90)
        parsed.append(
            {
                "name": name,
                "unit": unit,
                "landed": landed,
                "incoterm": incoterm,
                "payment": payment,
                "lead": int(lead) if lead is not None else None,
                "missing": missing,
            }
        )
        missing_global.extend(missing)

    min_landed = min((p["landed"] for p in parsed if p["unit"] > 0), default=1.0) or 1.0
    max_lead = max((p["lead"] or 90 for p in parsed), default=90) or 90

    for p in parsed:
        price_s = (min_landed / p["landed"]) if p["landed"] > 0 else 0.0
        lead_s = 1.0 - ((p["lead"] or 90) / max_lead) * 0.7 if p["lead"] else 0.3
        pay_s = _payment_score(p["payment"])
        inco_s = _incoterm_score(p["incoterm"])

        risk_s = 0.8
        profile = suppliers.get(p["name"]) or {}
        flags = profile.get("risk_flags") or []
        if flags:
            risk_s = max(0.2, 0.8 - 0.15 * len(flags))

        breakdown = {
            "price": round(price_s, 3),
            "lead_time": round(lead_s, 3),
            "payment": round(pay_s, 3),
            "incoterm": round(inco_s, 3),
            "risk": round(risk_s, 3),
        }
        total = sum(breakdown[k] * weights[k] for k in weights)
        scores.append(
            SupplierScore(
                supplier_name=p["name"],
                unit_price=round(p["unit"], 2),
                landed_cost_per_t=round(p["landed"], 2),
                score=round(total, 4),
                breakdown=breakdown,
                missing=p["missing"],
            )
        )

    scores.sort(key=lambda s: s.score, reverse=True)
    analysis = Analysis(scores=scores, weights=weights, missing_data=missing_global)

    # If something critical is missing and buyer hasn't answered, ask.
    unanswered = [
        m
        for m in missing_global
        if m not in (state.get("buyer_answers") or {})
    ]
    next_route = "ask_buyer" if unanswered and not state.get("buyer_answers") else "decide"

    # For the seed happy-path we usually have complete quotes — still allow F8 via tests.
    if state.get("force_ask"):
        next_route = "ask_buyer"

    usage = fake_llm_call("analysis", prompt_chars=800, out_chars=400)
    return {
        "analysis": analysis.model_dump(),
        "missing_question": (
            f"Missing quote fields: {', '.join(unanswered[:5])}. "
            "Can you fill them or confirm we should proceed without?"
            if next_route == "ask_buyer"
            else None
        ),
        "steps_used": int(state.get("steps_used") or 0) + 1,
        "tokens_in": int(state.get("tokens_in") or 0) + usage["tokens_in"],
        "tokens_out": int(state.get("tokens_out") or 0) + usage["tokens_out"],
        "cost_eur": round(float(state.get("cost_eur") or 0) + usage["cost_eur"], 6),
        "next_route": next_route,
    }
