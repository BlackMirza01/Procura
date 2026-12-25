from __future__ import annotations

import json
import os
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

# isolate DB / checkpoints before app imports settings
TEST_DIR = Path(__file__).resolve().parent / "_tmp"
TEST_DIR.mkdir(exist_ok=True)
os.environ["PROCURA_DATABASE_URL"] = f"sqlite:///{TEST_DIR / 'test.db'}"
os.environ["PROCURA_CHECKPOINT_DB"] = str(TEST_DIR / "test_checkpoints.db")
os.environ["PROCURA_MAX_STEPS"] = "25"
os.environ.setdefault("PROCURA_SECRET_KEY", "test-only-key-0123456789abcdef0123456789")

from app.config import FIXTURES_DIR, get_settings  # noqa: E402
from app.db import Base, get_db  # noqa: E402
from app.graph import build as graph_build  # noqa: E402
from app.main import app  # noqa: E402
from app.models import User  # noqa: E402
from app.security import hash_password  # noqa: E402


@pytest.fixture(autouse=True)
def _clean_env(tmp_path, monkeypatch):
    db_path = tmp_path / "procura_test.db"
    ck_path = tmp_path / "ck_test.db"
    outbox = tmp_path / "outbox"
    outbox.mkdir()
    monkeypatch.setenv("PROCURA_DATABASE_URL", f"sqlite:///{db_path}")
    monkeypatch.setenv("PROCURA_CHECKPOINT_DB", str(ck_path))
    monkeypatch.setattr("app.config.OUTBOX_DIR", outbox)
    monkeypatch.setattr("app.tools.email.OUTBOX_DIR", outbox)
    monkeypatch.setattr("app.services.UPLOAD_DIR", tmp_path / "uploads")
    (tmp_path / "uploads").mkdir()

    get_settings.cache_clear()
    graph_build._CONN = None
    graph_build._SAVER = None
    graph_build._GRAPH = None

    engine = create_engine(
        f"sqlite:///{db_path}",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    TestingSession = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    Base.metadata.create_all(bind=engine)

    # re-bind app db module
    import app.db as dbmod
    import app.seed as seedmod

    dbmod.engine = engine
    dbmod.SessionLocal = TestingSession
    seedmod.SessionLocal = TestingSession

    def override_get_db():
        db = TestingSession()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db

    # seed buyer
    db = TestingSession()
    db.add(
        User(
            email="buyer@procura.local",
            password_hash=hash_password("password123"),
            role="buyer",
            name="Alex Buyer",
        )
    )
    db.commit()
    db.close()

    graph_build.get_graph()
    yield {"outbox": outbox, "session": TestingSession, "fixtures": FIXTURES_DIR}

    app.dependency_overrides.clear()
    get_settings.cache_clear()
    if graph_build._CONN:
        try:
            graph_build._CONN.close()
        except Exception:
            pass
    graph_build._CONN = None
    graph_build._SAVER = None
    graph_build._GRAPH = None


@pytest.fixture
def client():
    return TestClient(app)


@pytest.fixture
def auth_header(client):
    r = client.post(
        "/api/auth/token",
        data={"username": "buyer@procura.local", "password": "password123"},
    )
    assert r.status_code == 200, r.text
    token = r.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def labels():
    return json.loads((FIXTURES_DIR / "labels.json").read_text(encoding="utf-8"))


@pytest.fixture
def quoted_case(client, auth_header):
    """A case with the three fixture quotes uploaded, ready to run."""
    r = client.post(
        "/api/cases",
        headers=auth_header,
        json={
            "title": "Fixture case",
            "material": "LLDPE film grade",
            "qty_t": 500,
            "delivery_place": "Rotterdam",
            "delivery_by": "2026-03-15",
            "budget_eur": 700000,
            "freight_eur_per_t": 45,
            "duty_pct": 0,
        },
    )
    assert r.status_code == 201, r.text
    case_id = r.json()["id"]
    for name in ("quote_polychem.txt", "quote_gulfresin.txt", "quote_nordicfilm.txt"):
        with (FIXTURES_DIR / "quotes" / name).open("rb") as fh:
            up = client.post(f"/api/cases/{case_id}/files", headers=auth_header, files={"file": (name, fh, "text/plain")})
        assert up.status_code == 200, up.text
    return case_id
