"""The daily email summary. 'fact' lines come straight from the data. 'suggestion' lines are advice that needs a person's decision."""

from datetime import datetime, timedelta, timezone

from psycopg import Connection

from northcrest_db.mail_priority import asks_for_approval
from northcrest_db.mail_store import _SELECT, LISTS, MailStore

VISIT_GAP = timedelta(minutes=30)
LOOK_BACK = timedelta(days=7)
STALE_REPLY = timedelta(hours=24)


class MailSummary:
    def __init__(self, conn: Connection, store: MailStore) -> None:
        self._conn = conn
        self._store = store

    def visit(self, user_id: str) -> datetime:
        """When the person last looked. A new visit starts after 30 quiet minutes, so a refresh does not wipe the summary."""
        now = datetime.now(timezone.utc)
        row = self._conn.execute("SELECT since_at, last_active_at FROM mail_visits WHERE user_id = %(user)s", {"user": user_id}).fetchone()
        if row is None:
            since = now - timedelta(hours=24)
            self._conn.execute(
                "INSERT INTO mail_visits (tenant_id, user_id, since_at, last_active_at) VALUES (app_tenant(), %(user)s, %(since)s, %(now)s)",
                {"user": user_id, "since": since, "now": now},
            )
            return since
        since = row["last_active_at"] if now - row["last_active_at"] > VISIT_GAP else row["since_at"]
        since = max(since, now - LOOK_BACK)
        self._conn.execute(
            "UPDATE mail_visits SET since_at = %(since)s, last_active_at = %(now)s WHERE user_id = %(user)s",
            {"user": user_id, "since": since, "now": now},
        )
        return since

    def build(self, since: datetime, user_id: str) -> dict:
        threads = self._store._rows(
            f"""
            {_SELECT}
            WHERE ({LISTS["inbox"]}) ORDER BY t.last_message_at DESC LIMIT 200
            """
        )
        latest = self._latest_inbound([row["id"] for row in threads])
        now = datetime.now(timezone.utc)
        sections = [
            ("Important new conversations", self._new_important(threads, latest, since)),
            ("Decisions waiting for approval", self._approvals(threads, latest)),
            ("Overdue replies and follow-ups", self._overdue(threads, now)),
            ("Team activity needing attention", self._team(threads, now, user_id)),
            ("Suggested for today", self._suggestions(threads, now)),
        ]
        return {"since": since, "sections": [{"title": title, "items": items} for title, items in sections if items]}

    def _latest_inbound(self, ids: list) -> dict:
        rows = self._store._rows(
            """
            SELECT DISTINCT ON (thread_id) thread_id, body, sent_at FROM mail_messages
            WHERE thread_id = ANY(%(ids)s) AND direction = 'in' ORDER BY thread_id, sent_at DESC
            """,
            {"ids": ids},
        )
        return {row["thread_id"]: row for row in rows}

    def _new_important(self, threads: list, latest: dict, since: datetime) -> list:
        items = []
        for row in threads:
            got = latest.get(row["id"])
            if got and got["sent_at"] > since and row["priority"] in ("urgent", "high"):
                items.append(_fact(f"{row['priority'].capitalize()}: {row['subject']} ({row['priority_reason'].removeprefix('Suggested: ').rstrip('.')})", row))
        return items[:5]

    def _approvals(self, threads: list, latest: dict) -> list:
        items = []
        for row in threads:
            got = latest.get(row["id"])
            if row["needs_reply"] and got and asks_for_approval(row["subject"], got["body"]):
                items.append(_fact(f"{row['contact_name'] or row['contact_email']} is asking for approval: {row['subject']}", row))
        return items[:5]

    def _overdue(self, threads: list, now: datetime) -> list:
        items = []
        for row in threads:
            if row["overdue"]:
                items.append(_fact(f"Follow-up overdue: {row['subject']}", row))
            elif row["needs_reply"] and now - row["last_message_at"] > STALE_REPLY:
                days = (now - row["last_message_at"]).days
                waited = f"{days} day{'s' if days != 1 else ''}" if days else f"{(now - row['last_message_at']).seconds // 3600} hours"
                items.append(_fact(f"Reply overdue, waiting {waited}: {row['subject']}", row))
        return items[:6]

    def _team(self, threads: list, now: datetime, user_id: str) -> list:
        items = []
        for row in threads:
            if row["owner_id"] and str(row["owner_id"]) != user_id and row["needs_reply"] and row["priority"] in ("urgent", "high"):
                if now - row["last_message_at"] > timedelta(hours=4):
                    items.append(_fact(f"{row['owner_name']} owns this and it has waited: {row['subject']}", row))
            elif not row["owner_id"] and row["priority"] in ("urgent", "high"):
                items.append(_fact(f"Nobody owns this {row['priority']} conversation: {row['subject']}", row))
        return items[:5]

    def _suggestions(self, threads: list, now: datetime) -> list:
        items = []
        unowned = [row for row in threads if not row["owner_id"] and row["priority"] in ("urgent", "high")]
        for row in unowned[:2]:
            items.append(_suggest(f"Assign an owner to: {row['subject']}", row))
        waiting = sorted((row for row in threads if row["needs_reply"]), key=lambda row: row["last_message_at"])
        if waiting:
            items.append(_suggest(f"Reply to the one that has waited longest: {waiting[0]['subject']}", waiting[0]))
        for row in [row for row in threads if row["overdue"]][:2]:
            items.append(_suggest(f"Send a follow-up on: {row['subject']}", row))
        return items[:6]


def _fact(text: str, row: dict) -> dict:
    return {"kind": "fact", "text": text, "thread_id": row["id"]}


def _suggest(text: str, row: dict) -> dict:
    return {"kind": "suggestion", "text": text, "thread_id": row["id"]}
