"""Postgres adapter for the invoice desk. Tenant id comes from the session setting."""

import json
from datetime import date

from psycopg import Connection

_RECEIVABLE = """
SELECT i.id, i.number, i.title, i.status, i.total_amount, i.balance_amount, i.due_on, i.issued_on, i.sent_at, i.viewed_at, i.paid_at,
  i.contact_id, i.quote_id, i.recurring_id, i.owner_user_id, i.pay_link, i.dispute_reason, i.reminders_on,
  i.last_reminder_at, i.reminder_count, i.created_at,
  c.full_name AS contact_name, c.email AS contact_email, u.full_name AS owner_name,
  (SELECT count(*) FROM payments p WHERE p.invoice_id = i.id AND p.deleted_at IS NULL AND p.status = 'failed') AS failed_payments
FROM invoices i
LEFT JOIN contacts c ON c.id = i.contact_id
LEFT JOIN users u ON u.id = i.owner_user_id
WHERE i.deleted_at IS NULL
"""

_PAYABLE = """
SELECT s.id, s.supplier_name, s.number, s.amount, s.due_on, s.received_on, s.status, s.source, s.approver_user_id, s.approved_at,
  s.scheduled_for, s.paid_on, s.po_number, s.spend_record_id, s.block_reason, s.cleared_flags, s.notes, s.created_at,
  a.full_name AS approver_name
FROM supplier_invoices s
LEFT JOIN users a ON a.id = s.approver_user_id
WHERE s.deleted_at IS NULL
"""

_RECEIVABLE_COLUMNS = (
    "number", "title", "status", "total_amount", "balance_amount", "due_on", "issued_on", "sent_at", "viewed_at", "paid_at",
    "contact_id", "quote_id", "recurring_id", "owner_user_id", "pay_link", "dispute_reason", "reminders_on", "last_reminder_at", "reminder_count",
)  # fmt: skip
_PAYABLE_COLUMNS = (
    "supplier_name", "number", "amount", "due_on", "status", "approver_user_id", "approved_at", "approved_by", "scheduled_for", "paid_on",
    "po_number", "spend_record_id", "block_reason", "cleared_flags", "notes",
)  # fmt: skip


