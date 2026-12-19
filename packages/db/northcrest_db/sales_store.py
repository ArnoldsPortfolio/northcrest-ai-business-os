"""Sales rows for the session tenant. The tenant id comes from the session setting."""

from psycopg import Connection

_LEADS = """
SELECT
  l.id, l.stage, l.status, l.source, l.campaign, l.lost_reason,
  l.created_at, l.contacted_at, l.quoted_at, l.closed_at, l.assigned_user_id,
  c.full_name, c.phone, c.email,
  u.full_name AS owner_name,
  linked.total AS linked_total,
  loose.total AS loose_total,
  inv.total_amount AS invoice_total,
  inv.balance_amount
FROM leads l
LEFT JOIN contacts c ON c.id = l.contact_id AND c.deleted_at IS NULL
LEFT JOIN users u ON u.id = l.assigned_user_id AND u.deleted_at IS NULL
LEFT JOIN LATERAL (
  SELECT SUM(total_amount) AS total
  FROM quotes
  WHERE lead_id = l.id AND deleted_at IS NULL
) linked ON true
LEFT JOIN LATERAL (
  SELECT SUM(total_amount) AS total
  FROM quotes
  WHERE contact_id = l.contact_id AND lead_id IS NULL AND deleted_at IS NULL
) loose ON true
LEFT JOIN LATERAL (
  SELECT SUM(total_amount) AS total_amount, SUM(balance_amount) AS balance_amount
  FROM invoices
  WHERE contact_id = l.contact_id AND deleted_at IS NULL
) inv ON true
WHERE l.deleted_at IS NULL
ORDER BY l.created_at DESC
LIMIT 200
"""

_CUSTOMERS_CORE = """
SELECT c.id
FROM contacts c
WHERE c.deleted_at IS NULL AND (
  c.import_batch_id IS NOT NULL
  OR EXISTS (SELECT 1 FROM leads l WHERE l.contact_id = c.id AND l.deleted_at IS NULL AND l.stage = 'won')
  OR EXISTS (SELECT 1 FROM invoices i WHERE i.contact_id = c.id AND i.deleted_at IS NULL AND i.status <> 'draft')
  OR EXISTS (SELECT 1 FROM jobs j WHERE j.contact_id = c.id AND j.deleted_at IS NULL)
)
"""

_CUSTOMERS = """
SELECT c.id, c.full_name, c.email, c.phone, c.created_at,
       (SELECT count(*) FROM jobs j WHERE j.contact_id = c.id AND j.deleted_at IS NULL) AS job_count,
       (SELECT coalesce(sum(i.total_amount), 0) FROM invoices i
         WHERE i.contact_id = c.id AND i.deleted_at IS NULL AND i.status <> 'draft') AS invoiced,
       (SELECT coalesce(sum(i.balance_amount), 0) FROM invoices i
         WHERE i.contact_id = c.id AND i.deleted_at IS NULL AND i.status NOT IN ('draft', 'paid')) AS outstanding,
       greatest(
         (SELECT max(j.created_at) FROM jobs j WHERE j.contact_id = c.id AND j.deleted_at IS NULL),
         (SELECT max(i.created_at) FROM invoices i WHERE i.contact_id = c.id AND i.deleted_at IS NULL AND i.status <> 'draft'),
         c.created_at
       ) AS last_activity
FROM contacts c
WHERE c.deleted_at IS NULL AND (
  c.import_batch_id IS NOT NULL
  OR EXISTS (SELECT 1 FROM leads l WHERE l.contact_id = c.id AND l.deleted_at IS NULL AND l.stage = 'won')
  OR EXISTS (SELECT 1 FROM invoices i WHERE i.contact_id = c.id AND i.deleted_at IS NULL AND i.status <> 'draft')
  OR EXISTS (SELECT 1 FROM jobs j WHERE j.contact_id = c.id AND j.deleted_at IS NULL)
)
ORDER BY last_activity DESC NULLS LAST, c.created_at DESC
LIMIT 500
"""


