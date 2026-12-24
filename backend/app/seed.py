"""Seed buyer + one LLDPE case with three quote fixtures."""

from __future__ import annotations

import json
import uuid
from pathlib import Path

from sqlalchemy.orm import Session

from app.config import FIXTURES_DIR
from app.db import SessionLocal, init_db
from app.models import Case, User
from app.security import hash_password
from app.services import copy_fixture_into_case


def seed_if_empty() -> None:
    init_db()
    db = SessionLocal()
    try:
        if db.query(User).filter(User.email == "buyer@procura.local").first():
            return
        _seed(db)
    finally:
        db.close()


def _seed(db: Session) -> None:
    buyer = User(
        email="buyer@procura.local",
        password_hash=hash_password("password123"),
        role="buyer",
        name="Alex Buyer",
    )
    db.add(buyer)
    db.commit()
    db.refresh(buyer)

    case = Case(
        id=str(uuid.uuid4()),
        owner_id=buyer.id,
        title="500t film-grade LLDPE — Q1",
        status="draft",
        material="LLDPE film grade",
        qty_t=500.0,
        delivery_place="Rotterdam",
        delivery_by="2026-03-15",
        budget_eur=700000.0,
        freight_eur_per_t=45.0,
        duty_pct=0.0,
        state_json="{}",
    )
    db.add(case)
    db.commit()
    db.refresh(case)

    quotes_dir = FIXTURES_DIR / "quotes"
    for name in ("quote_polychem.txt", "quote_gulfresin.txt", "quote_nordicfilm.txt"):
        copy_fixture_into_case(db, case, quotes_dir / name, name)

    # stash labelled answer next to the case for evals/tests
    labels = json.loads((FIXTURES_DIR / "labels.json").read_text(encoding="utf-8"))
    case.state_json = json.dumps({"seed_labels": labels, "schema_version": 1})
    db.add(case)
    db.commit()


def main() -> None:
    init_db()
    db = SessionLocal()
    try:
        existing = db.query(User).filter(User.email == "buyer@procura.local").first()
        if existing:
            print("already seeded")
            return
        _seed(db)
        print("seeded buyer@procura.local / password123")
    finally:
        db.close()


if __name__ == "__main__":
    main()
