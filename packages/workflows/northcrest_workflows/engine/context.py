"""The escalation context bundle: what a person taking over a stuck task needs so they never have to ask "what happened?"."""

from psycopg import Connection

_CUT = 500


def _clip(value) -> str:
    return str(value or "")[:_CUT]


class PostgresContextSource:
    """Reads the customer, their recent messages and calls, and what agents already did. The run's payload names the contact as `contact_id`."""

    def __init__(self, conn: Connection) -> None:
        self._conn = conn

    def __call__(self, run: dict) -> dict:
        contact_id = str((run.get("payload") or {}).get("contact_id") or "")
        return {
            "customer": self._customer(contact_id),
            "history": self._history(contact_id),
            "transcript": self._calls(contact_id),
            "agent_activity": self._agents(contact_id, run["id"]),
        }

    def _customer(self, contact_id: str) -> dict:
        row = self._conn.execute("SELECT full_name, email, phone FROM contacts WHERE id::text = %(c)s", {"c": contact_id}).fetchone() if contact_id else None
        return {"id": contact_id, "name": row["full_name"], "email": row["email"], "phone": row["phone"]} if row else {"id": contact_id}

    def _history(self, contact_id: str) -> list[dict]:
        rows = self._conn.execute(
            """
            SELECT m.direction, m.channel, m.body, m.created_at FROM messages m JOIN conversations c ON c.id = m.conversation_id
            WHERE c.contact_id::text = %(c)s AND m.deleted_at IS NULL ORDER BY m.created_at DESC LIMIT 20
            """,
            {"c": contact_id},
        ).fetchall()
        return [{"direction": r["direction"], "channel": r["channel"], "body": _clip(r["body"]), "at": r["created_at"]} for r in reversed(rows)]

    def _calls(self, contact_id: str) -> list[dict]:
        rows = self._conn.execute(
            """
            SELECT l.outcome, l.answers, l.created_at FROM call_logs l JOIN contacts k ON k.phone = l.from_number
            WHERE k.id::text = %(c)s ORDER BY l.created_at DESC LIMIT 5
            """,
            {"c": contact_id},
        ).fetchall()
        return [{"outcome": r["outcome"], "answers": r["answers"], "at": r["created_at"]} for r in reversed(rows)]

    def _agents(self, contact_id: str, run_id: str) -> list[dict]:
        rows = self._conn.execute(
            """
            SELECT agent_key, tool, summary, state, created_at FROM action_log
            WHERE args->>'contact_id' = %(c)s OR args->>'run_id' = %(r)s ORDER BY created_at DESC LIMIT 20
            """,
            {"c": contact_id, "r": run_id},
        ).fetchall()
        return [
            {"agent": r["agent_key"], "tool": r["tool"], "summary": _clip(r["summary"]), "state": r["state"], "at": r["created_at"]} for r in reversed(rows)
        ]
