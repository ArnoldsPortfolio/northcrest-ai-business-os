"""Files sent in an assistant chat. The company id is app_tenant(), never a parameter."""

from psycopg import Connection

TENANT_STORAGE_LIMIT = 500 * 1024 * 1024


class ChatAttachmentStore:
    def __init__(self, conn: Connection) -> None:
        self._conn = conn

    def used_bytes(self) -> int:
        row = self._conn.execute("SELECT COALESCE(SUM(byte_size), 0)::bigint AS used FROM chat_attachments WHERE deleted_at IS NULL").fetchone()
        return int(row["used"])

    def save(self, user_id: str, filename: str, kind: str, content_type: str, data: bytes, text_excerpt: str, scan_status: str = "unscanned") -> dict:
        row = self._conn.execute(
            """
            INSERT INTO chat_attachments (tenant_id, user_id, filename, kind, content_type, byte_size, data, text_excerpt, scan_status)
            VALUES (app_tenant(), %(user_id)s, %(filename)s, %(kind)s, %(content_type)s, %(size)s, %(data)s, %(text)s, %(scan)s)
            RETURNING id::text AS id, filename, kind, content_type, byte_size
            """,
            {
                "user_id": user_id,
                "filename": filename,
                "kind": kind,
                "content_type": content_type,
                "size": len(data),
                "data": data,
                "text": text_excerpt,
                "scan": scan_status,
            },
        ).fetchone()
        return _meta(row)

    def get(self, attachment_id: str) -> dict | None:
        row = self._conn.execute(
            """
            SELECT id::text AS id, user_id::text AS user_id, thread_id::text AS thread_id, filename, kind, content_type, byte_size, data
            FROM chat_attachments WHERE id = %(id)s AND deleted_at IS NULL
            """,
            {"id": attachment_id},
        ).fetchone()
        if row is None:
            return None
        return {**_meta(row), "user_id": row["user_id"], "thread_id": row["thread_id"], "data": bytes(row["data"])}

    def for_send(self, user_id: str, ids: list[str], thread_id: str) -> list[dict]:
        """The sender's own files that are not on another chat, in the order they were picked."""
        if not ids:
            return []
        rows = self._conn.execute(
            """
            SELECT id::text AS id, filename, kind, content_type, byte_size, data, text_excerpt
            FROM chat_attachments
            WHERE id = ANY(%(ids)s::uuid[]) AND user_id = %(user_id)s AND deleted_at IS NULL
              AND (thread_id IS NULL OR thread_id = %(thread_id)s) AND message_id IS NULL
            """,
            {"ids": ids, "user_id": user_id, "thread_id": thread_id},
        ).fetchall()
        by_id = {row["id"]: {**_meta(row), "data": bytes(row["data"]), "text_excerpt": row["text_excerpt"]} for row in rows}
        return [by_id[item] for item in ids if item in by_id]

    def link(self, ids: list[str], thread_id: str, message_id: str) -> None:
        if not ids:
            return
        self._conn.execute(
            "UPDATE chat_attachments SET thread_id = %(thread)s, message_id = %(message)s WHERE id = ANY(%(ids)s::uuid[]) AND message_id IS NULL",
            {"ids": ids, "thread": thread_id, "message": message_id},
        )

    def for_thread(self, thread_id: str) -> list[dict]:
        rows = self._conn.execute(
            """
            SELECT id::text AS id, message_id::text AS message_id, filename, kind, content_type, byte_size
            FROM chat_attachments
            WHERE thread_id = %(thread)s AND message_id IS NOT NULL AND deleted_at IS NULL
            ORDER BY created_at
            """,
            {"thread": thread_id},
        ).fetchall()
        return [{**_meta(row), "message_id": row["message_id"]} for row in rows]

    def history(self, thread_id: str) -> list[dict]:
        """What the model may re-read on later turns: names, extracted text, and the image bytes."""
        rows = self._conn.execute(
            """
            SELECT id::text AS id, message_id::text AS message_id, filename, kind, content_type, byte_size, text_excerpt,
                   CASE WHEN kind = 'image' THEN data ELSE NULL END AS data
            FROM chat_attachments
            WHERE thread_id = %(thread)s AND message_id IS NOT NULL AND deleted_at IS NULL AND kind <> 'video'
            ORDER BY created_at
            """,
            {"thread": thread_id},
        ).fetchall()
        return [
            {**_meta(row), "message_id": row["message_id"], "text_excerpt": row["text_excerpt"], "data": bytes(row["data"]) if row["data"] else b""}
            for row in rows
        ]


def _meta(row) -> dict:
    return {"id": row["id"], "name": row["filename"], "kind": row["kind"], "content_type": row["content_type"], "size": int(row["byte_size"])}
