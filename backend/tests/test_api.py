from __future__ import annotations

from pathlib import Path

from app.config import FIXTURES_DIR


def _create_case_with_quotes(client, headers):
    r = client.post(
        "/api/cases",
        headers=headers,
        json={
            "title": "API LLDPE case",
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
        path = FIXTURES_DIR / "quotes" / name
        with path.open("rb") as fh:
            up = client.post(
                f"/api/cases/{case_id}/files",
                headers=headers,
                files={"file": (name, fh, "text/plain")},
            )
        assert up.status_code == 200, up.text
    return case_id


def test_login_and_run_with_approvals(client, auth_header, labels):
    case_id = _create_case_with_quotes(client, auth_header)
    r = client.post(f"/api/cases/{case_id}/run", headers=auth_header)
    assert r.status_code == 202, r.text
    body = r.json()
    assert body["status"] == "waiting_human"
    assert body["approval_id"]

    # approve plan
    r = client.post(
        f"/api/approvals/{body['approval_id']}",
        headers=auth_header,
        json={"action": "approve"},
    )
    assert r.status_code == 200, r.text
    body = r.json()
    while body.get("interrupt") and body["interrupt"].get("kind") == "question":
        r = client.post(
            f"/api/approvals/{body['approval_id']}",
            headers=auth_header,
            json={"action": "answer", "value": {"reply": "proceed without"}},
        )
        assert r.status_code == 200
        body = r.json()

    assert body["interrupt"]["kind"] == "recommendation"
    chosen = body["interrupt"]["recommendation"]["chosen"]
    assert chosen == labels["recommended_supplier"]

    r = client.post(
        f"/api/approvals/{body['approval_id']}",
        headers=auth_header,
        json={"action": "approve"},
    )
    body = r.json()
    assert body["interrupt"]["kind"] == "email"

    # still no outbox file until email approved — checked relative to monkeypatched dir in graph tests;
    # here we just ensure status still waiting
    assert body["status"] == "waiting_human"

    r = client.post(
        f"/api/approvals/{body['approval_id']}",
        headers=auth_header,
        json={"action": "approve"},
    )
    body = r.json()
    assert body["status"] == "done"
    assert body["state"]["email_draft"]["sent"] is True

    events = client.get(f"/api/cases/{case_id}/events", headers=auth_header)
    assert events.status_code == 200
    assert len(events.json()) >= 3
