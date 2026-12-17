"""Read the fields of a supplier invoice from its text. Anything it cannot find stays empty and goes to review."""

import re
from datetime import date, datetime

_NUMBER = re.compile(r"invoice\s*(?:no\.?|number|#|num)?\s*[:#]?\s*([A-Za-z0-9][A-Za-z0-9\-/]{2,})", re.I)
_TOTAL = re.compile(r"(?:total\s*due|amount\s*due|balance\s*due|total)\s*[:\-]?\s*\$?\s*([0-9][0-9,]*(?:\.[0-9]{2})?)", re.I)
_DUE = re.compile(r"due\s*(?:date|on)?\s*[:\-]?\s*(\d{4}-\d{2}-\d{2}|\d{1,2}/\d{1,2}/\d{4})", re.I)
_PO = re.compile(r"\b(?:po|purchase\s*order)\s*(?:no\.?|number|#)?\s*[:#]?\s*([A-Za-z0-9][A-Za-z0-9\-]{1,})", re.I)
_FROM = re.compile(r"^(?:from|supplier|vendor|bill\s*from)\s*[:\-]\s*(.+)$", re.I | re.M)


def read_invoice_text(text: str) -> dict:
    """Best-effort capture from pasted or uploaded text."""
    number = _first(_NUMBER, text)
    if number and number.lower() in ("date", "number", "total"):
        number = ""
    amount = _first(_TOTAL, text).replace(",", "")
    return {
        "supplier_name": _first(_FROM, text)[:160],
        "number": number[:80],
        "amount": float(amount) if amount else 0.0,
        "due_on": _date(_first(_DUE, text)),
        "po_number": _first(_PO, text)[:80],
        **read_discount(text),
    }


_TERMS_SLASH = re.compile(r"(\d+(?:\.\d+)?)\s*/\s*(\d{1,3})\s*,?\s*net\s*(\d{1,3})", re.I)
_TERMS_WORDS = re.compile(r"(\d+(?:\.\d+)?)\s*%\s*(?:discount\s*)?(?:if\s+paid\s+)?(?:within|in)\s*(\d{1,3})\s*days", re.I)


def read_discount(text: str) -> dict:
    """Early-pay terms such as "2/10 net 30" or "2% if paid within 10 days". Empty when not stated."""
    found = _TERMS_SLASH.search(text or "") or _TERMS_WORDS.search(text or "")
    if not found:
        return {"discount_pct": 0.0, "discount_days": 0}
    pct, days = float(found.group(1)), int(found.group(2))
    return {"discount_pct": pct, "discount_days": days} if 0 < pct <= 50 and 0 < days <= 120 else {"discount_pct": 0.0, "discount_days": 0}


def read_receipt_text(text: str) -> dict:
    """Best-effort capture from receipt text: vendor, total and date. What it cannot find stays empty."""
    lines = [line.strip() for line in (text or "").splitlines() if line.strip()]
    labelled = _first(_FROM, text) or _first(re.compile(r"^(?:merchant|store)\s*[:\-]\s*(.+)$", re.I | re.M), text)
    amount = _first(_TOTAL, text).replace(",", "")
    day = _date(_first(re.compile(r"(\d{4}-\d{2}-\d{2}|\d{1,2}/\d{1,2}/\d{4})"), text))
    return {"vendor": (labelled or (lines[0] if lines else ""))[:160], "amount": float(amount) if amount else 0.0, "spent_on": day}


def _first(pattern: re.Pattern, text: str) -> str:
    found = pattern.search(text or "")
    return found.group(1).strip() if found else ""


def _date(raw: str) -> date | None:
    for fmt in ("%Y-%m-%d", "%m/%d/%Y"):
        try:
            return datetime.strptime(raw, fmt).date()
        except ValueError:
            continue
    return None
