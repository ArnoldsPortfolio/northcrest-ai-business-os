"""Postgres row for one staff user's listen preference. Tenant id is app_tenant(), never a parameter."""

from psycopg import Connection


class PostgresListenPreference:
    def __init__(self, conn: Connection) -> None:
        self._conn = conn

    def read(self, user_id: str) -> bool:
        row = self._conn.execute(
            """
            SELECT auto_activate
            FROM assistant_listen_preferences
            WHERE user_id = %(user_id)s
            """,
            {"user_id": user_id},
        ).fetchone()
        if row is None:
            return False
        return bool(row["auto_activate"])

    def save(self, user_id: str, auto_activate: bool) -> bool:
        row = self._conn.execute(
            """
            INSERT INTO assistant_listen_preferences (tenant_id, user_id, auto_activate)
            VALUES (app_tenant(), %(user_id)s, %(auto_activate)s)
            ON CONFLICT (tenant_id, user_id)
            DO UPDATE SET auto_activate = EXCLUDED.auto_activate
            RETURNING auto_activate
            """,
            {"user_id": user_id, "auto_activate": auto_activate},
        ).fetchone()
        return bool(row["auto_activate"])
