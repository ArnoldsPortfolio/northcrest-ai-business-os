"""Fleet reads for the Personal Assistant Agent. Customer phones stay out of the prompt."""

from datetime import datetime

from psycopg import Connection

from northcrest_adapters.rows import plain_row

_KINDS = {
    "leads": """
        SELECT l.id, l.status, l.tier, l.score, l.problem, l.source, l.created_at, c.full_name
        FROM leads l
        LEFT JOIN contacts c ON c.id = l.contact_id AND c.deleted_at IS NULL
        WHERE l.deleted_at IS NULL
        ORDER BY l.created_at DESC
        LIMIT %(limit)s
    """,
    "quotes": """
        SELECT id, title, status, total_amount, needs_review, created_at
        FROM quotes
        WHERE deleted_at IS NULL
        ORDER BY created_at DESC
        LIMIT %(limit)s
    """,
    "invoices": """
        SELECT id, status, total_amount, balance_amount, due_on, created_at
        FROM invoices
        WHERE deleted_at IS NULL
        ORDER BY created_at DESC
        LIMIT %(limit)s
    """,
    "appointments": """
        SELECT id, title, starts_at, ends_at, status
        FROM appointments
        WHERE deleted_at IS NULL
        ORDER BY starts_at
        LIMIT %(limit)s
    """,
    "escalations": """
        SELECT id, reason, priority, status, summary, due_at, created_at
        FROM escalation_tasks
        WHERE deleted_at IS NULL
        ORDER BY priority, created_at DESC
        LIMIT %(limit)s
    """,
    "jobs": """
        SELECT id, title, status, priority, created_at
        FROM jobs
        WHERE deleted_at IS NULL
        ORDER BY created_at DESC
        LIMIT %(limit)s
    """,
    "reviews": """
        SELECT id, private_rating, status, created_at
        FROM reviews
        WHERE deleted_at IS NULL
        ORDER BY created_at DESC
        LIMIT %(limit)s
    """,
    "payments": """
        SELECT id, amount, status, created_at
        FROM payments
        WHERE deleted_at IS NULL
        ORDER BY created_at DESC
        LIMIT %(limit)s
    """,
}


_RECEIVED = ("paid", "succeeded", "completed", "captured")


