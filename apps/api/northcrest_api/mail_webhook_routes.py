"""Email in by webhook. An owner makes an inbound mailbox and gets a key once. Any service that can post JSON (a forwarding rule, Zapier,
Postmark, Mailgun, SendGrid) sends each email to the URL with that key, and it lands in the email dashboard.

The public route proves who is calling with the key, then finds the company through a narrow database function that returns ids only."""

import json
import logging

import psycopg
from fastapi import APIRouter, HTTPException, Request
from northcrest_adapters.mail_inbound import InboundRejected, parse_inbound
from northcrest_db.mail_inbound import hash_key, new_key, receive, resolve_mail_key
from northcrest_db.session import tenant_connection
from psycopg.rows import dict_row
from pydantic import BaseModel, Field

from northcrest_api.gmail_routes import _dsn, _user
from northcrest_api.intake_routes import _base_url, _record_id

router = APIRouter(tags=["mail"])
MAX_BODY = 512 * 1024


class WebhookMailbox(BaseModel):
    address: str = Field(max_length=200)
    label: str = Field(default="", max_length=80)


def _endpoint(request: Request) -> str:
    return f"{_base_url(request)}/v1/webhooks/mail"


@router.get("/v1/mail/webhook/info")
def info(request: Request) -> dict:
    _user(request)
    return {"endpoint": _endpoint(request)}


@router.post("/v1/mail/webhook/connect")
def connect(body: WebhookMailbox, request: Request) -> dict:
    user = _user(request, owner_only=True)
    address = body.address.strip().lower()
    if "@" not in address or any(char in address for char in "\r\n <>,"):
        raise HTTPException(status_code=400, detail="Enter the full email address the mail is sent to, like office@yourcompany.com.")
    key, hashed, hint = new_key()
    with tenant_connection(_dsn(), user.tenant_id) as conn:
        if conn.execute("SELECT 1 FROM mail_accounts WHERE lower(address) = %(a)s AND deleted_at IS NULL", {"a": address}).fetchone():
            raise HTTPException(status_code=409, detail="That address is already connected. Disconnect it first, or use another address.")
        row = conn.execute(
            """
            INSERT INTO mail_accounts (tenant_id, label, address, provider, webhook_key_hash, webhook_key_hint, connected_by)
            VALUES (app_tenant(), %(label)s, %(address)s, 'webhook', %(hash)s, %(hint)s, %(user)s) RETURNING id
            """,
            {"label": (body.label.strip() or address)[:80], "address": address, "hash": hashed, "hint": hint, "user": user.user_id},
        ).fetchone()
    return {
        "id": str(row["id"]),
        "key": key,
        "endpoint": _endpoint(request),
        "message": "Inbox added. Copy the key now: it is shown only once.",
    }


@router.post("/v1/mail/webhook/{account_id}/rotate")
def rotate(account_id: str, request: Request) -> dict:
    user = _user(request, owner_only=True)
    checked = _record_id(account_id)
    key, hashed, hint = new_key()
    with tenant_connection(_dsn(), user.tenant_id) as conn:
        row = conn.execute(
            "UPDATE mail_accounts SET webhook_key_hash = %(h)s, webhook_key_hint = %(hint)s, disconnected_at = NULL, sync_error = '' "
            "WHERE id = %(id)s AND provider = 'webhook' AND deleted_at IS NULL RETURNING id",
            {"h": hashed, "hint": hint, "id": checked},
        ).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="That inbound inbox was not found")
    return {"id": checked, "key": key, "endpoint": _endpoint(request), "message": "New key made. The old key no longer works. Copy the new one now."}


def _key_from(request: Request) -> str:
    header = request.headers.get("x-mail-key", "").strip()
    bearer = request.headers.get("authorization", "")
    return header or (bearer[7:].strip() if bearer.lower().startswith("bearer ") else "")


@router.post("/v1/webhooks/mail")
async def mail_webhook(request: Request) -> dict:
    key = _key_from(request)
    raw = await request.body()
    if len(raw) > MAX_BODY:
        raise HTTPException(status_code=413, detail="That email is too large")
    with psycopg.connect(_dsn(), row_factory=dict_row) as lookup:
        found = resolve_mail_key(lookup, hash_key(key)) if key else None
    if not found:
        raise HTTPException(status_code=401, detail="The mail key is missing or not valid")
    try:
        data = json.loads(raw.decode() or "{}")
    except ValueError:
        raise HTTPException(status_code=400, detail="The body must be JSON") from None
    if not isinstance(data, dict):
        raise HTTPException(status_code=400, detail="The body must be a JSON object")
    with tenant_connection(_dsn(), str(found["tenant_id"])) as conn:
        account = conn.execute("SELECT id, address FROM mail_accounts WHERE id = %(id)s", {"id": found["account_id"]}).fetchone()
        try:
            result = receive(conn, dict(account), parse_inbound(data, account["address"]))
        except InboundRejected as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
    logging.getLogger(__name__).info("inbound mail %s", result["outcome"])
    return result
