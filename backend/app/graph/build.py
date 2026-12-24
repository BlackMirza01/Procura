from __future__ import annotations

import sqlite3
from typing import Any

from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command

from app.config import get_settings
from app.graph.nodes import (
    analysis_node,
    approve_email_node,
    approve_plan_node,
    approve_recommendation_node,
    ask_buyer_node,
    budget_stop_node,
    decide_node,
    documents_node,
    draft_email_node,
    plan_node,
    research_node,
    route_from_supervisor,
    send_email_node,
    supervisor_node,
)
from app.graph.state import CaseState

_CONN: sqlite3.Connection | None = None
_SAVER: SqliteSaver | None = None
_GRAPH = None


def _get_saver() -> SqliteSaver:
    global _CONN, _SAVER
    if _SAVER is None:
        settings = get_settings()
        # check_same_thread=False — FastAPI workers share the connection
        _CONN = sqlite3.connect(settings.checkpoint_db, check_same_thread=False)
        _SAVER = SqliteSaver(_CONN)
        _SAVER.setup()
    return _SAVER


def build_graph():
    g = StateGraph(CaseState)
    g.add_node("supervisor", supervisor_node)
    g.add_node("plan", plan_node)
    g.add_node("approve_plan", approve_plan_node)
    g.add_node("research", research_node)
    g.add_node("documents", documents_node)
    g.add_node("analysis", analysis_node)
    g.add_node("ask_buyer", ask_buyer_node)
    g.add_node("decide", decide_node)
    g.add_node("approve_recommendation", approve_recommendation_node)
    g.add_node("draft_email", draft_email_node)
    g.add_node("approve_email", approve_email_node)
    g.add_node("send_email", send_email_node)
    g.add_node("budget_stop", budget_stop_node)

    g.add_edge(START, "supervisor")
    g.add_conditional_edges(
        "supervisor",
        route_from_supervisor,
        {
            "plan": "plan",
            "approve_plan": "approve_plan",
            "research": "research",
            "documents": "documents",
            "analysis": "analysis",
            "ask_buyer": "ask_buyer",
            "decide": "decide",
            "approve_recommendation": "approve_recommendation",
            "draft_email": "draft_email",
            "approve_email": "approve_email",
            "send_email": "send_email",
            "budget_stop": "budget_stop",
            "done": END,
        },
    )
    # specialists report back to supervisor
    for node in (
        "plan",
        "approve_plan",
        "research",
        "documents",
        "analysis",
        "ask_buyer",
        "decide",
        "approve_recommendation",
        "draft_email",
        "approve_email",
        "send_email",
    ):
        g.add_edge(node, "supervisor")
    g.add_edge("budget_stop", END)

    return g.compile(checkpointer=_get_saver())


def get_graph():
    global _GRAPH
    if _GRAPH is None:
        _GRAPH = build_graph()
    return _GRAPH


def reset_graph_for_tests(checkpoint_path: str | None = None):
    """Rebuild graph with a fresh sqlite checkpointer (tests use tmp paths)."""
    global _CONN, _SAVER, _GRAPH
    if _CONN is not None:
        try:
            _CONN.close()
        except Exception:
            pass
    _CONN = None
    _SAVER = None
    _GRAPH = None
    if checkpoint_path:
        get_settings.cache_clear()  # type: ignore[attr-defined]
        # settings already overridden via env in tests usually
    _GRAPH = build_graph()
    return _GRAPH


def thread_config(case_id: str) -> dict[str, Any]:
    return {"configurable": {"thread_id": case_id}}


def initial_state(
    case_id: str,
    request: dict[str, Any],
    file_texts: list[dict[str, Any]],
) -> CaseState:
    return {
        "schema_version": 1,
        "case_id": case_id,
        "request": request,
        "file_texts": file_texts,
        "plan": None,
        "suppliers": {},
        "quotes": [],
        "analysis": None,
        "recommendation": None,
        "email_draft": None,
        "sources": {},
        "next_route": "plan",
        "steps_used": 0,
        "cost_eur": 0.0,
        "tokens_in": 0,
        "tokens_out": 0,
        "human_notes": [],
        "buyer_answers": {},
        "status": "running",
        "plan_approved": False,
        "recommendation_approved": False,
        "email_approved": False,
        "missing_question": None,
    }


def _interrupt_payload(result: dict[str, Any] | Any) -> dict[str, Any] | None:
    interrupts = None
    if isinstance(result, dict) and "__interrupt__" in result:
        interrupts = result["__interrupt__"]
    if interrupts:
        first = interrupts[0]
        value = getattr(first, "value", first)
        return value if isinstance(value, dict) else {"raw": value}
    return None


def run_case(case_id: str, state: CaseState) -> tuple[dict[str, Any], dict[str, Any] | None]:
    graph = get_graph()
    result = graph.invoke(state, thread_config(case_id))
    values = {k: v for k, v in dict(result).items() if k != "__interrupt__"}
    return values, _interrupt_payload(result)


def resume_case(
    case_id: str, decision: dict[str, Any]
) -> tuple[dict[str, Any], dict[str, Any] | None]:
    graph = get_graph()
    result = graph.invoke(Command(resume=decision), thread_config(case_id))
    values = {k: v for k, v in dict(result).items() if k != "__interrupt__"}
    return values, _interrupt_payload(result)


def get_case_state(case_id: str) -> dict[str, Any] | None:
    graph = get_graph()
    snap = graph.get_state(thread_config(case_id))
    if not snap or not snap.values:
        return None
    return dict(snap.values)
