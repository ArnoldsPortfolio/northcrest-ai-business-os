"""Team channel rows. Tenant id is app_tenant(), never a parameter."""

import json
from uuid import UUID

from psycopg import Connection
from psycopg.errors import UniqueViolation

_DEPARTMENTS = (("sales", "Sales"), ("dispatch", "Dispatch"), ("field", "Field"), ("billing", "Billing"))
_ENTITY = {
    "channel": "SELECT 1 FROM team_channels WHERE id = %(id)s",
    "customer": "SELECT 1 FROM contacts WHERE id = %(id)s AND deleted_at IS NULL",
    "job": "SELECT 1 FROM jobs WHERE id = %(id)s AND deleted_at IS NULL",
}


class TeamChannelStore:
    def __init__(self, conn: Connection) -> None:
        self._conn = conn

    def ensure_departments(self) -> None:
        for slug, name in _DEPARTMENTS:
            self._conn.execute(
                """
                INSERT INTO team_channels (tenant_id, slug, name, kind)
                VALUES (app_tenant(), %(slug)s, %(name)s, 'department')
                ON CONFLICT (tenant_id, slug) DO NOTHING
                """,
                {"slug": slug, "name": name},
            )

    def channels(self) -> list[dict]:
        rows = self._conn.execute(
            """
            SELECT id, slug, name, kind
            FROM team_channels
            ORDER BY CASE slug WHEN 'sales' THEN 1 WHEN 'dispatch' THEN 2 WHEN 'field' THEN 3 WHEN 'billing' THEN 4 ELSE 5 END, name
            """
        ).fetchall()
        return [dict(row) for row in rows]

    def channel(self, channel_id: str) -> dict | None:
        row = self._conn.execute("SELECT id, slug, name, kind FROM team_channels WHERE id = %(id)s", {"id": channel_id}).fetchone()
        return dict(row) if row else None

    def insert_channel(self, slug: str, name: str, user_id: str) -> dict | None:
        self._conn.execute("SAVEPOINT team_channel")
        try:
            row = self._conn.execute(
                """
                INSERT INTO team_channels (tenant_id, slug, name, kind, created_by)
                VALUES (app_tenant(), %(slug)s, %(name)s, 'custom', %(user_id)s)
                RETURNING id, slug, name, kind
                """,
                {"slug": slug, "name": name, "user_id": user_id},
            ).fetchone()
        except UniqueViolation:
            self._conn.execute("ROLLBACK TO SAVEPOINT team_channel")
            return None
        self._conn.execute("RELEASE SAVEPOINT team_channel")
        return dict(row) if row else None

    def entity_exists(self, entity_type: str, entity_id: str) -> bool:
        sql = _ENTITY.get(entity_type)
        if sql is None:
            return False
        return self._conn.execute(sql, {"id": entity_id}).fetchone() is not None

    def thread(self, entity_type: str, entity_id: str) -> dict | None:
        row = self._conn.execute(
            """
            SELECT id, entity_type, entity_id
            FROM team_threads
            WHERE entity_type = %(entity_type)s AND entity_id = %(entity_id)s
            """,
            {"entity_type": entity_type, "entity_id": entity_id},
        ).fetchone()
        return dict(row) if row else None

    def ensure_thread(self, entity_type: str, entity_id: str) -> dict:
        self._conn.execute(
            """
            INSERT INTO team_threads (tenant_id, entity_type, entity_id)
            VALUES (app_tenant(), %(entity_type)s, %(entity_id)s)
            ON CONFLICT (tenant_id, entity_type, entity_id) DO NOTHING
            """,
            {"entity_type": entity_type, "entity_id": entity_id},
        )
        found = self.thread(entity_type, entity_id)
        if found is None:
            raise RuntimeError("thread was not saved")
        return found

    def messages(self, thread_id: str) -> list[dict]:
        rows = self._conn.execute(
            """
            SELECT m.id, m.author_user_id, u.full_name AS author_name, m.body,
                   m.mentioned_user_ids, m.source, m.sms_log, m.created_at,
                   a.updated_at AS avatar_updated_at
            FROM team_messages m
            JOIN users u ON u.id = m.author_user_id
            LEFT JOIN user_avatars a ON a.user_id = u.id AND a.deleted_at IS NULL
            WHERE m.thread_id = %(thread_id)s
            ORDER BY m.created_at ASC
            LIMIT 200
            """,
            {"thread_id": thread_id},
        ).fetchall()
        return [_message_row(row) for row in rows]

    def insert_message(self, thread_id: str, author_id: str, body: str, mentioned: list[str], source: str, sms_log: list[dict]) -> dict:
        row = self._conn.execute(
            """
            INSERT INTO team_messages (tenant_id, thread_id, author_user_id, body, mentioned_user_ids, source, sms_log)
            VALUES (
              app_tenant(), %(thread_id)s, %(author_id)s, %(body)s,
              COALESCE(%(mentioned)s::uuid[], '{}'::uuid[]), %(source)s, %(sms_log)s::jsonb
            )
            RETURNING id, author_user_id, body, mentioned_user_ids, source, sms_log, created_at
            """,
            {
                "thread_id": thread_id,
                "author_id": author_id,
                "body": body,
                "mentioned": [UUID(item) for item in mentioned] or None,
                "source": source,
                "sms_log": json.dumps(sms_log),
            },
        ).fetchone()
        self._conn.execute("UPDATE team_threads SET updated_at = now() WHERE id = %(id)s", {"id": thread_id})
        return _message_row(row)

    def people(self) -> list[dict]:
        rows = self._conn.execute(
            """
            SELECT u.id, u.full_name, u.email, u.role,
                   COALESCE(s.phone, '') AS phone,
                   COALESCE(s.sms_fallback_enabled, false) AS sms_fallback_enabled,
                   a.updated_at AS avatar_updated_at
            FROM users u
            LEFT JOIN team_member_settings s ON s.user_id = u.id
            LEFT JOIN user_avatars a ON a.user_id = u.id AND a.deleted_at IS NULL
            WHERE u.deleted_at IS NULL AND u.role <> 'platform_admin'
            ORDER BY u.full_name
            """
        ).fetchall()
        return [dict(row) for row in rows]

    def member(self, user_id: str) -> dict | None:
        row = self._conn.execute(
            "SELECT id, full_name, email, role FROM users WHERE id = %(id)s AND deleted_at IS NULL",
            {"id": user_id},
        ).fetchone()
        return dict(row) if row else None

    def phone_in_use(self, phone: str, user_id: str) -> bool:
        row = self._conn.execute(
            "SELECT 1 FROM team_member_settings WHERE phone = %(phone)s AND user_id <> %(id)s",
            {"phone": phone, "id": user_id},
        ).fetchone()
        return row is not None

    def save_sms(self, user_id: str, phone: str, enabled: bool) -> None:
        self._conn.execute(
            """
            INSERT INTO team_member_settings (tenant_id, user_id, phone, sms_fallback_enabled)
            VALUES (app_tenant(), %(id)s, %(phone)s, %(enabled)s)
            ON CONFLICT (tenant_id, user_id) DO UPDATE
            SET phone = EXCLUDED.phone, sms_fallback_enabled = EXCLUDED.sms_fallback_enabled, updated_at = now()
            """,
            {"id": user_id, "phone": phone, "enabled": enabled},
        )

    def drop_stale_routes(self, user_id: str, keep_phone: str) -> None:
        self._conn.execute(
            "DELETE FROM team_sms_thread_routes WHERE user_id = %(id)s AND phone <> %(phone)s",
            {"id": user_id, "phone": keep_phone},
        )

    def upsert_route(self, phone: str, user_id: str, thread_id: str) -> None:
        self._conn.execute(
            """
            INSERT INTO team_sms_thread_routes (tenant_id, phone, user_id, thread_id)
            VALUES (app_tenant(), %(phone)s, %(user_id)s, %(thread_id)s)
            ON CONFLICT (tenant_id, phone) DO UPDATE
            SET user_id = EXCLUDED.user_id, thread_id = EXCLUDED.thread_id, updated_at = now()
            """,
            {"phone": phone, "user_id": user_id, "thread_id": thread_id},
        )

    def route_for_phone(self, phone: str) -> dict | None:
        row = self._conn.execute(
            """
            SELECT r.thread_id, r.user_id
            FROM team_sms_thread_routes r
            JOIN users u ON u.id = r.user_id AND u.deleted_at IS NULL
            WHERE r.phone = %(phone)s
            """,
            {"phone": phone},
        ).fetchone()
        return dict(row) if row else None

    def texting(self) -> dict:
        row = self._conn.execute(
            """
            SELECT t.timezone,
                   COALESCE(s.from_number, '') AS from_number,
                   COALESCE(s.quiet_start, TIME '20:00') AS quiet_start,
                   COALESCE(s.quiet_end, TIME '08:00') AS quiet_end,
                   COALESCE(NULLIF(s.business_name, ''), t.name, 'Your team') AS company
            FROM tenants t
            LEFT JOIN texting_settings s ON s.tenant_id = t.id
            WHERE t.id = app_tenant()
            """
        ).fetchone()
        return dict(row) if row else {"timezone": "America/Los_Angeles", "from_number": "", "quiet_start": None, "quiet_end": None, "company": "Your team"}

    def company(self) -> str:
        return str(self.texting()["company"])


def _message_row(row) -> dict:
    data = dict(row)
    log = data.get("sms_log")
    if isinstance(log, str):
        data["sms_log"] = json.loads(log)
    return data
