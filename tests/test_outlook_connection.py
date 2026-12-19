"""Outlook connection against a fake Microsoft: connect, sync, reply, token rotation, disconnect, and who may do what."""

import json
import os
import urllib.parse

import httpx
import psycopg
import pytest
from fastapi.testclient import TestClient
from northcrest_adapters import outlook

os.environ.setdefault("NORTHCREST_ENV", "local")
os.environ.setdefault("SESSION_SECRET", "local-dev-only-change-me")
os.environ.setdefault("DATABASE_URL", "postgresql://northcrest_app:northcrest_app@localhost:5432/northcrest")
os.environ.setdefault("DATABASE_URL_MIGRATE", "postgresql://postgres:postgres@localhost:5432/northcrest")
os.environ.setdefault("DEMO_PASSWORD", "summit-peak-demo")

from northcrest_api import outlook_service  # noqa: E402
from northcrest_api.main import app  # noqa: E402

from staff_login import StaffLogin  # noqa: E402

MIGRATE = os.environ["DATABASE_URL_MIGRATE"]
OWNER = "jordan.hale@summitpeak.example"
DISPATCHER = "casey.nguyen@summitpeak.example"
TECH = "riley.brooks@summitpeak.example"
ADDRESS = "office@summitpeak.example"


def _msg(mid, conv, sender, to, subject, body, when, html=False, files=(), draft=False):
    return {
        "id": mid,
        "conversationId": conv,
        "subject": subject,
        "from": {"emailAddress": {"name": sender.split("@")[0].title(), "address": sender}},
        "toRecipients": [{"emailAddress": {"name": "", "address": to}}],
        "receivedDateTime": f"2026-12-{when:02d}T10:00:00Z",
        "internetMessageId": f"<{mid}@mail.test>",
        "isDraft": draft,
        "body": {"contentType": "html" if html else "text", "content": body},
        "attachments": [{"name": name} for name in files],
    }


