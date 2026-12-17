"""Bank statement reading and matching. Pure functions.

A match is evidence that a bank line belongs to a record. It never marks an invoice paid or changes a bill.
"""

import csv
import re
from datetime import date, datetime

MAX_LINES = 500
FAR_DAYS = 45
_DATE = re.compile(r"^(\d{4}-\d{2}-\d{2}|\d{1,2}/\d{1,2}/\d{4})$")


def parse_amount(raw: str) -> float | None:
    text = (raw or "").strip()
    if not text:
        return None
    negative = (text.startswith("(") and text.endswith(")")) or text.startswith("-") or text.endswith("-")
    digits = re.sub(r"[\s$,()+\-]", "", text)
    if not re.fullmatch(r"\d+(\.\d{1,2})?", digits):
        return None
    value = round(float(digits), 2)
    return -value if negative else value


def parse_day(raw: str) -> date | None:
    for fmt in ("%Y-%m-%d", "%m/%d/%Y"):
        try:
            return datetime.strptime(raw.strip(), fmt).date()
        except ValueError:
            continue
    return None


def _fields(line: str) -> list[str]:
    delimiter = "\t" if "\t" in line else ","
    return [part.strip() for part in next(csv.reader([line], delimiter=delimiter))]


def _read_line(line: str) -> dict | str:
    parts = _fields(line)
    day = next((part for part in parts if _DATE.match(part)), "")
    posted = parse_day(day) if day else None
    amount_at = next((i for i in range(len(parts) - 1, -1, -1) if parts[i] != day and parse_amount(parts[i]) is not None), -1)
    if posted is None:
        return "No date found"
    if amount_at < 0:
        return "No amount found"
    amount = parse_amount(parts[amount_at]) or 0.0
    if amount == 0:
        return "The amount is zero"
    words = [part for i, part in enumerate(parts) if i != amount_at and part != day and part]
    return {"posted_on": posted, "description": " ".join(words)[:200] or "(no description)", "amount": amount}


def parse_statement(text: str) -> tuple[list[dict], list[dict]]:
    """Return (lines read, lines skipped with a reason). A header row is ignored."""
    lines: list[dict] = []
    skipped: list[dict] = []
    rows = [row.strip() for row in (text or "").splitlines() if row.strip()]
    for index, row in enumerate(rows[: MAX_LINES + 1]):
        if len(lines) >= MAX_LINES:
            skipped.append({"line": row[:80], "reason": f"Only the first {MAX_LINES} lines are read at a time"})
            break
        read = _read_line(row)
        if isinstance(read, str):
            if index == 0 and "date" in row.lower():
                continue
            skipped.append({"line": row[:80], "reason": read})
        else:
            lines.append(read)
    return lines, skipped


def records(receivables: list[dict], payables: list[dict], expenses: list[dict]) -> list[dict]:
    """Everything a bank line could belong to. `open` says whether it can still be matched by itself."""
    out: list[dict] = []
    for inv in receivables:
        balance = float(inv["balance_amount"] or 0)
        out.append(
            {
                "kind": "invoice", "id": str(inv["id"]), "sign": 1, "cents": round(balance * 100), "on": inv.get("due_on") or inv.get("issued_on"),
                "name": inv.get("contact_name") or "", "label": f"{inv['number'] or 'Invoice'} · {inv.get('contact_name') or 'Customer'}",
                "open": balance > 0 and inv["status"] not in ("draft", "disputed", "paid"),
            }
        )  # fmt: skip
    for bill in payables:
        out.append(
            {
                "kind": "bill", "id": str(bill["id"]), "sign": -1, "cents": round(float(bill["amount"] or 0) * 100),
                "on": bill.get("paid_on") or bill.get("scheduled_for") or bill.get("due_on"), "name": bill["supplier_name"] or "",
                "label": f"{bill['number'] or 'Bill'} · {bill['supplier_name'] or 'Supplier'}", "open": bill["status"] in ("scheduled", "paid"),
            }
        )  # fmt: skip
    for item in expenses:
        out.append(
            {
                "kind": "expense", "id": str(item["id"]), "sign": -1, "cents": round(float(item["amount"]) * 100), "on": item["spent_on"],
                "name": item["vendor"], "label": f"Expense · {item['vendor']}", "open": item["status"] == "approved",
            }
        )  # fmt: skip
    return out


def exact_matches(line: dict, pool: list[dict], taken: set[tuple[str, str]]) -> list[dict]:
    sign = 1 if line["amount"] > 0 else -1
    cents = round(abs(line["amount"]) * 100)
    return [r for r in pool if r["open"] and r["sign"] == sign and r["cents"] == cents and (r["kind"], r["id"]) not in taken]


def _names_it(description: str, name: str) -> bool:
    words = [word for word in re.split(r"[^a-z0-9]+", name.lower()) if len(word) >= 4]
    text = description.lower()
    return any(word in text for word in words)


def _days_apart(line: dict, record: dict) -> int | None:
    on = record.get("on")
    return abs((line["posted_on"] - on).days) if isinstance(on, date) else None


def decide(line: dict, pool: list[dict], taken: set[tuple[str, str]]) -> dict:
    """Match only when the answer is certain. Return {record, reason}: record is None when a person must decide."""
    found = exact_matches(line, pool, taken)
    if not found:
        return {"record": None, "reason": "No open record has exactly this amount."}
    if len(found) == 1:
        gap = _days_apart(line, found[0])
        if gap is not None and gap > FAR_DAYS:
            return {"record": None, "reason": f"One record has this amount, but its date is {gap} days from this line."}
        return {"record": found[0], "reason": "Exact amount, and the only open record with it."}
    named = [r for r in found if _names_it(line["description"], r["name"])]
    if len(named) == 1:
        return {"record": named[0], "reason": f"Exact amount, and the description names {named[0]['name']}."}
    return {"record": None, "reason": f"{len(found)} records have this amount. Pick the right one."}


def options(line: dict, pool: list[dict], taken: set[tuple[str, str]], limit: int = 8) -> list[dict]:
    sign = 1 if line["amount"] > 0 else -1
    cents = round(abs(line["amount"]) * 100)
    usable = [r for r in pool if r["open"] and r["sign"] == sign and (r["kind"], r["id"]) not in taken]
    usable.sort(key=lambda r: (abs(r["cents"] - cents), r["label"]))
    return usable[:limit]
