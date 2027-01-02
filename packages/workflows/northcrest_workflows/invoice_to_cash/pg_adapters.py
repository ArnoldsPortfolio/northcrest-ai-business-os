"""Postgres adapter for invoice_to_cash: one `PgLedger` desk.

An invoice is an `invoices` row: status, total, balance, due date, sent and paid times, contact and job are real columns; the rest (lines,
bill-to, terms, paid amount) is in `invoices.doc`. A payment is a `payments` row keyed by the payer's payment id, so the same payment never
posts twice. A revision after sending is a new invoice that points at the old one, which is kept and marked superseded. Credits, late fees,
write-offs and payment plans change the ledger only.

Nothing here moves real money. Charging a card, refunding, and paying a vendor raise `NotConnected` until a payment provider is wired in, so
an approved step fails where a person can see it instead of pretending. Other gaps: a job's labor, parts and fees come from `job_work.data`
(set by the office or technician); the signed estimate is an accepted quote; a change order adds its amount to the expected total; a
customer's tax-exempt certificate and jurisdiction are not stored (everyone is "home"); the tax rate and holidays come from company
settings; the customer update-card link is a placeholder on the public base URL.
"""

import copy
import json
import os
from datetime import UTC, datetime

from psycopg import Connection

from northcrest_workflows.errors import WorkflowRejected

_SELECT = "SELECT id, status, total_amount, balance_amount, version, supersedes, doc FROM invoices WHERE deleted_at IS NULL"
_TO_DB = {"partial": "partially_paid"}
_FROM_DB = {"partially_paid": "partial"}


class NotConnected(WorkflowRejected):
    """Raised when a step would move money and no payment provider is connected."""


def _base() -> str:
    return os.environ.get("PUBLIC_BASE_URL", "").strip().rstrip("/") or "https://pay.example.com"


def _day(value):
    return datetime.fromisoformat(value.replace("Z", "+00:00")).date() if value else None


