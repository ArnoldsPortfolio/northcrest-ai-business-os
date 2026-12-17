"""Pure rules for invoice state, attention flags, next actions, and cash timing. No database, no clock."""

from datetime import date, timedelta

from northcrest_invoicing.errors import InvoicingRejected

DUE_SOON_DAYS = 7
CUSTOMER_STATES = ("draft", "sent", "viewed", "partially_paid", "paid", "overdue", "disputed")
SUPPLIER_STATES = ("received", "awaiting_approval", "scheduled", "paid", "overdue", "blocked")
_PAID_PAYMENT = ("succeeded", "paid", "completed")


def money(value: object) -> float:
    return round(float(value or 0), 2)


def paid_payment(status: object) -> bool:
    return str(status or "") in _PAID_PAYMENT


def receivable_state(inv: dict, today: date) -> str:
    """The one status the desk shows. Overdue is worked out from the due date, never stored."""
    raw = str(inv.get("status") or "")
    total, balance = money(inv.get("total_amount")), money(inv.get("balance_amount"))
    if raw == "draft":
        return "draft"
    if raw == "paid" or (balance <= 0 < total):
        return "paid"
    if raw == "disputed":
        return "disputed"
    due = inv.get("due_on")
    if due is not None and due < today:
        return "overdue"
    if balance < total:
        return "partially_paid"
    return "viewed" if inv.get("viewed_at") else "sent"


def days_overdue(inv: dict, today: date) -> int:
    due = inv.get("due_on")
    if due is None or receivable_state(inv, today) in ("draft", "paid"):
        return 0
    return max((today - due).days, 0)


def receivable_flags(inv: dict, today: date) -> list[dict]:
    """Reasons a person must look at this invoice. Each says why."""
    state = receivable_state(inv, today)
    if state == "paid":
        return []
    flags = []
    if state == "disputed":
        flags.append({"key": "dispute", "label": "Disputed", "detail": str(inv.get("dispute_reason") or "The customer disputes this invoice.")})
    if int(inv.get("failed_payments") or 0) > 0:
        flags.append({"key": "failed_payment", "label": "Payment failed", "detail": "A payment attempt on this invoice failed."})
    missing = missing_customer_fields(inv)
    if missing:
        flags.append({"key": "missing_info", "label": "Missing information", "detail": "Add " + ", ".join(missing) + "."})
    return flags


def missing_customer_fields(inv: dict) -> list[str]:
    missing = []
    if not inv.get("contact_id"):
        missing.append("a customer")
    if inv.get("due_on") is None:
        missing.append("a due date")
    if money(inv.get("total_amount")) <= 0:
        missing.append("an amount")
    return missing


def receivable_next_action(inv: dict, today: date) -> dict:
    state = receivable_state(inv, today)
    flags = {flag["key"] for flag in receivable_flags(inv, today)}
    for key, action in (("missing_info", ("fix", "Add missing details")), ("failed_payment", ("remind", "Follow up on failed payment"))):
        if key in flags:
            return {"key": action[0], "label": action[1]}
    fixed = {
        "disputed": ("resolve", "Resolve dispute"),
        "draft": ("send", "Send invoice"),
        "paid": ("none", "Nothing to do"),
        "overdue": ("remind", "Send reminder"),
    }
    if state in fixed:
        return {"key": fixed[state][0], "label": fixed[state][1]}
    due = inv.get("due_on")
    if due is not None and (due - today).days <= 3:
        return {"key": "remind", "label": "Send reminder"}
    if state == "partially_paid":
        return {"key": "payment", "label": "Record payment"}
    return {"key": "wait", "label": "Waiting for payment"}


def due_soon(inv: dict, today: date) -> bool:
    due = inv.get("due_on")
    state = receivable_state(inv, today)
    return due is not None and state in ("sent", "viewed", "partially_paid") and today <= due <= today + timedelta(days=DUE_SOON_DAYS)


def payable_state(inv: dict, today: date) -> str:
    raw = str(inv.get("status") or "received")
    if raw in ("paid", "blocked"):
        return raw
    due = inv.get("due_on")
    if due is not None and due < today:
        return "overdue"
    return raw


def payable_flags(inv: dict, others: list[dict], spend: list[dict]) -> list[dict]:
    """Missing fields, a possible duplicate, or a mismatch with the matched purchase order or expense."""
    flags = []
    missing = missing_supplier_fields(inv)
    if missing:
        flags.append({"key": "missing_info", "label": "Missing information", "detail": "Add " + ", ".join(missing) + "."})
    flags.extend(_duplicate_flag(inv, others))
    flags.extend(_mismatch_flag(inv, spend))
    cleared = set(inv.get("cleared_flags") or [])
    return [flag for flag in flags if flag["key"] not in cleared or flag["key"] == "missing_info"]


def missing_supplier_fields(inv: dict) -> list[str]:
    missing = []
    if not str(inv.get("supplier_name") or "").strip():
        missing.append("a supplier")
    if not str(inv.get("number") or "").strip():
        missing.append("an invoice number")
    if money(inv.get("amount")) <= 0:
        missing.append("an amount")
    if inv.get("due_on") is None:
        missing.append("a due date")
    return missing


def _same_supplier(a: dict, b: dict) -> bool:
    name = str(a.get("supplier_name") or "").strip().lower()
    return bool(name) and name == str(b.get("supplier_name") or "").strip().lower()


