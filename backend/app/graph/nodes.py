from __future__ import annotations

from typing import Any

from langgraph.types import interrupt

from app.agents.analysis import run_analysis
from app.agents.decision import draft_email, run_decision
from app.agents.document import run_documents
from app.agents.research import run_research
from app.config import get_settings
from app.graph.state import CaseState, Plan
from app.llm.mock import fake_llm_call
from app.tools.email import write_outbox
from app.tools.search import search_suppliers


def _bump(state: CaseState, node: str, extra: dict[str, Any] | None = None) -> dict[str, Any]:
    usage = fake_llm_call(node)
    out = {
        "steps_used": int(state.get("steps_used") or 0) + 1,
        "tokens_in": int(state.get("tokens_in") or 0) + usage["tokens_in"],
        "tokens_out": int(state.get("tokens_out") or 0) + usage["tokens_out"],
        "cost_eur": round(float(state.get("cost_eur") or 0) + usage["cost_eur"], 6),
    }
    if extra:
        out.update(extra)
    return out


def supervisor_node(state: CaseState) -> dict[str, Any]:
    """Pick the next specialist. Never calls tools itself."""
    settings = get_settings()
    status = state.get("status") or "running"
    if status in ("done", "failed", "budget_stop"):
        return {"next_route": "done", "status": status}

    steps = int(state.get("steps_used") or 0)
    cost = float(state.get("cost_eur") or 0)
    if steps >= settings.max_steps or cost >= settings.max_cost_eur:
        return {"next_route": "budget_stop", "status": "budget_stop"}

    if not state.get("plan"):
        return {"next_route": "plan"}
    if not state.get("plan_approved"):
        return {"next_route": "approve_plan"}
    if not state.get("suppliers"):
        return {"next_route": "research"}
    if not state.get("quotes"):
        return {"next_route": "documents"}
    if not state.get("analysis"):
        return {"next_route": "analysis"}

    # ask once when analysis left a question hanging
    if (
        state.get("missing_question")
        and not state.get("buyer_answers")
        and not state.get("recommendation")
    ):
        return {"next_route": "ask_buyer"}

    if not state.get("recommendation"):
        return {"next_route": "decide"}
    if not state.get("recommendation_approved"):
        return {"next_route": "approve_recommendation"}
    if not state.get("email_draft"):
        return {"next_route": "draft_email"}
    if not state.get("email_approved"):
        return {"next_route": "approve_email"}
    if not (state.get("email_draft") or {}).get("sent"):
        return {"next_route": "send_email"}
    return {"next_route": "done", "status": "done"}


def plan_node(state: CaseState) -> dict[str, Any]:
    req = state.get("request") or {}
    material = req.get("material", "LLDPE")
    hits = search_suppliers(material, limit=3)
    names = [h["name"] for h in hits]
    # Prefer names that match uploaded quote suppliers when we already know filenames
    plan = Plan(
        suppliers_to_research=names
        or ["PolyChem GmbH", "GulfResin LLC", "NordicFilm AS"],
        questions=[
            f"Confirm freight assumption €{req.get('freight_eur_per_t', 40)}/t for non-CIF quotes",
            "Any preferred payment terms?",
        ],
        notes="Research top matching suppliers, extract uploaded quotes, then score landed cost.",
    )
    return _bump(
        state,
        "plan",
        {
            "plan": plan.model_dump(),
            "next_route": "approve_plan",
            "status": "waiting_human",
        },
    )


def approve_plan_node(state: CaseState) -> dict[str, Any]:
    payload = {"kind": "plan", "plan": state.get("plan")}
    decision = interrupt(payload)
    # decision: {action, value}
    action = (decision or {}).get("action", "approve") if isinstance(decision, dict) else "approve"
    plan = dict(state.get("plan") or {})
    notes = list(state.get("human_notes") or [])
    if action == "reject":
        notes.append("Plan rejected by buyer")
        return {
            "plan": None,
            "plan_approved": False,
            "human_notes": notes,
            "status": "failed",
            "next_route": "done",
        }
    if action == "edit" and isinstance(decision, dict) and decision.get("value"):
        value = decision["value"]
        if isinstance(value, dict):
            plan.update(value)
        notes.append("Plan edited by buyer")
    return {
        "plan": plan,
        "plan_approved": True,
        "human_notes": notes,
        "status": "running",
        "next_route": "research",
        "steps_used": int(state.get("steps_used") or 0) + 1,
    }


