"""Mailpit stand-in: approved emails land as files in outbox/."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

from app.config import OUTBOX_DIR


def write_outbox(case_id: str, to: str, subject: str, body: str) -> str:
    OUTBOX_DIR.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    path = OUTBOX_DIR / f"{case_id}_{stamp}.eml"
    content = (
        f"To: {to}\n"
        f"Subject: {subject}\n"
        f"Date: {stamp}\n"
        f"X-Procura-Case: {case_id}\n"
        f"\n"
        f"{body}\n"
    )
    path.write_text(content, encoding="utf-8")
    return str(path)
