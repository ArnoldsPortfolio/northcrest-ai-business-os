"""Product feedback rows. Tenant id is app_tenant(), never a parameter."""

from psycopg import Connection

_LIST_LIMIT = 50


class FeedbackStore:
    def __init__(self, conn: Connection) -> None:
        self._conn = conn

    def insert(self, user_id: str, rating: int | None, category: str, message: str) -> dict:
        row = self._conn.execute(
            """
            INSERT INTO product_feedback (tenant_id, user_id, rating, category, message)
            VALUES (app_tenant(), %(user_id)s::uuid, %(rating)s, %(category)s, %(message)s)
            RETURNING id, user_id, rating, category, message, created_at
            """,
            {"user_id": user_id, "rating": rating, "category": category, "message": message},
        ).fetchone()
        return dict(row)

    def list_for_user(self, user_id: str) -> list[dict]:
        rows = self._conn.execute(
            """
            SELECT f.id, f.user_id, f.rating, f.category, f.message, f.created_at, u.full_name AS author_name
            FROM product_feedback f
            JOIN users u ON u.id = f.user_id
            WHERE f.user_id = %(user_id)s::uuid AND f.deleted_at IS NULL
            ORDER BY f.created_at DESC
            LIMIT %(limit)s
            """,
            {"user_id": user_id, "limit": _LIST_LIMIT},
        ).fetchall()
        return [dict(row) for row in rows]

    def list_for_company(self) -> list[dict]:
        rows = self._conn.execute(
            """
            SELECT f.id, f.user_id, f.rating, f.category, f.message, f.created_at, u.full_name AS author_name
            FROM product_feedback f
            JOIN users u ON u.id = f.user_id
            WHERE f.deleted_at IS NULL
            ORDER BY f.created_at DESC
            LIMIT %(limit)s
            """,
            {"limit": _LIST_LIMIT},
        ).fetchall()
        return [dict(row) for row in rows]

    def company_name(self) -> str:
        row = self._conn.execute("SELECT name FROM tenants WHERE id = app_tenant() AND deleted_at IS NULL").fetchone()
        return str(row["name"]) if row else ""
