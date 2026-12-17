"""Postgres storage for Personal Assistant Agent threads, messages, and suggestions."""

import json
from decimal import Decimal

from northcrest_assistant.errors import AssistantRejected
from northcrest_assistant.schemas import NewMessage, NewSuggestion, NewThread, Suggestion, SuggestionDecision, ThreadRecord
from psycopg import Connection
from psycopg.errors import UniqueViolation

from northcrest_adapters.rows import plain_row


class AssistantThreadRepository:
    def __init__(self, conn: Connection) -> None:
        self._conn = conn

    def list_for_user(self, owner_user_id: str, limit: int, agent_key: str | None = None) -> list[ThreadRecord]:
        rows = self._conn.execute(
            """
            SELECT id, owner_user_id, title, channel, updated_at, agent_key
            FROM assistant_threads
            WHERE owner_user_id = %(user_id)s AND deleted_at IS NULL
              AND (%(agent_key)s::text IS NULL OR agent_key = %(agent_key)s)
            ORDER BY updated_at DESC
            LIMIT %(limit)s
            """,
            {"user_id": owner_user_id, "limit": limit, "agent_key": agent_key},
        ).fetchall()
        return [_thread(row) for row in rows]

    def insert(self, draft: NewThread) -> ThreadRecord:
        row = self._conn.execute(
            """
            INSERT INTO assistant_threads (tenant_id, owner_user_id, channel, agent_key)
            VALUES (app_tenant(), %(user_id)s, %(channel)s, %(agent_key)s)
            RETURNING id, owner_user_id, title, channel, updated_at, agent_key
            """,
            {"user_id": draft.owner_user_id, "channel": draft.channel, "agent_key": draft.agent_key},
        ).fetchone()
        return _thread(row)

    def get_for_user(self, thread_id: str, owner_user_id: str) -> ThreadRecord | None:
        row = self._conn.execute(
            """
            SELECT id, owner_user_id, title, channel, updated_at, agent_key
            FROM assistant_threads
            WHERE id = %(id)s AND owner_user_id = %(user_id)s AND deleted_at IS NULL
            """,
            {"id": thread_id, "user_id": owner_user_id},
        ).fetchone()
        if row is None:
            return None
        return _thread(row)

    def set_title_if_blank(self, thread_id: str, title: str) -> None:
        self._conn.execute(
            """
            UPDATE assistant_threads
            SET title = %(title)s
            WHERE id = %(id)s AND title = '' AND deleted_at IS NULL
            """,
            {"id": thread_id, "title": title[:80]},
        )

    def rename_for_user(self, thread_id: str, owner_user_id: str, title: str) -> ThreadRecord | None:
        row = self._conn.execute(
            """
            UPDATE assistant_threads
            SET title = %(title)s
            WHERE id = %(id)s AND owner_user_id = %(user_id)s AND deleted_at IS NULL
            RETURNING id, owner_user_id, title, channel, updated_at, agent_key
            """,
            {"id": thread_id, "user_id": owner_user_id, "title": title[:80]},
        ).fetchone()
        if row is None:
            return None
        return _thread(row)

    def delete_for_user(self, thread_id: str, owner_user_id: str) -> bool:
        row = self._conn.execute(
            """
            UPDATE assistant_threads
            SET deleted_at = now()
            WHERE id = %(id)s AND owner_user_id = %(user_id)s AND deleted_at IS NULL
            RETURNING id
            """,
            {"id": thread_id, "user_id": owner_user_id},
        ).fetchone()
        if row is None:
            return False
        self._conn.execute(
            """
            UPDATE assistant_messages
            SET deleted_at = now()
            WHERE thread_id = %(id)s AND deleted_at IS NULL
            """,
            {"id": thread_id},
        )
        return True

    def touch(self, thread_id: str) -> None:
        self._conn.execute(
            """
            UPDATE assistant_threads
            SET title = title
            WHERE id = %(id)s AND deleted_at IS NULL
            """,
            {"id": thread_id},
        )


