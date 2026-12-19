"""Postgres adapter for the invoice desk. Tenant id comes from the session setting."""

import json
from datetime import date

from psycopg import Connection

_RECEIVABLE = """
SELECT i.id, i.number, i.title, i.status, i.total_amount, i.balance_amount, i.due_on, i.issued_on, i.sent_at, i.viewed_at, i.paid_at,
  i.contact_id, i.quote_id, i.recurring_id, i.owner_user_id, i.pay_link, i.dispute_reason, i.reminders_on,
  i.last_reminder_at, i.reminder_count, i.created_at,
  i.quickbooks_id, i.quickbooks_paid,
  c.full_name AS contact_name, c.email AS contact_email, c.phone AS contact_phone, u.full_name AS owner_name,
  (SELECT count(*) FROM payments p WHERE p.invoice_id = i.id AND p.deleted_at IS NULL AND p.status = 'failed') AS failed_payments
FROM invoices i
LEFT JOIN contacts c ON c.id = i.contact_id
LEFT JOIN users u ON u.id = i.owner_user_id
WHERE i.deleted_at IS NULL
"""

_PAYABLE = """
SELECT s.id, s.supplier_name, s.number, s.amount, s.due_on, s.received_on, s.status, s.source, s.approver_user_id, s.approved_at,
  s.scheduled_for, s.paid_on,
  s.po_number, s.spend_record_id, s.block_reason, s.cleared_flags, s.notes, s.category, s.discount_pct, s.discount_days, s.created_at,
  a.full_name AS approver_name
FROM supplier_invoices s
LEFT JOIN users a ON a.id = s.approver_user_id
WHERE s.deleted_at IS NULL
"""

