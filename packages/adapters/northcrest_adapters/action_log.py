"""The action ledger. Every agent action gets a row, whether it ran, failed, or was refused."""

import json

from psycopg import Connection

from northcrest_adapters.rows import plain_row


class PostgresActionLog:
    def __init__(self, conn: Connection) -> None:
        self._conn = conn

    def record(self, entry: dict) -> dict:
        row = self._conn.execute(
            """
            INSERT INTO action_log (
              tenant_id, thread_id, agent_key, tool, level, approval, summary, args, state, result, error, actor_user_id, finished_at
            )
            VALUES (
              app_tenant(), %(thread_id)s, %(agent_key)s, %(tool)s, %(level)s, %(approval)s, %(summary)s,
              %(args)s, %(state)s, %(result)s, %(error)s, %(actor)s,
              CASE WHEN %(state)s IN ('completed', 'failed', 'rejected', 'canceled', 'expired', 'partial') THEN now() END
            )
            RETURNING id, request_id, state
            """,
            {
                "thread_id": entry.get("thread_id"),
                "agent_key": entry.get("agent_key", ""),
                "tool": entry["tool"],
                "level": entry["level"],
                "approval": entry["approval"],
                "summary": entry.get("summary", "")[:300],
                "args": json.dumps(entry.get("args") or {}, default=str),
                "state": entry["state"],
                "result": json.dumps(entry.get("result") or {}, default=str),
                "error": entry.get("error", "")[:500],
                "actor": entry.get("actor") or None,
            },
        ).fetchone()
        return plain_row(row or {})

    def recent(self, limit: int) -> list[dict]:
        rows = self._conn.execute(
            """
            SELECT l.id, l.agent_key, l.tool, l.level, l.approval, l.summary, l.state, l.error, l.created_at, l.finished_at
            FROM action_log l
            ORDER BY l.created_at DESC
            LIMIT %(limit)s
            """,
            {"limit": limit},
        ).fetchall()
        return [plain_row(row) for row in rows]
