"""Personal profile photos. The company id is app_tenant(), never a parameter."""

from psycopg import Connection


class AvatarStore:
    def __init__(self, conn: Connection) -> None:
        self._conn = conn

    def save(self, user_id: str, content_type: str, image: bytes) -> object | None:
        row = self._conn.execute(
            """
            INSERT INTO user_avatars (tenant_id, user_id, content_type, image, byte_size)
            SELECT app_tenant(), u.id, %(content_type)s, %(image)s, %(byte_size)s
            FROM users u
            WHERE u.id = %(user_id)s AND u.deleted_at IS NULL
            ON CONFLICT (user_id) DO UPDATE
            SET content_type = EXCLUDED.content_type,
                image = EXCLUDED.image,
                byte_size = EXCLUDED.byte_size,
                deleted_at = NULL,
                updated_at = now()
            RETURNING updated_at
            """,
            {"user_id": user_id, "content_type": content_type, "image": image, "byte_size": len(image)},
        ).fetchone()
        return row["updated_at"] if row else None

    def clear(self, user_id: str) -> None:
        self._conn.execute("DELETE FROM user_avatars WHERE user_id = %(user_id)s", {"user_id": user_id})

    def read(self, user_id: str) -> tuple[bytes, str] | None:
        row = self._conn.execute(
            """
            SELECT a.content_type, a.image
            FROM user_avatars a
            JOIN users u ON u.id = a.user_id AND u.deleted_at IS NULL
            WHERE a.user_id = %(user_id)s AND a.deleted_at IS NULL
            """,
            {"user_id": user_id},
        ).fetchone()
        if row is None:
            return None
        return bytes(row["image"]), str(row["content_type"])

    def stamp(self, user_id: str) -> object | None:
        row = self._conn.execute(
            """
            SELECT a.updated_at
            FROM user_avatars a
            JOIN users u ON u.id = a.user_id AND u.deleted_at IS NULL
            WHERE a.user_id = %(user_id)s AND a.deleted_at IS NULL
            """,
            {"user_id": user_id},
        ).fetchone()
        return row["updated_at"] if row else None
