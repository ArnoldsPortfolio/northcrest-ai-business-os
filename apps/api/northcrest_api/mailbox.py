"""One place that picks Gmail or Outlook for an account, so routes do not repeat the choice."""

from fastapi import HTTPException
from northcrest_core.sealed import sealing_ready
from northcrest_db.mail_store import MailRejected
from psycopg import Connection

from northcrest_api import gmail_service, imap_service, outlook_service
from northcrest_api.gmail_service import _account

SERVICES = {"gmail": ("Gmail", gmail_service), "outlook": ("Outlook", outlook_service), "imap": ("This mailbox", imap_service)}


def _pick(provider: str):
    if provider not in SERVICES:
        raise MailRejected("This account is not a connected mailbox.")
    return SERVICES[provider]


def configured(provider: str, base_url: str) -> bool:
    return _pick(provider)[1].config(base_url) is not None and sealing_ready()


def config(provider: str, base_url: str):
    name, service = _pick(provider)
    cfg = service.config(base_url)
    if cfg is None:
        raise HTTPException(status_code=503, detail=f"{name} is not set up for this app yet. See Settings, Setup.")
    if not sealing_ready():
        raise HTTPException(status_code=503, detail=f"{name} cannot be connected until CONNECTOR_SECRET is set.")
    return cfg


def sync(conn: Connection, account_id: str, base_url: str) -> int:
    provider = _account(conn, account_id)["provider"]
    if provider == "webhook":
        return 0  # mail arrives by itself; there is nothing to pull
    return _pick(provider)[1].sync(conn, account_id, config(provider, base_url))


def disconnect(conn: Connection, account_id: str) -> None:
    if _account(conn, account_id)["provider"] == "webhook":
        conn.execute(
            "UPDATE mail_accounts SET webhook_key_hash = NULL, disconnected_at = now(), "
            "sync_error = 'Disconnected. Make a new key to receive mail again.' WHERE id = %(id)s",
            {"id": account_id},
        )
        return
    _pick(_account(conn, account_id)["provider"])[1].disconnect(conn, account_id)


def send_reply(conn: Connection, thread: dict, body: str, base_url: str) -> str:
    from northcrest_db.pilot_usage import PilotUsage

    PilotUsage(conn).claim_email()
    provider = str(thread["account_provider"])
    return _pick(provider)[1].send_reply(conn, thread, body, config(provider, base_url))
