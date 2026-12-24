from __future__ import annotations

import re
from typing import Any

from app.graph.state import CaseState, FieldCite, QuoteExtraction
from app.llm.mock import fake_llm_call
from app.tools.pdf import page_of_match


_PRICE = re.compile(
    r"(?:price|unit\s*price|rate)\s*[:=]?\s*([€$£]|EUR|USD|GBP)?\s*([0-9][0-9.,]*)\s*(?:/|\s*per\s*)?\s*(?:t|tonne|mt)?",
    re.I,
)
_CURRENCY = re.compile(r"\b(EUR|USD|GBP|€|\$)\b", re.I)
_INCO = re.compile(r"\b(CIF|FOB|EXW|DDP|CFR|DAP|FCA)\b\s*([A-Za-z ]+)?", re.I)
_PAYMENT = re.compile(
    r"(?:payment(?:\s*terms)?)\s*[:=]?\s*(.+?)(?:\n|$)",
    re.I,
)
_LEAD = re.compile(r"(?:lead\s*time|delivery)\s*[:=]?\s*(\d+)\s*(?:days|day|weeks|week)", re.I)
_MOQ = re.compile(r"(?:MOQ|minimum)\s*[:=]?\s*([0-9][0-9.,]*)\s*(?:t|tonne|mt)?", re.I)
_VALID = re.compile(r"(?:valid(?:ity)?(?:\s*until|\s*to)?|quote\s*valid)\s*[:=]?\s*([0-9]{4}-[0-9]{2}-[0-9]{2}|[0-9]{1,2}[./][0-9]{1,2}[./][0-9]{2,4})", re.I)
_PENALTY = re.compile(r"(?:penalt(?:y|ies)|liquidated\s*damages)\s*[:=]?\s*(.+?)(?:\n|$)", re.I)
_SUPPLIER = re.compile(r"(?:from|supplier|seller|offered\s*by)\s*[:=]?\s*(.+?)(?:\n|$)", re.I)


def _cite(file_id: str, text: str, value: Any, raw: str) -> FieldCite:
    return FieldCite(value=value, file_id=file_id, page=page_of_match(text, raw or str(value)), raw=raw)


def _parse_number(raw: str) -> float:
    return float(raw.replace(",", "").replace(" ", ""))


def extract_quote(file_id: str, filename: str, text: str) -> QuoteExtraction:
    supplier = "Unknown supplier"
    m = _SUPPLIER.search(text)
    if m:
        supplier = m.group(1).strip()
    # also look for a company-looking first heading
    for line in text.splitlines()[:8]:
        if "quote" in line.lower() or "offer" in line.lower():
            continue
        if line.strip() and len(line.strip()) < 80 and not line.strip().startswith("---"):
            # prefer explicit supplier line if present
            if m:
                break
            supplier = line.strip()
            break

    price = currency = incoterm = payment = lead = moq = validity = penalties = None

    if pm := _PRICE.search(text):
        cur = (pm.group(1) or "EUR").replace("€", "EUR").replace("$", "USD").replace("£", "GBP")
        val = _parse_number(pm.group(2))
        price = _cite(file_id, text, val, pm.group(0))
        currency = _cite(file_id, text, cur.upper() if len(cur) == 3 else cur, pm.group(0))
    elif cm := _CURRENCY.search(text):
        cur = cm.group(1).replace("€", "EUR").replace("$", "USD")
        currency = _cite(file_id, text, cur.upper(), cm.group(0))

    if im := _INCO.search(text):
        place = (im.group(2) or "").strip()
        val = f"{im.group(1).upper()} {place}".strip()
        incoterm = _cite(file_id, text, val, im.group(0))

    if pay := _PAYMENT.search(text):
        payment = _cite(file_id, text, pay.group(1).strip(), pay.group(0))

    if lm := _LEAD.search(text):
        days = int(lm.group(1))
        if "week" in lm.group(0).lower():
            days *= 7
        lead = _cite(file_id, text, days, lm.group(0))

    if mm := _MOQ.search(text):
        moq = _cite(file_id, text, _parse_number(mm.group(1)), mm.group(0))

    if vm := _VALID.search(text):
        validity = _cite(file_id, text, vm.group(1), vm.group(0))

    if pen := _PENALTY.search(text):
        penalties = _cite(file_id, text, pen.group(1).strip(), pen.group(0))

    return QuoteExtraction(
        supplier_name=supplier,
        file_id=file_id,
        filename=filename,
        price_per_t=price,
        currency=currency,
        incoterm=incoterm,
        payment_terms=payment,
        lead_time_days=lead,
        moq_t=moq,
        validity_date=validity,
        penalties=penalties,
    )


def run_documents(state: CaseState) -> dict[str, Any]:
    quotes = []
    total_chars = 0
    for f in state.get("file_texts") or []:
        total_chars += len(f.get("text") or "")
        q = extract_quote(f["file_id"], f.get("filename", ""), f.get("text", ""))
        quotes.append(q.model_dump())

    usage = fake_llm_call("documents", prompt_chars=total_chars, out_chars=300 * max(1, len(quotes)))
    return {
        "quotes": quotes,
        "steps_used": int(state.get("steps_used") or 0) + 1,
        "tokens_in": int(state.get("tokens_in") or 0) + usage["tokens_in"],
        "tokens_out": int(state.get("tokens_out") or 0) + usage["tokens_out"],
        "cost_eur": round(float(state.get("cost_eur") or 0) + usage["cost_eur"], 6),
        "next_route": "analysis",
    }
