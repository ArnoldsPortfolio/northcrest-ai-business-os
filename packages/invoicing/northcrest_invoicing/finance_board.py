"""Read side for expenses, budgets and compliance dates."""

from datetime import date

from northcrest_invoicing import bank, rules
from northcrest_invoicing.bank_actions import load_records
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

    def bank(self, role: str) -> dict:
        guard(role)
        rows = self._store.bank_lines()
        pool = load_records(self._store)
        labels = {(r["kind"], r["id"]): r["label"] for r in pool}
        taken = {(row["match_kind"], str(row["match_id"])) for row in rows if row["status"] == "matched"}
        items = [self._bank_row(row, pool, taken, labels) for row in rows]
        waiting = [item for item in items if item["status"] == "unmatched"]
        return {
            "items": items,
            "summary": {
                "matched": sum(1 for item in items if item["status"] == "matched"),
                "unmatched": len(waiting),
                "ignored": sum(1 for item in items if item["status"] == "ignored"),
                "unmatched_in": round(sum(item["amount"] for item in waiting if item["amount"] > 0), 2),
                "unmatched_out": round(-sum(item["amount"] for item in waiting if item["amount"] < 0), 2),
            },
        }

    @staticmethod
    def _bank_row(row: dict, pool: list[dict], taken: set, labels: dict) -> dict:
        amount = money(row["amount"])
        key = (row["match_kind"], str(row["match_id"])) if row["match_id"] else None
        choices = bank.options({"amount": amount, "posted_on": row["posted_on"]}, pool, taken) if row["status"] == "unmatched" else []
        return {
            "id": str(row["id"]),
            "posted_on": row["posted_on"],
            "description": row["description"],
            "amount": amount,
            "status": row["status"],
            "match_kind": row["match_kind"],
            "match_id": str(row["match_id"]) if row["match_id"] else None,
            "match_label": labels.get(key, "A record that is no longer listed") if key else "",
            "reason": row["match_reason"] or "",
            "by_person": row["matched_by"] is not None,
            "options": [{"kind": r["kind"], "id": r["id"], "label": r["label"], "amount": round(r["cents"] / 100, 2)} for r in choices],
        }
