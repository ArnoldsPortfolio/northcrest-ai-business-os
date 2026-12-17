"""Postgres adapter for the phone receptionist. Row-level security hides other companies' calls."""

from psycopg import Connection
from psycopg.types.json import Jsonb

_SETTINGS = "enabled, transfer_number, open_start, open_end, open_days, greeting, after_hours_message, emergency_words"


class VoiceStore:
    def __init__(self, conn: Connection) -> None:
        self._conn = conn

    def _one(self, sql: str, params: dict | None = None) -> dict | None:
        row = self._conn.execute(sql, params or {}).fetchone()
        return dict(row) if row else None

    def tenant(self) -> dict:
        return self._one("SELECT id, name, timezone FROM tenants WHERE id = app_tenant()") or {"name": "", "timezone": "America/Los_Angeles"}

    def settings(self) -> dict:
        self._conn.execute("INSERT INTO voice_settings (tenant_id) VALUES (app_tenant()) ON CONFLICT (tenant_id) DO NOTHING")
        return self._one(f"SELECT {_SETTINGS} FROM voice_settings") or {}  # noqa: S608

    def save_settings(self, fields: dict) -> None:
        self.settings()
        self._conn.execute(
            "UPDATE voice_settings SET enabled = %(enabled)s, transfer_number = %(transfer_number)s, open_start = %(open_start)s, open_end = %(open_end)s, "
            "open_days = %(open_days)s, greeting = %(greeting)s, after_hours_message = %(after_hours_message)s, emergency_words = %(emergency_words)s, "
            "updated_at = now()",
            fields,
        )

    def texting_number(self) -> str:
        row = self._one("SELECT from_number FROM texting_settings")
        return str((row or {}).get("from_number") or "")

    def open_call(self, sid: str, caller: str, to: str, after_hours: bool) -> dict:
        self._conn.execute(
            "INSERT INTO call_logs (tenant_id, call_sid, from_number, to_number, after_hours) VALUES (app_tenant(), %s, %s, %s, %s) "
            "ON CONFLICT (call_sid) DO NOTHING",
            (sid, caller, to, after_hours),
        )
        return self.call(sid) or {}

    def call(self, sid: str) -> dict | None:
        return self._one("SELECT * FROM call_logs WHERE call_sid = %s", (sid,))

    def update_call(self, sid: str, **fields) -> None:
        if not fields:
            return
        sets = ", ".join(f"{name} = %({name})s" for name in fields)
        values = {k: (Jsonb(v) if k == "answers" else v) for k, v in fields.items()}
        self._conn.execute(f"UPDATE call_logs SET {sets}, updated_at = now() WHERE call_sid = %(sid)s", {**values, "sid": sid})  # noqa: S608

    def recent_calls(self, limit: int) -> list[dict]:
        rows = self._conn.execute(
            "SELECT id, from_number, after_hours, outcome, urgent, lead_id, duration_seconds, answers, created_at FROM call_logs "
            "ORDER BY created_at DESC LIMIT %s",
            (limit,),
        ).fetchall()
        return [dict(row) for row in rows]
