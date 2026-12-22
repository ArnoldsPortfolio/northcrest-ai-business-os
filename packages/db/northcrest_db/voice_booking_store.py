"""Appointments for the phone receptionist. Tenant id is app_tenant(), never a caller argument."""

from datetime import datetime

from psycopg import Connection
from psycopg.errors import ExclusionViolation


class VoiceBookingStore:
    def __init__(self, conn: Connection) -> None:
        self._conn = conn

    def active_technicians(self) -> list[dict]:
        rows = self._conn.execute(
            """
            SELECT id::text AS id, full_name, skills
            FROM technicians
            WHERE deleted_at IS NULL AND active = true
            ORDER BY full_name
            """
        ).fetchall()
        return [{"id": row["id"], "full_name": row["full_name"], "skills": list(row["skills"] or [])} for row in rows]

    def busy_between(self, start: datetime, end: datetime) -> list[dict]:
        rows = self._conn.execute(
            """
            SELECT technician_id::text AS technician_id, starts_at, ends_at
            FROM appointments
            WHERE deleted_at IS NULL
              AND status IN ('held', 'booked', 'in_progress')
              AND starts_at < %(end)s AND ends_at > %(start)s
            """,
            {"start": start, "end": end},
        ).fetchall()
        return [dict(row) for row in rows]

    def technician_active(self, technician_id: str) -> bool:
        row = self._conn.execute(
            """
            SELECT 1 FROM technicians
            WHERE id = %(id)s AND deleted_at IS NULL AND active = true
            """,
            {"id": technician_id},
        ).fetchone()
        return row is not None

    def contact_for_lead(self, lead_id: str) -> str | None:
        row = self._conn.execute(
            "SELECT contact_id::text AS contact_id FROM leads WHERE id = %(id)s AND deleted_at IS NULL",
            {"id": lead_id},
        ).fetchone()
        if row is None or not row["contact_id"]:
            return None
        return str(row["contact_id"])

    def insert_visit(self, contact_id: str | None, technician_id: str, starts: datetime, ends: datetime, title: str) -> dict | None:
        try:
            with self._conn.transaction():
                appointment = self._conn.execute(
                    """
                    INSERT INTO appointments (tenant_id, contact_id, technician_id, starts_at, ends_at, status, title)
                    VALUES (app_tenant(), %(contact)s, %(tech)s, %(starts)s, %(ends)s, 'booked', %(title)s)
                    RETURNING id::text AS id
                    """,
                    {"contact": contact_id, "tech": technician_id, "starts": starts, "ends": ends, "title": title},
                ).fetchone()
                job = self._conn.execute(
                    """
                    INSERT INTO jobs (tenant_id, contact_id, technician_id, appointment_id, title, status, priority)
                    VALUES (app_tenant(), %(contact)s, %(tech)s, %(appointment)s, %(title)s, 'scheduled', 'standard')
                    RETURNING id::text AS id
                    """,
                    {"contact": contact_id, "tech": technician_id, "appointment": appointment["id"], "title": title},
                ).fetchone()
        except ExclusionViolation:
            return None
        return {"appointment_id": appointment["id"], "job_id": job["id"]}

    def faq(self, question: str) -> list[str]:
        needle = _like(question)
        if not needle:
            return []
        rows = self._conn.execute(
            """
            SELECT body FROM knowledge_chunks
            WHERE deleted_at IS NULL AND body ILIKE %(q)s ESCAPE '\\'
            ORDER BY created_at DESC
            LIMIT 3
            """,
            {"q": needle},
        ).fetchall()
        return [str(row["body"] or "") for row in rows]


def _like(question: str) -> str:
    text = " ".join(str(question or "").split())[:80]
    if len(text) < 3:
        return ""
    escaped = text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"
