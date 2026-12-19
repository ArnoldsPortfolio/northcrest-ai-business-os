"""Outlook work for the email dashboard: keep sign-ins fresh, pull conversations in, send replies out.

Same rules as Gmail: tokens are sealed with CONNECTOR_SECRET, never returned by any route, and error text never carries a token.
"""

import os
from collections.abc import Callable
from datetime import datetime, timezone

import httpx
from northcrest_adapters import outlook
from northcrest_adapters.outlook import OutlookClient, OutlookConfig, OutlookError
from northcrest_core.sealed import SealError, seal, unseal
from northcrest_db.mail_ingest import MailIngest
from northcrest_db.mail_store import MailStore
from psycopg import Connection

from northcrest_api.gmail_service import _account
from northcrest_api.gmail_service import connect as _connect

# Tests swap this for a fake Microsoft. In production it stays None and the adapter uses a real client.
HTTP: Callable[[], httpx.Client | None] = lambda: None  # noqa: E731


def config(base_url: str) -> OutlookConfig | None:
    return OutlookConfig.from_env(base_url or os.environ.get("PUBLIC_BASE_URL", "").strip().rstrip("/") or "http://localhost")


def connect(conn: Connection, user_id: str, address: str, tokens: dict) -> str:
    return _connect(conn, user_id, address, tokens, provider="outlook")


def _fresh_token(conn: Connection, account: dict, cfg: OutlookConfig) -> str:
    """A working access token. Refreshes when the old one is about to expire and stores the new refresh token Microsoft returns."""
    if account["provider"] != "outlook" or account["disconnected_at"] is not None or not account["refresh_token"]:
        raise OutlookError("This Outlook account is not connected. Connect Outlook again.", reconnect=True)
    try:
        expires = account["token_expires_at"]
        if account["access_token"] and expires and (expires - datetime.now(timezone.utc)).total_seconds() > 60:
            return unseal(account["access_token"])
        fresh = outlook.refresh(cfg, unseal(account["refresh_token"]), HTTP())
        new_refresh = seal(fresh["refresh_token"]) if fresh["refresh_token"] else ""
        conn.execute(
            "UPDATE mail_accounts SET access_token = %(a)s, token_expires_at = now() + make_interval(secs => %(s)s), "
            "refresh_token = CASE WHEN %(r)s = '' THEN refresh_token ELSE %(r)s END WHERE id = %(id)s",
            {
                "a": seal(fresh["access_token"]),
                "s": fresh["expires_in"],
                "r": new_refresh,
                "id": account["id"],
            },
        )
        return fresh["access_token"]
    except SealError as exc:
        raise OutlookError(str(exc), reconnect=True) from exc


def disconnect(conn: Connection, account_id: str) -> None:
    _account(conn, account_id)
    conn.execute(
        "UPDATE mail_accounts SET access_token = '', refresh_token = '', token_expires_at = NULL, disconnected_at = now(), "
        "sync_error = 'Disconnected. Connect Outlook again to receive new mail.' WHERE id = %(id)s",
        {"id": account_id},
    )


def sync(conn: Connection, account_id: str, cfg: OutlookConfig) -> int:
    """Pull recent conversations in. A failure is written on the account so it shows in the inbox, then raised."""
    account = _account(conn, account_id)
    try:
        client = OutlookClient(_fresh_token(conn, account, cfg), HTTP())
        ingest = MailIngest(MailStore(conn))
        added = 0
        for parsed in outlook.parse_conversations(client.recent_messages(), account["address"]):
            added += ingest.apply(account, parsed)
    except OutlookError as exc:
        conn.execute("UPDATE mail_accounts SET sync_error = %(e)s WHERE id = %(id)s", {"e": str(exc)[:300], "id": account_id})
        conn.commit()  # the caller's connection rolls back when an error is raised; the saved reason must stay
        raise
    conn.execute("UPDATE mail_accounts SET last_synced_at = now(), sync_error = '' WHERE id = %(id)s", {"id": account_id})
    return added


def send_reply(conn: Connection, thread: dict, body: str, cfg: OutlookConfig) -> str:
    """Reply to the customer's latest message from the account that received the conversation. Returns the id the sent copy keeps."""
    account = _account(conn, str(thread["account_id"]))
    last_in = conn.execute(
        "SELECT external_id FROM mail_messages WHERE thread_id = %(id)s AND direction = 'in' AND external_id IS NOT NULL ORDER BY sent_at DESC LIMIT 1",
        {"id": thread["id"]},
    ).fetchone()
    try:
        if last_in is None:
            raise OutlookError("There is no message from the customer in this conversation to reply to.")
        return OutlookClient(_fresh_token(conn, account, cfg), HTTP()).reply(last_in["external_id"], body)
    except OutlookError as exc:
        if exc.reconnect:
            conn.execute("UPDATE mail_accounts SET sync_error = %(e)s WHERE id = %(id)s", {"e": str(exc)[:300], "id": account["id"]})
            conn.commit()
        raise