def research_node(state: CaseState) -> dict[str, Any]:
    return run_research(state)


def documents_node(state: CaseState) -> dict[str, Any]:
    return run_documents(state)


def analysis_node(state: CaseState) -> dict[str, Any]:
    return run_analysis(state)


def ask_buyer_node(state: CaseState) -> dict[str, Any]:
    question = state.get("missing_question") or "Need more information to continue."
    decision = interrupt({"kind": "question", "question": question})
    answers = dict(state.get("buyer_answers") or {})
    if isinstance(decision, dict):
        value = decision.get("value")
        if isinstance(value, dict):
            answers.update(value)
        else:
            answers["reply"] = value if value is not None else decision.get("action")
        answers["_raw"] = decision
    else:
        answers["reply"] = str(decision)
    return {
        "buyer_answers": answers,
        "missing_question": None,
        "status": "running",
        "next_route": "decide",
        "steps_used": int(state.get("steps_used") or 0) + 1,
        "human_notes": list(state.get("human_notes") or []) + [f"Buyer answered: {answers}"],
    }


def decide_node(state: CaseState) -> dict[str, Any]:
    return run_decision(state)


def approve_recommendation_node(state: CaseState) -> dict[str, Any]:
    payload = {"kind": "recommendation", "recommendation": state.get("recommendation")}
    decision = interrupt(payload)
    action = (decision or {}).get("action", "approve") if isinstance(decision, dict) else "approve"
    rec = dict(state.get("recommendation") or {})
    notes = list(state.get("human_notes") or [])

    if action == "reject":
        notes.append("Recommendation rejected")
        return {
            "recommendation": None,
            "recommendation_approved": False,
            "analysis": None,
            "human_notes": notes,
            "status": "running",
            "next_route": "analysis",
        }
    if action == "edit" and isinstance(decision, dict) and decision.get("value"):
        value = decision["value"]
        if isinstance(value, dict):
            rec.update(value)
            rec["edited"] = True
        notes.append("Recommendation edited")
    return {
        "recommendation": rec,
        "recommendation_approved": True,
        "human_notes": notes,
        "status": "running",
        "next_route": "draft_email",
        "steps_used": int(state.get("steps_used") or 0) + 1,
    }


def draft_email_node(state: CaseState) -> dict[str, Any]:
    return draft_email(state)


def approve_email_node(state: CaseState) -> dict[str, Any]:
    payload = {"kind": "email", "email_draft": state.get("email_draft")}
    decision = interrupt(payload)
    action = (decision or {}).get("action", "approve") if isinstance(decision, dict) else "approve"
    draft = dict(state.get("email_draft") or {})
    notes = list(state.get("human_notes") or [])
    if action == "reject":
        notes.append("Email rejected — not sent")
        return {
            "email_draft": {**draft, "sent": False},
            "email_approved": False,
            "human_notes": notes,
            "status": "done",
            "next_route": "done",
        }
    if action == "edit" and isinstance(decision, dict) and decision.get("value"):
        value = decision["value"]
        if isinstance(value, dict):
            draft.update(value)
        notes.append("Email edited before send")
    return {
        "email_draft": draft,
        "email_approved": True,
        "human_notes": notes,
        "status": "running",
        "next_route": "send_email",
        "steps_used": int(state.get("steps_used") or 0) + 1,
    }


def send_email_node(state: CaseState) -> dict[str, Any]:
    draft = dict(state.get("email_draft") or {})
    path = write_outbox(
        state.get("case_id") or "unknown",
        draft.get("to") or "sales@supplier.example",
        draft.get("subject") or "RFQ",
        draft.get("body") or "",
    )
    draft["sent"] = True
    draft["outbox_path"] = path
    return {
        "email_draft": draft,
        "status": "done",
        "next_route": "done",
        "steps_used": int(state.get("steps_used") or 0) + 1,
    }


def budget_stop_node(state: CaseState) -> dict[str, Any]:
    return {"status": "budget_stop", "next_route": "done"}


def route_from_supervisor(state: CaseState) -> str:
    return state.get("next_route") or "done"
