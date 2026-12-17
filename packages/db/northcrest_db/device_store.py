"""Phones signed in for push, for the session tenant."""

from psycopg import Connection


class DeviceStore:
    def __init__(self, conn: Connection) -> None:
        self._conn = conn

    def register(self, user_id: str, platform: str, token: str) -> None:
        self._conn.execute("SELECT app_release_device_token(%s)", (token,))
        self._conn.execute(
            "INSERT INTO device_tokens (tenant_id, user_id, platform, token) VALUES (app_tenant(), %s, %s, %s)",
            (user_id, platform, token),
        )

    def remove(self, user_id: str, token: str) -> None:
        self._conn.execute("UPDATE device_tokens SET deleted_at = now() WHERE user_id = %s AND token = %s AND deleted_at IS NULL", (user_id, token))

    def drop(self, token: str) -> None:
        self._conn.execute("UPDATE device_tokens SET deleted_at = now() WHERE token = %s AND deleted_at IS NULL", (token,))

    def count_for(self, user_id: str) -> int:
        row = self._conn.execute("SELECT count(*) AS n FROM device_tokens WHERE user_id = %s AND deleted_at IS NULL", (user_id,)).fetchone()
        return int(row["n"])

    def tokens_for_user(self, user_id: str) -> list[str]:
        rows = self._conn.execute("SELECT token FROM device_tokens WHERE user_id = %s AND deleted_at IS NULL", (user_id,)).fetchall()
        return [str(row["token"]) for row in rows]

    def tokens_for_roles(self, roles: list[str]) -> list[str]:
        rows = self._conn.execute(
            """
            SELECT d.token FROM device_tokens d JOIN users u ON u.id = d.user_id
            WHERE d.deleted_at IS NULL AND u.deleted_at IS NULL AND u.role = ANY(%s)
            """,
            (roles,),
        ).fetchall()
        return [str(row["token"]) for row in rows]
