from __future__ import annotations

import json

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.db import get_db
from app.deps import get_current_user
from app.models import Approval, Case, User
from app.schemas import ApprovalDecision, ApprovalOut
from app.services import continue_run

router = APIRouter(prefix="/approvals", tags=["approvals"])


@router.get("")
def list_open(
    status: str = "open",
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    q = (
        db.query(Approval)
        .join(Case, Case.id == Approval.case_id)
        .filter(Case.owner_id == user.id)
    )
    if status:
        q = q.filter(Approval.status == status)
    rows = q.order_by(Approval.created_at.desc()).all()
    return [
        ApprovalOut(
            id=a.id,
            case_id=a.case_id,
            kind=a.kind,
            payload=json.loads(a.payload_json or "{}"),
            status=a.status,
            answer=json.loads(a.answer_json) if a.answer_json else None,
            created_at=a.created_at,
            decided_at=a.decided_at,
        )
        for a in rows
    ]


@router.post("/{approval_id}")
def decide(
    approval_id: str,
    body: ApprovalDecision,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    appr = db.query(Approval).filter(Approval.id == approval_id).first()
    if not appr:
        raise HTTPException(status_code=404, detail="Approval not found")
    case = db.query(Case).filter(Case.id == appr.case_id, Case.owner_id == user.id).first()
    if not case:
        raise HTTPException(status_code=404, detail="Case not found")
    if appr.status != "open":
        raise HTTPException(status_code=409, detail="Approval already decided")

    decision = {"action": body.action, "value": body.value}
    appr.decided_by = user.id
    result = continue_run(db, case, decision, appr)
    return {
        "status": result["case"].status,
        "interrupt": result["interrupt"],
        "approval_id": result["approval"].id if result["approval"] else None,
        "steps_used": result["case"].steps_used,
        "cost_eur": result["case"].cost_eur,
        "state": result["state"],
    }
