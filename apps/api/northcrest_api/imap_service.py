"""IMAP/SMTP work for the email dashboard: save a mailbox, pull conversations in, send replies out.

The password is sealed with CONNECTOR_SECRET and never returned by any route. Error text shown to people never carries it.
"""

from dataclasses import dataclass

from northcrest_adapters import imap
from northcrest_adapters.imap import ImapError, ServerSettings
from northcrest_core.sealed import SealError, seal, unseal
from northcrest_db.mail_ingest import MailIngest
from northcrest_db.mail_store import MailRejected, MailStore
from psycopg import Connection

# Tests swap these for fakes. In production they open real connections.
MAILBOX = imap.ImapMailbox
SMTP = imap.Smtp()


@dataclass(frozen=True)
class ImapConfig:
    """IMAP needs no vendor app, only the private phrase that seals the password (checked by `mailbox`)."""


def config(base_url: str) -> ImapConfig:
    return ImapConfig()


def _row(conn: Connection, account_id: str) -> dict:
    row = conn.execute(
        "SELECT id, address, provider, password, server_settings, disconnected_at FROM mail_accounts WHERE id = %(id)s AND deleted_at IS NULL",
        {"id": account_id},
    ).fetchone()
    if row is None:
        raise MailRejected("That mail account was not found")
    return dict(row)


def _credentials(account: dict) -> tuple[ServerSettings, str]:
    if account["provider"] != "imap" or account["disconnected_at"] is not None or not account["password"]:
        raise ImapError("This mailbox is not connected. Connect it again.", reconnect=True)
    try:
        return ServerSettings.from_json(account["server_settings"]), unseal(account["password"])
    except (SealError, KeyError, ValueError) as exc:
        raise ImapError("This mailbox needs to be connected again.", reconnect=True) from exc


def verify(settings: ServerSettings, password: str) -> None:
    """Sign in to both servers once. Raises ImapError with a plain reason."""
    imap.check_ports(settings)
    MAILBOX(settings, password).close()
    SMTP.verify(settings, password)


def connect(conn: Connection, user_id: str, address: str, settings: ServerSettings, password: str) -> str:
    """Save a verified mailbox. Connecting the same address again replaces the old settings."""
    row = conn.execute(
        """
        INSERT INTO mail_accounts (tenant_id, label, address, provider, server_settings, password, connected_by)
        VALUES (app_tenant(), %(label)s, %(address)s, 'imap', %(settings)s, %(password)s, %(user)s)
        ON CONFLICT (tenant_id, lower(address)) WHERE deleted_at IS NULL DO UPDATE SET
          provider = 'imap', server_settings = EXCLUDED.server_settings, password = EXCLUDED.password, connected_by = EXCLUDED.connected_by,
          access_token = '', refresh_token = '', sync_error = '', disconnected_at = NULL
        RETURNING id
        """,
        {"label": address[:80], "address": address, "settings": _json(settings), "password": seal(password), "user": user_id},
    ).fetchone()
    return str(row["id"])


def _json(settings: ServerSettings):
    from psycopg.types.json import Jsonb

    return Jsonb(settings.to_json())


def disconnect(conn: Connection, account_id: str) -> None:
    _row(conn, account_id)
    conn.execute(
        "UPDATE mail_accounts SET password = '', disconnected_at = now(), sync_error = 'Disconnected. Connect this mailbox again to receive new mail.' "
        "WHERE id = %(id)s",
        {"id": account_id},
    )


def _fail(conn: Connection, account_id: str, exc: ImapError) -> None:
    conn.execute("UPDATE mail_accounts SET sync_error = %(e)s WHERE id = %(id)s", {"e": str(exc)[:300], "id": account_id})
    conn.commit()  # the caller's connection rolls back when an error is raised; the saved reason must stay


def sync(conn: Connection, account_id: str, cfg: ImapConfig) -> int:
    """Pull recent conversations in. A failure is written on the account so it shows in the inbox, then raised."""
    account = _row(conn, account_id)
    try:
        settings, password = _credentials(account)
        mailbox = MAILBOX(settings, password)
        try:
            raw = mailbox.recent()
        finally:
            mailbox.close()
        ingest = MailIngest(MailStore(conn))
        added = sum(ingest.apply(account, parsed) for parsed in imap.parse_conversations(raw, account["address"]))
    except ImapError as exc:
        _fail(conn, account_id, exc)
        raise
    conn.execute("UPDATE mail_accounts SET last_synced_at = now(), sync_error = '' WHERE id = %(id)s", {"id": account_id})
    return added


def send_reply(conn: Connection, thread: dict, body: str, cfg: ImapConfig) -> str:
    """Send a reply through the account's SMTP server. Returns the Message-ID it carries, which the sent-folder copy shares."""
    account = _row(conn, str(thread["account_id"]))
    root = conn.execute("SELECT external_id FROM mail_threads WHERE id = %(id)s", {"id": thread["id"]}).fetchone()
    last_in = conn.execute(
        "SELECT rfc_message_id FROM mail_messages WHERE thread_id = %(id)s AND direction = 'in' AND rfc_message_id IS NOT NULL ORDER BY sent_at DESC LIMIT 1",
        {"id": thread["id"]},
    ).fetchone()
    try:
        settings, password = _credentials(account)
        message, message_id = imap.build_reply(
            account["address"],
            thread["contact_email"],
            thread["subject"],
            body,
            (root or {}).get("external_id") or "",
            (last_in or {}).get("rfc_message_id") or "",
        )
        SMTP.send(settings, password, message)
    except ImapError as exc:
        if exc.reconnect:
            _fail(conn, account["id"], exc)
        raise
    return message_id
