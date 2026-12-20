"""In-memory ports for Personal Assistant Agent tests. No database and no network."""

from dataclasses import replace
from datetime import datetime, timezone
from decimal import Decimal

from northcrest_assistant.schemas import NewMessage, NewSuggestion, NewThread, Suggestion, ThreadRecord


class MemoryThreads:
    def __init__(self) -> None:
        self.threads: dict[str, ThreadRecord] = {}
        self.messages: list[dict] = []
        self._seq = 0

    def list_threads(self, owner_user_id: str, limit: int, agent_key: str | None = None) -> list[ThreadRecord]:
        rows = [row for row in self.threads.values() if row.owner_user_id == owner_user_id]
        if agent_key:
            rows = [row for row in rows if row.agent_key == agent_key]
        rows.sort(key=_stamp, reverse=True)
        return rows[:limit]

    def recent_for_agent(self, owner_user_id: str, agent_key: str, limit: int) -> list[dict]:
        ids = {row.id for row in self.threads.values() if row.owner_user_id == owner_user_id and row.agent_key == agent_key}
        rows = [row for row in self.messages if row["thread_id"] in ids and row["role"] == "owner"]
        return rows[-limit:]

    def create_thread(self, draft: NewThread) -> ThreadRecord:
        self._seq += 1
        row = ThreadRecord(
            id=f"thread-{self._seq}",
            owner_user_id=draft.owner_user_id,
            title="",
            channel=draft.channel,
            updated_at=datetime.now(timezone.utc),
            agent_key=draft.agent_key,
        )
        self.threads[row.id] = row
        return row

    def get_thread(self, thread_id: str, owner_user_id: str) -> ThreadRecord | None:
        row = self.threads.get(thread_id)
        if row is None or row.owner_user_id != owner_user_id:
            return None
        return row

    def set_title_if_blank(self, thread_id: str, title: str) -> None:
        row = self.threads.get(thread_id)
        if row is None or row.title:
            return
        self.threads[thread_id] = replace(row, title=title[:80], updated_at=datetime.now(timezone.utc))

    def rename_thread(self, thread_id: str, owner_user_id: str, title: str) -> ThreadRecord | None:
        row = self.get_thread(thread_id, owner_user_id)
        if row is None:
            return None
        renamed = replace(row, title=title[:80], updated_at=datetime.now(timezone.utc))
        self.threads[thread_id] = renamed
        return renamed

    def delete_thread(self, thread_id: str, owner_user_id: str) -> bool:
        row = self.get_thread(thread_id, owner_user_id)
        if row is None:
            return False
        del self.threads[thread_id]
        self.messages = [row for row in self.messages if row["thread_id"] != thread_id]
        return True

    def list_messages(self, thread_id: str, limit: int) -> list[dict]:
        rows = [row for row in self.messages if row["thread_id"] == thread_id]
        return rows[-limit:]

    def truncate_from(self, thread_id: str, message_id: str) -> int:
        rows = self.messages
        at = next((i for i, row in enumerate(rows) if row["id"] == message_id and row["thread_id"] == thread_id and row["role"] == "owner"), None)
        if at is None:
            return 0
        gone = [row for row in rows[at:] if row["thread_id"] == thread_id]
        self.messages = [row for row in rows if row not in gone]
        return len(gone)

    def append_message(self, message: NewMessage) -> dict:
        self._seq += 1
        saved = {
            "id": f"msg-{self._seq}",
            "thread_id": message.thread_id,
            "role": message.role,
            "modality": message.modality,
            "body": message.body,
            "model": message.model,
            "tool_name": message.tool_name,
            "cost_amount": message.cost_amount,
        }
        self.messages.append(saved)
        return saved