class AssistantMessageRepository:
    def __init__(self, conn: Connection) -> None:
        self._conn = conn

    def recent_owner_lines(self, owner_user_id: str, agent_key: str, limit: int) -> list[dict]:
        rows = self._conn.execute(
            """
            SELECT m.id, m.role, m.body, m.created_at
            FROM assistant_messages m
            JOIN assistant_threads t ON t.id = m.thread_id
            WHERE t.owner_user_id = %(user_id)s AND t.agent_key = %(agent_key)s
              AND t.deleted_at IS NULL AND m.deleted_at IS NULL AND m.role = 'owner'
            ORDER BY m.created_at DESC
            LIMIT %(limit)s
            """,
            {"user_id": owner_user_id, "agent_key": agent_key, "limit": limit},
        ).fetchall()
        return [plain_row(row) for row in rows]

    def list_for_thread(self, thread_id: str, limit: int) -> list[dict]:
        rows = self._conn.execute(
            """
            SELECT id, role, modality, body, tool_name, model, created_at
            FROM (
              SELECT id, role, modality, body, tool_name, model, created_at, ordinal
              FROM assistant_messages
              WHERE thread_id = %(thread_id)s AND deleted_at IS NULL
              ORDER BY ordinal DESC
              LIMIT %(limit)s
            ) recent
            ORDER BY ordinal ASC
            """,
            {"thread_id": thread_id, "limit": limit},
        ).fetchall()
        return [plain_row(row) for row in rows]

    def truncate_from(self, thread_id: str, message_id: str) -> int:
        """Hides one owner line and everything after it. Returns how many lines were hidden."""
        cursor = self._conn.execute(
            """
            UPDATE assistant_messages SET deleted_at = now()
            WHERE thread_id = %(thread_id)s AND deleted_at IS NULL
              AND ordinal >= (
                SELECT ordinal FROM assistant_messages
                WHERE id = %(message_id)s AND thread_id = %(thread_id)s AND role = 'owner' AND deleted_at IS NULL
              )
            """,
            {"thread_id": thread_id, "message_id": message_id},
        )
        return int(cursor.rowcount)

    def append(self, message: NewMessage) -> dict:
        row = self._conn.execute(
            """
            INSERT INTO assistant_messages (
              tenant_id, thread_id, role, modality, body, tool_name, model,
              input_tokens, output_tokens, cost_amount
            )
            VALUES (
              app_tenant(), %(thread_id)s, %(role)s, %(modality)s, %(body)s, %(tool_name)s, %(model)s,
              %(input_tokens)s, %(output_tokens)s, %(cost_amount)s
            )
            RETURNING id, role, modality, body, model, tool_name
            """,
            {
                "thread_id": message.thread_id,
                "role": message.role,
                "modality": message.modality,
                "body": message.body,
                "tool_name": message.tool_name,
                "model": message.model,
                "input_tokens": message.input_tokens,
                "output_tokens": message.output_tokens,
                "cost_amount": message.cost_amount,
            },
        ).fetchone()
        return plain_row(row)


class AssistantSuggestionRepository:
    def __init__(self, conn: Connection) -> None:
        self._conn = conn

    def open_suggestions(self, limit: int) -> list[Suggestion]:
        rows = self._conn.execute(
            """
            SELECT id, thread_id, rule_key, title, reason, action_kind, gate_kind, required_role,
                   priority, money_impact_amount, score, status, dedupe_key
            FROM assistant_suggestions
            WHERE status = 'proposed' AND deleted_at IS NULL
            ORDER BY score DESC, priority ASC, created_at DESC
            LIMIT %(limit)s
            """,
            {"limit": limit},
        ).fetchall()
        return [_suggestion(row) for row in rows]

    def find_proposed(self, dedupe_key: str) -> Suggestion | None:
        row = self._conn.execute(
            """
            SELECT id, thread_id, rule_key, title, reason, action_kind, gate_kind, required_role,
                   priority, money_impact_amount, score, status, dedupe_key
            FROM assistant_suggestions
            WHERE dedupe_key = %(key)s AND status = 'proposed' AND deleted_at IS NULL
            LIMIT 1
            """,
            {"key": dedupe_key},
        ).fetchone()
        if row is None:
            return None
        return _suggestion(row)

    def insert_if_new(self, suggestion: NewSuggestion) -> Suggestion | None:
        if self.find_proposed(suggestion.dedupe_key) is not None:
            return None
        try:
            with self._conn.transaction():
                row = self._conn.execute(_INSERT_SUGGESTION, _suggestion_params(suggestion)).fetchone()
        except UniqueViolation:
            return None
        return _suggestion(row)

    def decide(self, decision: SuggestionDecision) -> Suggestion:
        _ = decision
        raise AssistantRejected("Suggestion decisions are not available yet")


