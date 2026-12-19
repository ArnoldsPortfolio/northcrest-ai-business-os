"""Postgres adapter for the business email dashboard. Row-level security scopes every query to the session tenant."""

from datetime import datetime, timedelta, timezone

from psycopg import Connection

from northcrest_db.mail_category import suggest_category
from northcrest_db.mail_priority import needs_reply, suggest_priority

# A snoozed thread counts as open again once its time has passed, so nothing needs a clock job to come back.
EFFECTIVE = "CASE WHEN t.status = 'snoozed' AND t.snoozed_until <= now() THEN 'open' ELSE t.status END"
LIVE = f"({EFFECTIVE}) IN ('open', 'waiting')"
OVERDUE = f"({EFFECTIVE}) IN ('open', 'waiting') AND t.follow_up_at IS NOT NULL AND t.follow_up_at < now()"

# Each dashboard card is one filter. The card counts and the list behind each card use the same text, so they always agree.
LISTS = {
    "inbox": LIVE,
    "attention": f"{LIVE} AND t.priority IN ('urgent', 'high')",
    "needs_reply": f"({EFFECTIVE}) = 'open' AND t.needs_reply",
    "waiting": f"({EFFECTIVE}) = 'waiting'",
    "overdue": OVERDUE,
    "unassigned": f"{LIVE} AND t.owner_id IS NULL",
    "workload": f"(({LIVE} AND t.owner_id IS NULL) OR ({OVERDUE}))",
    "snoozed": "t.status = 'snoozed' AND t.snoozed_until > now()",
    "resolved": "t.status = 'resolved'",
    "all": "true",
}

_PRIORITY_ORDER = "CASE t.priority WHEN 'urgent' THEN 0 WHEN 'high' THEN 1 WHEN 'normal' THEN 2 ELSE 3 END"

_SELECT = f"""
SELECT t.id, t.subject, t.summary, t.contact_name, t.contact_email, t.category, t.category_manual, t.priority, t.priority_reason,
       ({EFFECTIVE}) AS status, t.needs_reply, t.owner_id, u.full_name AS owner_name, t.follow_up_at, t.snoozed_until,
       t.last_message_at, t.account_id, a.label AS account_label, a.address AS account_address, a.provider AS account_provider,
       ({OVERDUE}) AS overdue, t.priority_manual, COALESCE(c.important, false) AS contact_important
FROM mail_threads t
JOIN mail_accounts a ON a.id = t.account_id
LEFT JOIN users u ON u.id = t.owner_id
LEFT JOIN mail_contacts c ON lower(c.email) = lower(t.contact_email)
"""


_EQUALS = {
    "account_id": "t.account_id = %(account_id)s",
    "category": "t.category = %(category)s",
    "status": f"({EFFECTIVE}) = %(status)s",
    "sender": "(t.contact_name ILIKE %(sender)s OR t.contact_email ILIKE %(sender)s)",
    "since": "t.last_message_at >= %(since)s",
    "until": "t.last_message_at < %(until)s",
}

_SEARCH = """(t.subject ILIKE %(q)s OR t.contact_name ILIKE %(q)s OR t.contact_email ILIKE %(q)s OR EXISTS (
  SELECT 1 FROM mail_messages m WHERE m.thread_id = t.id AND (m.body ILIKE %(q)s
    OR EXISTS (SELECT 1 FROM unnest(m.attachments) AS file WHERE file ILIKE %(q)s))))"""


def _clauses(filters: dict) -> tuple[list[str], dict]:
    """The WHERE pieces for a list plus every filter the person picked. Filters combine with AND."""
    where = [LISTS.get(filters.get("list") or "inbox", LISTS["inbox"])]
    params: dict = {}
    for key, clause in _EQUALS.items():
        if filters.get(key):
            where.append(clause)
            params[key] = like(filters[key]) if key == "sender" else filters[key]
    owner = filters.get("owner")
    if owner == "unassigned":
        where.append("t.owner_id IS NULL")
    elif owner:
        where.append("t.owner_id = %(owner)s")
        params["owner"] = owner
    query = (filters.get("q") or "").strip()
    if query:
        where.append(_SEARCH)
        params["q"] = like(query)
    return where, params


