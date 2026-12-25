"""Mailpit stand-in: approved emails land as files in outbox/."""

from __future__ import annotations

import re
from datetime import datetime, timezone

from app.config import OUTBOX_DIR


def _header(value: str) -> str:
    """Collapse line breaks so a value cannot start a new header."""
    return re.sub(r"[\r\n]+", " ", value).strip()


def write_outbox(case_id: str, to: str, subject: str, body: str) -> str:
    OUTBOX_DIR.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    safe_case = re.sub(r"[^A-Za-z0-9_-]", "_", case_id)
    path = OUTBOX_DIR / f"{safe_case}_{stamp}.eml"
    content = (
        f"To: {_header(to)}\n"
        f"Subject: {_header(subject)}\n"
        f"Date: {stamp}\n"
        f"X-Procura-Case: {safe_case}\n"
        f"\n"
        f"{body}\n"
    )
    path.write_text(content, encoding="utf-8")
    return str(path)
