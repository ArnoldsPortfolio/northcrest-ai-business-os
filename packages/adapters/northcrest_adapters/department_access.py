"""Which department agents this tenant has turned on. Tenant id is app_tenant()."""

from psycopg import Connection


class PostgresDepartmentAccess:
    def __init__(self, conn: Connection) -> None:
        self._conn = conn

    def enabled(self) -> frozenset[str]:
        rows = self._conn.execute(
            """
            SELECT department_key
            FROM assistant_department_access
            WHERE enabled
            """
        ).fetchall()
        return frozenset(row["department_key"] for row in rows)

    def replace(self, keys: tuple[str, ...]) -> frozenset[str]:
        self._conn.execute("DELETE FROM assistant_department_access")
        for key in keys:
            self._conn.execute(
                """
                INSERT INTO assistant_department_access (tenant_id, department_key, enabled)
                VALUES (app_tenant(), %(key)s, true)
                """,
                {"key": key},
            )
        return frozenset(keys)
