"""Postgres side of owner-confirmed actions: the proposal rows and the three writes they can make."""

import json
from datetime import datetime

from northcrest_assistant.actions import payload_hash
from psycopg import Connection

from northcrest_adapters.rows import plain_row

_COLUMNS = "id, thread_id, kind, args, summary, status, result, payload_hash, expires_at, deferred_until"


class PostgresActionStore:
    def __init__(self, conn: Connection) -> None:
        self._conn = conn

    def insert(self, thread_id: str | None, kind: str, args: dict, summary: str, created_by: str) -> dict:
        row = self._conn.execute(
            f"""
            INSERT INTO assistant_actions (tenant_id, thread_id, kind, args, summary, created_by, payload_hash)
            VALUES (app_tenant(), %(thread_id)s, %(kind)s, %(args)s, %(summary)s, %(created_by)s, %(hash)s)
            RETURNING {_COLUMNS}
            """,
            {"thread_id": thread_id, "kind": kind, "args": json.dumps(args), "summary": summary, "created_by": created_by, "hash": payload_hash(kind, args)},
        ).fetchone()
        return plain_row(row or {})

    def pending(self, limit: int) -> list[dict]:
        rows = self._conn.execute(
            f"SELECT {_COLUMNS} FROM assistant_actions WHERE status = 'proposed' AND expires_at > now() "
            "AND (deferred_until IS NULL OR deferred_until <= now()) ORDER BY created_at DESC LIMIT %(limit)s",
            {"limit": limit},
        ).fetchall()
        return [plain_row(row) for row in rows]

    def revise(self, action_id: str, args: dict, summary: str) -> dict:
        """The owner edited the proposal: store the new text and bind approval to it."""
        row = self._conn.execute(
            f"UPDATE assistant_actions SET args = %(args)s, summary = %(summary)s, payload_hash = %(hash)s WHERE id = %(id)s RETURNING {_COLUMNS}",
            {"id": action_id, "args": json.dumps(args), "summary": summary, "hash": payload_hash(self._kind(action_id), args)},
        ).fetchone()
        return plain_row(row or {})

    def _kind(self, action_id: str) -> str:
        row = self._conn.execute("SELECT kind FROM assistant_actions WHERE id = %(id)s", {"id": action_id}).fetchone()
        return str(row["kind"]) if row else ""

    def defer(self, action_id: str, hours: int) -> dict:
        row = self._conn.execute(
            f"UPDATE assistant_actions SET deferred_until = now() + make_interval(hours => %(h)s) WHERE id = %(id)s RETURNING {_COLUMNS}",
            {"id": action_id, "h": hours},
        ).fetchone()
        return plain_row(row or {})

    def attempt(self):
        return self._conn.transaction()

    def lock(self, action_id: str) -> dict | None:
        """Read one action and hold its row until the transaction ends, so a double tap runs once."""
        row = self._conn.execute(f"SELECT {_COLUMNS} FROM assistant_actions WHERE id = %(id)s FOR UPDATE", {"id": action_id}).fetchone()
        return plain_row(row) if row else None

    def finish(self, action_id: str, status: str, result: dict) -> dict:
        row = self._conn.execute(
            f"UPDATE assistant_actions SET status = %(status)s, result = %(result)s WHERE id = %(id)s RETURNING {_COLUMNS}",
            {"id": action_id, "status": status, "result": json.dumps(result)},
        ).fetchone()
        return plain_row(row or {})

    def add_contact(self, fields: dict) -> dict:
        row = self._conn.execute(
            """
            INSERT INTO contacts (tenant_id, full_name, email, phone)
            VALUES (app_tenant(), %(full_name)s, %(email)s, %(phone)s)
            RETURNING id, full_name, email, phone
            """,
            fields,
        ).fetchone()
        return plain_row(row or {})

    def add_meeting(self, fields: dict, created_by: str) -> dict:
        row = self._conn.execute(
            """
            INSERT INTO team_meetings (tenant_id, title, notes, location, starts_at, ends_at, created_by)
            VALUES (app_tenant(), %(title)s, %(notes)s, %(location)s, %(starts_at)s, %(ends_at)s, %(created_by)s)
            RETURNING id, title, starts_at, ends_at
            """,
            {**fields, "created_by": created_by},
        ).fetchone()
        return plain_row(row or {})

    def add_task(self, fields: dict, created_by: str) -> dict:
        row = self._conn.execute(
            """
            INSERT INTO tasks (tenant_id, title, due_at, created_by)
            VALUES (app_tenant(), %(title)s, %(due_at)s, %(created_by)s)
            RETURNING id, title, due_at
            """,
            {**fields, "created_by": created_by},
        ).fetchone()
        return plain_row(row or {})

    def owner_email(self, user_id: str) -> str:
        row = self._conn.execute("SELECT email FROM users WHERE id = %(id)s AND deleted_at IS NULL", {"id": user_id}).fetchone()
        return str(row["email"]) if row else ""

    def agenda(self, start: datetime, end: datetime) -> list[str]:
        """One line per meeting or appointment in the window, for drafting a calendar email."""
        rows = self._conn.execute(
            """
            SELECT title, starts_at FROM team_meetings WHERE deleted_at IS NULL AND starts_at >= %(s)s AND starts_at < %(e)s
            UNION ALL
            SELECT title, starts_at FROM appointments
              WHERE deleted_at IS NULL AND status NOT IN ('cancelled', 'no_show') AND starts_at >= %(s)s AND starts_at < %(e)s
            ORDER BY starts_at
            LIMIT 40
            """,
            {"s": start, "e": end},
        ).fetchall()
        return [f"{row['starts_at']:%a %b %d %H:%M} UTC - {row['title'] or 'Appointment'}" for row in rows]
