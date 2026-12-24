from __future__ import annotations

from typing import Any, Literal, TypedDict

from pydantic import BaseModel, Field


class Source(BaseModel):
    id: str
    kind: Literal["url", "file"]
    url: str | None = None
    file_id: str | None = None
    page: int | None = None
    label: str = ""


class SourcingRequest(BaseModel):
    material: str
    qty_t: float
    delivery_place: str
    delivery_by: str
    budget_eur: float
    freight_eur_per_t: float = 40.0
    duty_pct: float = 0.0


class Plan(BaseModel):
    suppliers_to_research: list[str]
    questions: list[str]
    notes: str = ""


class Fact(BaseModel):
    text: str
    source_ids: list[str] = Field(default_factory=list)


class SupplierProfile(BaseModel):
    name: str
    location: str = ""
    capacity_t_year: float | None = None
    certifications: list[str] = Field(default_factory=list)
    recent_news: list[Fact] = Field(default_factory=list)
    risk_flags: list[Fact] = Field(default_factory=list)
    source_ids: list[str] = Field(default_factory=list)


class FieldCite(BaseModel):
    value: Any
    file_id: str
    page: int
    raw: str = ""


class QuoteExtraction(BaseModel):
    supplier_name: str
    file_id: str
    filename: str = ""
    price_per_t: FieldCite | None = None
    currency: FieldCite | None = None
    incoterm: FieldCite | None = None
    payment_terms: FieldCite | None = None
    lead_time_days: FieldCite | None = None
    moq_t: FieldCite | None = None
    validity_date: FieldCite | None = None
    penalties: FieldCite | None = None


class SupplierScore(BaseModel):
    supplier_name: str
    unit_price: float
    landed_cost_per_t: float
    score: float
    breakdown: dict[str, float] = Field(default_factory=dict)
    missing: list[str] = Field(default_factory=list)


class Analysis(BaseModel):
    scores: list[SupplierScore]
    weights: dict[str, float] = Field(
        default_factory=lambda: {
            "price": 0.45,
            "lead_time": 0.2,
            "payment": 0.15,
            "incoterm": 0.1,
            "risk": 0.1,
        }
    )
    missing_data: list[str] = Field(default_factory=list)


class Recommendation(BaseModel):
    ranking: list[str]
    chosen: str
    rationale: str
    risks: list[str] = Field(default_factory=list)
    source_ids: list[str] = Field(default_factory=list)
    edited: bool = False


class EmailDraft(BaseModel):
    to: str
    subject: str
    body: str
    sent: bool = False
    outbox_path: str | None = None


class CaseState(TypedDict, total=False):
    schema_version: int
    case_id: str
    request: dict[str, Any]
    file_texts: list[dict[str, Any]]  # {file_id, filename, text, pages}
    plan: dict[str, Any] | None
    suppliers: dict[str, Any]
    quotes: list[dict[str, Any]]
    analysis: dict[str, Any] | None
    recommendation: dict[str, Any] | None
    email_draft: dict[str, Any] | None
    sources: dict[str, Any]
    next_route: str
    steps_used: int
    cost_eur: float
    tokens_in: int
    tokens_out: int
    human_notes: list[str]
    buyer_answers: dict[str, Any]
    status: str
    plan_approved: bool
    recommendation_approved: bool
    email_approved: bool
    missing_question: str | None
