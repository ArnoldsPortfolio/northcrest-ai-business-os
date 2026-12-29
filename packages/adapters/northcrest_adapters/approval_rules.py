"""Postgres side of "always allow" rules: one standing note per kind of planned action."""

from decimal import Decimal

from psycopg import Connection


class PostgresApprovalRules:
    def __init__(self, conn: Connection) -> None:
        self._conn = conn

    def rules(self) -> dict[str, Decimal | None]:
        rows = self._conn.execute("SELECT kind, max_amount FROM approval_rules").fetchall()
        return {str(row["kind"]): row["max_amount"] for row in rows}

    def listed(self) -> list[dict]:
        rows = self._conn.execute("SELECT kind, max_amount, created_at FROM approval_rules ORDER BY created_at").fetchall()
        return [{"kind": str(row["kind"]), "max_amount": row["max_amount"], "created_at": row["created_at"]} for row in rows]

    def allow(self, kind: str, max_amount: Decimal | None, user_id: str) -> None:
        self._conn.execute(
            """
            INSERT INTO approval_rules (tenant_id, kind, max_amount, created_by) VALUES (app_tenant(), %(kind)s, %(amount)s, %(user)s)
            ON CONFLICT (tenant_id, kind) DO UPDATE SET max_amount = EXCLUDED.max_amount, created_by = EXCLUDED.created_by, created_at = now()
            """,
            {"kind": kind, "amount": max_amount, "user": user_id or None},
        )

    def remove(self, kind: str) -> None:
        self._conn.execute("DELETE FROM approval_rules WHERE kind = %(kind)s", {"kind": kind})
