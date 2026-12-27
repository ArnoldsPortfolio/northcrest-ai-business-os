"""Store an email posted to the inbound webhook. Safe to post twice: a message already stored is skipped.

A reply joins its conversation by the Message-ID it answers. Without one, the same sender and the same subject (ignoring Re: and Fwd:) within
30 days join the same conversation. Anything else starts a new one."""

import hashlib
import secrets
import uuid

from northcrest_adapters.mail_inbound import normalize_subject
from psycopg import Connection

from northcrest_db.mail_ingest import MailIngest
from northcrest_db.mail_store import MailStore

JOIN_DAYS = 30


def hash_key(key: str) -> str:
    return hashlib.sha256(key.encode()).hexdigest()


def new_key() -> tuple[str, str, str]:
    key = "ncm_" + secrets.token_urlsafe(32)
    return key, hash_key(key), key[-4:]


def resolve_mail_key(conn: Connection, key_hash: str) -> dict | None:
    return conn.execute("SELECT * FROM app_resolve_mail_key(%s)", (key_hash,)).fetchone()


def _thread_for(conn: Connection, account_id: str, message: dict) -> str | None:
    """The external id of the conversation this message belongs to, or None when it starts a new one."""
    if message["references"]:
        row = conn.execute(
            "SELECT t.id, t.external_id FROM mail_messages m JOIN mail_threads t ON t.id = m.thread_id "
            "WHERE t.account_id = %(a)s AND m.rfc_message_id = ANY(%(refs)s) ORDER BY m.sent_at DESC LIMIT 1",
            {"a": account_id, "refs": message["references"]},
        ).fetchone()
        if row:
            return _ensure_external(conn, row)
    row = conn.execute(
        """
        SELECT id, external_id FROM mail_threads
        WHERE account_id = %(a)s AND contact_email = %(c)s AND last_message_at > now() - make_interval(days => %(days)s)
          AND regexp_replace(lower(trim(subject)), '^\\s*((re|fwd?|aw)\\s*:\\s*)+', '') = %(s)s
        ORDER BY last_message_at DESC LIMIT 1
        """,
        {"a": account_id, "c": message["other_email"], "days": JOIN_DAYS, "s": normalize_subject(message["subject"])},
    ).fetchone()
    return _ensure_external(conn, row) if row else None


def _ensure_external(conn: Connection, row: dict) -> str:
    if row["external_id"]:
        return str(row["external_id"])
    external = "wh-" + uuid.uuid4().hex
    conn.execute("UPDATE mail_threads SET external_id = %(e)s WHERE id = %(id)s", {"e": external, "id": row["id"]})
    return external


def receive(conn: Connection, account: dict, message: dict) -> dict:
    """Returns {"outcome": "added" | "duplicate"}."""
    if message["rfc_message_id"]:
        seen = conn.execute(
            "SELECT 1 FROM mail_messages m JOIN mail_threads t ON t.id = m.thread_id WHERE t.account_id = %(a)s AND m.rfc_message_id = %(m)s LIMIT 1",
            {"a": account["id"], "m": message["rfc_message_id"]},
        ).fetchone()
        if seen:
            return {"outcome": "duplicate"}
    thread = _thread_for(conn, str(account["id"]), message) or "wh-" + uuid.uuid4().hex
    parsed = {"id": thread, "version": message["id"], "messages": [message]}
    added = MailIngest(MailStore(conn)).apply(account, parsed)
    conn.execute("UPDATE mail_accounts SET last_synced_at = now(), sync_error = '' WHERE id = %(id)s", {"id": account["id"]})
    return {"outcome": "added" if added else "duplicate"}