class MailNotFound(Exception):
    pass


class MailRejected(Exception):
    pass


def like(value: str) -> str:
    """Escape LIKE wildcards so a search for 100% finds 100%."""
    return "%" + value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"


class MailStore:
    def __init__(self, conn: Connection) -> None:
        self._conn = conn

    def accounts(self) -> list[dict]:
        return self._rows(
            "SELECT id, label, address, provider, last_synced_at, sync_error, (disconnected_at IS NOT NULL) AS disconnected "
            "FROM mail_accounts WHERE deleted_at IS NULL ORDER BY label"
        )

    def members(self) -> list[dict]:
        return self._rows("SELECT id, full_name, role FROM users WHERE deleted_at IS NULL AND role <> 'platform_admin' ORDER BY full_name")

    def categories(self) -> list[str]:
        rows = self._rows("SELECT DISTINCT category FROM mail_threads ORDER BY category")
        return [row["category"] for row in rows]

    def counts(self) -> dict:
        row = self._conn.execute(
            f"""
            SELECT
              count(*) FILTER (WHERE {LISTS["attention"]}) AS attention,
              count(*) FILTER (WHERE {LISTS["needs_reply"]}) AS needs_reply,
              count(*) FILTER (WHERE {LISTS["waiting"]}) AS waiting,
              count(*) FILTER (WHERE {LISTS["overdue"]}) AS overdue,
              count(*) FILTER (WHERE {LISTS["unassigned"]}) AS unassigned,
              count(*) FILTER (WHERE {LISTS["workload"]}) AS workload,
              count(*) FILTER (WHERE {LISTS["snoozed"]}) AS snoozed
            FROM mail_threads t
            """
        ).fetchone()
        return {key: int(value) for key, value in row.items()}

    def threads(self, filters: dict) -> list[dict]:
        where, params = _clauses(filters)
        query = (filters.get("q") or "").strip()
        order = "t.last_message_at DESC" if filters.get("sort") == "date" else f"{_PRIORITY_ORDER}, t.last_message_at DESC"
        rows = self._rows(f"{_SELECT} WHERE {' AND '.join(where)} ORDER BY {order} LIMIT 200", params)
        if query:
            found = self._matches([row["id"] for row in rows], query)
            for row in rows:
                row["match"] = found.get(row["id"], "")
        return rows

    def thread(self, thread_id: str) -> dict:
        rows = self._rows(f"{_SELECT} WHERE t.id = %(id)s", {"id": thread_id})
        if not rows:
            raise MailNotFound("That conversation was not found")
        thread = rows[0]
        thread["messages"] = self._rows(
            """
            SELECT m.id, m.direction, m.from_name, m.from_email, m.to_email, m.body, m.attachments, m.delivered, m.sent_at,
                   u.full_name AS sent_by
            FROM mail_messages m LEFT JOIN users u ON u.id = m.created_by
            WHERE m.thread_id = %(id)s ORDER BY m.sent_at, m.id
            """,
            {"id": thread_id},
        )
        thread["notes"] = self._rows(
            """
            SELECT n.id, n.body, n.created_at, u.full_name AS author FROM mail_notes n LEFT JOIN users u ON u.id = n.author_id
            WHERE n.thread_id = %(id)s ORDER BY n.created_at, n.id
            """,
            {"id": thread_id},
        )
        thread["tasks"] = self._rows(
            """
            SELECT k.id, k.title, k.due_at, k.status, k.source_text, k.owner_id, u.full_name AS owner_name, k.completed_at
            FROM mail_tasks k LEFT JOIN users u ON u.id = k.owner_id
            WHERE k.thread_id = %(id)s AND k.status <> 'dismissed' ORDER BY k.created_at, k.id
            """,
            {"id": thread_id},
        )
        thread["events"] = self._rows(
            """
            SELECT e.id, e.kind, e.detail, e.created_at, u.full_name AS actor FROM mail_events e LEFT JOIN users u ON u.id = e.actor_id
            WHERE e.thread_id = %(id)s ORDER BY e.created_at, e.id
            """,
            {"id": thread_id},
        )
        return thread

    def reply(self, thread_id: str, user_id: str, body: str, follow_up_days: int | None = None, external_id: str | None = None) -> dict:
        text = body.strip()
        if not text:
            raise MailRejected("Write a reply first")
        thread = self.thread(thread_id)
        # The reply goes out under the account that received the conversation.
        self._conn.execute(
            """
            INSERT INTO mail_messages (tenant_id, thread_id, direction, from_name, from_email, to_email, body, delivered, created_by, external_id)
            VALUES (app_tenant(), %(thread)s, 'out', %(name)s, %(from)s, %(to)s, %(body)s, %(sent)s, %(user)s, %(ext)s)
            """,
            {
                "thread": thread_id,
                "name": thread["account_label"],
                "from": thread["account_address"],
                "to": thread["contact_email"],
                "body": text,
                "user": user_id,
                "sent": external_id is not None,
                "ext": external_id,
            },
        )
        self._conn.execute(
            """
            UPDATE mail_threads SET status = 'waiting', needs_reply = false, snoozed_until = NULL, last_message_at = now(),
                   owner_id = COALESCE(owner_id, %(user)s),
                   follow_up_at = CASE WHEN %(days)s::int IS NULL THEN NULL ELSE now() + make_interval(days => %(days)s::int) END
            WHERE id = %(id)s
            """,
            {"id": thread_id, "user": user_id, "days": follow_up_days},
        )
        self._event(thread_id, user_id, "message", "Replied. Waiting on the contact")
        return self.thread(thread_id)

    def assign(self, thread_id: str, user_id: str | None, actor: str | None = None) -> dict:
        names = self._rows("SELECT full_name FROM users WHERE id = %(id)s AND deleted_at IS NULL AND role <> 'platform_admin'", {"id": user_id})
        if user_id is not None and not names:
            raise MailRejected("Pick a person on your team")
        self._update(thread_id, "owner_id = %(owner)s", {"owner": user_id})
        self._event(thread_id, actor, "assigned", f"Assigned to {names[0]['full_name']}" if names else "Unassigned")
        return self.thread(thread_id)

    def add_note(self, thread_id: str, author: str, body: str) -> dict:
        """An internal note. It lives apart from the messages, so it can never go out in a reply."""
        text = body.strip()
        if not text:
            raise MailRejected("Write a note first")
        if len(text) > 4000:
            raise MailRejected("Notes can be up to 4000 characters")
        self.thread(thread_id)
        self._conn.execute(
            "INSERT INTO mail_notes (tenant_id, thread_id, author_id, body) VALUES (app_tenant(), %(thread)s, %(author)s, %(body)s)",
            {"thread": thread_id, "author": author, "body": text},
        )
        return self.thread(thread_id)

    def _event(self, thread_id: str, actor: str | None, kind: str, detail: str) -> None:
        self._conn.execute(
            "INSERT INTO mail_events (tenant_id, thread_id, actor_id, kind, detail) VALUES (app_tenant(), %(thread)s, %(actor)s, %(kind)s, %(detail)s)",
            {"thread": thread_id, "actor": actor, "kind": kind, "detail": detail},
        )

    def snooze(self, thread_id: str, until: datetime, actor: str | None = None) -> dict:
        if until.tzinfo is None:
            until = until.replace(tzinfo=timezone.utc)
        if until <= datetime.now(timezone.utc) + timedelta(seconds=30):
            raise MailRejected("Pick a time in the future")
        self._update(thread_id, "status = 'snoozed', snoozed_until = %(until)s", {"until": until})
        self._event(thread_id, actor, "status", f"Snoozed until {until.strftime('%b %d, %H:%M')} UTC")
        return self.thread(thread_id)

    def resolve(self, thread_id: str, actor: str | None = None) -> dict:
        # Resolving also stops any follow-up reminder.
        self._update(thread_id, "status = 'resolved', needs_reply = false, snoozed_until = NULL, follow_up_at = NULL", {})
        self._event(thread_id, actor, "status", "Marked resolved")
        return self.thread(thread_id)

    def reopen(self, thread_id: str, actor: str | None = None) -> dict:
        self._update(thread_id, "status = 'open', snoozed_until = NULL", {})
        self._event(thread_id, actor, "status", "Reopened")
        return self.thread(thread_id)

    def set_priority(self, thread_id: str, level: str | None, actor: str | None = None) -> dict:
        """A level you pick always wins. Passing None hands the decision back to the rules."""
        if level is None:
            self._update(thread_id, "priority_manual = false", {})
            self._rescore(thread_id)
            self._event(thread_id, actor, "priority", "Priority returned to automatic")
        elif level in ("urgent", "high", "normal", "low"):
            self._update(thread_id, "priority = %(level)s, priority_reason = 'Set by you.', priority_manual = true", {"level": level})
            self._event(thread_id, actor, "priority", f"Priority set to {level}")
        else:
            raise MailRejected("Priority must be urgent, high, normal or low")
        return self.thread(thread_id)

    def set_needs_reply(self, thread_id: str, wanted: bool) -> dict:
        """Add a conversation to Needs reply, or mark that no reply is needed."""
        self._update(
            thread_id,
            "needs_reply = %(wanted)s, status = CASE WHEN %(wanted)s AND status IN ('waiting', 'resolved') THEN 'open' ELSE status END",
            {"wanted": wanted},
        )
        return self.thread(thread_id)

    def set_follow_up(self, thread_id: str, at: datetime | None) -> dict:
        if at is not None and self.thread(thread_id)["status"] == "resolved":
            raise MailRejected("Reopen the conversation to set a follow-up")
        self._update(thread_id, "follow_up_at = %(at)s", {"at": at})
        return self.thread(thread_id)

    def set_important(self, email: str, important: bool) -> int:
        """Mark a contact important (or not) and re-check their conversations. Returns how many were re-checked."""
        self._conn.execute(
            """
            INSERT INTO mail_contacts (tenant_id, email, important) VALUES (app_tenant(), %(email)s, %(flag)s)
            ON CONFLICT (tenant_id, lower(email)) DO UPDATE SET important = EXCLUDED.important
            """,
            {"email": email.strip(), "flag": important},
        )
        ids = [
            row["id"]
            for row in self._rows("SELECT id FROM mail_threads WHERE lower(contact_email) = lower(%(email)s) AND NOT priority_manual", {"email": email.strip()})
        ]
        for thread_id in ids:
            self._rescore(str(thread_id))
        return len(ids)

    def receive(self, thread_id: str, body: str, attachments: list[str] | None = None) -> dict:
        """A new message from the contact. The sync step will call this for real mail."""
        text = body.strip()
        if not text:
            raise MailRejected("The message is empty")
        thread = self.thread(thread_id)
        self._conn.execute(
            """
            INSERT INTO mail_messages (tenant_id, thread_id, direction, from_name, from_email, to_email, body, attachments, delivered)
            VALUES (app_tenant(), %(thread)s, 'in', %(name)s, %(from)s, %(to)s, %(body)s, %(files)s, true)
            """,
            {
                "thread": thread_id,
                "name": thread["contact_name"],
                "from": thread["contact_email"],
                "to": thread["account_address"],
                "body": text,
                "files": attachments or [],
            },
        )
        wants_reply = needs_reply(text)
        # A request reopens a resolved conversation and surfaces a snoozed one early. A plain thank-you leaves resolved work resolved.
        reopen = thread["status"] != "resolved" or wants_reply
        self._conn.execute(
            """
            UPDATE mail_threads SET last_message_at = now(), summary = %(summary)s, needs_reply = CASE WHEN %(reopen)s THEN %(wants)s ELSE needs_reply END,
                   status = CASE WHEN %(reopen)s THEN 'open' ELSE status END,
                   snoozed_until = NULL, follow_up_at = CASE WHEN %(reopen)s THEN NULL ELSE follow_up_at END
            WHERE id = %(id)s
            """,
            {"id": thread_id, "summary": " ".join(text.split())[:300], "reopen": reopen, "wants": wants_reply},
        )
        self._rescore(thread_id)
        self.recategorize(thread_id)
        self._scan_tasks(thread_id, text)
        self._event(thread_id, None, "message", "New message from the contact" + (" (reopened)" if reopen and thread["status"] != "open" else ""))
        return self.thread(thread_id)

    def recategorize(self, thread_id: str) -> None:
        """Suggest a category from the latest message in, unless the person picked one by hand."""
        row = self._conn.execute(
            """
            SELECT t.subject, t.contact_email, t.category_manual, a.address,
                   (SELECT body FROM mail_messages m WHERE m.thread_id = t.id AND m.direction = 'in' ORDER BY m.sent_at DESC LIMIT 1) AS body
            FROM mail_threads t JOIN mail_accounts a ON a.id = t.account_id WHERE t.id = %(id)s
            """,
            {"id": thread_id},
        ).fetchone()
        if row is None or row["category_manual"] or row["body"] is None:
            return
        name = suggest_category(row["subject"], row["body"], row["contact_email"], row["address"])
        self._conn.execute("UPDATE mail_threads SET category = %(name)s WHERE id = %(id)s", {"name": name, "id": thread_id})

    def _scan_tasks(self, thread_id: str, body: str) -> None:
        from northcrest_db.mail_extras import MailExtras

        MailExtras(self).scan(thread_id, body)

    def _rescore(self, thread_id: str) -> None:
        """Suggest a priority from the latest message in. Skipped when the person set one by hand."""
        row = self._conn.execute(
            """
            SELECT t.subject, t.priority_manual, COALESCE(c.important, false) AS important,
                   (SELECT body FROM mail_messages m WHERE m.thread_id = t.id AND m.direction = 'in' ORDER BY m.sent_at DESC LIMIT 1) AS body
            FROM mail_threads t LEFT JOIN mail_contacts c ON lower(c.email) = lower(t.contact_email)
            WHERE t.id = %(id)s
            """,
            {"id": thread_id},
        ).fetchone()
        if row is None or row["priority_manual"] or row["body"] is None:
            return
        level, reason = suggest_priority(row["subject"], row["body"], row["important"])
        self._conn.execute(
            "UPDATE mail_threads SET priority = %(level)s, priority_reason = %(reason)s WHERE id = %(id)s", {"id": thread_id, "level": level, "reason": reason}
        )

    def summary_facts(self) -> dict:
        """What changed in the last 24 hours, straight from the data."""
        recent = self._rows(
            f"{_SELECT} WHERE {LIVE} AND t.priority IN ('urgent', 'high') AND t.last_message_at > now() - interval '24 hours' "
            f"ORDER BY {_PRIORITY_ORDER}, t.last_message_at DESC LIMIT 5"
        )
        overdue = self._rows(f"{_SELECT} WHERE {OVERDUE} ORDER BY t.follow_up_at LIMIT 5")
        unassigned = self._rows(f"{_SELECT} WHERE {LISTS['unassigned']} AND t.priority IN ('urgent', 'high') ORDER BY t.last_message_at DESC LIMIT 5")
        return {"recent": recent, "overdue": overdue, "unassigned": unassigned}

    def add_sample(self, user_id: str, sample: dict) -> int:
        if self._conn.execute("SELECT 1 FROM mail_accounts WHERE deleted_at IS NULL LIMIT 1").fetchone():
            raise MailRejected("This company already has mail accounts")
        ids: dict[str, str] = {}
        for account in sample["accounts"]:
            row = self._conn.execute(
                """
                INSERT INTO mail_accounts (tenant_id, label, address, provider, last_synced_at, sync_error)
                VALUES (app_tenant(), %(label)s, %(address)s, 'sample', %(synced)s, %(error)s) RETURNING id
                """,
                {**account, "synced": datetime.now(timezone.utc) - timedelta(minutes=account["synced_minutes_ago"]), "error": account.get("sync_error", "")},
            ).fetchone()
            ids[account["address"]] = str(row["id"])
        members = {row["role"]: str(row["id"]) for row in reversed(self.members())}
        count = 0
        for item in sample["threads"]:
            now = datetime.now(timezone.utc)
            last = now - timedelta(hours=item["hours_ago"])
            owner = members.get(item["owner_role"]) if item.get("owner_role") else None
            thread = self._conn.execute(
                """
                INSERT INTO mail_threads (tenant_id, account_id, subject, summary, contact_name, contact_email, category, priority, priority_reason,
                                          status, needs_reply, owner_id, follow_up_at, last_message_at)
                VALUES (app_tenant(), %(account)s, %(subject)s, %(summary)s, %(name)s, %(email)s, %(category)s, %(priority)s, %(reason)s,
                        %(status)s, %(needs_reply)s, %(owner)s, %(follow_up)s, %(last)s) RETURNING id
                """,
                {
                    "account": ids[item["account"]],
                    "subject": item["subject"],
                    "summary": item["summary"],
                    "name": item["name"],
                    "email": item["email"],
                    "category": item["category"],
                    "priority": item["priority"],
                    "reason": item["reason"],
                    "status": item["status"],
                    "needs_reply": item["needs_reply"],
                    "owner": owner,
                    "follow_up": now + timedelta(hours=item["follow_up_hours"]) if item.get("follow_up_hours") is not None else None,
                    "last": last,
                },
            ).fetchone()
            for position, message in enumerate(item["messages"]):
                sent = last - timedelta(hours=message.get("hours_before", 0))
                inbound = message["direction"] == "in"
                self._conn.execute(
                    """
                    INSERT INTO mail_messages (tenant_id, thread_id, direction, from_name, from_email, to_email, body, attachments, delivered, sent_at)
                    VALUES (app_tenant(), %(thread)s, %(direction)s, %(from_name)s, %(from_email)s, %(to_email)s, %(body)s, %(files)s, true, %(sent)s)
                    """,
                    {
                        "thread": thread["id"],
                        "direction": message["direction"],
                        "from_name": item["name"] if inbound else item["account"],
                        "from_email": item["email"] if inbound else item["account"],
                        "to_email": item["account"] if inbound else item["email"],
                        "body": message["body"],
                        "files": message.get("attachments", []),
                        "sent": sent - timedelta(minutes=position),
                    },
                )
            count += 1
        return count

    def _update(self, thread_id: str, assignment: str, params: dict) -> None:
        cursor = self._conn.execute(f"UPDATE mail_threads SET {assignment} WHERE id = %(id)s", {**params, "id": thread_id})
        if cursor.rowcount == 0:
            raise MailNotFound("That conversation was not found")

    def _matches(self, ids: list, query: str) -> dict:
        if not ids:
            return {}
        rows = self._rows(
            """
            SELECT DISTINCT ON (m.thread_id) m.thread_id, m.body,
                   (SELECT file FROM unnest(m.attachments) AS file WHERE file ILIKE %(q)s LIMIT 1) AS file
            FROM mail_messages m
            WHERE m.thread_id = ANY(%(ids)s) AND (m.body ILIKE %(q)s OR EXISTS (SELECT 1 FROM unnest(m.attachments) AS file WHERE file ILIKE %(q)s))
            ORDER BY m.thread_id, m.sent_at DESC
            """,
            {"ids": ids, "q": like(query)},
        )
        found = {}
        for row in rows:
            found[row["thread_id"]] = snippet(row["body"], query) if query.lower() in row["body"].lower() else f"Attachment: {row['file']}"
        return found

    def _rows(self, sql: str, params: dict | None = None) -> list[dict]:
        return [dict(row) for row in self._conn.execute(sql, params or {}).fetchall()]


def snippet(text: str, query: str, width: int = 70) -> str:
    """The words around the first match, so a result shows why it matched."""
    flat = " ".join(text.split())
    at = flat.lower().find(query.lower())
    if at < 0:
        return flat[: width * 2]
    start = max(0, at - width)
    end = min(len(flat), at + len(query) + width)
    return ("…" if start else "") + flat[start:end] + ("…" if end < len(flat) else "")
