"""Postgres adapter for the dispatch calendar. Tenant id comes from the session setting."""

import json
from datetime import date, datetime

from psycopg import Connection


class DispatchCalendarStore:
    """One query per method. Row-level security hides other tenants."""

    def __init__(self, conn: Connection) -> None:
        self._conn = conn

    def tenant_view(self) -> dict:
        row = self._conn.execute(
            """
            SELECT timezone, config->'dispatch_calendar' AS dispatch_calendar
            FROM tenants
            WHERE id = app_tenant() AND deleted_at IS NULL
            """
        ).fetchone()
        if row is None:
            return {"timezone": "America/Los_Angeles", "dispatch_calendar": None}
        return {"timezone": row["timezone"], "dispatch_calendar": row["dispatch_calendar"]}

    def jobs(self, start: datetime, end: datetime, only_user: str | None) -> list[dict]:
        return self._rows(
            """
            SELECT
              a.id,
              COALESCE(j.title, a.title) AS title,
              a.starts_at,
              a.ends_at,
              a.status,
              t.full_name AS technician_name,
              j.id AS job_id,
              j.status AS job_status,
              j.priority,
              a.contact_id,
              c.full_name AS contact_name,
              lead.id AS lead_id,
              COALESCE(NULLIF(j.title, ''), NULLIF(a.title, ''), 'Appointment') AS job_type
            FROM appointments a
            JOIN technicians t ON t.id = a.technician_id AND t.deleted_at IS NULL
            LEFT JOIN contacts c ON c.id = a.contact_id AND c.deleted_at IS NULL
            LEFT JOIN LATERAL (
              SELECT id
              FROM leads
              WHERE contact_id = a.contact_id AND deleted_at IS NULL
              ORDER BY CASE WHEN closed_at IS NULL THEN 0 ELSE 1 END, created_at DESC
              LIMIT 1
            ) lead ON true
            LEFT JOIN LATERAL (
              SELECT id, title, status, priority
              FROM jobs
              WHERE appointment_id = a.id AND deleted_at IS NULL
              ORDER BY created_at
              LIMIT 1
            ) j ON true
            WHERE a.deleted_at IS NULL AND a.status <> 'cancelled'
              AND a.starts_at < %(end)s
              AND a.ends_at > %(start)s
              AND (%(only_user)s::uuid IS NULL OR t.user_id = %(only_user)s::uuid)
            ORDER BY a.starts_at
            """,
            {"start": start, "end": end, "only_user": only_user},
        )

    def meetings(self, start: datetime, end: datetime, user_id: str) -> list[dict]:
        return self._rows(
            """
            SELECT id, title, notes, location, starts_at, ends_at, calendar, category
            FROM team_meetings
            WHERE deleted_at IS NULL
              AND (calendar = 'team' OR created_by = %(user)s::uuid)
              AND starts_at < %(end)s
              AND ends_at > %(start)s
            ORDER BY starts_at
            """,
            {"start": start, "end": end, "user": user_id},
        )

    def insert_meeting(self, fields: dict, created_by: str) -> dict:
        row = self._conn.execute(
            """
            INSERT INTO team_meetings (tenant_id, title, notes, location, starts_at, ends_at, calendar, category, created_by)
            VALUES (
              app_tenant(), %(title)s, %(notes)s, %(location)s, %(starts_at)s, %(ends_at)s, %(calendar)s, %(category)s, %(created_by)s
            )
            RETURNING id, title, notes, location, starts_at, ends_at, calendar, category
            """,
            {**fields, "calendar": fields.get("calendar") or "team", "category": fields.get("category") or "", "created_by": created_by},
        ).fetchone()
        return dict(row or {})

    def update_meeting(self, meeting_id: str, fields: dict, user_id: str) -> dict | None:
        row = self._conn.execute(
            """
            UPDATE team_meetings
            SET title = %(title)s, notes = %(notes)s, location = %(location)s,
                starts_at = %(starts_at)s, ends_at = %(ends_at)s, calendar = COALESCE(%(calendar)s, calendar), category = COALESCE(%(category)s, category)
            WHERE id = %(id)s AND deleted_at IS NULL AND (calendar = 'team' OR created_by = %(user)s::uuid)
            RETURNING id, title, notes, location, starts_at, ends_at, calendar, category
            """,
            {**fields, "calendar": fields.get("calendar"), "category": fields.get("category"), "id": meeting_id, "user": user_id},
        ).fetchone()
        if row is None:
            return None
        return dict(row)

    def tasks(self) -> list[dict]:
        return self._rows(
            """
            SELECT id, title, due_at, status
            FROM tasks
            WHERE deleted_at IS NULL AND status = 'open'
            ORDER BY due_at NULLS LAST, created_at
            LIMIT 50
            """,
            {},
        )

    def complete_task(self, task_id: str) -> bool:
        result = self._conn.execute("UPDATE tasks SET status = 'done' WHERE id = %(id)s AND deleted_at IS NULL AND status = 'open'", {"id": task_id})
        return bool(result.rowcount)

    def goals(self, start: date, end: date) -> list[dict]:
        return self._rows(
            """
            SELECT id, title, detail, goal_year AS year, quarter, status, progress
            FROM quarterly_goals
            WHERE deleted_at IS NULL
              AND make_date(goal_year, (quarter - 1) * 3 + 1, 1) < %(end)s
              AND (
                CASE
                  WHEN quarter = 4 THEN make_date(goal_year + 1, 1, 1)
                  ELSE make_date(goal_year, quarter * 3 + 1, 1)
                END
              ) > %(start)s
            ORDER BY goal_year, quarter, title
            """,
            {"start": start, "end": end},
        )

    def insert_goal(self, fields: dict, created_by: str) -> dict:
        row = self._conn.execute(
            """
            INSERT INTO quarterly_goals (
              tenant_id, title, detail, goal_year, quarter, status, progress, created_by
            )
            VALUES (
              app_tenant(), %(title)s, %(detail)s, %(goal_year)s, %(quarter)s,
              %(status)s, %(progress)s, %(created_by)s
            )
            RETURNING id, title, detail, goal_year AS year, quarter, status, progress
            """,
            {**fields, "created_by": created_by},
        ).fetchone()
        return dict(row or {})

    def update_goal(self, goal_id: str, fields: dict) -> dict | None:
        row = self._conn.execute(
            """
            UPDATE quarterly_goals
            SET title = %(title)s, detail = %(detail)s, goal_year = %(goal_year)s, quarter = %(quarter)s,
                status = %(status)s, progress = %(progress)s
            WHERE id = %(id)s AND deleted_at IS NULL
            RETURNING id, title, detail, goal_year AS year, quarter, status, progress
            """,
            {**fields, "id": goal_id},
        ).fetchone()
        if row is None:
            return None
        return dict(row)

    def delete_meeting(self, meeting_id: str, user_id: str) -> bool:
        result = self._conn.execute(
            "UPDATE team_meetings SET deleted_at = now() WHERE id = %(id)s AND deleted_at IS NULL AND (calendar = 'team' OR created_by = %(user)s::uuid)",
            {"id": meeting_id, "user": user_id},
        )
        return bool(result.rowcount)

    def delete_goal(self, goal_id: str) -> bool:
        result = self._conn.execute("UPDATE quarterly_goals SET deleted_at = now() WHERE id = %(id)s AND deleted_at IS NULL", {"id": goal_id})
        return bool(result.rowcount)

    def insert_task(self, fields: dict, created_by: str) -> dict:
        row = self._conn.execute(
            """
            INSERT INTO tasks (tenant_id, title, due_at, created_by)
            VALUES (app_tenant(), %(title)s, %(due_at)s, %(created_by)s)
            RETURNING id, title, due_at, status
            """,
            {**fields, "created_by": created_by},
        ).fetchone()
        return dict(row or {})

    def update_task(self, task_id: str, fields: dict) -> dict | None:
        row = self._conn.execute(
            """
            UPDATE tasks SET title = %(title)s, due_at = %(due_at)s
            WHERE id = %(id)s AND deleted_at IS NULL AND status = 'open'
            RETURNING id, title, due_at, status
            """,
            {**fields, "id": task_id},
        ).fetchone()
        return dict(row) if row else None

    def delete_task(self, task_id: str) -> bool:
        result = self._conn.execute("UPDATE tasks SET deleted_at = now() WHERE id = %(id)s AND deleted_at IS NULL", {"id": task_id})
        return bool(result.rowcount)

    def move_job(self, appointment_id: str, starts_at: datetime, ends_at: datetime) -> str:
        """Move a visit. A visit cannot land on top of another one for the same technician."""
        row = self._conn.execute(
            "SELECT technician_id FROM appointments WHERE id = %(id)s AND deleted_at IS NULL AND status IN ('held', 'booked') FOR UPDATE",
            {"id": appointment_id},
        ).fetchone()
        if row is None:
            return "missing"
        clash = self._conn.execute(
            """
            SELECT 1 FROM appointments
            WHERE technician_id = %(t)s AND id <> %(id)s AND deleted_at IS NULL AND status NOT IN ('cancelled', 'no_show')
              AND starts_at < %(e)s AND ends_at > %(s)s
            LIMIT 1
            """,
            {"t": row["technician_id"], "id": appointment_id, "s": starts_at, "e": ends_at},
        ).fetchone()
        if clash:
            return "overlap"
        self._conn.execute("UPDATE appointments SET starts_at = %(s)s, ends_at = %(e)s WHERE id = %(id)s", {"s": starts_at, "e": ends_at, "id": appointment_id})
        return "ok"

    def cancel_job(self, appointment_id: str) -> bool:
        result = self._conn.execute(
            "UPDATE appointments SET status = 'cancelled' WHERE id = %(id)s AND deleted_at IS NULL AND status IN ('held', 'booked')",
            {"id": appointment_id},
        )
        return bool(result.rowcount)

    def save_tabs(self, payload: dict) -> dict:
        row = self._conn.execute(
            """
            UPDATE tenants
            SET config = jsonb_set(COALESCE(config, '{}'::jsonb), '{dispatch_calendar}', %(payload)s::jsonb, true)
            WHERE id = app_tenant() AND deleted_at IS NULL
            RETURNING config->'dispatch_calendar' AS dispatch_calendar
            """,
            {"payload": json.dumps(payload)},
        ).fetchone()
        if row is None:
            return {}
        return dict(row["dispatch_calendar"])

    def _rows(self, sql: str, params: dict) -> list[dict]:
        return [dict(row) for row in self._conn.execute(sql, params).fetchall()]
