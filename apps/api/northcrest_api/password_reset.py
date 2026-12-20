"""Password reset tokens. Only a SHA-256 hash is stored. The raw token is never logged."""

from __future__ import annotations

import hashlib
import logging
import os
import secrets
from datetime import UTC, datetime, timedelta

import psycopg
from northcrest_adapters.email_smtp import SmtpMailer
from northcrest_db.passwords import hash_password
from northcrest_team.addresses import EmailAddress, PasswordChoice
from psycopg.rows import dict_row

log = logging.getLogger(__name__)
GENERIC = "If that email is on file, we sent a reset link."
TOKEN_MINUTES = 45
_EMAILS = EmailAddress()
_RULES = PasswordChoice()


def request_reset(email: str, database_url: str) -> dict:
    parsed = _EMAILS.parse(email)
    token = secrets.token_urlsafe(32)
    token_hash = _hash(token)
    expires = datetime.now(UTC) + timedelta(minutes=TOKEN_MINUTES)
    found = _begin(database_url, parsed, token_hash, expires) if parsed else None
    if found is not None:
        _deliver(found["email"], token)
    return {"ok": True, "message": GENERIC}


def finish_reset(token: str, password: str, database_url: str) -> dict:
    refusal = _RULES.refusal(password)
    if refusal:
        raise ValueError(refusal)
    if not token.strip():
        raise LookupError("invalid")
    outcome = _finish(database_url, _hash(token.strip()), hash_password(password))
    if outcome != "ok":
        raise LookupError(outcome)
    return {"ok": True}


def _begin(database_url: str, email: str, token_hash: str, expires: datetime) -> dict | None:
    with psycopg.connect(database_url, row_factory=dict_row) as conn:
        row = conn.execute(
            "SELECT * FROM app_begin_password_reset(%s, %s, %s)",
            (email, token_hash, expires),
        ).fetchone()
        conn.commit()
    return row


def _finish(database_url: str, token_hash: str, password_hash: str) -> str:
    with psycopg.connect(database_url, row_factory=dict_row) as conn:
        row = conn.execute("SELECT * FROM app_finish_password_reset(%s, %s)", (token_hash, password_hash)).fetchone()
        conn.commit()
    if row is None:
        return "invalid"
    return str(row["outcome"])


def _deliver(email: str, token: str) -> None:
    mailer = SmtpMailer.from_env()
    if mailer is None:
        log.info("password reset email skipped; mail is not configured")
        return
    try:
        mailer.send(email, "Reset your North Crest password", _body(token))
    except Exception:
        log.exception("password reset email failed")


def _body(token: str) -> str:
    url = _reset_url(token)
    return (
        "Someone asked to reset the password for this North Crest sign-in.\n\n"
        f"Open this link to choose a new password:\n{url}\n\n"
        "The link works once and expires in 45 minutes. If you did not ask for this, you can ignore the email."
    )


def _reset_url(token: str) -> str:
    base = os.environ.get("PUBLIC_BASE_URL", "").strip().rstrip("/")
    path = f"/reset-password?token={token}"
    return f"{base}{path}" if base else path


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()
