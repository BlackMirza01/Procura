from __future__ import annotations

from app.agents.document import extract_quote
from app.config import FIXTURES_DIR


def test_extraction_matches_labels(labels):
    quotes = labels["quotes"]
    hits = 0
    total = 0
    for filename, expected in quotes.items():
        text = (FIXTURES_DIR / "quotes" / filename).read_text(encoding="utf-8")
        got = extract_quote("file-" + filename, filename, text)
        checks = [
            (got.supplier_name, expected["supplier_name"], "eq"),
            (got.price_per_t.value if got.price_per_t else None, expected["price_per_t"], "eq"),
            (
                str(got.currency.value).upper() if got.currency else None,
                expected["currency"].upper(),
                "eq",
            ),
            (
                (got.incoterm.value if got.incoterm else "") or "",
                expected["incoterm"],
                "contains_both",
            ),
            (
                (got.payment_terms.value if got.payment_terms else "") or "",
                expected["payment_terms_contains"],
                "contains",
            ),
            (
                got.lead_time_days.value if got.lead_time_days else None,
                expected["lead_time_days"],
                "eq",
            ),
            (got.moq_t.value if got.moq_t else None, expected["moq_t"], "eq"),
        ]
        for actual, exp, mode in checks:
            total += 1
            if mode == "eq" and actual == exp:
                hits += 1
            elif mode == "contains" and str(exp).lower() in str(actual).lower():
                hits += 1
            elif mode == "contains_both":
                # CIF Rotterdam vs CIF  Rotterdam etc.
                a = str(actual).upper().replace("  ", " ")
                e = str(exp).upper()
                if e in a or all(tok in a for tok in e.split()):
                    hits += 1
            else:
                # helpful assert message on failure path counted above
                pass

    accuracy = hits / total if total else 0
    assert accuracy >= 0.95, f"field accuracy {accuracy:.2%} ({hits}/{total})"
