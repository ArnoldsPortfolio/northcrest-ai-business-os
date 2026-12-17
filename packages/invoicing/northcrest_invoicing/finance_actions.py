"""Expenses with approval, monthly budgets, and compliance dates. Every change leaves an audit line."""

from datetime import date, datetime, timedelta

from northcrest_invoicing import rules
from northcrest_invoicing.capture import read_receipt_text
from northcrest_invoicing.errors import InvoicingForbidden, InvoicingNotFound, InvoicingRejected
from northcrest_invoicing.receivable_actions import _amount, _day, _text

KINDS = ("tax", "license", "insurance", "other")
_EDITABLE = ("vendor", "description", "category", "amount", "spent_on", "contact_id", "invoice_id")


class FinanceActions:
    def __init__(self, store, now: datetime) -> None:
        self._store = store
        self._now = now
        self._today: date = now.date()

    # expenses -----------------------------------------------------------------------

    def _load(self, expense_id: str) -> dict:
        row = self._store.expense(expense_id)
        if row is None:
            raise InvoicingNotFound("Expense not found")
        return row

    def create_expense(self, user_id: str, raw: dict) -> str:
        text = str(raw.get("text") or "")
        found = read_receipt_text(text) if text.strip() else {}
        fields = self._expense_fields({**{k: v for k, v in found.items() if v}, **{k: v for k, v in raw.items() if v not in (None, "")}}, creating=True)
        fields |= {"status": "submitted", "submitted_by": user_id, "source": "receipt" if text.strip() else "manual", "receipt_text": text[:4000]}
        expense_id = self._store.insert_expense(fields)
        detail = "Read from the receipt text. Check the vendor, total and date." if text.strip() else "Entered by hand."
        self._store.add_event("expense", expense_id, "Submitted", detail, user_id)
        return expense_id

    def update_expense(self, user_id: str, expense_id: str, raw: dict) -> None:
        row = self._load(expense_id)
        if row["status"] != "submitted":
            raise InvoicingRejected("Only an expense that is waiting for approval can be edited")
        fields = self._expense_fields({name: raw[name] for name in _EDITABLE if name in raw}, creating=False)
        if not fields:
            raise InvoicingRejected("Nothing to change")
        self._store.update_expense(expense_id, fields)
        self._store.add_event("expense", expense_id, "Details updated", "Changed: " + ", ".join(sorted(fields)) + ".", user_id)

    def _expense_fields(self, raw: dict, creating: bool) -> dict:
        fields: dict = {}
        if creating or "vendor" in raw:
            fields["vendor"] = _text(raw.get("vendor"), "A vendor", 1, 160)
        if creating or "amount" in raw:
            fields["amount"] = _amount(raw.get("amount"), "The total")
        if creating or "spent_on" in raw:
            fields["spent_on"] = self._spent_on(raw.get("spent_on"))
        if "description" in raw:
            fields["description"] = str(raw.get("description") or "").strip()[:300]
        if creating or "category" in raw:
            fields["category"] = rules.clean_category(raw.get("category"))
        fields.update(self._job(raw))
        return fields

    def _spent_on(self, value: object) -> date:
        if value in (None, ""):
            return self._today
        day = value if isinstance(value, date) else _day(value, "Date")
        if day > self._today + timedelta(days=1):
            raise InvoicingRejected("The date is in the future")
        return day

    def _job(self, raw: dict) -> dict:
        if "invoice_id" not in raw and "contact_id" not in raw:
            return {}
        invoice_id, contact_id = raw.get("invoice_id") or None, raw.get("contact_id") or None
        if invoice_id:
            invoice = self._store.receivable(str(invoice_id))
            if invoice is None:
                raise InvoicingRejected("Choose a job from your invoices")
            return {"invoice_id": str(invoice_id), "contact_id": str(invoice["contact_id"]) if invoice.get("contact_id") else None}
        if contact_id and not any(str(c["id"]) == str(contact_id) for c in self._store.contacts()):
            raise InvoicingRejected("Choose a customer from your list")
        return {"invoice_id": None, "contact_id": str(contact_id) if contact_id else None}

    def decide(self, role: str, user_id: str, expense_id: str, approve: bool, note: object = "") -> str:
        row = self._load(expense_id)
        if row["status"] != "submitted":
            raise InvoicingRejected("This expense was already decided")
        if not rules.may_decide_expense(role, user_id, row):
            over = rules.money(row["amount"]) >= rules.OWNER_ONLY_OVER
            limit = f"Only an owner can decide an expense of ${rules.OWNER_ONLY_OVER} or more"
            raise InvoicingForbidden(limit if over else "You cannot decide an expense you submitted")
        reason = ""
        if not approve:
            reason = _text(note, "A reason", 3, 300)
        self._store.update_expense(
            expense_id, {"status": "approved" if approve else "rejected", "decided_by": user_id, "decided_at": self._now, "reject_reason": reason}
        )
        self._store.add_event("expense", expense_id, "Approved" if approve else "Rejected", reason, user_id)
        return "Expense approved" if approve else "Expense rejected"

    # budgets ------------------------------------------------------------------------

    def save_budgets(self, role: str, user_id: str, raw: object) -> str:
        if role != "owner":
            raise InvoicingForbidden("Only an owner can change budgets")
        if not isinstance(raw, list) or len(raw) > len(rules.CATEGORIES):
            raise InvoicingRejected("Send a list of budgets")
        wanted = _wanted_budgets(raw)
        for row in self._store.budgets():
            if row["category"] not in wanted:
                self._store.delete_budget(row["id"])
                self._store.add_event("budget", row["id"], "Budget removed", f"{row['category']}.", user_id)
        for category, (amount, alert) in wanted.items():
            budget_id, changed = self._store.upsert_budget(category, amount, alert)
            if changed:
                self._store.add_event("budget", budget_id, "Budget set", f"{category}: ${amount:,.2f} a month, alert at {alert}%.", user_id)
        return "Budgets saved"

    # compliance ---------------------------------------------------------------------

    def add_compliance(self, user_id: str, raw: dict) -> str:
        kind = str(raw.get("kind") or "other")
        if kind not in KINDS:
            raise InvoicingRejected("Choose tax, license, insurance or other")
        fields = {
            "title": _text(raw.get("title"), "A title", 2, 160),
            "kind": kind,
            "due_on": _day(raw.get("due_on"), "Due date"),
            "note": str(raw.get("note") or "").strip()[:300],
        }
        item_id = self._store.insert_compliance(fields, user_id)
        self._store.add_event("compliance", item_id, "Date added", f"{fields['title']}, due {fields['due_on'].isoformat()}.", user_id)
        return item_id

    def complete_compliance(self, user_id: str, item_id: str, done: bool) -> str:
        if not self._store.set_compliance_done(item_id, done):
            raise InvoicingNotFound("Reminder not found")
        self._store.add_event("compliance", item_id, "Marked done" if done else "Reopened", "", user_id)
        return "Marked done" if done else "Reopened"


def _wanted_budgets(raw: list) -> dict[str, tuple[float, int]]:
    wanted: dict[str, tuple[float, int]] = {}
    for item in raw:
        category = str(item.get("category") or "") if isinstance(item, dict) else ""
        if category not in rules.CATEGORIES:
            raise InvoicingRejected("Choose a category from the list")
        amount = _budget_amount(item.get("monthly_amount"))
        if amount > 0:
            wanted[category] = (amount, _alert(item.get("alert_at_pct")))
    return wanted


def _budget_amount(value: object) -> float:
    try:
        amount = round(float(value or 0), 2)
    except (TypeError, ValueError):
        raise InvoicingRejected("A budget must be a number") from None
    if amount < 0 or amount > 10_000_000:
        raise InvoicingRejected("A budget must be between 0 and 10,000,000")
    return amount


def _alert(value: object) -> int:
    try:
        pct = int(value if value is not None else 80)
    except (TypeError, ValueError):
        raise InvoicingRejected("The alert level must be a number") from None
    if pct < 50 or pct > 100:
        raise InvoicingRejected("The alert level must be between 50 and 100 percent")
    return pct
