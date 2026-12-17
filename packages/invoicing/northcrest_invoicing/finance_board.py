"""Read side for expenses, budgets and compliance dates."""

from datetime import date

from northcrest_invoicing import rules
from northcrest_invoicing.board import guard
from northcrest_invoicing.errors import InvoicingNotFound
from northcrest_invoicing.rules import money


class FinanceBoard:
    def __init__(self, store, today: date) -> None:
        self._store = store
        self._today = today

    @staticmethod
    def _expense_row(row: dict) -> dict:
        return {
            "id": str(row["id"]),
            "spent_on": row["spent_on"],
            "vendor": row["vendor"],
            "description": row["description"] or "",
            "amount": money(row["amount"]),
            "category": row["category"],
            "status": row["status"],
            "source": row["source"],
            "contact_id": str(row["contact_id"]) if row.get("contact_id") else None,
            "contact_name": row.get("contact_name") or "",
            "invoice_id": str(row["invoice_id"]) if row.get("invoice_id") else None,
            "invoice_number": row.get("invoice_number") or "",
            "submitted_by": row.get("submitter") or "",
            "decided_by": row.get("decider") or "",
            "decided_at": row.get("decided_at"),
            "reject_reason": row.get("reject_reason") or "",
            "owner_only": money(row["amount"]) >= rules.OWNER_ONLY_OVER,
        }

    def expenses(self, role: str) -> dict:
        guard(role)
        return {
            "items": [self._expense_row(row) for row in self._store.expenses()],
            "categories": list(rules.CATEGORIES),
            "owner_only_over": rules.OWNER_ONLY_OVER,
        }

    def expense(self, role: str, expense_id: str) -> dict:
        guard(role)
        row = self._store.expense(expense_id)
        if row is None:
            raise InvoicingNotFound("Expense not found")
        return {**self._expense_row(row), "receipt_text": row.get("receipt_text") or "", "events": self._store.events_for(expense_id)}

    def budgets(self, role: str) -> dict:
        guard(role)
        rows = self._store.budgets()
        return {"items": [{"category": r["category"], "monthly_amount": money(r["monthly_amount"]), "alert_at_pct": r["alert_at_pct"]} for r in rows]}

    def compliance(self, role: str) -> dict:
        guard(role)
        items = [{**row, "id": str(row["id"]), "done": row["done_at"] is not None, "done_at": row["done_at"]} for row in self._store.compliance_items()]
        return {"items": items, "today": self._today}
