"""Stored briefings and the job that writes them. Writing is idempotent: a second run for the same day changes nothing."""

import json
from datetime import date, datetime, timedelta

from northcrest_assistant import briefing_schedule, insights
from northcrest_db.automation_store import AutomationStore
from psycopg import Connection

from northcrest_adapters.insights_read import PostgresInsights
from northcrest_adapters.rows import plain_row


class PostgresBriefings:
    def __init__(self, conn: Connection) -> None:
        self._conn = conn

    def get(self, kind: str, for_date: date) -> dict | None:
        row = self._conn.execute(
            "SELECT id, kind, for_date, body, recommendations, created_at FROM briefings WHERE kind = %(k)s AND for_date = %(d)s",
            {"k": kind, "d": for_date},
        ).fetchone()
        return plain_row(row) if row else None

    def save(self, kind: str, for_date: date, body: str, recs: list[dict]) -> bool:
        row = self._conn.execute(
            """
            INSERT INTO briefings (tenant_id, kind, for_date, body, recommendations)
            VALUES (app_tenant(), %(k)s, %(d)s, %(b)s, %(r)s)
            ON CONFLICT (tenant_id, kind, for_date) DO NOTHING
            RETURNING id
            """,
            {"k": kind, "d": for_date, "b": body, "r": json.dumps(recs)},
        ).fetchone()
        return row is not None

    def zone(self) -> str:
        row = self._conn.execute("SELECT timezone FROM tenants WHERE id = app_tenant()").fetchone()
        return str(row["timezone"]) if row else "UTC"


def ensure_briefing(conn: Connection, now: datetime, zone: str | None = None) -> dict | None:
    """Return today's due briefing, writing it first if nobody has yet. None before the company's morning hour."""
    store = PostgresBriefings(conn)
    settings = AutomationStore(conn).load()
    zone = settings.timezone or zone or store.zone()
    slot = briefing_schedule.due(now, zone, settings.morning_briefing_hour, settings.evening_briefing_hour, settings.briefings_enabled)
    if slot is None:
        return None
    kind, for_date = slot
    existing = store.get(kind, for_date)
    if existing:
        return existing
    read = PostgresInsights(conn)
    picture = insights.build_picture(read, now)
    here = briefing_schedule.local_now(now, zone)
    start = here.replace(hour=0, minute=0, second=0, microsecond=0)
    text = insights.briefing(kind, picture["recommendations"], read.meeting_titles(start, start + timedelta(days=1)), read.open_task_titles())
    store.save(kind, for_date, text, picture["recommendations"])
    return store.get(kind, for_date)