class InvoicingStore:
    """One query per method. Row-level security hides other tenants."""

    def __init__(self, conn: Connection) -> None:
        self._conn = conn

    def _rows(self, sql: str, params: dict | None = None) -> list[dict]:
        return [dict(row) for row in self._conn.execute(sql, params or {}).fetchall()]

    def _one(self, sql: str, params: dict | None = None) -> dict | None:
        row = self._conn.execute(sql, params or {}).fetchone()
        return dict(row) if row else None

    def receivables(self) -> list[dict]:
        return self._rows(_RECEIVABLE + " ORDER BY i.due_on NULLS LAST, i.created_at DESC LIMIT 500")

    def receivable(self, invoice_id: str) -> dict | None:
        return self._one(_RECEIVABLE + " AND i.id = %(id)s", {"id": invoice_id})

    def payments_for(self, invoice_id: str) -> list[dict]:
        return self._rows(
            """
            SELECT id, amount, status, kind, method, note, received_on, created_at
            FROM payments WHERE invoice_id = %(id)s AND deleted_at IS NULL ORDER BY created_at DESC
            """,
            {"id": invoice_id},
        )

    def paid_between(self, start: date, end: date) -> list[dict]:
        return self._rows(
            """
            SELECT p.id, p.amount, p.invoice_id, COALESCE(p.received_on, p.created_at::date) AS day
            FROM payments p
            WHERE p.deleted_at IS NULL AND p.invoice_id IS NOT NULL AND p.status IN ('succeeded', 'paid', 'completed')
              AND COALESCE(p.received_on, p.created_at::date) BETWEEN %(s)s AND %(e)s
            """,
            {"s": start, "e": end},
        )

    def unmatched_payments(self) -> list[dict]:
        return self._rows(
            """
            SELECT id, amount, status, method, note, provider_ref, COALESCE(received_on, created_at::date) AS received_on, created_at
            FROM payments
            WHERE deleted_at IS NULL AND invoice_id IS NULL AND status IN ('succeeded', 'paid', 'completed')
            ORDER BY created_at DESC LIMIT 50
            """
        )

    def unmatched_payment(self, payment_id: str) -> dict | None:
        return self._one(
            "SELECT id, amount FROM payments WHERE id = %(id)s AND deleted_at IS NULL AND invoice_id IS NULL FOR UPDATE",
            {"id": payment_id},
        )

    def attach_payment(self, payment_id: str, invoice_id: str) -> None:
        self._conn.execute("UPDATE payments SET invoice_id = %(i)s WHERE id = %(p)s", {"i": invoice_id, "p": payment_id})

    def add_payment(self, invoice_id: str, fields: dict) -> str:
        row = self._conn.execute(
            """
            INSERT INTO payments (tenant_id, invoice_id, amount, status, kind, method, note, received_on)
            VALUES (app_tenant(), %(invoice)s, %(amount)s, %(status)s, %(kind)s, %(method)s, %(note)s, %(received_on)s)
            RETURNING id
            """,
            {**fields, "invoice": invoice_id},
        ).fetchone()
        return str((row or {})["id"])

    def insert_receivable(self, fields: dict) -> str:
        columns = [name for name in _RECEIVABLE_COLUMNS if name in fields]
        marks = ", ".join(f"%({name})s" for name in columns)
        row = self._conn.execute(
            f"INSERT INTO invoices (tenant_id, {', '.join(columns)}) VALUES (app_tenant(), {marks}) RETURNING id",  # noqa: S608 - names come from a fixed list
            fields,
        ).fetchone()
        return str((row or {})["id"])

    def update_receivable(self, invoice_id: str, fields: dict) -> None:
        columns = [name for name in _RECEIVABLE_COLUMNS if name in fields]
        if not columns:
            return
        sets = ", ".join(f"{name} = %({name})s" for name in columns)
        self._conn.execute(f"UPDATE invoices SET {sets} WHERE id = %(id)s AND deleted_at IS NULL", {**fields, "id": invoice_id})  # noqa: S608

    def next_number(self, prefix: str) -> str:
        row = self._conn.execute("SELECT count(*) AS n FROM invoices WHERE number LIKE %(like)s", {"like": f"{prefix}-%"}).fetchone()
        return f"{prefix}-{int((row or {})['n']) + 1001}"

    def payables(self) -> list[dict]:
        return self._rows(_PAYABLE + " ORDER BY s.due_on NULLS LAST, s.created_at DESC LIMIT 500")

    def payable(self, payable_id: str) -> dict | None:
        return self._one(_PAYABLE + " AND s.id = %(id)s", {"id": payable_id})

    def insert_payable(self, fields: dict) -> str:
        columns = [name for name in _PAYABLE_COLUMNS if name in fields] + ["source"]
        marks = ", ".join(f"%({name})s" for name in columns)
        row = self._conn.execute(
            f"INSERT INTO supplier_invoices (tenant_id, {', '.join(columns)}) VALUES (app_tenant(), {marks}) RETURNING id",  # noqa: S608
            {"source": "manual", **fields},
        ).fetchone()
        return str((row or {})["id"])

    def update_payable(self, payable_id: str, fields: dict) -> None:
        columns = [name for name in _PAYABLE_COLUMNS if name in fields]
        if not columns:
            return
        sets = ", ".join(f"{name} = %({name})s" for name in columns)
        self._conn.execute(f"UPDATE supplier_invoices SET {sets} WHERE id = %(id)s AND deleted_at IS NULL", {**fields, "id": payable_id})  # noqa: S608

    def spend_records(self) -> list[dict]:
        return self._rows(
            "SELECT id, kind, supplier_name, number, amount, spent_on FROM spend_records WHERE deleted_at IS NULL ORDER BY spent_on DESC LIMIT 300"
        )

    def add_event(self, kind: str, subject_id: str, event: str, detail: str, user_id: str | None, automated: bool = False) -> None:
        self._conn.execute(
            """
            INSERT INTO invoice_events (tenant_id, subject_kind, subject_id, event, detail, actor_user_id, automated)
            VALUES (app_tenant(), %(kind)s, %(id)s, %(event)s, %(detail)s, %(user)s, %(auto)s)
            """,
            {"kind": kind, "id": subject_id, "event": event, "detail": detail, "user": user_id, "auto": automated},
        )

    def events_for(self, subject_id: str) -> list[dict]:
        return self._rows(
            """
            SELECT e.event, e.detail, e.automated, e.created_at, u.full_name AS actor
            FROM invoice_events e LEFT JOIN users u ON u.id = e.actor_user_id
            WHERE e.subject_id = %(id)s ORDER BY e.created_at DESC LIMIT 30
            """,
            {"id": subject_id},
        )

    def recent_events(self, limit: int) -> list[dict]:
        return self._rows(
            """
            SELECT e.event, e.detail, e.automated, e.created_at, e.subject_kind AS kind, e.subject_id AS subject_id, u.full_name AS actor,
              COALESCE(i.number, s.number, '') AS number, COALESCE(c.full_name, s.supplier_name, '') AS who
            FROM invoice_events e
            LEFT JOIN users u ON u.id = e.actor_user_id
            LEFT JOIN invoices i ON i.id = e.subject_id
            LEFT JOIN contacts c ON c.id = i.contact_id
            LEFT JOIN supplier_invoices s ON s.id = e.subject_id
            ORDER BY e.created_at DESC LIMIT %(n)s
            """,
            {"n": limit},
        )

    def recurring(self) -> list[dict]:
        return self._rows(
            """
            SELECT r.id, r.contact_id, r.title, r.amount, r.cadence, r.next_on, r.net_days, r.active, c.full_name AS contact_name
            FROM recurring_invoices r LEFT JOIN contacts c ON c.id = r.contact_id
            WHERE r.deleted_at IS NULL ORDER BY r.next_on
            """
        )

    def insert_recurring(self, fields: dict, user_id: str) -> str:
        row = self._conn.execute(
            """
            INSERT INTO recurring_invoices (tenant_id, contact_id, title, amount, cadence, next_on, net_days, created_by)
            VALUES (app_tenant(), %(contact_id)s, %(title)s, %(amount)s, %(cadence)s, %(next_on)s, %(net_days)s, %(user)s)
            RETURNING id
            """,
            {**fields, "user": user_id},
        ).fetchone()
        return str((row or {})["id"])

    def update_recurring(self, recurring_id: str, fields: dict) -> bool:
        result = self._conn.execute(
            "UPDATE recurring_invoices SET active = COALESCE(%(active)s, active), next_on = COALESCE(%(next_on)s, next_on) "
            "WHERE id = %(id)s AND deleted_at IS NULL",
            {"active": fields.get("active"), "next_on": fields.get("next_on"), "id": recurring_id},
        )
        return bool(result.rowcount)

    def settings(self) -> dict:
        row = self._conn.execute("SELECT config FROM invoice_settings WHERE tenant_id = app_tenant()").fetchone()
        return dict(row["config"]) if row else {}

    def save_settings(self, config: dict) -> None:
        self._conn.execute(
            """
            INSERT INTO invoice_settings (tenant_id, config) VALUES (app_tenant(), %(c)s::jsonb)
            ON CONFLICT (tenant_id) DO UPDATE SET config = EXCLUDED.config, updated_at = now()
            """,
            {"c": json.dumps(config, default=str)},
        )

    def contacts(self) -> list[dict]:
        return self._rows("SELECT id, full_name, email FROM contacts WHERE deleted_at IS NULL ORDER BY full_name LIMIT 200")

    def billable_quotes(self) -> list[dict]:
        return self._rows(
            """
            SELECT q.id, q.title, q.total_amount, q.contact_id, c.full_name AS contact_name
            FROM quotes q LEFT JOIN contacts c ON c.id = q.contact_id
            WHERE q.deleted_at IS NULL AND q.status IN ('accepted', 'approved')
              AND NOT EXISTS (SELECT 1 FROM invoices i WHERE i.quote_id = q.id AND i.deleted_at IS NULL)
            ORDER BY q.created_at DESC LIMIT 50
            """
        )

    def quote(self, quote_id: str) -> dict | None:
        return self._one("SELECT id, title, total_amount, contact_id FROM quotes WHERE id = %(id)s AND deleted_at IS NULL", {"id": quote_id})

    def people(self) -> list[dict]:
        return self._rows("SELECT id, full_name, role FROM users WHERE deleted_at IS NULL AND role IN ('owner', 'dispatcher') ORDER BY full_name")

    def user_name(self, user_id: str | None) -> str:
        if not user_id:
            return ""
        row = self._conn.execute("SELECT full_name FROM users WHERE id = %(id)s", {"id": user_id}).fetchone()
        return str(row["full_name"]) if row else ""