class PgLedger:
    def __init__(self, conn: Connection) -> None:
        self._conn = conn

    # --- jobs, customers, estimates, settings ----------------------------------------------------------------------------------

    def job(self, job_id: str) -> dict:
        row = self._conn.execute(
            "SELECT j.updated_at, j.status, w.data FROM jobs j LEFT JOIN job_work w ON w.job_id = j.id WHERE j.id = %(j)s", {"j": job_id}
        ).fetchone()
        if row is None:
            raise KeyError(job_id)
        data = row["data"] or {}
        return {
            "labor": data.get("labor", 0),
            "parts": data.get("parts", 0),
            "fees": data.get("fees", 0),
            "blocked_by": list(data.get("blocked_by", [])),
            "completed_at": row["updated_at"].astimezone(UTC).isoformat() if row["status"] == "completed" else "",
        }

    def customer(self, customer_id: str) -> dict:
        row = self._conn.execute("SELECT id, full_name, phone FROM contacts WHERE id = %(c)s AND deleted_at IS NULL", {"c": customer_id}).fetchone()
        if row is None:
            raise KeyError(customer_id)
        phone = "".join(ch for ch in str(row["phone"] or "") if ch.isdigit())[-10:]
        return {"id": str(row["id"]), "name": row["full_name"] or "", "phone": phone, "jurisdiction": "home"}

    def _config(self, key: str, default):
        row = self._conn.execute("SELECT config->%(k)s AS v FROM tenants WHERE id = app_tenant()", {"k": key}).fetchone()
        value = (row or {}).get("v")
        return default if value is None else value

    def tax_rate(self, jurisdiction: str) -> float:
        return float(self._config("tax_rate", 0.08))

    def holidays(self) -> list[str]:
        return list(self._config("holidays", []))

    def estimate_for(self, job_id: str) -> dict | None:
        row = self._conn.execute(
            "SELECT total_amount FROM quotes WHERE status = 'accepted' AND deleted_at IS NULL AND doc->>'job_id' = %(j)s "
            "ORDER BY version DESC, created_at DESC LIMIT 1",
            {"j": job_id},
        ).fetchone()
        if row is None:
            return None
        changes = self._conn.execute("SELECT data FROM job_records WHERE kind = 'change_order' AND job_id = %(j)s", {"j": job_id}).fetchall()
        return {"total": float(row["total_amount"]), "change_orders": [{"total": float(c["data"].get("amount") or 0)} for c in changes]}

    # --- invoices --------------------------------------------------------------------------------------------------------------

    def _view(self, row: dict) -> dict:
        doc = dict(row["doc"])
        return {
            **doc,
            "id": str(row["id"]),
            "status": _FROM_DB.get(row["status"], row["status"]),
            "total": float(row["total_amount"]),
            "balance": float(row["balance_amount"]),
            "version": row["version"],
        }

    def invoice(self, inv_id: str) -> dict:
        row = self._conn.execute(f"{_SELECT} AND id = %(i)s", {"i": inv_id}).fetchone()  # noqa: S608
        if row is None:
            raise KeyError(inv_id)
        return self._view(row)

    def invoices(self) -> list[dict]:
        return [self._view(r) for r in self._conn.execute(f"{_SELECT} ORDER BY created_at").fetchall()]  # noqa: S608

    def _insert(self, doc: dict, version: int, supersedes: str | None) -> str:
        row = self._conn.execute(
            """
            INSERT INTO invoices (tenant_id, contact_id, job_id, title, status, total_amount, balance_amount, doc, version, supersedes, reminders_on)
            VALUES (app_tenant(), %(c)s, %(j)s, %(t)s, %(s)s, %(a)s, %(b)s, %(d)s::jsonb, %(v)s, %(p)s, false) RETURNING id
            """,
            {
                "c": doc["customer"]["id"],
                "j": doc.get("job_id") or None,
                "t": f"Invoice for {doc.get('kind', 'final')} billing"[:200],
                "s": _TO_DB.get(doc["status"], doc["status"]),
                "a": doc["total"],
                "b": doc["balance"],
                "d": json.dumps(doc, default=str),
                "v": version,
                "p": supersedes,
            },
        ).fetchone()
        return str(row["id"])

    def _once(self, kind: str, key: str, make) -> str:
        row = self._conn.execute("SELECT data FROM job_records WHERE kind = %(k)s AND idem_key = %(i)s", {"k": kind, "i": key}).fetchone()
        if row:
            return row["data"]["id"]
        new_id = make()
        self._record(kind, key, {"id": new_id})
        return new_id

    def _record(self, kind: str, key: str, data: dict, job_id: str | None = None) -> None:
        self._conn.execute(
            "INSERT INTO job_records (tenant_id, job_id, kind, idem_key, data) VALUES (app_tenant(), %(j)s, %(k)s, %(i)s, %(d)s::jsonb) ON CONFLICT DO NOTHING",
            {"j": job_id, "k": kind, "i": key, "d": json.dumps(data, default=str)},
        )

    def create_invoice(self, record: dict, key: str) -> str:
        return self._once("invoice_create", key, lambda: self._insert({k: v for k, v in record.items() if k != "id"}, 1, None))

    def update_invoice(self, inv_id: str, fields: dict) -> None:
        doc = {k: v for k, v in self.invoice(inv_id).items() if k not in ("id", "version")}
        doc.update(copy.deepcopy(fields))
        self._conn.execute(
            """
            UPDATE invoices SET doc = %(d)s::jsonb, status = %(s)s, total_amount = %(a)s, balance_amount = %(b)s, due_on = %(due)s, sent_at = %(sent)s,
                   paid_at = %(paid)s, pay_link = %(l)s, updated_at = now() WHERE id = %(i)s
            """,
            {
                "d": json.dumps(doc, default=str),
                "s": _TO_DB.get(doc["status"], doc["status"]),
                "a": doc["total"],
                "b": doc["balance"],
                "due": _day(doc.get("due")),
                "sent": doc.get("sent_at") or None,
                "paid": doc.get("paid_at") or None,
                "l": doc.get("link"),
                "i": inv_id,
            },
        )

    def link(self, inv_id: str) -> str:
        return f"{_base()}/i/{inv_id}"

    def revise_invoice(self, inv_id: str, changes: dict, key: str) -> str:
        def make() -> str:
            old = self.invoice(inv_id)
            if old["status"] == "draft":
                self.update_invoice(inv_id, changes)
                return inv_id
            total = changes.get("total", old["total"])
            doc = {k: v for k, v in old.items() if k not in ("id", "version", "superseded_by")} | changes
            doc |= {"total": total, "balance": round(total - old["paid"], 2), "supersedes": inv_id}
            new_id = self._insert(doc, old["version"] + 1, inv_id)
            self.update_invoice(inv_id, {"status": "superseded", "superseded_by": new_id})
            return new_id

        return self._once("invoice_revise", key, make)

    # --- payments, credits, fees -----------------------------------------------------------------------------------------------

    def has_payment(self, payment_id: str) -> bool:
        return self._conn.execute("SELECT 1 FROM payments WHERE external_id = %(p)s", {"p": payment_id}).fetchone() is not None

    def record_payment(self, inv_id: str, payment_id: str, amount: float, new: dict, at: str) -> None:
        self._conn.execute(
            "INSERT INTO payments (tenant_id, invoice_id, amount, status, method, kind, external_id, received_on) "
            "VALUES (app_tenant(), %(i)s, %(a)s, 'succeeded', 'other', 'payment', %(p)s, %(d)s)",
            {"i": inv_id, "a": amount, "p": payment_id, "d": _day(at)},
        )
        self.update_invoice(inv_id, {**new, **({"paid_at": at} if new["status"] == "paid" else {})})

    def hold_payment(self, inv_id: str, payment: dict, problem: str) -> None:
        self._record("held_payment", payment["payment_id"], {"invoice_id": inv_id, "amount": payment["amount"], "problem": problem})

    def credit(self, inv_id: str, amount: float, key: str) -> None:
        inv = self.invoice(inv_id)
        if self._new("invoice_credit", key, {"invoice_id": inv_id, "amount": amount}):
            self.update_invoice(inv_id, {"balance": round(inv["balance"] - amount, 2)})

    def write_off(self, inv_id: str, key: str) -> float:
        inv = self.invoice(inv_id)
        if self._new("invoice_write_off", key, {"invoice_id": inv_id, "amount": inv["balance"]}):
            self.update_invoice(inv_id, {"status": "written_off", "balance": 0.0, "written_off": inv["balance"]})
            return inv["balance"]
        return float(
            self._conn.execute("SELECT data FROM job_records WHERE kind = 'invoice_write_off' AND idem_key = %(k)s", {"k": key}).fetchone()["data"]["amount"]
        )

    def add_fee(self, inv_id: str, fee: float, key: str) -> None:
        inv = self.invoice(inv_id)
        if self._new("late_fee", key, {"invoice_id": inv_id, "fee": fee}):
            self.update_invoice(inv_id, {"total": round(inv["total"] + fee, 2), "balance": round(inv["balance"] + fee, 2)})

    def set_payment_plan(self, inv_id: str, installments: list, key: str) -> None:
        self._record("payment_plan", key, {"invoice_id": inv_id, "installments": installments})

    def _new(self, kind: str, key: str, data: dict) -> bool:
        """True the first time a key is used, so a retried step cannot credit, charge a fee or write off twice."""
        row = self._conn.execute(
            "INSERT INTO job_records (tenant_id, kind, idem_key, data) VALUES (app_tenant(), %(k)s, %(i)s, %(d)s::jsonb) ON CONFLICT DO NOTHING RETURNING id",
            {"k": kind, "i": key, "d": json.dumps(data, default=str)},
        ).fetchone()
        return row is not None

    # --- money that leaves or is charged: not connected ------------------------------------------------------------------------

    def refund(self, inv_id: str, amount: float, payment_id: str, key: str) -> None:
        raise NotConnected("Refunds are not connected to a payment provider yet")

    def charge_invoice(self, inv_id: str, amount: float, key: str, at: str) -> None:
        raise NotConnected("Card charging is not connected to a payment provider yet")

    def charge_plan(self, plan_id: str, amount: float, key: str) -> bool:
        raise NotConnected("Card charging is not connected to a payment provider yet")

    def pay_vendor(self, vendor_id: str, amount: float, key: str) -> None:
        raise NotConnected("Vendor payments are not connected to a bank yet")

    def submit_chargeback_response(self, inv_id: str, evidence: list, key: str) -> None:
        self._record("chargeback_response", key, {"invoice_id": inv_id, "evidence": evidence})  # an evidence pack a person submits to the processor

    # --- recurring plans, vendors, disputes ------------------------------------------------------------------------------------

    def plan(self, plan_id: str) -> dict:
        row = self._conn.execute("SELECT contact_id FROM recurring_invoices WHERE id = %(p)s AND deleted_at IS NULL", {"p": plan_id}).fetchone()
        if row is None:
            raise KeyError(plan_id)
        return {"id": plan_id, "customer": self.customer(str(row["contact_id"])), "update_link": f"{_base()}/card/{plan_id}"}

    def vendor(self, vendor_id: str) -> dict:
        row = self._conn.execute("SELECT id, bank_account_ref FROM vendors WHERE id = %(v)s AND deleted_at IS NULL", {"v": vendor_id}).fetchone()
        if row is None:
            raise KeyError(vendor_id)
        return {"id": str(row["id"]), "bank_account": row["bank_account_ref"]}

    def suppressed(self, customer_id: str) -> bool:
        return self._conn.execute("SELECT 1 FROM job_records WHERE kind = 'suppress' AND idem_key = %(c)s", {"c": customer_id}).fetchone() is not None

    def disputed(self, inv_id: str) -> bool:
        row = self._conn.execute("SELECT dispute_reason FROM invoices WHERE id = %(i)s", {"i": inv_id}).fetchone()
        return bool(row and row["dispute_reason"])

    def set_dispute(self, inv_id: str, customer_id: str, reason: str) -> None:
        self._conn.execute("UPDATE invoices SET dispute_reason = %(r)s WHERE id = %(i)s", {"r": reason or "disputed", "i": inv_id})
        self._record("suppress", customer_id, {"reason": "dispute"})

    def stop_customer(self, customer_id: str, notice: str) -> None:
        self._record("suppress", customer_id, {"reason": notice})
