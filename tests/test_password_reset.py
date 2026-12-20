"""Password reset stores only a token hash, hides whether the email exists, and drops old sessions."""

import hashlib
import os
import re

import psycopg
from fastapi.testclient import TestClient
from psycopg.rows import dict_row

os.environ.setdefault("NORTHCREST_ENV", "local")
os.environ.setdefault("SESSION_SECRET", "local-dev-only-change-me")
os.environ.setdefault("DATABASE_URL", "postgresql://northcrest_app:northcrest_app@localhost:5432/northcrest")
os.environ.setdefault("DATABASE_URL_MIGRATE", "postgresql://postgres:postgres@localhost:5432/northcrest")
os.environ.setdefault("DEMO_PASSWORD", "summit-peak-demo")

from northcrest_api import password_reset  # noqa: E402
from northcrest_api.main import app  # noqa: E402
from northcrest_db.passwords import hash_password  # noqa: E402

MIGRATE = os.environ["DATABASE_URL_MIGRATE"]
EMAIL = "riley.brooks@summitpeak.example"
OLD = "summit-peak-demo"
NEW = "brand-new-reset-1"


class _Mail:
    def __init__(self) -> None:
        self.sent: list[tuple[str, str, str]] = []

    def send(self, to: str, subject: str, body: str) -> None:
        self.sent.append((to, subject, body))


def _token_from(mail: _Mail) -> str:
    match = re.search(r"token=([A-Za-z0-9_-]+)", mail.sent[-1][2])
    assert match is not None
    return match.group(1)


def _restore() -> None:
    with psycopg.connect(MIGRATE) as conn:
        conn.execute(
            "UPDATE users SET password_hash = %s, session_version = 1 WHERE email = %s",
            (hash_password(OLD), EMAIL),
        )
        conn.execute("DELETE FROM password_reset_tokens")
        conn.execute("DELETE FROM auth_rate_windows")
        conn.commit()


def test_reset_happy_path_revokes_the_old_session(monkeypatch) -> None:
    _restore()
    mail = _Mail()
    monkeypatch.setattr(password_reset.SmtpMailer, "from_env", classmethod(lambda cls: mail))
    client = TestClient(app)
    try:
        signed = client.post("/v1/session/login", json={"email": EMAIL, "password": OLD})
        assert signed.status_code == 200
        asked = client.post("/v1/auth/forgot-password", json={"email": EMAIL})
        assert asked.status_code == 200
        assert asked.json()["message"] == password_reset.GENERIC
        token = _token_from(mail)
        with psycopg.connect(MIGRATE, row_factory=dict_row) as conn:
            row = conn.execute("SELECT token_hash FROM password_reset_tokens WHERE used_at IS NULL").fetchone()
        assert row["token_hash"] == hashlib.sha256(token.encode()).hexdigest()
        assert token not in row["token_hash"]
        done = client.post("/v1/auth/reset-password", json={"token": token, "password": NEW})
        assert done.status_code == 200, done.text
        assert client.get("/v1/me").status_code == 401
        assert client.post("/v1/session/login", json={"email": EMAIL, "password": OLD}).status_code == 401
        assert client.post("/v1/session/login", json={"email": EMAIL, "password": NEW}).status_code == 200
        again = client.post("/v1/auth/reset-password", json={"token": token, "password": "another-password-2"})
        assert again.status_code == 400
    finally:
        _restore()


def test_unknown_email_gets_the_same_reply_and_sends_nothing(monkeypatch) -> None:
    _restore()
    mail = _Mail()
    monkeypatch.setattr(password_reset.SmtpMailer, "from_env", classmethod(lambda cls: mail))
    client = TestClient(app)
    known = client.post("/v1/auth/forgot-password", json={"email": EMAIL})
    unknown = client.post("/v1/auth/forgot-password", json={"email": "nobody@example.test"})
    assert known.status_code == unknown.status_code == 200
    assert known.json() == unknown.json()
    assert [item[0] for item in mail.sent] == [EMAIL]


def test_expired_token_is_rejected(monkeypatch) -> None:
    _restore()
    mail = _Mail()
    monkeypatch.setattr(password_reset.SmtpMailer, "from_env", classmethod(lambda cls: mail))
    client = TestClient(app)
    assert client.post("/v1/auth/forgot-password", json={"email": EMAIL}).status_code == 200
    token = _token_from(mail)
    with psycopg.connect(MIGRATE) as conn:
        conn.execute("UPDATE password_reset_tokens SET expires_at = now() - interval '1 minute'")
        conn.commit()
    refused = client.post("/v1/auth/reset-password", json={"token": token, "password": NEW})
    assert refused.status_code == 400
    assert "expired" in refused.json()["detail"].lower()
    assert client.post("/v1/session/login", json={"email": EMAIL, "password": OLD}).status_code == 200
    _restore()


def test_short_password_is_rejected(monkeypatch) -> None:
    _restore()
    mail = _Mail()
    monkeypatch.setattr(password_reset.SmtpMailer, "from_env", classmethod(lambda cls: mail))
    client = TestClient(app)
    assert client.post("/v1/auth/forgot-password", json={"email": EMAIL}).status_code == 200
    token = _token_from(mail)
    refused = client.post("/v1/auth/reset-password", json={"token": token, "password": "short"})
    assert refused.status_code == 400
    _restore()
