"""Read uploaded quote text. PDFs are mocked as .txt fixtures with page markers."""

from __future__ import annotations

from pathlib import Path


def read_quote_text(path: str | Path) -> tuple[str, int]:
    """Return (full_text, page_count). Pages are split on form-feed or '--- page N ---'."""
    p = Path(path)
    text = p.read_text(encoding="utf-8", errors="replace")
    if "\f" in text:
        pages = [x for x in text.split("\f") if x.strip()]
        return text, max(1, len(pages))
    markers = [line for line in text.splitlines() if line.strip().lower().startswith("--- page")]
    if markers:
        return text, max(1, len(markers))
    return text, 1


def page_of_match(text: str, snippet: str) -> int:
    """Best-effort page number for a matched snippet."""
    lower = text.lower()
    idx = lower.find(snippet.lower())
    if idx < 0:
        return 1
    before = text[:idx]
    if "\f" in text:
        return before.count("\f") + 1
    page = 1
    for line in before.splitlines():
        if line.strip().lower().startswith("--- page"):
            # try parse the number
            parts = line.replace("-", " ").split()
            for part in parts:
                if part.isdigit():
                    page = int(part)
    return page
