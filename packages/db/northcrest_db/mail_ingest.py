"""Put a real mailbox conversation into the inbox. Safe to run again: messages already stored are skipped."""

from northcrest_db.mail_priority import needs_reply
from northcrest_db.mail_store import MailStore


class MailIngest:
    def __init__(self, store: MailStore) -> None:
        self._store = store
        self._conn = store._conn

    def apply(self, account: dict, parsed: dict) -> int:
        """Store one conversation from the mailbox. Returns how many new messages were added."""
        existing = self._conn.execute(
            "SELECT id, external_version FROM mail_threads WHERE account_id = %(account)s AND external_id = %(ext)s",
            {"account": account["id"], "ext": parsed["id"]},
        ).fetchone()
        if existing is not None and existing["external_version"] == parsed["version"]:
            return 0
        messages = parsed["messages"]
        if not messages:
            return 0
        known = existing is not None
        thread_id = str(existing["id"]) if known else self._create(account, parsed)
        added = [message for message in messages if self._insert(thread_id, account, message)]
        if added:
            self._settle(thread_id, added, known)
        self._conn.execute("UPDATE mail_threads SET external_version = %(v)s WHERE id = %(id)s", {"v": parsed["version"], "id": thread_id})
        return len(added)

    def _create(self, account: dict, parsed: dict) -> str:
        first = parsed["messages"][0]
        inbound = next((message for message in parsed["messages"] if message["direction"] == "in"), None)
        contact = inbound or first
        row = self._conn.execute(
            """
            INSERT INTO mail_threads (tenant_id, account_id, subject, summary, contact_name, contact_email, external_id, last_message_at)
            VALUES (app_tenant(), %(account)s, %(subject)s, %(summary)s, %(name)s, %(email)s, %(ext)s, %(last)s) RETURNING id
            """,
            {
                "account": account["id"],
                "subject": first["subject"][:300],
                "summary": " ".join((inbound or first)["body"].split())[:300],
                "name": contact["other_name"][:120],
                "email": (contact["other_email"] or account["address"])[:200],
                "ext": parsed["id"],
                "last": parsed["messages"][-1]["sent_at"],
            },
        ).fetchone()
        return str(row["id"])

    def _insert(self, thread_id: str, account: dict, message: dict) -> bool:
        cursor = self._conn.execute(
            """
            INSERT INTO mail_messages (tenant_id, thread_id, direction, from_name, from_email, to_email, body, attachments, delivered, sent_at,
                                       external_id, rfc_message_id)
            VALUES (app_tenant(), %(thread)s, %(direction)s, %(from_name)s, %(from_email)s, %(to_email)s, %(body)s, %(files)s, true, %(sent)s,
                    %(ext)s, %(rfc)s)
            ON CONFLICT DO NOTHING
            """,
            {
                "thread": thread_id,
                "direction": message["direction"],
                "from_name": message["from_name"][:120],
                "from_email": message["from_email"] or account["address"],
                "to_email": message["to_email"] or account["address"],
                "body": message["body"],
                "files": message["attachments"],
                "sent": message["sent_at"],
                "ext": message["id"],
                "rfc": message["rfc_message_id"],
            },
        )
        return cursor.rowcount == 1

    def _settle(self, thread_id: str, added: list[dict], known: bool) -> None:
        """Set status, reply flag and suggestions from the newest message, the same way a live message would."""
        newest = added[-1]
        if newest["direction"] == "out":
            self._conn.execute(
                "UPDATE mail_threads SET status = CASE WHEN status = 'resolved' THEN status ELSE 'waiting' END, needs_reply = false, "
                "snoozed_until = NULL, last_message_at = %(at)s WHERE id = %(id)s",
                {"id": thread_id, "at": newest["sent_at"]},
            )
            if known:
                self._store._event(thread_id, None, "message", "Replied from Gmail. Waiting on the contact")
            return
        wants = needs_reply(newest["body"])
        previous = self._conn.execute("SELECT status FROM mail_threads WHERE id = %(id)s", {"id": thread_id}).fetchone()["status"]
        reopen = previous != "resolved" or wants
        self._conn.execute(
            """
            UPDATE mail_threads SET last_message_at = %(at)s, summary = %(summary)s,
                   needs_reply = CASE WHEN %(reopen)s THEN %(wants)s ELSE needs_reply END,
                   status = CASE WHEN %(reopen)s THEN 'open' ELSE status END, snoozed_until = NULL,
                   follow_up_at = CASE WHEN %(reopen)s THEN NULL ELSE follow_up_at END
            WHERE id = %(id)s
            """,
            {"id": thread_id, "at": newest["sent_at"], "summary": " ".join(newest["body"].split())[:300], "reopen": reopen, "wants": wants},
        )
        self._store._rescore(thread_id)
        self._store.recategorize(thread_id)
        self._store._scan_tasks(thread_id, newest["body"])
        if known:
            self._store._event(thread_id, None, "message", "New message from the contact" + (" (reopened)" if reopen and previous != "open" else ""))
