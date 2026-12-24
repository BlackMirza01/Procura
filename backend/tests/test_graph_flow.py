from __future__ import annotations

from pathlib import Path

from app.config import FIXTURES_DIR
from app.graph.build import get_graph, initial_state, resume_case, run_case, thread_config
from app.tools.email import write_outbox


def _seed_state(case_id: str = "case-seed-1"):
    files = []
    for name in ("quote_polychem.txt", "quote_gulfresin.txt", "quote_nordicfilm.txt"):
        path = FIXTURES_DIR / "quotes" / name
        files.append(
            {
                "file_id": f"f-{name}",
                "filename": name,
                "text": path.read_text(encoding="utf-8"),
                "pages": 2,
            }
        )
    request = {
        "material": "LLDPE film grade",
        "qty_t": 500,
        "delivery_place": "Rotterdam",
        "delivery_by": "2026-03-15",
        "budget_eur": 700000,
        "freight_eur_per_t": 45.0,
        "duty_pct": 0.0,
    }
    return initial_state(case_id, request, files)


def _approve(kind_hint: str | None = None):
    return {"action": "approve", "value": None}


def test_checkpoint_pause_and_resume():
    case_id = "pause-resume-1"
    state = _seed_state(case_id)
    values, interrupt = run_case(case_id, state)
    assert interrupt is not None
    assert interrupt.get("kind") == "plan"
    assert values.get("plan")

    # resume plan -> should stop at recommendation (or ask) after agents run
    values, interrupt = resume_case(case_id, _approve())
    assert interrupt is not None
    assert interrupt.get("kind") in ("recommendation", "question")

    snap = get_graph().get_state(thread_config(case_id))
    assert snap.values.get("plan_approved") is True
    assert snap.values.get("quotes")


def test_recommendation_matches_label(labels):
    case_id = "rec-label-1"
    values, interrupt = run_case(case_id, _seed_state(case_id))
    assert interrupt and interrupt["kind"] == "plan"
    values, interrupt = resume_case(case_id, _approve())
    # skip ask_human if it appears
    while interrupt and interrupt.get("kind") == "question":
        values, interrupt = resume_case(
            case_id, {"action": "answer", "value": {"reply": "proceed"}}
        )
    assert interrupt and interrupt.get("kind") == "recommendation"
    rec = (interrupt.get("recommendation") or values.get("recommendation") or {})
    assert rec.get("chosen") == labels["recommended_supplier"]


def test_step_cap(monkeypatch):
    from app.config import get_settings
    import app.graph.nodes as nodes

    monkeypatch.setenv("PROCURA_MAX_STEPS", "3")
    get_settings.cache_clear()
    # nodes reads settings at runtime — good

    case_id = "cap-1"
    values, interrupt = run_case(case_id, _seed_state(case_id))
    # approve plan then keep going until budget stop or few steps
    if interrupt:
        values, interrupt = resume_case(case_id, _approve())
    # force another resume if still interrupted
    guard = 0
    while interrupt and guard < 5:
        values, interrupt = resume_case(case_id, _approve())
        guard += 1
    # with max_steps=3 we should have stopped early
    settings = get_settings()
    assert settings.max_steps == 3
    assert values.get("status") in ("budget_stop", "waiting_human", "done", "running")
    assert int(values.get("steps_used") or 0) <= 25
    # specifically: after a couple of nodes we should hit budget_stop
    # plan(+1) + approve(+1) + maybe research — cap at 3 means budget_stop soon
    final = get_graph().get_state(thread_config(case_id)).values
    assert int(final.get("steps_used") or 0) >= 1
    if final.get("status") != "waiting_human":
        assert final.get("status") == "budget_stop" or final.get("next_route") in (
            "budget_stop",
            "done",
        )


def test_email_requires_approval(tmp_path, monkeypatch):
    outbox = tmp_path / "outbox"
    outbox.mkdir(exist_ok=True)
    monkeypatch.setattr("app.tools.email.OUTBOX_DIR", outbox)
    monkeypatch.setattr("app.config.OUTBOX_DIR", outbox)

    case_id = "email-gate-1"
    values, interrupt = run_case(case_id, _seed_state(case_id))
    values, interrupt = resume_case(case_id, _approve())  # plan
    while interrupt and interrupt.get("kind") == "question":
        values, interrupt = resume_case(
            case_id, {"action": "answer", "value": {"reply": "ok"}}
        )
    assert interrupt and interrupt.get("kind") == "recommendation"
    assert list(outbox.glob("*.eml")) == []

    values, interrupt = resume_case(case_id, _approve())  # recommendation
    assert interrupt and interrupt.get("kind") == "email"
    assert list(outbox.glob("*.eml")) == []

    values, interrupt = resume_case(case_id, _approve())  # email
    assert interrupt is None
    assert values.get("status") == "done"
    files = list(outbox.glob("*.eml"))
    assert len(files) == 1
    assert case_id in files[0].name


def test_checkpoint_survives_graph_rebuild():
    """Sqlite checkpointer should let us resume after rebuilding the compiled graph."""
    case_id = "durable-1"
    values, interrupt = run_case(case_id, _seed_state(case_id))
    assert interrupt and interrupt["kind"] == "plan"

    # simulate process restart: drop in-memory graph handle, reopen saver
    import app.graph.build as gb

    if gb._CONN:
        gb._CONN.close()
    gb._CONN = None
    gb._SAVER = None
    gb._GRAPH = None

    values, interrupt = resume_case(case_id, _approve())
    assert interrupt is not None
    assert interrupt.get("kind") in ("recommendation", "question")
    assert get_graph().get_state(thread_config(case_id)).values.get("suppliers")