_RECEIVABLE_COLUMNS = (
    "number", "title", "status", "total_amount", "balance_amount", "due_on", "issued_on", "sent_at", "viewed_at", "paid_at",
    "contact_id", "quote_id", "recurring_id", "owner_user_id", "pay_link", "pay_token", "quickbooks_id", "quickbooks_paid",
    "dispute_reason", "reminders_on", "last_reminder_at", "reminder_count",
)  # fmt: skip
_PAYABLE_COLUMNS = (
    "supplier_name", "number", "amount", "due_on", "status", "approver_user_id", "approved_at", "approved_by", "scheduled_for", "paid_on",
    "po_number", "spend_record_id", "block_reason", "cleared_flags", "notes", "category", "discount_pct", "discount_days",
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

    def company_name(self) -> str:
        row = self._one("SELECT name FROM tenants WHERE id = app_tenant() AND deleted_at IS NULL")
        return str(row["name"]) if row else ""

    def unsynced_receivables(self, limit: int) -> list[dict]:
        """Sent or paid invoices that QuickBooks has not been given yet, or whose payment it has not been given."""
        return self._rows(
            _RECEIVABLE + " AND i.status <> 'draft' AND (i.quickbooks_id IS NULL OR (i.status = 'paid' AND NOT i.quickbooks_paid)) "
            "ORDER BY i.created_at LIMIT %(limit)s",
            {"limit": limit},
        )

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
            INSERT INTO payments (tenant_id, invoice_id, amount, status, kind, method, note, received_on, external_id)
            VALUES (app_tenant(), %(invoice)s, %(amount)s, %(status)s, %(kind)s, %(method)s, %(note)s, %(received_on)s, %(external_id)s)
            ON CONFLICT (external_id) WHERE external_id IS NOT NULL DO NOTHING
            RETURNING id
            """,
            {"external_id": None, **fields, "invoice": invoice_id},
        ).fetchone()
        return str(row["id"]) if row else ""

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
              COALESCE(i.number, s.number, '') AS number, COALESCE(c.full_name, s.supplier_name, x.vendor, b.category, ci.title, bl.description, '') AS who
            FROM invoice_events e
            LEFT JOIN users u ON u.id = e.actor_user_id
            LEFT JOIN invoices i ON i.id = e.subject_id
            LEFT JOIN contacts c ON c.id = i.contact_id
            LEFT JOIN supplier_invoices s ON s.id = e.subject_id
            LEFT JOIN expenses x ON x.id = e.subject_id
            LEFT JOIN budgets b ON b.id = e.subject_id
            LEFT JOIN compliance_items ci ON ci.id = e.subject_id
            LEFT JOIN bank_lines bl ON bl.id = e.subject_id
            ORDER BY e.created_at DESC LIMIT %(n)s
            """,
            {"n": limit},
        )

    # expenses, budgets, compliance ------------------------------------------------------------

    _EXPENSE = """
        SELECT x.id, x.spent_on, x.vendor, x.description, x.amount, x.category, x.status, x.source, x.receipt_text, x.contact_id, x.invoice_id,
          x.submitted_by, x.decided_by, x.decided_at, x.reject_reason, x.created_at,
          c.full_name AS contact_name, i.number AS invoice_number, u.full_name AS submitter, d.full_name AS decider
        FROM expenses x
        LEFT JOIN contacts c ON c.id = x.contact_id
        LEFT JOIN invoices i ON i.id = x.invoice_id
        LEFT JOIN users u ON u.id = x.submitted_by
        LEFT JOIN users d ON d.id = x.decided_by
        WHERE x.deleted_at IS NULL
    """

    def expenses(self) -> list[dict]:
        return self._rows(self._EXPENSE + " ORDER BY x.spent_on DESC, x.created_at DESC LIMIT 500")

    def expense(self, expense_id: str) -> dict | None:
        return self._one(self._EXPENSE + " AND x.id = %(id)s", {"id": expense_id})

    def insert_expense(self, fields: dict) -> str:
        columns = list(fields)
        marks = ", ".join(f"%({name})s" for name in columns)
        row = self._conn.execute(
            f"INSERT INTO expenses (tenant_id, {', '.join(columns)}) VALUES (app_tenant(), {marks}) RETURNING id",  # noqa: S608
            fields,
        ).fetchone()
        return str((row or {})["id"])

    def update_expense(self, expense_id: str, fields: dict) -> None:
        sets = ", ".join(f"{name} = %({name})s" for name in fields)
        self._conn.execute(f"UPDATE expenses SET {sets}, updated_at = now() WHERE id = %(id)s AND deleted_at IS NULL", {**fields, "id": expense_id})  # noqa: S608

    def budgets(self) -> list[dict]:
        return self._rows("SELECT id, category, monthly_amount, alert_at_pct FROM budgets ORDER BY category")

    def upsert_budget(self, category: str, amount: float, alert: int) -> tuple[str, bool]:
        before = self._one("SELECT id, monthly_amount, alert_at_pct FROM budgets WHERE category = %(c)s", {"c": category})
        row = self._conn.execute(
            """
            INSERT INTO budgets (tenant_id, category, monthly_amount, alert_at_pct) VALUES (app_tenant(), %(c)s, %(a)s, %(p)s)
            ON CONFLICT (tenant_id, category) DO UPDATE SET monthly_amount = EXCLUDED.monthly_amount, alert_at_pct = EXCLUDED.alert_at_pct, updated_at = now()
            RETURNING id
            """,
            {"c": category, "a": amount, "p": alert},
        ).fetchone()
        changed = before is None or float(before["monthly_amount"]) != amount or before["alert_at_pct"] != alert
        return str((row or {})["id"]), changed

    def delete_budget(self, budget_id: str) -> None:
        self._conn.execute("DELETE FROM budgets WHERE id = %(id)s", {"id": budget_id})

    def compliance_items(self) -> list[dict]:
        return self._rows("SELECT id, title, kind, due_on, note, done_at FROM compliance_items WHERE deleted_at IS NULL ORDER BY due_on, created_at LIMIT 200")

    def insert_compliance(self, fields: dict, user_id: str) -> str:
        row = self._conn.execute(
            """
            INSERT INTO compliance_items (tenant_id, title, kind, due_on, note, created_by)
            VALUES (app_tenant(), %(title)s, %(kind)s, %(due_on)s, %(note)s, %(u)s) RETURNING id
            """,
            {**fields, "u": user_id},
        ).fetchone()
        return str((row or {})["id"])

    def set_compliance_done(self, item_id: str, done: bool) -> bool:
        result = self._conn.execute(
            "UPDATE compliance_items SET done_at = CASE WHEN %(d)s THEN now() ELSE NULL END WHERE id = %(id)s AND deleted_at IS NULL",
            {"d": done, "id": item_id},
        )
        return result.rowcount > 0

    # bank lines -----------------------------------------------------------------------------

    def bank_lines(self) -> list[dict]:
        return self._rows(
            "SELECT id, posted_on, description, amount, status, match_kind, match_id, match_reason, matched_by, matched_at, created_at "
            "FROM bank_lines WHERE deleted_at IS NULL ORDER BY posted_on DESC, created_at DESC LIMIT 1000"
        )

    def bank_line(self, line_id: str) -> dict | None:
        return self._one(
            "SELECT id, posted_on, description, amount, status, match_kind, match_id, match_reason, matched_by, matched_at "
            "FROM bank_lines WHERE id = %(id)s AND deleted_at IS NULL",
            {"id": line_id},
        )

    def insert_bank_line(self, fields: dict, user_id: str) -> str:
        row = self._conn.execute(
            """
            INSERT INTO bank_lines (tenant_id, posted_on, description, amount, status, match_kind, match_id, match_reason, matched_by, matched_at, imported_by)
            VALUES (app_tenant(), %(posted_on)s, %(description)s, %(amount)s, %(status)s, %(match_kind)s, %(match_id)s, %(match_reason)s, NULL,
              CASE WHEN %(status)s = 'matched' THEN now() END, %(u)s) RETURNING id
            """,
            {**fields, "u": user_id},
        ).fetchone()
        return str((row or {})["id"])

    def update_bank_line(self, line_id: str, fields: dict) -> None:
        sets = ", ".join(f"{name} = %({name})s" for name in fields)
        self._conn.execute(f"UPDATE bank_lines SET {sets} WHERE id = %(id)s AND deleted_at IS NULL", {**fields, "id": line_id})  # noqa: S608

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
