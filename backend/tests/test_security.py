
import pytest
from app.config import get_settings
from app.tools.email import write_outbox


def test_repeated_bad_logins_are_throttled(client):
    form = {"username": "throttle-test@procura.local", "password": "wrong"}
    for _ in range(5):
        assert client.post("/api/auth/token", data=form).status_code == 401
    blocked = client.post("/api/auth/token", data=form)
    assert blocked.status_code == 429
    assert "Retry-After" in blocked.headers


def _new_case(client, headers):
    r = client.post(
        "/api/cases",
        headers=headers,
        json={
            "title": "Upload checks",
            "material": "LLDPE film grade",
            "qty_t": 100,
            "delivery_place": "Rotterdam",
            "delivery_by": "2026-03-15",
            "budget_eur": 100000,
            "freight_eur_per_t": 45,
            "duty_pct": 0,
        },
    )
    assert r.status_code == 201, r.text
    return r.json()["id"]


def test_upload_with_unsupported_extension_is_rejected(client, auth_header):
    case_id = _new_case(client, auth_header)
    r = client.post(
        f"/api/cases/{case_id}/files",
        headers=auth_header,
        files={"file": ("payload.exe", b"MZ", "application/octet-stream")},
    )
    assert r.status_code == 415


def test_oversized_upload_is_rejected(client, auth_header, monkeypatch):
    monkeypatch.setattr(get_settings(), "max_upload_bytes", 100)
    case_id = _new_case(client, auth_header)
    r = client.post(
        f"/api/cases/{case_id}/files",
        headers=auth_header,
        files={"file": ("quote.txt", b"x" * 500, "text/plain")},
    )
    assert r.status_code == 413


def test_file_count_is_capped(client, auth_header, monkeypatch):
    monkeypatch.setattr(get_settings(), "max_files_per_case", 1)
    case_id = _new_case(client, auth_header)
    first = client.post(f"/api/cases/{case_id}/files", headers=auth_header, files={"file": ("a.txt", b"a", "text/plain")})
    second = client.post(f"/api/cases/{case_id}/files", headers=auth_header, files={"file": ("b.txt", b"b", "text/plain")})
    assert first.status_code == 200
    assert second.status_code == 400


def test_an_approval_can_only_be_decided_once(client, auth_header, quoted_case):
    case_id = quoted_case
    approval_id = client.post(f"/api/cases/{case_id}/run", headers=auth_header).json()["approval_id"]

    first = client.post(f"/api/approvals/{approval_id}", headers=auth_header, json={"action": "approve"})
    second = client.post(f"/api/approvals/{approval_id}", headers=auth_header, json={"action": "approve"})
    assert first.status_code == 200
    assert second.status_code == 409


def test_failed_resume_releases_the_approval(client, auth_header, quoted_case, monkeypatch):
    case_id = quoted_case
    approval_id = client.post(f"/api/cases/{case_id}/run", headers=auth_header).json()["approval_id"]

    def boom(*_args, **_kwargs):
        raise RuntimeError("resume failed")

    monkeypatch.setattr("app.api.approvals.continue_run", boom)
    with pytest.raises(RuntimeError):
        client.post(f"/api/approvals/{approval_id}", headers=auth_header, json={"action": "approve"})

    monkeypatch.undo()
    open_ids = [a["id"] for a in client.get("/api/approvals", headers=auth_header).json()]
    assert approval_id in open_ids


def test_approvals_require_a_token(client, auth_header, quoted_case):
    case_id = quoted_case
    approval_id = client.post(f"/api/cases/{case_id}/run", headers=auth_header).json()["approval_id"]
    assert client.post(f"/api/approvals/{approval_id}", json={"action": "approve"}).status_code == 401


def test_outbox_headers_cannot_be_injected(tmp_path, monkeypatch):
    monkeypatch.setattr("app.tools.email.OUTBOX_DIR", tmp_path)
    path = write_outbox(
        "case-1",
        "a@example.com\nBcc: attacker@example.com",
        "Hello\r\nBcc: attacker@example.com",
        "Body",
    )
    header_block = open(path, encoding="utf-8").read().split("\n\n", 1)[0]
    assert "\nBcc:" not in header_block


def test_outbox_filename_cannot_escape_the_folder(tmp_path, monkeypatch):
    monkeypatch.setattr("app.tools.email.OUTBOX_DIR", tmp_path)
    path = write_outbox("../../evil", "a@example.com", "Hi", "Body")
    assert str(path).startswith(str(tmp_path))