class FakeMicrosoft:
    def __init__(self) -> None:
        self.folders: dict[str, list[dict]] = {"inbox": [], "sentitems": []}
        self.calls: list[tuple[str, str]] = []
        self.requests: list[httpx.Request] = []
        self.fail_api = 0
        self.refresh_count = 0
        self.patched: dict | None = None

    def handle(self, request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        path = url.split("?")[0]
        self.calls.append((request.method, path))
        self.requests.append(request)
        if path == outlook.TOKEN:
            form = dict(urllib.parse.parse_qsl(request.content.decode()))
            if form["grant_type"] == "authorization_code":
                return httpx.Response(200, json={"access_token": "access-1", "refresh_token": "refresh-1", "expires_in": 3600})
            self.refresh_count += 1
            return httpx.Response(
                200, json={"access_token": f"access-r{self.refresh_count}", "refresh_token": f"refresh-r{self.refresh_count}", "expires_in": 3600}
            )
        if self.fail_api:
            return httpx.Response(self.fail_api, json={"error": "no"})
        rest = path.split("/v1.0/me")[1]
        if rest == "":
            return httpx.Response(200, json={"mail": ADDRESS.upper(), "userPrincipalName": "x@y.test"})
        if rest.startswith("/mailFolders/"):
            return httpx.Response(200, json={"value": self.folders[rest.split("/")[2]]})
        if rest.endswith("/createReply"):
            return httpx.Response(201, json={"id": "draft-1"})
        if rest == "/messages/draft-1" and request.method == "PATCH":
            self.patched = json.loads(request.content)
            return httpx.Response(200, json={})
        if rest == "/messages/draft-1/send":
            return httpx.Response(202)
        return httpx.Response(404)


@pytest.fixture()
def ms(monkeypatch):
    fake = FakeMicrosoft()
    monkeypatch.setattr(outlook_service, "HTTP", lambda: httpx.Client(transport=httpx.MockTransport(fake.handle)))
    monkeypatch.setenv("MICROSOFT_CLIENT_ID", "ms-client")
    monkeypatch.setenv("MICROSOFT_CLIENT_SECRET", "ms-secret")
    monkeypatch.setenv("CONNECTOR_SECRET", "a-long-private-phrase-for-tests")
    monkeypatch.setenv("PUBLIC_BASE_URL", "https://api.example.test")
    monkeypatch.setenv("WEB_BASE_URL", "https://desk.example.test")
    with psycopg.connect(MIGRATE, autocommit=True) as conn:
        tenant = conn.execute("SELECT id FROM tenants WHERE slug = 'summit-peak'").fetchone()
        if tenant is None:
            pytest.skip("seed data is not loaded")

        def wipe() -> None:
            for table in ("mail_events", "mail_notes", "mail_messages", "mail_threads", "mail_accounts"):
                conn.execute(f"DELETE FROM {table} WHERE tenant_id = %s", (tenant[0],))

        wipe()
        yield fake
        wipe()


def _login(email: str) -> TestClient:
    client = TestClient(app)
    assert client.post("/v1/session/login", json={"email": email, "password": StaffLogin().password_for(email)}).status_code == 200
    return client


def _connect(client: TestClient) -> None:
    url = client.post("/v1/mail/outlook/start").json()["url"]
    state = urllib.parse.parse_qs(urllib.parse.urlparse(url).query)["state"][0]
    response = client.get("/v1/mail/outlook/callback", params={"code": "good", "state": state}, follow_redirects=False)
    assert response.status_code == 303 and response.headers["location"].endswith("/mail?outlook=connected"), response.headers


def _account_id(client: TestClient) -> str:
    return client.get("/v1/mail/overview").json()["accounts"][0]["id"]


def _load(ms: FakeMicrosoft) -> None:
    ms.folders["inbox"] = [
        _msg("m1", "c1", "dana@customer.test", ADDRESS, "Quote for the water heater", "Can you send a quote?", 10, files=["photo.pdf"]),
        _msg("m2", "c2", "sam@customer.test", ADDRESS, "Invoice question", "<p>Why is this <b>so high</b>?</p>", 11, html=True),
        _msg("m9", "c9", "sam@customer.test", ADDRESS, "Unsent", "draft text", 12, draft=True),
    ]
    ms.folders["sentitems"] = [_msg("m3", "c2", ADDRESS, "sam@customer.test", "RE: Invoice question", "Looking into it.", 12)]


def test_start_builds_microsoft_link_with_read_and_send_scopes(ms) -> None:
    url = _login(OWNER).post("/v1/mail/outlook/start").json()["url"]
    query = urllib.parse.parse_qs(urllib.parse.urlparse(url).query)
    assert url.startswith(outlook.AUTHORIZE) and query["redirect_uri"] == ["https://api.example.test/v1/mail/outlook/callback"]
    assert {"offline_access", "Mail.Read", "Mail.Send"} <= set(query["scope"][0].split())


def test_not_set_up_is_a_clear_503(ms, monkeypatch) -> None:
    monkeypatch.delenv("MICROSOFT_CLIENT_ID")
    owner = _login(OWNER)
    assert owner.get("/v1/mail/outlook/status").json() == {"configured": False}
    response = owner.post("/v1/mail/outlook/start")
    assert response.status_code == 503 and "Outlook" in response.json()["detail"]


def test_roles(ms) -> None:
    assert _login(DISPATCHER).post("/v1/mail/outlook/start").status_code == 403
    assert _login(DISPATCHER).get("/v1/mail/outlook/status").status_code == 200
    assert _login(TECH).get("/v1/mail/outlook/status").status_code == 403


def test_callback_rejects_a_gmail_state_and_handles_cancel(ms) -> None:
    owner = _login(OWNER)
    gmail_url = owner.post("/v1/mail/gmail/start")
    if gmail_url.status_code == 200:
        state = urllib.parse.parse_qs(urllib.parse.urlparse(gmail_url.json()["url"]).query)["state"][0]
        assert owner.get("/v1/mail/outlook/callback", params={"code": "x", "state": state}, follow_redirects=False).status_code == 400
    url = owner.post("/v1/mail/outlook/start").json()["url"]
    state = urllib.parse.parse_qs(urllib.parse.urlparse(url).query)["state"][0]
    cancelled = owner.get("/v1/mail/outlook/callback", params={"error": "access_denied", "state": state}, follow_redirects=False)
    assert cancelled.headers["location"] == "https://desk.example.test/mail?outlook=cancelled"


def test_connect_seals_tokens_and_never_returns_them(ms) -> None:
    owner = _login(OWNER)
    _connect(owner)
    with psycopg.connect(MIGRATE) as conn:
        access, refresh = conn.execute("SELECT access_token, refresh_token FROM mail_accounts WHERE provider = 'outlook'").fetchone()
    assert access and refresh and "access-1" not in access and "refresh-1" not in refresh
    text = owner.get("/v1/mail/overview").text
    assert "access-1" not in text and "refresh-1" not in text and access not in text
    assert owner.get("/v1/mail/overview").json()["accounts"][0]["address"] == ADDRESS


def test_sync_groups_conversations_skips_drafts_and_is_idempotent(ms) -> None:
    owner = _login(OWNER)
    _connect(owner)
    _load(ms)
    account = _account_id(owner)
    assert owner.post(f"/v1/mail/accounts/{account}/sync").json()["added"] == 3
    assert owner.post(f"/v1/mail/accounts/{account}/sync").json()["added"] == 0
    rows = {row["subject"]: row for row in owner.get("/v1/mail/threads").json()["threads"]}
    assert set(rows) == {"Quote for the water heater", "Invoice question"}
    invoice = owner.get(f"/v1/mail/threads/{rows['Invoice question']['id']}").json()
    assert [m["direction"] for m in invoice["messages"]] == ["in", "out"]
    assert "so high" in invoice["messages"][0]["body"] and "<b>" not in invoice["messages"][0]["body"]
    assert rows["Invoice question"]["status"] == "waiting" and rows["Invoice question"]["needs_reply"] is False
    quote = owner.get(f"/v1/mail/threads/{rows['Quote for the water heater']['id']}").json()
    assert quote["messages"][0]["attachments"] == ["photo.pdf"]
    request = next(r for r in ms.requests if "/mailFolders/inbox" in str(r.url))
    assert request.headers["Prefer"] == 'IdType="ImmutableId"'


def test_new_message_in_a_known_conversation_is_added(ms) -> None:
    owner = _login(OWNER)
    _connect(owner)
    _load(ms)
    account = _account_id(owner)
    owner.post(f"/v1/mail/accounts/{account}/sync")
    ms.folders["inbox"].append(_msg("m4", "c1", "dana@customer.test", ADDRESS, "Quote for the water heater", "Any update?", 14))
    assert owner.post(f"/v1/mail/accounts/{account}/sync").json()["added"] == 1


def test_sync_failure_is_written_on_the_account(ms) -> None:
    owner = _login(OWNER)
    _connect(owner)
    account = _account_id(owner)
    ms.fail_api = 401
    response = owner.post(f"/v1/mail/accounts/{account}/sync")
    assert response.status_code == 409 and "Connect Outlook again" in response.json()["detail"]
    shown = owner.get("/v1/mail/overview").json()["accounts"][0]
    assert shown["failed"] is True and "Connect Outlook again" in shown["sync_error"]


def test_reply_goes_to_the_latest_customer_message_and_is_not_duplicated_by_the_next_sync(ms) -> None:
    owner = _login(OWNER)
    _connect(owner)
    _load(ms)
    account = _account_id(owner)
    owner.post(f"/v1/mail/accounts/{account}/sync")
    thread = next(row for row in owner.get("/v1/mail/threads").json()["threads"] if row["subject"] == "Quote for the water heater")
    assert owner.post(f"/v1/mail/threads/{thread['id']}/reply", json={"body": " "}).status_code == 400
    response = owner.post(f"/v1/mail/threads/{thread['id']}/reply", json={"body": "Yes, $450 installed."})
    assert response.status_code == 200, response.text
    assert ("POST", "https://graph.microsoft.com/v1.0/me/messages/m1/createReply") in ms.calls
    assert ms.patched == {"body": {"contentType": "text", "content": "Yes, $450 installed."}}
    assert ("POST", "https://graph.microsoft.com/v1.0/me/messages/draft-1/send") in ms.calls
    assert response.json()["messages"][-1]["delivered"] is True
    # The sent copy shows up in Sent Items with the same id, so the next sync adds nothing.
    ms.folders["sentitems"].append(_msg("draft-1", "c1", ADDRESS, "dana@customer.test", "RE: Quote", "Yes, $450 installed.", 15))
    assert owner.post(f"/v1/mail/accounts/{account}/sync").json()["added"] == 0
    assert len(owner.get(f"/v1/mail/threads/{thread['id']}").json()["messages"]) == 2


def test_failed_send_is_not_recorded(ms) -> None:
    owner = _login(OWNER)
    _connect(owner)
    _load(ms)
    owner.post(f"/v1/mail/accounts/{_account_id(owner)}/sync")
    thread = next(row for row in owner.get("/v1/mail/threads").json()["threads"] if row["subject"] == "Quote for the water heater")
    ms.fail_api = 403
    assert owner.post(f"/v1/mail/threads/{thread['id']}/reply", json={"body": "Hello"}).status_code == 409
    ms.fail_api = 0
    assert len(owner.get(f"/v1/mail/threads/{thread['id']}").json()["messages"]) == 1


def test_refresh_stores_the_rotated_refresh_token(ms) -> None:
    owner = _login(OWNER)
    _connect(owner)
    with psycopg.connect(MIGRATE, autocommit=True) as conn:
        before = conn.execute("SELECT refresh_token FROM mail_accounts WHERE provider = 'outlook'").fetchone()[0]
        conn.execute("UPDATE mail_accounts SET token_expires_at = now() + interval '10 seconds' WHERE provider = 'outlook'")
    account = _account_id(owner)
    owner.post(f"/v1/mail/accounts/{account}/sync")
    assert ms.refresh_count == 1
    with psycopg.connect(MIGRATE) as conn:
        after = conn.execute("SELECT refresh_token FROM mail_accounts WHERE provider = 'outlook'").fetchone()[0]
    assert after != before
    owner.post(f"/v1/mail/accounts/{account}/sync")
    assert ms.refresh_count == 1


def test_disconnect_clears_tokens_and_shows_banner(ms) -> None:
    owner = _login(OWNER)
    _connect(owner)
    account = _account_id(owner)
    assert _login(DISPATCHER).post(f"/v1/mail/accounts/{account}/disconnect").status_code == 403
    assert owner.post(f"/v1/mail/accounts/{account}/disconnect").status_code == 200
    with psycopg.connect(MIGRATE) as conn:
        assert conn.execute("SELECT access_token, refresh_token FROM mail_accounts WHERE provider = 'outlook'").fetchone() == ("", "")
    shown = owner.get("/v1/mail/overview").json()["accounts"][0]
    assert shown["disconnected"] is True and "Connect Outlook again" in shown["sync_error"]
    assert owner.post(f"/v1/mail/accounts/{account}/sync").status_code == 409


def test_parser_handles_missing_pieces() -> None:
    parsed = outlook.parse_message({"id": "z", "receivedDateTime": "2026-12-01T00:00:00Z", "body": {}}, ADDRESS)
    assert parsed["subject"] == "(no subject)" and parsed["body"] == "(no text)" and parsed["direction"] == "in"