class PostgresFleetRead:
    def __init__(self, conn: Connection) -> None:
        self._conn = conn

    def counts(self) -> dict[str, int]:
        from northcrest_db.sales_store import SalesStore

        row = self._conn.execute(
            """
            SELECT
              (SELECT count(*) FROM leads WHERE deleted_at IS NULL) AS leads,
              (SELECT count(*) FROM jobs WHERE deleted_at IS NULL AND status NOT IN ('paid', 'lost')) AS open_jobs,
              (SELECT count(*) FROM quotes WHERE deleted_at IS NULL AND status = 'needs_review') AS quotes_waiting,
              (SELECT count(*) FROM escalation_tasks WHERE deleted_at IS NULL AND status = 'open') AS open_escalations
            """
        ).fetchone()
        counts = {"leads": 0, "open_jobs": 0, "quotes_waiting": 0, "open_escalations": 0, "customers": 0}
        if row is not None:
            counts.update({key: int(row[key]) for key in row})
        counts["customers"] = SalesStore(self._conn).customer_count()
        return counts

    def find_person(self, query: str) -> list[dict]:
        """Look up a person by name on contacts and leads. Phones and emails stay out."""
        needle = " ".join(query.split())
        if not needle:
            return []
        return self._rows(
            """
            SELECT c.id, c.full_name,
                   EXISTS (
                     SELECT 1 FROM leads l WHERE l.contact_id = c.id AND l.deleted_at IS NULL
                   ) AS is_lead
            FROM contacts c
            WHERE c.deleted_at IS NULL AND c.full_name ILIKE %(q)s
            ORDER BY c.full_name
            LIMIT 10
            """,
            {"q": f"%{needle}%"},
        )

    def metrics(self) -> list[dict]:
        return self._rows(
            """
            SELECT agent_key, display_name, sector, status, tasks_run, success_rate, error_rate, latency_ms
            FROM agent_metrics
            WHERE deleted_at IS NULL
            ORDER BY sector, display_name
            """
        )

    def activity(self, limit: int) -> list[dict]:
        return self._rows(
            """
            SELECT id, sector, actor_kind, summary, status, created_at
            FROM agent_activity
            WHERE deleted_at IS NULL
            ORDER BY created_at DESC
            LIMIT %(limit)s
            """,
            {"limit": self._limit(limit)},
        )

    def list_records(self, kind: str, limit: int) -> list[dict]:
        sql = _KINDS.get(kind)
        if sql is None:
            return []
        return self._rows(sql, {"limit": self._limit(limit)})

    def recent_events(self, since: datetime, limit: int) -> list[dict]:
        return self._rows(
            """
            SELECT id, name, payload, created_at
            FROM events
            WHERE deleted_at IS NULL AND created_at >= %(since)s
            ORDER BY created_at DESC
            LIMIT %(limit)s
            """,
            {"since": since, "limit": self._limit(limit)},
        )

    def _rows(self, sql: str, params: dict | None = None) -> list[dict]:
        return [plain_row(row) for row in self._conn.execute(sql, params or {}).fetchall()]

    def _limit(self, value: int) -> int:
        if value < 1:
            return 1
        if value > 50:
            return 50
        return value

    def sales_summary(self, start: datetime, end: datetime, limit: int = 5) -> dict:
        """Money received and accepted-quote best sellers for one window. Window is start inclusive, end exclusive."""
        received = self._conn.execute(
            """
            SELECT coalesce(sum(amount), 0) AS total, count(*) AS payments
            FROM payments
            WHERE deleted_at IS NULL AND status = ANY(%(received)s) AND created_at >= %(start)s AND created_at < %(end)s
            """,
            {"received": list(_RECEIVED), "start": start, "end": end},
        ).fetchone()
        sellers = self._conn.execute(
            """
            SELECT coalesce(c.name, l.sku) AS name, sum(l.qty) AS units, sum(l.qty * l.unit_price) AS sales
            FROM quote_lines l
            JOIN quotes q ON q.id = l.quote_id AND q.deleted_at IS NULL AND q.status = 'accepted'
            LEFT JOIN catalog_items c ON c.tenant_id = l.tenant_id AND c.sku = l.sku AND c.deleted_at IS NULL
            WHERE l.deleted_at IS NULL AND q.created_at >= %(start)s AND q.created_at < %(end)s
            GROUP BY coalesce(c.name, l.sku)
            ORDER BY sum(l.qty * l.unit_price) DESC
            LIMIT %(limit)s
            """,
            {"start": start, "end": end, "limit": limit},
        ).fetchall()
        return {
            "revenue": str(received["total"]) if received else "0",
            "payments": int(received["payments"]) if received else 0,
            "top_sellers": [plain_row(row) for row in sellers],
        }

    def upcoming(self, start: datetime, end: datetime, limit: int) -> list[dict]:
        """Meetings and appointments in the window, with times already in the company time zone."""
        from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

        from northcrest_db.home_store import PostgresHome

        row = self._conn.execute("SELECT timezone FROM tenants WHERE id = app_tenant()").fetchone()
        try:
            zone = ZoneInfo(str((row or {}).get("timezone") or "UTC"))
        except (ZoneInfoNotFoundError, ValueError):
            zone = ZoneInfo("UTC")
        out = []
        for item in PostgresHome(self._conn).upcoming(start, end, limit):
            begins = item["starts_at"].astimezone(zone)
            when = begins.strftime("%A %b %d, %I:%M %p").replace(" 0", " ")
            out.append({"kind": item["kind"], "title": item["title"], "when": when, "where": item["location"], "zone": zone.key})
        return out

    def list_inbox(self, limit: int = 20) -> list[dict]:
        """Unread mail threads and inbound texts. Bodies stay short. Emails stay out of the prompt."""
        mail = self._rows(
            """
            SELECT t.id, t.subject, t.contact_name, t.needs_reply, t.last_message_at
            FROM mail_threads t
            WHERE t.needs_reply OR t.status IN ('open', 'waiting')
            ORDER BY t.last_message_at DESC
            LIMIT %(limit)s
            """,
            {"limit": self._limit(limit)},
        )
        texts = self._rows(
            """
            SELECT m.id, c.full_name AS contact_name, left(m.body, 140) AS preview, m.created_at
            FROM messages m
            LEFT JOIN conversations v ON v.id = m.conversation_id
            LEFT JOIN contacts c ON c.id = v.contact_id
            WHERE m.direction = 'inbound' AND m.deleted_at IS NULL AND NOT m.blocked
            ORDER BY m.created_at DESC
            LIMIT %(limit)s
            """,
            {"limit": self._limit(limit)},
        )
        return [{"kind": "mail", **row} for row in mail] + [{"kind": "text", **row} for row in texts]

    def list_customers(self, limit: int = 20) -> list[dict]:
        from northcrest_db.sales_store import SalesStore

        rows = SalesStore(self._conn).customers()[: self._limit(limit)]
        return [{"id": row.get("id"), "name": row.get("full_name"), "jobs": row.get("job_count")} for row in rows]

    def list_callbacks(self, limit: int = 20) -> list[dict]:
        return self._rows(
            """
            SELECT id, summary, reason, priority, status, due_at
            FROM escalation_tasks
            WHERE deleted_at IS NULL AND status = 'open'
            ORDER BY priority, created_at DESC
            LIMIT %(limit)s
            """,
            {"limit": self._limit(limit)},
        )

    def revenue_snapshot(self, start: datetime, end: datetime) -> dict:
        from northcrest_db.home_store import PostgresHome, percent_of_goal

        home = PostgresHome(self._conn)
        month = home.revenue(start, end)
        goal = home.goal()
        return {
            "revenue": str(month["revenue"]),
            "sales": month["sales"],
            "new_leads": month["new_leads"],
            "monthly_goal": str(goal) if goal is not None else None,
            "percent_of_goal": percent_of_goal(month["revenue"], goal),
        }
