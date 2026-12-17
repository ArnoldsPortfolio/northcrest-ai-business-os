"""Reads for the insights views, and the vendor list. Row security keeps every query inside the owner's company."""

from datetime import date, datetime

from psycopg import Connection

from northcrest_adapters.rows import plain_row


class PostgresInsights:
    def __init__(self, conn: Connection) -> None:
        self._conn = conn

    def _rows(self, sql: str, params: dict | None = None) -> list[dict]:
        return [dict(row) for row in self._conn.execute(sql, params or {}).fetchall()]

    def inbound_messages(self, limit: int) -> list[dict]:
        return self._rows(
            """
            SELECT m.id, m.body, m.channel, m.created_at, c.full_name AS contact_name
            FROM messages m
            LEFT JOIN conversations v ON v.id = m.conversation_id
            LEFT JOIN contacts c ON c.id = v.contact_id
            WHERE m.direction = 'inbound' AND m.deleted_at IS NULL AND NOT m.blocked
            ORDER BY m.created_at DESC
            LIMIT %(limit)s
            """,
            {"limit": limit},
        )

    def open_invoices(self) -> list[dict]:
        return self._rows(
            """
            SELECT i.id, i.balance_amount, i.due_on, c.full_name AS contact_name
            FROM invoices i LEFT JOIN contacts c ON c.id = i.contact_id
            WHERE i.deleted_at IS NULL AND i.status NOT IN ('draft', 'paid', 'void') AND i.balance_amount > 0
            """
        )

    def paid_since(self, since: datetime) -> float:
        row = self._conn.execute(
            "SELECT COALESCE(SUM(amount), 0) AS total FROM payments "
            "WHERE deleted_at IS NULL AND status IN ('succeeded', 'paid', 'completed') AND created_at >= %(s)s",
            {"s": since},
        ).fetchone()
        return float(row["total"]) if row else 0.0

    def open_leads(self) -> list[dict]:
        return self._rows(
            """
            SELECT l.id, l.problem, l.status, l.tier, l.updated_at, c.full_name AS contact_name
            FROM leads l LEFT JOIN contacts c ON c.id = l.contact_id
            WHERE l.deleted_at IS NULL AND l.status NOT IN ('won', 'lost', 'closed')
            """
        )

    def reviews(self) -> list[dict]:
        return self._rows(
            """
            SELECT r.id, r.private_rating, r.status, c.full_name AS contact_name
            FROM reviews r LEFT JOIN contacts c ON c.id = r.contact_id
            WHERE r.deleted_at IS NULL
            ORDER BY r.created_at DESC LIMIT 200
            """
        )

    def meeting_titles(self, start: datetime, end: datetime) -> list[str]:
        rows = self._rows(
            "SELECT title FROM team_meetings WHERE deleted_at IS NULL AND starts_at >= %(s)s AND starts_at < %(e)s ORDER BY starts_at LIMIT 10",
            {"s": start, "e": end},
        )
        return [str(row["title"]) for row in rows]

    def open_task_titles(self) -> list[str]:
        rows = self._rows("SELECT title FROM tasks WHERE deleted_at IS NULL AND status = 'open' ORDER BY due_at NULLS LAST, created_at LIMIT 10")
        return [str(row["title"]) for row in rows]

    def vendors(self) -> list[dict]:
        return self._rows(
            "SELECT id, name, category, contact_email, monthly_cost, contract_end, status, notes FROM vendors "
            "WHERE deleted_at IS NULL ORDER BY contract_end NULLS LAST, name"
        )

    def add_vendor(self, fields: dict) -> dict:
        row = self._conn.execute(
            """
            INSERT INTO vendors (tenant_id, name, category, contact_email, monthly_cost, contract_end, notes)
            VALUES (app_tenant(), %(name)s, %(category)s, %(contact_email)s, %(monthly_cost)s, %(contract_end)s, %(notes)s)
            RETURNING id, name, category, contact_email, monthly_cost, contract_end, status, notes
            """,
            fields,
        ).fetchone()
        return plain_row(row or {})

    def end_vendor(self, vendor_id: str) -> bool:
        row = self._conn.execute("UPDATE vendors SET status = 'ended' WHERE id = %(id)s AND deleted_at IS NULL RETURNING id", {"id": vendor_id}).fetchone()
        return row is not None


def clean_vendor(body: dict) -> tuple[dict, str]:
    """Returns the fields to save, or a reason in plain words."""
    name = str(body.get("name") or "").strip()
    if not name:
        return {}, "A vendor needs a name."
    end_text = str(body.get("contract_end") or "").strip()
    end: date | None = None
    if end_text:
        try:
            end = date.fromisoformat(end_text)
        except ValueError:
            return {}, "The contract end date should look like 2027-03-31."
    try:
        cost = float(body.get("monthly_cost") or 0)
    except (TypeError, ValueError):
        return {}, "Monthly cost should be a number."
    if cost < 0:
        return {}, "Monthly cost cannot be negative."
    return {
        "name": name[:120],
        "category": str(body.get("category") or "").strip()[:60],
        "contact_email": str(body.get("contact_email") or "").strip()[:200],
        "monthly_cost": cost,
        "contract_end": end,
        "notes": str(body.get("notes") or "").strip()[:500],
    }, ""
