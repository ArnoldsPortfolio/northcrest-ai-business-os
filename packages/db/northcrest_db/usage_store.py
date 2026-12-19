"""One row per call to the language model. Token counts only: no message text is stored."""

from uuid import UUID

from psycopg import Connection


class PostgresModelUsage:
    def __init__(self, conn: Connection) -> None:
        self._conn = conn

    def record(self, turn_id: str, thread_id: str | None, kind: str, model: str, prompt_tokens: int, completion_tokens: int) -> None:
        try:
            thread = str(UUID(thread_id)) if thread_id else None
        except ValueError:
            thread = None
        self._conn.execute(
            """
            INSERT INTO model_usage (tenant_id, turn_id, thread_id, kind, model, prompt_tokens, completion_tokens)
            VALUES (app_tenant(), %(turn)s, %(thread)s, %(kind)s, %(model)s, %(p)s, %(c)s)
            """,
            {"turn": turn_id, "thread": thread, "kind": kind, "model": model[:80], "p": max(0, prompt_tokens), "c": max(0, completion_tokens)},
        )

    def summary(self, days: int) -> dict:
        """Measured totals for the last N days, and the average cost of one chat turn."""
        days = max(1, min(90, days))
        total = self._conn.execute(
            """
            SELECT count(*) AS calls, count(DISTINCT turn_id) AS turns,
                   coalesce(sum(prompt_tokens), 0) AS prompt, coalesce(sum(completion_tokens), 0) AS completion
            FROM model_usage WHERE created_at > now() - make_interval(days => %(d)s)
            """,
            {"d": days},
        ).fetchone()
        kinds = self._conn.execute(
            """
            SELECT kind, count(*) AS calls, coalesce(sum(prompt_tokens), 0) AS prompt, coalesce(sum(completion_tokens), 0) AS completion
            FROM model_usage WHERE created_at > now() - make_interval(days => %(d)s) GROUP BY kind ORDER BY kind
            """,
            {"d": days},
        ).fetchall()
        per_day = self._conn.execute(
            """
            SELECT created_at::date AS day, count(DISTINCT turn_id) AS turns,
                   coalesce(sum(prompt_tokens + completion_tokens), 0) AS tokens
            FROM model_usage WHERE created_at > now() - make_interval(days => %(d)s) GROUP BY 1 ORDER BY 1
            """,
            {"d": days},
        ).fetchall()
        turns = int(total["turns"])
        prompt, completion = int(total["prompt"]), int(total["completion"])
        return {
            "days": days,
            "turns": turns,
            "model_calls": int(total["calls"]),
            "prompt_tokens": prompt,
            "completion_tokens": completion,
            "per_turn": {
                "model_calls": round(int(total["calls"]) / turns, 2) if turns else None,
                "prompt_tokens": round(prompt / turns) if turns else None,
                "completion_tokens": round(completion / turns) if turns else None,
            },
            "by_kind": [
                {"kind": row["kind"], "calls": int(row["calls"]), "prompt_tokens": int(row["prompt"]), "completion_tokens": int(row["completion"])}
                for row in kinds
            ],
            "per_day": [{"day": row["day"].isoformat(), "turns": int(row["turns"]), "tokens": int(row["tokens"])} for row in per_day],
        }