class MemorySuggestions:
    def __init__(self) -> None:
        self.rows: list[Suggestion] = []
        self._seq = 0

    def open_suggestions(self, limit: int) -> list[Suggestion]:
        open_rows = [row for row in self.rows if row.status == "proposed"]
        return open_rows[:limit]

    def find_proposed(self, dedupe_key: str) -> Suggestion | None:
        for row in self.rows:
            if row.dedupe_key == dedupe_key and row.status == "proposed":
                return row
        return None

    def insert_if_new(self, suggestion: NewSuggestion) -> Suggestion | None:
        if self.find_proposed(suggestion.dedupe_key) is not None:
            return None
        self._seq += 1
        stored = Suggestion(
            id=f"sug-{self._seq}",
            thread_id=suggestion.thread_id,
            rule_key=suggestion.rule_key,
            title=suggestion.title,
            reason=suggestion.reason,
            action_kind=suggestion.action_kind,
            gate_kind=suggestion.gate_kind,
            required_role=suggestion.required_role,
            priority=suggestion.priority,
            money_impact_amount=suggestion.money_impact_amount,
            score=suggestion.score,
            status="proposed",
            dedupe_key=suggestion.dedupe_key,
        )
        self.rows.append(stored)
        return stored

    def decide(self, decision) -> Suggestion:
        raise AssertionError(decision)


class FixedFleet:
    def __init__(self, snapshot: dict | None = None) -> None:
        self.snapshot = snapshot or {
            "counts": {"leads": 0, "open_jobs": 0, "quotes_waiting": 0, "open_escalations": 0},
            "quotes": [],
            "invoices": [],
            "escalations": [],
            "leads": [],
            "appointments": [],
            "metrics": [],
            "activity": [],
        }

    def counts(self) -> dict[str, int]:
        return dict(self.snapshot["counts"])

    def find_person(self, query: str) -> list[dict]:
        needle = query.strip().lower()
        rows = list(self.snapshot.get("people") or [])
        if not needle:
            return []
        return [row for row in rows if needle in str(row.get("full_name") or "").lower()]

    def metrics(self) -> list[dict]:
        return list(self.snapshot["metrics"])

    def activity(self, limit: int) -> list[dict]:
        return list(self.snapshot["activity"])[:limit]

    def list_records(self, kind: str, limit: int) -> list[dict]:
        return list(self.snapshot.get(kind) or [])[:limit]

    def recent_events(self, since: datetime, limit: int) -> list[dict]:
        _ = since
        return []

    def sales_summary(self, start: datetime, end: datetime, limit: int = 5) -> dict:
        _ = (start, end, limit)
        return {"revenue": "0", "payments": 0, "top_sellers": []}

    def list_inbox(self, limit: int = 20) -> list[dict]:
        return list(self.snapshot.get("inbox") or [])[:limit]

    def list_customers(self, limit: int = 20) -> list[dict]:
        return list(self.snapshot.get("customers") or [])[:limit]

    def list_callbacks(self, limit: int = 20) -> list[dict]:
        rows = [row for row in self.snapshot.get("escalations") or [] if str(row.get("status") or "open") == "open"]
        return rows[:limit]


def waiting_quote_fleet() -> FixedFleet:
    return FixedFleet(
        {
            "counts": {"leads": 2, "open_jobs": 1, "quotes_waiting": 1, "open_escalations": 0},
            "quotes": [
                {
                    "id": "quote-1",
                    "title": "Water heater replacement",
                    "status": "needs_review",
                    "total_amount": "6800.00",
                    "needs_review": True,
                }
            ],
            "invoices": [],
            "escalations": [],
            "leads": [],
            "appointments": [],
            "metrics": [],
            "activity": [],
        }
    )


def money(value: str) -> Decimal:
    return Decimal(value)


def _stamp(row: ThreadRecord) -> datetime:
    if row.updated_at is None:
        return datetime.min.replace(tzinfo=timezone.utc)
    if row.updated_at.tzinfo is None:
        return row.updated_at.replace(tzinfo=timezone.utc)
    return row.updated_at