def _earlier(other: dict, inv: dict) -> bool:
    """Only the later arrival is the possible duplicate. The first one on file is the original."""
    return (other["created_at"], str(other["id"])) < (inv["created_at"], str(inv["id"]))


def _duplicate_flag(inv: dict, others: list[dict]) -> list[dict]:
    for other in others:
        if str(other["id"]) == str(inv["id"]) or not _same_supplier(inv, other) or not _earlier(other, inv):
            continue
        same_number = bool(inv.get("number")) and inv.get("number") == other.get("number")
        close_dates = abs((inv["received_on"] - other["received_on"]).days) <= 30
        same_amount = money(inv.get("amount")) > 0 and money(inv.get("amount")) == money(other.get("amount")) and close_dates
        if same_number or same_amount:
            why = f"Invoice {other.get('number') or '(no number)'} from {other.get('supplier_name')} for ${money(other.get('amount')):,.2f} is already on file."
            return [{"key": "duplicate", "label": "Possible duplicate", "detail": why}]
    return []


def _mismatch_flag(inv: dict, spend: list[dict]) -> list[dict]:
    matched = next((row for row in spend if str(row["id"]) == str(inv.get("spend_record_id") or "")), None)
    if matched is not None:
        if abs(money(matched["amount"]) - money(inv.get("amount"))) > 0.009:
            detail = f"The invoice is ${money(inv.get('amount')):,.2f} but {matched['number'] or 'the matched record'} is ${money(matched['amount']):,.2f}."
            return [{"key": "mismatch", "label": "Total does not match", "detail": detail}]
        return []
    claimed = str(inv.get("po_number") or "").strip()
    if claimed and not any(row["number"] == claimed for row in spend):
        return [{"key": "mismatch", "label": "Purchase order not found", "detail": f"The invoice cites {claimed}, which is not on file."}]
    return []


def payable_next_action(inv: dict, flags: list[dict], today: date) -> dict:
    state = payable_state(inv, today)
    keys = {flag["key"] for flag in flags}
    if "missing_info" in keys:
        return {"key": "fix", "label": "Add missing details"}
    if keys:
        return {"key": "review", "label": "Review " + flags[0]["label"].lower()}
    if state == "blocked":
        return {"key": "unblock", "label": "Resolve the block"}
    if state == "paid":
        return {"key": "none", "label": "Nothing to do"}
    if inv.get("approved_at") is None:
        return {"key": "approve", "label": "Approve" if inv.get("status") == "awaiting_approval" else "Send for approval"}
    if inv.get("status") == "scheduled":
        return {"key": "pay", "label": "Mark paid"}
    return {"key": "schedule", "label": "Schedule payment"}


def payable_due_date(inv: dict) -> date | None:
    return inv.get("scheduled_for") or inv.get("due_on")


def payable_due_soon(inv: dict, today: date) -> bool:
    when = payable_due_date(inv)
    return inv.get("status") != "paid" and when is not None and when <= today + timedelta(days=DUE_SOON_DAYS)


def payment_matches(amount: float, invoices: list[dict]) -> list[dict]:
    """Open invoices whose remaining balance equals the payment. One is a confident match; more than one needs a person."""
    return [
        {
            "invoice_id": str(inv["id"]),
            "customer": str(inv.get("contact_name") or "Unknown"),
            "balance": money(inv["balance_amount"]),
            "number": inv.get("number"),
        }
        for inv in invoices
        if money(inv["balance_amount"]) == money(amount)
    ]


def match_verdict(matches: list[dict]) -> str:
    return "confident" if len(matches) == 1 else ("ambiguous" if matches else "none")


def next_run(current: date, cadence: str) -> date:
    if cadence == "weekly":
        return current + timedelta(days=7)
    months = 3 if cadence == "quarterly" else 1
    month_index = current.month - 1 + months
    year, month = current.year + month_index // 12, month_index % 12 + 1
    return date(year, month, min(current.day, 28))


# costs ----------------------------------------------------------------------------------------

CATEGORIES = ("Materials", "Fuel & vehicles", "Subcontractors", "Tools & equipment", "Software", "Insurance", "Marketing", "Office", "Other")
DIRECT_COSTS = ("Materials", "Fuel & vehicles", "Subcontractors")
OWNER_ONLY_OVER = 500


def clean_category(value: object) -> str:
    text = str(value or "").strip()
    return text if text in CATEGORIES else "Other"


def may_decide_expense(role: str, user_id: str, expense: dict) -> bool:
    """An owner decides any expense. Anyone else may decide only a small one that they did not submit."""
    if role == "owner":
        return True
    return money(expense["amount"]) < OWNER_ONLY_OVER and str(expense.get("submitted_by") or "") != user_id


def clean_terms(pct: object, days: object) -> dict:
    """Early-pay discount terms. A percentage of zero means none."""
    try:
        percent = round(float(pct or 0), 2)
        window = int(days or 0)
    except (TypeError, ValueError):
        raise InvoicingRejected("The discount and the number of days must be numbers") from None
    if percent == 0:
        return {"discount_pct": 0.0, "discount_days": 0}
    if percent < 0 or percent > 50 or window < 1 or window > 120:
        raise InvoicingRejected("The discount must be between 0 and 50 percent, paid within 1 to 120 days")
    return {"discount_pct": percent, "discount_days": window}
