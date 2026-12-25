from __future__ import annotations

import hashlib
import json
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from sqlalchemy.orm import Session

from app.config import UPLOAD_DIR
from app.graph.build import get_case_state, initial_state, resume_case, run_case
from app.models import Approval, Case, CaseFile, Event
from app.tools.pdf import read_quote_text


def _now() -> datetime:
    return datetime.now(timezone.utc)


def log_event(
    db: Session,
    case_id: str,
    node: str,
    event_type: str,
    data: dict[str, Any] | None = None,
    step: int = 0,
) -> Event:
    ev = Event(
        case_id=case_id,
        step=step,
        node=node,
        type=event_type,
        data_json=json.dumps(data or {}),
    )
    db.add(ev)
    db.commit()
    db.refresh(ev)
    return ev


def persist_state(db: Session, case: Case, state: dict[str, Any]) -> None:
    case.state_json = json.dumps(state)
    case.steps_used = int(state.get("steps_used") or 0)
    case.cost_eur = float(state.get("cost_eur") or 0)
    case.tokens_in = int(state.get("tokens_in") or 0)
    case.tokens_out = int(state.get("tokens_out") or 0)
    case.status = str(state.get("status") or case.status)
    case.updated_at = _now()
    db.add(case)
    db.commit()
    db.refresh(case)


def open_approval(db: Session, case_id: str, kind: str, payload: dict[str, Any]) -> Approval:
    # close any previous open ones of same kind (shouldn't happen often)
    for old in (
        db.query(Approval)
        .filter(Approval.case_id == case_id, Approval.kind == kind, Approval.status == "open")
        .all()
    ):
        old.status = "superseded"
        db.add(old)
    appr = Approval(
        id=str(uuid.uuid4()),
        case_id=case_id,
        kind=kind,
        payload_json=json.dumps(payload),
        status="open",
    )
    db.add(appr)
    db.commit()
    db.refresh(appr)
    return appr


ALLOWED_QUOTE_SUFFIXES = {".txt", ".md", ".csv"}


class UnsupportedFileType(ValueError):
    pass


def save_upload(db: Session, case: Case, filename: str, data: bytes) -> CaseFile:
    suffix = (Path(filename).suffix or ".txt").lower()
    if suffix not in ALLOWED_QUOTE_SUFFIXES:
        allowed = ", ".join(sorted(ALLOWED_QUOTE_SUFFIXES))
        raise UnsupportedFileType(f"Unsupported file type {suffix!r}; use one of: {allowed}")
    file_id = str(uuid.uuid4())
    dest_dir = UPLOAD_DIR / case.id
    dest_dir.mkdir(parents=True, exist_ok=True)
    path = dest_dir / f"{file_id}{suffix}"
    path.write_bytes(data)
    _, pages = read_quote_text(path)
    cf = CaseFile(
        id=file_id,
        case_id=case.id,
        filename=filename,
        path=str(path),
        pages=pages,
        sha256=hashlib.sha256(data).hexdigest(),
    )
    db.add(cf)
    db.commit()
    db.refresh(cf)
    return cf


def _file_texts(case: Case) -> list[dict[str, Any]]:
    out = []
    for f in case.files:
        text, pages = read_quote_text(f.path)
        out.append(
            {
                "file_id": f.id,
                "filename": f.filename,
                "text": text,
                "pages": pages or f.pages,
            }
        )
    return out


def start_run(db: Session, case: Case) -> dict[str, Any]:
    request = {
        "material": case.material,
        "qty_t": case.qty_t,
        "delivery_place": case.delivery_place,
        "delivery_by": case.delivery_by,
        "budget_eur": case.budget_eur,
        "freight_eur_per_t": case.freight_eur_per_t,
        "duty_pct": case.duty_pct,
    }
    state = initial_state(case.id, request, _file_texts(case))
    case.status = "running"
    db.add(case)
    db.commit()
    log_event(db, case.id, "run", "started", {"request": request})

    values, interrupt_payload = run_case(case.id, state)
    return _after_invoke(db, case, values, interrupt_payload, node_hint="run")


def continue_run(db: Session, case: Case, decision: dict[str, Any], approval: Approval) -> dict[str, Any]:
    approval.status = "decided"
    approval.answer_json = json.dumps(decision)
    approval.decided_at = _now()
    db.add(approval)
    db.commit()
    log_event(
        db,
        case.id,
        f"approve_{approval.kind}",
        "human_decision",
        {"decision": decision, "approval_id": approval.id},
        step=case.steps_used,
    )
    values, interrupt_payload = resume_case(case.id, decision)
    return _after_invoke(db, case, values, interrupt_payload, node_hint=approval.kind)


def _after_invoke(
    db: Session,
    case: Case,
    values: dict[str, Any],
    interrupt_payload: dict[str, Any] | None,
    node_hint: str,
) -> dict[str, Any]:
    if interrupt_payload:
        kind = interrupt_payload.get("kind") or "question"
        values = {**values, "status": "waiting_human"}
        persist_state(db, case, values)
        appr = open_approval(db, case.id, kind, interrupt_payload)
        log_event(
            db,
            case.id,
            kind,
            "interrupt",
            {"approval_id": appr.id, "payload": interrupt_payload},
            step=int(values.get("steps_used") or 0),
        )
        return {"case": case, "state": values, "interrupt": interrupt_payload, "approval": appr}

    persist_state(db, case, values)
    log_event(
        db,
        case.id,
        node_hint,
        "completed" if values.get("status") == "done" else "step",
        {
            "status": values.get("status"),
            "next_route": values.get("next_route"),
            "chosen": (values.get("recommendation") or {}).get("chosen"),
        },
        step=int(values.get("steps_used") or 0),
    )
    return {"case": case, "state": values, "interrupt": None, "approval": None}


def reload_state_from_checkpoint(case_id: str) -> dict[str, Any] | None:
    """After a process restart SqliteSaver still has the thread — prefer that."""
    return get_case_state(case_id)


def copy_fixture_into_case(db: Session, case: Case, fixture_path: Path, filename: str) -> CaseFile:
    data = fixture_path.read_bytes()
    return save_upload(db, case, filename, data)


def sync_case_from_graph(db: Session, case: Case) -> Case:
    state = get_case_state(case.id)
    if state:
        # interrupt() pauses before the node returns, so checkpointer status
        # can still say "running" — open approvals win.
        open_appr = (
            db.query(Approval)
            .filter(Approval.case_id == case.id, Approval.status == "open")
            .first()
        )
        if open_appr:
            state = {**state, "status": "waiting_human"}
        persist_state(db, case, state)
    return case
