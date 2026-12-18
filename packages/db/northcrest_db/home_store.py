"""Numbers for the Home page: revenue against the monthly goal, what is coming up, and where new leads came from."""

from datetime import datetime, timedelta
from decimal import Decimal, InvalidOperation

from psycopg import Connection

_RECEIVED = ("paid", "succeeded", "completed", "captured")
GOAL_KEY = "revenue_goal_monthly"


def month_start(now: datetime) -> datetime:
    return now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)


def percent_of_goal(revenue: Decimal, goal: Decimal | None) -> int | None:
    if goal is None or goal <= 0:
        return None
    return int((revenue / goal * 100).to_integral_value())


class PostgresHome:
    def __init__(self, conn: Connection) -> None:
        self._conn = conn

    def goal(self) -> Decimal | None:
        row = self._conn.execute("SELECT config ->> %(k)s AS goal FROM tenants WHERE id = app_tenant()", {"k": GOAL_KEY}).fetchone()
        try:
            value = Decimal(str((row or {}).get("goal") or ""))
        except InvalidOperation:
            return None
        return value if value > 0 else None

    def set_goal(self, amount: Decimal | None) -> None:
        if amount is None:
            self._conn.execute("UPDATE tenants SET config = config - %(k)s WHERE id = app_tenant()", {"k": GOAL_KEY})
            return
        self._conn.execute(
            "UPDATE tenants SET config = jsonb_set(config, ARRAY[%(k)s], to_jsonb(%(v)s::text)) WHERE id = app_tenant()",
            {"k": GOAL_KEY, "v": str(amount)},
        )

    def revenue(self, start: datetime, end: datetime) -> dict:
        row = self._conn.execute(
            """
            SELECT coalesce(sum(amount), 0) AS total, count(*) AS sales
            FROM payments
            WHERE deleted_at IS NULL AND status = ANY(%(r)s) AND created_at >= %(s)s AND created_at < %(e)s
            """,
            {"r": list(_RECEIVED), "s": start, "e": end},
        ).fetchone()
        leads = self._conn.execute(
            "SELECT count(*) AS n FROM leads WHERE deleted_at IS NULL AND created_at >= %(s)s AND created_at < %(e)s", {"s": start, "e": end}
        ).fetchone()
        return {"revenue": Decimal(str(row["total"])), "sales": int(row["sales"]), "new_leads": int(leads["n"])}

    def upcoming(self, start: datetime, end: datetime, limit: int = 20) -> list[dict]:
        rows = self._conn.execute(
            """
            SELECT 'meeting' AS kind, title, starts_at, ends_at, location FROM team_meetings
              WHERE deleted_at IS NULL AND starts_at >= %(s)s AND starts_at < %(e)s
            UNION ALL
            SELECT 'appointment' AS kind, coalesce(nullif(title, ''), 'Appointment') AS title, starts_at, ends_at, '' AS location FROM appointments
              WHERE deleted_at IS NULL AND status NOT IN ('cancelled', 'no_show', 'done') AND starts_at >= %(s)s AND starts_at < %(e)s
            ORDER BY starts_at
            LIMIT %(n)s
            """,
            {"s": start, "e": end, "n": limit},
        ).fetchall()
        return [dict(row) for row in rows]

    def lead_feed(self, limit: int = 8) -> list[dict]:
        rows = self._conn.execute(
            """
            SELECT l.id, l.source, l.created_at, coalesce(c.full_name, '') AS name
            FROM leads l LEFT JOIN contacts c ON c.id = l.contact_id
            WHERE l.deleted_at IS NULL
            ORDER BY l.created_at DESC
            LIMIT %(n)s
            """,
            {"n": limit},
        ).fetchall()
        return [dict(row) for row in rows]

    def overview(self, now: datetime) -> dict:
        start = month_start(now)
        month = self.revenue(start, now + timedelta(days=1))
        goal = self.goal()
        return {
            "month": {
                "revenue": str(month["revenue"]),
                "sales": month["sales"],
                "new_leads": month["new_leads"],
                "goal": str(goal) if goal is not None else None,
                "percent_of_goal": percent_of_goal(month["revenue"], goal),
            },
            "upcoming": self.upcoming(now, now + timedelta(days=7), 8),
            "lead_feed": self.lead_feed(8),
        }