class AssistantThreadStore:
    """One port over the thread and message repositories."""

    def __init__(self, conn: Connection) -> None:
        self._threads = AssistantThreadRepository(conn)
        self._messages = AssistantMessageRepository(conn)

    def list_threads(self, owner_user_id: str, limit: int, agent_key: str | None = None) -> list[ThreadRecord]:
        return self._threads.list_for_user(owner_user_id, limit, agent_key)

    def recent_for_agent(self, owner_user_id: str, agent_key: str, limit: int) -> list[dict]:
        return self._messages.recent_owner_lines(owner_user_id, agent_key, limit)

    def create_thread(self, draft: NewThread) -> ThreadRecord:
        return self._threads.insert(draft)

    def get_thread(self, thread_id: str, owner_user_id: str) -> ThreadRecord | None:
        return self._threads.get_for_user(thread_id, owner_user_id)

    def set_title_if_blank(self, thread_id: str, title: str) -> None:
        self._threads.set_title_if_blank(thread_id, title)

    def rename_thread(self, thread_id: str, owner_user_id: str, title: str) -> ThreadRecord | None:
        return self._threads.rename_for_user(thread_id, owner_user_id, title)

    def delete_thread(self, thread_id: str, owner_user_id: str) -> bool:
        return self._threads.delete_for_user(thread_id, owner_user_id)

    def list_messages(self, thread_id: str, limit: int) -> list[dict]:
        return self._messages.list_for_thread(thread_id, limit)

    def truncate_from(self, thread_id: str, message_id: str) -> int:
        return self._messages.truncate_from(thread_id, message_id)

    def append_message(self, message: NewMessage) -> dict:
        saved = self._messages.append(message)
        self._threads.touch(message.thread_id)
        return saved


def _thread(row) -> ThreadRecord:
    return ThreadRecord(
        id=str(row["id"]),
        owner_user_id=str(row["owner_user_id"]),
        title=row["title"] or "",
        channel=row["channel"],
        updated_at=row["updated_at"],
        agent_key=row["agent_key"] if "agent_key" in row.keys() else "personal-assistant",
    )


def _suggestion(row) -> Suggestion:
    money = row["money_impact_amount"]
    return Suggestion(
        id=str(row["id"]),
        thread_id=None if row["thread_id"] is None else str(row["thread_id"]),
        rule_key=row["rule_key"],
        title=row["title"],
        reason=row["reason"],
        action_kind=row["action_kind"],
        gate_kind=row["gate_kind"],
        required_role=row["required_role"],
        priority=int(row["priority"]),
        money_impact_amount=None if money is None else Decimal(money),
        score=Decimal(row["score"]),
        status=row["status"],
        dedupe_key=row["dedupe_key"],
    )


def _suggestion_params(suggestion: NewSuggestion) -> dict:
    return {
        "thread_id": suggestion.thread_id,
        "rule_key": suggestion.rule_key,
        "title": suggestion.title,
        "reason": suggestion.reason,
        "action_kind": suggestion.action_kind,
        "action_ref": json.dumps(suggestion.action_ref),
        "gate_kind": suggestion.gate_kind,
        "required_role": suggestion.required_role,
        "priority": suggestion.priority,
        "money": suggestion.money_impact_amount,
        "score": suggestion.score,
        "dedupe_key": suggestion.dedupe_key,
        "trigger_kind": suggestion.trigger_kind,
    }


_INSERT_SUGGESTION = """
INSERT INTO assistant_suggestions (
  tenant_id, thread_id, trigger_kind, rule_key, title, reason, action_kind, action_ref,
  gate_kind, required_role, priority, money_impact_amount, score, dedupe_key
)
VALUES (
  app_tenant(), %(thread_id)s, %(trigger_kind)s, %(rule_key)s, %(title)s, %(reason)s, %(action_kind)s,
  %(action_ref)s::jsonb, %(gate_kind)s, %(required_role)s, %(priority)s, %(money)s, %(score)s, %(dedupe_key)s
)
RETURNING id, thread_id, rule_key, title, reason, action_kind, gate_kind, required_role,
          priority, money_impact_amount, score, status, dedupe_key
"""
