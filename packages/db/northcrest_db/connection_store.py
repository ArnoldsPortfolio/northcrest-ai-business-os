"""Sealed CRM connections for the session tenant. Tokens arrive already encrypted."""

from psycopg import Connection
from psycopg.types.json import Jsonb


class ConnectionStore:
    def __init__(self, conn: Connection) -> None:
        self._conn = conn

    def one(self, provider: str) -> dict | None:
        row = self._conn.execute(
            "SELECT id, provider, access_token, refresh_token, expires_at, label, meta, created_at FROM crm_connections "
            "WHERE provider = %(p)s AND deleted_at IS NULL",
            {"p": provider},
        ).fetchone()
        return dict(row) if row else None

    def connected(self) -> dict[str, dict]:
        rows = self._conn.execute("SELECT provider, label, created_at FROM crm_connections WHERE deleted_at IS NULL").fetchall()
        return {str(row["provider"]): dict(row) for row in rows}

    def save(self, provider: str, access: str, refresh: str, expires_in: int, label: str, user_id: str | None, meta: dict | None = None) -> None:
        self._conn.execute(
            "UPDATE crm_connections SET deleted_at = now() WHERE provider = %(p)s AND deleted_at IS NULL",
            {"p": provider},
        )
        self._conn.execute(
            """
            INSERT INTO crm_connections (tenant_id, provider, access_token, refresh_token, expires_at, label, connected_by, meta)
            VALUES (app_tenant(), %(p)s, %(a)s, %(r)s, now() + make_interval(secs => %(s)s), %(l)s, %(u)s, %(m)s)
            """,
            {"p": provider, "a": access, "r": refresh, "s": expires_in, "l": label, "u": user_id, "m": Jsonb(meta or {})},
        )

    def update_tokens(self, provider: str, access: str, refresh: str, expires_in: int) -> None:
        self._conn.execute(
            """
            UPDATE crm_connections SET access_token = %(a)s, refresh_token = CASE WHEN %(r)s = '' THEN refresh_token ELSE %(r)s END,
              expires_at = now() + make_interval(secs => %(s)s), updated_at = now()
            WHERE provider = %(p)s AND deleted_at IS NULL
            """,
            {"p": provider, "a": access, "r": refresh, "s": expires_in},
        )

    def set_meta(self, provider: str, meta: dict) -> None:
        self._conn.execute("UPDATE crm_connections SET meta = %s, updated_at = now() WHERE provider = %s AND deleted_at IS NULL", (Jsonb(meta), provider))

    def remove(self, provider: str) -> None:
        self._conn.execute("UPDATE crm_connections SET deleted_at = now() WHERE provider = %(p)s AND deleted_at IS NULL", {"p": provider})
