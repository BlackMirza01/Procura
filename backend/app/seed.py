"""Seed buyer + one LLDPE case with three quote fixtures."""

from __future__ import annotations

import json
import os
import secrets
import uuid

from sqlalchemy.orm import Session

from app.config import FIXTURES_DIR
from app.db import SessionLocal, init_db
from app.models import Case, User
from app.security import hash_password
from app.services import copy_fixture_into_case


def _demo_password() -> str:
    return os.environ.get("PROCURA_DEMO_PASSWORD") or secrets.token_urlsafe(12)


def seed_if_empty(demo_password: str | None = None) -> str | None:
    """Create the demo buyer and case once. Returns the password if a user was created."""
    init_db()
    db = SessionLocal()
    try:
        if db.query(User).filter(User.email == "buyer@procura.local").first():
            return None
        password = demo_password or _demo_password()
        _seed(db, password)
        return password
    finally:
        db.close()


def _seed(db: Session, password: str) -> None:
    buyer = User(
        email="buyer@procura.local",
        password_hash=hash_password(password),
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
    password = seed_if_empty()
    if password is None:
        print("already seeded")
    elif os.environ.get("PROCURA_DEMO_PASSWORD"):
        print("seeded buyer@procura.local with PROCURA_DEMO_PASSWORD")
    else:
        print(f"seeded buyer@procura.local; password: {password}")


if __name__ == "__main__":
    main()
