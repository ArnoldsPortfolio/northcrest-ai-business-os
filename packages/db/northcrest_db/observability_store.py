"""Insert, list, and prune observability events. Callers pass the role DSN they already use."""

import json

import psycopg
from psycopg.rows import dict_row
from psycopg.types.json import Json

_LEVELS = frozenset({"info", "warning", "error"})
_CATEGORIES = frozenset({"api", "worker", "scheduler", "webhook"})


class ObservabilityStore:
    def __init__(self, dsn: str) -> None:
        self._dsn = dsn

    def insert(self, event: dict) -> None:
        with psycopg.connect(self._dsn) as conn:
            conn.execute(
                """
                INSERT INTO observability_events
                  (category, level, service, source, message, status_code, duration_ms, status, summary)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
                """,
                (
                    event["category"],
                    event["level"],
                    event.get("service") or "",
                    event.get("source") or "",
                    event.get("message") or "",
                    event.get("status_code"),
                    event.get("duration_ms"),
                    event.get("status") or "",
                    Json(event.get("summary") or {}),
                ),
            )
            conn.commit()

    def prune(self, days: int) -> int:
        with psycopg.connect(self._dsn, row_factory=dict_row) as conn:
            row = conn.execute("SELECT prune_observability_events(%s) AS removed", (days,)).fetchone()
            conn.commit()
        return int((row or {}).get("removed") or 0)

    def recent(self, *, level: str = "", category: str = "", runs: bool = False, limit: int = 50) -> list[dict]:
        clauses = ["TRUE"]
        params: list = []
        if level in _LEVELS:
            clauses.append("level = %s")
            params.append(level)
        if category in _CATEGORIES:
            clauses.append("category = %s")
            params.append(category)
        if runs:
            clauses.append("category IN ('worker', 'scheduler', 'webhook')")
        else:
            clauses.append("category = 'api'")
        params.append(limit)
        sql = (
            "SELECT id, category, level, service, source, message, status_code, duration_ms, status, summary, created_at "
            f"FROM observability_events WHERE {' AND '.join(clauses)} ORDER BY created_at DESC LIMIT %s"
        )
        with psycopg.connect(self._dsn, row_factory=dict_row) as conn:
            rows = conn.execute(sql, params).fetchall()
        return [_present(row) for row in rows]

    def error_counts(self) -> dict[str, int]:
        with psycopg.connect(self._dsn, row_factory=dict_row) as conn:
            row = conn.execute(
                """
                SELECT
                  count(*) FILTER (WHERE created_at >= now() - interval '24 hours') AS day,
                  count(*) FILTER (WHERE created_at >= now() - interval '7 days') AS week
                FROM observability_events
                WHERE level = 'error'
                """
            ).fetchone()
        return {"count_24h": int(row["day"] or 0), "count_7d": int(row["week"] or 0)}

    def reminder_holds(self) -> int:
        with psycopg.connect(self._dsn, row_factory=dict_row) as conn:
            row = conn.execute(
                """
                SELECT coalesce(sum((summary->>'held')::int), 0) AS held
                FROM observability_events
                WHERE source = 'appointment_reminders'
                  AND created_at >= now() - interval '7 days'
                """
            ).fetchone()
        return int(row["held"] or 0)


def _present(row: dict) -> dict:
    summary = row.get("summary") or {}
    if isinstance(summary, str):
        summary = json.loads(summary)
    return {
        "id": str(row["id"]),
        "category": row["category"],
        "level": row["level"],
        "service": row["service"],
        "source": row["source"],
        "message": row["message"],
        "status_code": row["status_code"],
        "duration_ms": row["duration_ms"],
        "status": row["status"],
        "summary": summary,
        "created_at": row["created_at"].isoformat() if row.get("created_at") else "",
    }
