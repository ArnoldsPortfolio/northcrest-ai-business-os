"""Gmail work for the email dashboard: keep sign-ins fresh, pull conversations in, send replies out.

Tokens are sealed with CONNECTOR_SECRET and are never returned by any route. Error text shown to people is plain and never carries a token.
"""

import os
from collections.abc import Callable
from datetime import datetime, timezone

import httpx
from northcrest_adapters import gmail
from northcrest_adapters.gmail import GmailClient, GmailConfig, GmailError
from northcrest_core.sealed import SealError, seal, unseal
from northcrest_db.mail_ingest import MailIngest
from northcrest_db.mail_store import MailRejected, MailStore
from psycopg import Connection

STALE_MINUTES = 5

# Tests swap this for a fake Google. In production it stays None and the adapter uses a real client.
HTTP: Callable[[], httpx.Client | None] = lambda: None  # noqa: E731


def config(base_url: str) -> GmailConfig | None:
    return GmailConfig.from_env(base_url or os.environ.get("PUBLIC_BASE_URL", "").strip().rstrip("/") or "http://localhost")


def _account(conn: Connection, account_id: str) -> dict:
    row = conn.execute(
        "SELECT id, address, label, provider, access_token, refresh_token, token_expires_at, disconnected_at FROM mail_accounts "
        "WHERE id = %(id)s AND deleted_at IS NULL",
        {"id": account_id},
    ).fetchone()
    if row is None:
        raise MailRejected("That mail account was not found")
    return dict(row)


def _fresh_token(conn: Connection, account: dict, cfg: GmailConfig) -> str:
    """A working access token. Refreshes and stores a new one when the old one is about to expire."""
    if account["provider"] != "gmail" or account["disconnected_at"] is not None or not account["refresh_token"]:
        raise GmailError("This Gmail account is not connected. Connect Gmail again.", reconnect=True)
    try:
        expires = account["token_expires_at"]
        if account["access_token"] and expires and (expires - datetime.now(timezone.utc)).total_seconds() > 60:
            return unseal(account["access_token"])
        fresh = gmail.refresh(cfg, unseal(account["refresh_token"]), HTTP())
        conn.execute(
            "UPDATE mail_accounts SET access_token = %(a)s, token_expires_at = now() + make_interval(secs => %(s)s) WHERE id = %(id)s",
            {"a": seal(fresh["access_token"]), "s": fresh["expires_in"], "id": account["id"]},
        )
        return fresh["access_token"]
    except SealError as exc:
        raise GmailError(str(exc), reconnect=True) from exc


def connect(conn: Connection, user_id: str, address: str, tokens: dict, provider: str = "gmail") -> str:
    """Save a newly signed-in Gmail or Outlook account. Connecting the same address again replaces the old sign-in."""
    row = conn.execute(
        """
        INSERT INTO mail_accounts (tenant_id, label, address, provider, access_token, refresh_token, token_expires_at, connected_by)
        VALUES (app_tenant(), %(label)s, %(address)s, %(provider)s, %(a)s, %(r)s, now() + make_interval(secs => %(s)s), %(user)s)
        ON CONFLICT (tenant_id, lower(address)) WHERE deleted_at IS NULL DO UPDATE SET
          provider = EXCLUDED.provider, access_token = EXCLUDED.access_token, token_expires_at = EXCLUDED.token_expires_at,
          connected_by = EXCLUDED.connected_by,
          refresh_token = CASE WHEN EXCLUDED.refresh_token = '' THEN mail_accounts.refresh_token ELSE EXCLUDED.refresh_token END,
          sync_error = '', disconnected_at = NULL
        RETURNING id
        """,
        {
            "label": address[:80],
            "address": address,
            "a": seal(tokens["access_token"]),
            "r": seal(tokens["refresh_token"]) if tokens["refresh_token"] else "",
            "s": tokens["expires_in"],
            "user": user_id,
            "provider": provider,
        },
    ).fetchone()
    return str(row["id"])


def disconnect(conn: Connection, account_id: str) -> None:
    account = _account(conn, account_id)
    if account["provider"] == "gmail" and account["refresh_token"]:
        try:
            gmail.revoke(unseal(account["refresh_token"]), HTTP())
        except SealError:
            pass
    conn.execute(
        "UPDATE mail_accounts SET access_token = '', refresh_token = '', token_expires_at = NULL, disconnected_at = now(), "
        "sync_error = 'Disconnected. Connect Gmail again to receive new mail.' WHERE id = %(id)s",
        {"id": account_id},
    )


def sync(conn: Connection, account_id: str, cfg: GmailConfig) -> int:
    """Pull recent conversations in. A failure is written on the account so it shows in the inbox, then raised."""
    account = _account(conn, account_id)
    try:
        client = GmailClient(_fresh_token(conn, account, cfg), HTTP())
        ingest = MailIngest(MailStore(conn))
        added = 0
        for item in client.recent_threads():
            known = conn.execute(
                "SELECT external_version FROM mail_threads WHERE account_id = %(a)s AND external_id = %(e)s", {"a": account_id, "e": item["id"]}
            ).fetchone()
            if known is not None and known["external_version"] == item["version"]:
                continue
            added += ingest.apply(account, gmail.parse_thread(client.thread(item["id"]), account["address"]))
    except GmailError as exc:
        conn.execute("UPDATE mail_accounts SET sync_error = %(e)s WHERE id = %(id)s", {"e": str(exc)[:300], "id": account_id})
        conn.commit()  # the caller's connection rolls back when an error is raised; the saved reason must stay
        raise
    conn.execute("UPDATE mail_accounts SET last_synced_at = now(), sync_error = '' WHERE id = %(id)s", {"id": account_id})
    return added


def send_reply(conn: Connection, thread: dict, body: str, cfg: GmailConfig) -> str:
    """Send a reply from the account that received the conversation. Returns Gmail's id for the sent message."""
    account = _account(conn, str(thread["account_id"]))
    ids = conn.execute("SELECT external_id FROM mail_threads WHERE id = %(id)s", {"id": thread["id"]}).fetchone()
    last_in = conn.execute(
        "SELECT rfc_message_id FROM mail_messages WHERE thread_id = %(id)s AND direction = 'in' AND rfc_message_id IS NOT NULL ORDER BY sent_at DESC LIMIT 1",
        {"id": thread["id"]},
    ).fetchone()
    try:
        client = GmailClient(_fresh_token(conn, account, cfg), HTTP())
        raw = gmail.build_reply(account["address"], thread["contact_email"], thread["subject"], body, last_in["rfc_message_id"] if last_in else "")
        sent = client.send(raw, ids["external_id"] if ids else None)
    except GmailError as exc:
        if exc.reconnect:
            conn.execute("UPDATE mail_accounts SET sync_error = %(e)s WHERE id = %(id)s", {"e": str(exc)[:300], "id": account["id"]})
            conn.commit()
        raise
    return str(sent["id"])


def stale_accounts(store: MailStore) -> list[str]:
    """Connected Gmail, Outlook and IMAP accounts that have not synced in the last few minutes."""
    rows = store._rows(
        "SELECT id FROM mail_accounts WHERE provider IN ('gmail', 'outlook', 'imap') AND deleted_at IS NULL AND disconnected_at IS NULL "
        "AND (last_synced_at IS NULL OR last_synced_at < now() - make_interval(mins => %(m)s))",
        {"m": STALE_MINUTES},
    )
    return [str(row["id"]) for row in rows]
