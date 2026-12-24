from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"


class UserOut(BaseModel):
    id: int
    email: str  # demo uses buyer@procura.local — EmailStr rejects .local
    role: str
    name: str

    model_config = {"from_attributes": True}


class CaseCreate(BaseModel):
    title: str = "Sourcing case"
    material: str
    qty_t: float = Field(gt=0)
    delivery_place: str
    delivery_by: str
    budget_eur: float = Field(gt=0)
    freight_eur_per_t: float = 40.0
    duty_pct: float = 0.0


class FileOut(BaseModel):
    id: str
    filename: str
    pages: int

    model_config = {"from_attributes": True}


class EventOut(BaseModel):
    id: int
    step: int
    node: str
    type: str
    data: dict[str, Any]
    created_at: datetime


class ApprovalOut(BaseModel):
    id: str
    case_id: str
    kind: str
    payload: dict[str, Any]
    status: str
    answer: dict[str, Any] | None = None
    created_at: datetime
    decided_at: datetime | None = None


class ApprovalDecision(BaseModel):
    action: Literal["approve", "edit", "reject", "answer"]
    value: dict[str, Any] | str | None = None


class CaseOut(BaseModel):
    id: str
    title: str
    status: str
    material: str
    qty_t: float
    delivery_place: str
    delivery_by: str
    budget_eur: float
    freight_eur_per_t: float
    duty_pct: float
    steps_used: int
    cost_eur: float
    tokens_in: int
    tokens_out: int
    state: dict[str, Any]
    files: list[FileOut] = []
    created_at: datetime
    updated_at: datetime | None = None


class CaseListItem(BaseModel):
    id: str
    title: str
    status: str
    material: str
    qty_t: float
    steps_used: int
    cost_eur: float
    created_at: datetime
    updated_at: datetime | None = None