class SalesStore:
    """One query per method. Row-level security hides other tenants."""

    def __init__(self, conn: Connection) -> None:
        self._conn = conn

    def leads(self) -> list[dict]:
        rows = []
        for row in self._conn.execute(_LEADS).fetchall():
            item = dict(row)
            if item["linked_total"] is not None:
                item["quote_total"] = item["linked_total"]
                item["quote_from"] = "lead"
            elif item["loose_total"] is not None:
                item["quote_total"] = item["loose_total"]
                item["quote_from"] = "contact"
            else:
                item["quote_total"] = None
                item["quote_from"] = "none"
            rows.append(item)
        return rows

    def loose_quotes(self) -> list[dict]:
        return self._rows(
            """
            SELECT id, status, total_amount
            FROM quotes
            WHERE lead_id IS NULL AND deleted_at IS NULL
            """
        )

    def invoices(self) -> list[dict]:
        return self._rows(
            """
            SELECT total_amount, balance_amount
            FROM invoices
            WHERE deleted_at IS NULL
            """
        )

    def staff(self) -> list[dict]:
        return self._rows(
            """
            SELECT id, full_name, role
            FROM users
            WHERE deleted_at IS NULL AND role IN ('owner', 'dispatcher')
            ORDER BY full_name
            """
        )

    def lead(self, lead_id: str) -> dict | None:
        row = self._conn.execute(
            """
            SELECT id, stage, status, lost_reason, contacted_at, quoted_at, closed_at
            FROM leads
            WHERE id = %(id)s AND deleted_at IS NULL
            """,
            {"id": lead_id},
        ).fetchone()
        return dict(row) if row else None

    def save_stage(self, lead_id: str, fields: dict) -> bool:
        result = self._conn.execute(
            """
            UPDATE leads
            SET stage = %(stage)s, lost_reason = %(lost_reason)s,
                contacted_at = %(contacted_at)s, quoted_at = %(quoted_at)s, closed_at = %(closed_at)s
            WHERE id = %(id)s AND deleted_at IS NULL
            """,
            {**fields, "id": lead_id},
        )
        return result.rowcount == 1

    def save_owner(self, lead_id: str, user_id: str) -> bool:
        result = self._conn.execute(
            """
            UPDATE leads SET assigned_user_id = %(user)s
            WHERE id = %(id)s AND deleted_at IS NULL
            """,
            {"id": lead_id, "user": user_id},
        )
        return result.rowcount == 1

    def staff_member(self, user_id: str) -> dict | None:
        row = self._conn.execute(
            """
            SELECT id, role FROM users
            WHERE id = %(id)s AND deleted_at IS NULL AND role IN ('owner', 'dispatcher')
            """,
            {"id": user_id},
        ).fetchone()
        return dict(row) if row else None

    def link_quote(self, quote_id: str, lead_id: str) -> bool:
        result = self._conn.execute(
            """
            UPDATE quotes SET lead_id = %(lead)s
            WHERE id = %(id)s AND deleted_at IS NULL
            """,
            {"id": quote_id, "lead": lead_id},
        )
        return result.rowcount == 1

    def companies(self) -> list[dict]:
        return self._rows(
            """
            SELECT co.id, co.name, co.industry, co.city, co.stage, co.deal_value, co.last_contacted_at, co.created_at,
                   c.full_name AS contact_name, c.email, c.phone
            FROM companies co
            LEFT JOIN contacts c ON c.id = co.primary_contact_id AND c.deleted_at IS NULL
            WHERE co.deleted_at IS NULL
            ORDER BY co.created_at DESC
            LIMIT 200
            """
        )

    def customers(self) -> list[dict]:
        """Imported people, plus anyone with a won lead, a sent invoice, or a job. Money counts sent invoices only."""
        return self._rows(_CUSTOMERS)

    def customer_count(self) -> int:
        row = self._conn.execute(f"SELECT count(*) AS n FROM ({_CUSTOMERS_CORE}) people").fetchone()
        return int(row["n"]) if row else 0

    def _rows(self, sql: str) -> list[dict]:
        return [dict(row) for row in self._conn.execute(sql).fetchall()]
