"""Postgres reads and writes for a caller's appointment. Row-level security hides other companies."""

from __future__ import annotations

from datetime import datetime

from psycopg import Connection
from psycopg.errors import ExclusionViolation


class VoiceBookingStore:
    def __init__(self, conn: Connection) -> None:
        self._conn = conn

    def technicians(self) -> list[dict]:
        rows = self._conn.execute("SELECT id, full_name FROM technicians WHERE deleted_at IS NULL AND active ORDER BY full_name").fetchall()
        return [dict(row) for row in rows]

    def busy(self, start: datetime, end: datetime) -> list[dict]:
        rows = self._conn.execute(
            """
            SELECT technician_id, starts_at, ends_at FROM appointments
            WHERE deleted_at IS NULL AND status IN ('held', 'booked', 'in_progress')
              AND starts_at < %(end)s AND ends_at > %(start)s
            """,
            {"start": start, "end": end},
        ).fetchall()
        return [dict(row) for row in rows]

    def technician_open(self, technician_id: str) -> bool:
        row = self._conn.execute(
            "SELECT 1 FROM technicians WHERE id = %(id)s AND deleted_at IS NULL AND active",
            {"id": technician_id},
        ).fetchone()
        return row is not None

    def insert_visit(self, contact_id: str | None, technician_id: str, starts_at: datetime, ends_at: datetime, title: str) -> str | None:
        try:
            with self._conn.transaction():
                row = self._conn.execute(
                    """
                    INSERT INTO appointments (tenant_id, contact_id, technician_id, starts_at, ends_at, status, title)
                    VALUES (app_tenant(), %(contact)s, %(tech)s, %(starts)s, %(ends)s, 'booked', %(title)s)
                    RETURNING id
                    """,
                    {"contact": contact_id, "tech": technician_id, "starts": starts_at, "ends": ends_at, "title": title[:160] or "Phone visit"},
                ).fetchone()
                self._conn.execute(
                    """
                    INSERT INTO jobs (tenant_id, contact_id, technician_id, appointment_id, title, status, priority)
                    VALUES (app_tenant(), %(contact)s, %(tech)s, %(visit)s, %(title)s, 'scheduled', 'standard')
                    """,
                    {"contact": contact_id, "tech": technician_id, "visit": row["id"], "title": title[:160] or "Phone visit"},
                )
        except ExclusionViolation:
            return None
        return str(row["id"])
