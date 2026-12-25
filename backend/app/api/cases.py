from __future__ import annotations

import json
import uuid

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import get_db
from app.deps import get_current_user
from app.models import Approval, Case, Event, User
from app.schemas import CaseCreate, CaseListItem, CaseOut, EventOut, FileOut
from app.services import UnsupportedFileType, save_upload, start_run, sync_case_from_graph
from app.uploads import read_limited

router = APIRouter(prefix="/cases", tags=["cases"])


def _case_out(case: Case) -> CaseOut:
    state = {}
    try:
        state = json.loads(case.state_json or "{}")
    except json.JSONDecodeError:
        state = {}
    return CaseOut(
        id=case.id,
        title=case.title,
        status=case.status,
        material=case.material,
        qty_t=case.qty_t,
        delivery_place=case.delivery_place,
        delivery_by=case.delivery_by,
        budget_eur=case.budget_eur,
        freight_eur_per_t=case.freight_eur_per_t,
        duty_pct=case.duty_pct,
        steps_used=case.steps_used,
        cost_eur=case.cost_eur,
        tokens_in=case.tokens_in,
        tokens_out=case.tokens_out,
        state=state,
        files=[FileOut.model_validate(f) for f in case.files],
        created_at=case.created_at,
        updated_at=case.updated_at,
    )


@router.get("", response_model=list[CaseListItem])
def list_cases(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = (
        db.query(Case)
        .filter(Case.owner_id == user.id)
        .order_by(Case.created_at.desc())
        .all()
    )
    open_ids = {
        a.case_id
        for a in db.query(Approval)
        .join(Case, Case.id == Approval.case_id)
        .filter(Case.owner_id == user.id, Approval.status == "open")
        .all()
    }
    return [
        CaseListItem(
            id=c.id,
            title=c.title,
            status="waiting_human" if c.id in open_ids else c.status,
            material=c.material,
            qty_t=c.qty_t,
            steps_used=c.steps_used,
            cost_eur=c.cost_eur,
            created_at=c.created_at,
            updated_at=c.updated_at,
        )
        for c in rows
    ]


@router.post("", response_model=CaseOut, status_code=201)
def create_case(
    body: CaseCreate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    case = Case(
        id=str(uuid.uuid4()),
        owner_id=user.id,
        title=body.title,
        status="draft",
        material=body.material,
        qty_t=body.qty_t,
        delivery_place=body.delivery_place,
        delivery_by=body.delivery_by,
        budget_eur=body.budget_eur,
        freight_eur_per_t=body.freight_eur_per_t,
        duty_pct=body.duty_pct,
        state_json="{}",
    )
    db.add(case)
    db.commit()
    db.refresh(case)
    return _case_out(case)


@router.get("/{case_id}", response_model=CaseOut)
def get_case(
    case_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    case = db.query(Case).filter(Case.id == case_id, Case.owner_id == user.id).first()
    if not case:
        raise HTTPException(status_code=404, detail="Case not found")
    sync_case_from_graph(db, case)
    db.refresh(case)
    return _case_out(case)


@router.post("/{case_id}/files", response_model=FileOut)
async def upload_file(
    case_id: str,
    file: UploadFile = File(...),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    case = db.query(Case).filter(Case.id == case_id, Case.owner_id == user.id).first()
    if not case:
        raise HTTPException(status_code=404, detail="Case not found")
    settings = get_settings()
    if len(case.files) >= settings.max_files_per_case:
        raise HTTPException(status_code=400, detail=f"Max {settings.max_files_per_case} files")
    data = await read_limited(file, settings.max_upload_bytes)
    try:
        cf = save_upload(db, case, file.filename or "quote.txt", data)
    except UnsupportedFileType as exc:
        raise HTTPException(status_code=415, detail=str(exc)) from None
    return FileOut.model_validate(cf)


@router.post("/{case_id}/run", status_code=202)
def run_case_endpoint(
    case_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    case = db.query(Case).filter(Case.id == case_id, Case.owner_id == user.id).first()
    if not case:
        raise HTTPException(status_code=404, detail="Case not found")
    if not case.files:
        raise HTTPException(status_code=400, detail="Upload at least one quote first")
    if case.status in ("running", "waiting_human", "done"):
        # allow re-run only from draft/failed/budget_stop
        if case.status == "waiting_human":
            raise HTTPException(status_code=409, detail="Case is waiting on an approval")
        if case.status == "done":
            raise HTTPException(status_code=409, detail="Case already finished")
    result = start_run(db, case)
    return {
        "status": result["case"].status,
        "interrupt": result["interrupt"],
        "approval_id": result["approval"].id if result["approval"] else None,
        "steps_used": result["case"].steps_used,
        "cost_eur": result["case"].cost_eur,
    }


@router.get("/{case_id}/events", response_model=list[EventOut])
def list_events(
    case_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    case = db.query(Case).filter(Case.id == case_id, Case.owner_id == user.id).first()
    if not case:
        raise HTTPException(status_code=404, detail="Case not found")
    rows = (
        db.query(Event)
        .filter(Event.case_id == case_id)
        .order_by(Event.id.asc())
        .all()
    )
    out = []
    for r in rows:
        try:
            data = json.loads(r.data_json or "{}")
        except json.JSONDecodeError:
            data = {}
        out.append(
            EventOut(
                id=r.id,
                step=r.step,
                node=r.node,
                type=r.type,
                data=data,
                created_at=r.created_at,
            )
        )
    return out


@router.get("/{case_id}/approvals")
def case_approvals(
    case_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    case = db.query(Case).filter(Case.id == case_id, Case.owner_id == user.id).first()
    if not case:
        raise HTTPException(status_code=404, detail="Case not found")
    rows = (
        db.query(Approval)
        .filter(Approval.case_id == case_id)
        .order_by(Approval.created_at.asc())
        .all()
    )
    return [
        {
            "id": a.id,
            "case_id": a.case_id,
            "kind": a.kind,
            "payload": json.loads(a.payload_json or "{}"),
            "status": a.status,
            "answer": json.loads(a.answer_json) if a.answer_json else None,
            "created_at": a.created_at,
            "decided_at": a.decided_at,
        }
        for a in rows
    ]
