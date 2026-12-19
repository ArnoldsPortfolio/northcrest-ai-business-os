"""Gmail connection against a fake Google: connect, sync, send, refresh, disconnect, and who may do what."""

import base64
import os
import urllib.parse
from email import message_from_bytes

import httpx
import psycopg
import pytest
from fastapi.testclient import TestClient
from northcrest_adapters import gmail

os.environ.setdefault("NORTHCREST_ENV", "local")
os.environ.setdefault("SESSION_SECRET", "local-dev-only-change-me")
os.environ.setdefault("DATABASE_URL", "postgresql://northcrest_app:northcrest_app@localhost:5432/northcrest")
os.environ.setdefault("DATABASE_URL_MIGRATE", "postgresql://postgres:postgres@localhost:5432/northcrest")
os.environ.setdefault("DEMO_PASSWORD", "summit-peak-demo")

from northcrest_api import gmail_service  # noqa: E402
from northcrest_api.main import app  # noqa: E402

from staff_login import StaffLogin  # noqa: E402

MIGRATE = os.environ["DATABASE_URL_MIGRATE"]
OWNER = "jordan.hale@summitpeak.example"
DISPATCHER = "casey.nguyen@summitpeak.example"
TECH = "riley.brooks@summitpeak.example"
ADDRESS = "office@summitpeak.example"


def _b64(text: str) -> str:
    return base64.urlsafe_b64encode(text.encode()).decode().rstrip("=")


def _message(mid: str, sender: str, to: str, subject: str, body: str, when: int, labels=None, html=False, files=()) -> dict:
    parts = [{"mimeType": "text/html" if html else "text/plain", "body": {"data": _b64(body)}}]
    parts += [{"mimeType": "application/pdf", "filename": name, "body": {"attachmentId": "a"}} for name in files]
    return {
        "id": mid,
        "labelIds": labels or ["INBOX"],
        "internalDate": str(when * 1000),
        "payload": {
            "mimeType": "multipart/mixed",
            "headers": [
                {"name": "From", "value": sender},
                {"name": "To", "value": to},
                {"name": "Subject", "value": subject},
                {"name": "Message-ID", "value": f"<{mid}@mail.test>"},
            ],
            "parts": parts,
        },
    }


class FakeGoogle:
    """Answers the few Google calls the app makes, and records what it was asked."""

    def __init__(self) -> None:
        self.threads: dict[str, dict] = {}
        self.calls: list[tuple[str, str]] = []
        self.sent: list[dict] = []
        self.fail_api = 0
        self.refresh_count = 0
        self.refresh_token_given = True

    def handle(self, request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        self.calls.append((request.method, url.split("?")[0]))
        if url.startswith(gmail.TOKEN):
            form = dict(urllib.parse.parse_qsl(request.content.decode()))
            if form["grant_type"] == "authorization_code":
                body = {"access_token": "access-1", "expires_in": 3600, "scope": "x"}
                if self.refresh_token_given:
                    body["refresh_token"] = "refresh-1"
                return httpx.Response(200, json=body)
            self.refresh_count += 1
            return httpx.Response(200, json={"access_token": f"access-r{self.refresh_count}", "expires_in": 3600})
        if url.startswith(gmail.REVOKE):
            return httpx.Response(200, json={})
        if self.fail_api:
            return httpx.Response(self.fail_api, json={"error": "no"})
        path = url.split("/users/me")[1].split("?")[0]
        if path == "/profile":
            return httpx.Response(200, json={"emailAddress": ADDRESS.upper()})
        if path == "/threads":
            return httpx.Response(200, json={"threads": [{"id": key, "historyId": item["historyId"]} for key, item in self.threads.items()]})
        if path.startswith("/threads/"):
            return httpx.Response(200, json=self.threads[path.split("/")[-1]])
        if path == "/messages/send":
            import json

            self.sent.append(json.loads(request.content))
            return httpx.Response(200, json={"id": "sent-1", "threadId": self.sent[-1].get("threadId")})
        return httpx.Response(404)


@pytest.fixture()
def google(monkeypatch):
    fake = FakeGoogle()
    monkeypatch.setattr(gmail_service, "HTTP", lambda: httpx.Client(transport=httpx.MockTransport(fake.handle)))
    monkeypatch.setenv("GOOGLE_CLIENT_ID", "google-client")
    monkeypatch.setenv("GOOGLE_CLIENT_SECRET", "google-secret")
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


def _connect(client: TestClient, google: FakeGoogle) -> None:
    url = client.post("/v1/mail/gmail/start").json()["url"]
    state = urllib.parse.parse_qs(urllib.parse.urlparse(url).query)["state"][0]
    response = client.get("/v1/mail/gmail/callback", params={"code": "good", "state": state}, follow_redirects=False)
    assert response.status_code == 303 and response.headers["location"].endswith("/mail?gmail=connected"), response.headers


def _account_id(client: TestClient) -> str:
    return client.get("/v1/mail/overview").json()["accounts"][0]["id"]


def _two_threads(google: FakeGoogle) -> None:
    google.threads = {
        "t1": {
            "id": "t1",
            "historyId": "10",
            "messages": [
                _message(
                    "m1",
                    "Dana Cole <dana@customer.test>",
                    ADDRESS,
                    "Quote for the water heater",
                    "Can you send a quote? Thanks",
                    1_700_000_000,
                    files=["photo.pdf"],
                ),
            ],
        },
        "t2": {
            "id": "t2",
            "historyId": "20",
            "messages": [
                _message("m2", "Sam <sam@customer.test>", ADDRESS, "Invoice question", "<p>Why is this <b>so high</b>?</p>", 1_700_000_100, html=True),
                _message("m3", f"Summit <{ADDRESS}>", "Sam <sam@customer.test>", "Re: Invoice question", "Looking into it.", 1_700_000_200, labels=["SENT"]),
            ],
        },
    }


def test_start_builds_google_link_with_both_scopes(google) -> None:
    url = _login(OWNER).post("/v1/mail/gmail/start").json()["url"]
    query = urllib.parse.parse_qs(urllib.parse.urlparse(url).query)
    assert url.startswith(gmail.AUTHORIZE) and query["access_type"] == ["offline"] and query["prompt"] == ["consent"]
    assert query["redirect_uri"] == ["https://api.example.test/v1/mail/gmail/callback"]
    assert "gmail.readonly" in query["scope"][0] and "gmail.send" in query["scope"][0]


def test_not_set_up_is_a_clear_503(google, monkeypatch) -> None:
    monkeypatch.delenv("GOOGLE_CLIENT_ID")
    owner = _login(OWNER)
    assert owner.get("/v1/mail/gmail/status").json() == {"configured": False}
    assert owner.post("/v1/mail/gmail/start").status_code == 503
    monkeypatch.setenv("GOOGLE_CLIENT_ID", "google-client")
    monkeypatch.delenv("CONNECTOR_SECRET")
    assert owner.post("/v1/mail/gmail/start").status_code == 503


def test_only_owner_or_platform_admin_connects_and_staff_can_view(google) -> None:
    assert _login(DISPATCHER).post("/v1/mail/gmail/start").status_code == 403
    assert _login(DISPATCHER).get("/v1/mail/gmail/status").status_code == 200
    assert _login(TECH).get("/v1/mail/gmail/status").status_code == 403
    assert _login(TECH).post("/v1/mail/gmail/start").status_code == 403


def test_callback_rejects_bad_state_and_handles_cancel(google) -> None:
    owner = _login(OWNER)
    assert owner.get("/v1/mail/gmail/callback", params={"code": "x", "state": "nope"}, follow_redirects=False).status_code == 400
    url = owner.post("/v1/mail/gmail/start").json()["url"]
    state = urllib.parse.parse_qs(urllib.parse.urlparse(url).query)["state"][0]
    cancelled = owner.get("/v1/mail/gmail/callback", params={"error": "access_denied", "state": state}, follow_redirects=False)
    assert cancelled.headers["location"] == "https://desk.example.test/mail?gmail=cancelled"


def test_connect_stores_sealed_tokens_and_never_returns_them(google) -> None:
    owner = _login(OWNER)
    _connect(owner, google)
    with psycopg.connect(MIGRATE) as conn:
        access, refresh = conn.execute("SELECT access_token, refresh_token FROM mail_accounts WHERE provider = 'gmail'").fetchone()
    assert access and refresh and "access-1" not in access and "refresh-1" not in refresh
    for path in ("/v1/mail/overview", "/v1/mail/threads"):
        text = owner.get(path).text
        assert "access-1" not in text and "refresh-1" not in text and access not in text
    account = owner.get("/v1/mail/overview").json()["accounts"][0]
    assert account["address"] == ADDRESS and account["provider"] == "gmail" and account["disconnected"] is False


def test_sync_brings_in_threads_once(google) -> None:
    owner = _login(OWNER)
    _connect(owner, google)
    _two_threads(google)
    account = _account_id(owner)
    assert owner.post(f"/v1/mail/accounts/{account}/sync").json()["added"] == 3
    again = owner.post(f"/v1/mail/accounts/{account}/sync").json()
    assert again["added"] == 0
    rows = {row["subject"]: row for row in owner.get("/v1/mail/threads").json()["threads"]}
    assert set(rows) == {"Quote for the water heater", "Invoice question"}
    assert rows["Quote for the water heater"]["contact_email"] == "dana@customer.test"
    assert rows["Invoice question"]["contact_email"] == "sam@customer.test"
    detail = owner.get(f"/v1/mail/threads/{rows['Invoice question']['id']}").json()
    assert [m["direction"] for m in detail["messages"]] == ["in", "out"]
    assert "so high" in detail["messages"][0]["body"] and "<b>" not in detail["messages"][0]["body"]
    quote = owner.get(f"/v1/mail/threads/{rows['Quote for the water heater']['id']}").json()
    assert quote["messages"][0]["attachments"] == ["photo.pdf"]
    assert owner.get("/v1/mail/overview").json()["accounts"][0]["last_synced_at"]


def test_new_message_in_known_thread_is_added_and_a_sent_last_message_waits(google) -> None:
    owner = _login(OWNER)
    _connect(owner, google)
    _two_threads(google)
    account = _account_id(owner)
    owner.post(f"/v1/mail/accounts/{account}/sync")
    google.threads["t1"]["historyId"] = "11"
    google.threads["t1"]["messages"].append(_message("m4", "Dana <dana@customer.test>", ADDRESS, "Quote for the water heater", "Any update?", 1_700_000_900))
    assert owner.post(f"/v1/mail/accounts/{account}/sync").json()["added"] == 1
    rows = {row["subject"]: row for row in owner.get("/v1/mail/threads").json()["threads"]}
    assert len(owner.get(f"/v1/mail/threads/{rows['Quote for the water heater']['id']}").json()["messages"]) == 2
    assert rows["Invoice question"]["status"] == "waiting" and rows["Invoice question"]["needs_reply"] is False


def test_sync_failure_is_written_on_the_account(google) -> None:
    owner = _login(OWNER)
    _connect(owner, google)
    account = _account_id(owner)
    google.fail_api = 401
    response = owner.post(f"/v1/mail/accounts/{account}/sync")
    assert response.status_code == 409 and "Connect Gmail again" in response.json()["detail"]
    shown = owner.get("/v1/mail/overview").json()["accounts"][0]
    assert shown["failed"] is True and "Connect Gmail again" in shown["sync_error"]
    google.fail_api = 0
    owner.post(f"/v1/mail/accounts/{account}/sync")
    assert owner.get("/v1/mail/overview").json()["accounts"][0]["failed"] is False


def test_reply_is_sent_through_gmail_in_the_same_conversation(google) -> None:
    owner = _login(OWNER)
    _connect(owner, google)
    _two_threads(google)
    owner.post(f"/v1/mail/accounts/{_account_id(owner)}/sync")
    thread = next(row for row in owner.get("/v1/mail/threads").json()["threads"] if row["subject"] == "Quote for the water heater")
    assert owner.post(f"/v1/mail/threads/{thread['id']}/reply", json={"body": "  "}).status_code == 400
    response = owner.post(f"/v1/mail/threads/{thread['id']}/reply", json={"body": "Yes, $450 installed."})
    assert response.status_code == 200, response.text
    sent = google.sent[0]
    assert sent["threadId"] == "t1"
    raw = message_from_bytes(base64.urlsafe_b64decode(sent["raw"] + "=="))
    assert raw["To"] == "dana@customer.test" and raw["From"] == ADDRESS and raw["Subject"] == "Re: Quote for the water heater"
    assert raw["In-Reply-To"] == "<m1@mail.test>" and "$450" in raw.get_payload()
    last = response.json()["messages"][-1]
    assert last["direction"] == "out" and last["delivered"] is True


def test_failed_send_is_not_recorded(google) -> None:
    owner = _login(OWNER)
    _connect(owner, google)
    _two_threads(google)
    owner.post(f"/v1/mail/accounts/{_account_id(owner)}/sync")
    thread = next(row for row in owner.get("/v1/mail/threads").json()["threads"] if row["subject"] == "Quote for the water heater")
    google.fail_api = 403
    response = owner.post(f"/v1/mail/threads/{thread['id']}/reply", json={"body": "Hello"})
    assert response.status_code == 409
    google.fail_api = 0
    assert len(owner.get(f"/v1/mail/threads/{thread['id']}").json()["messages"]) == 1


def test_token_is_refreshed_when_close_to_expiry(google) -> None:
    owner = _login(OWNER)
    _connect(owner, google)
    with psycopg.connect(MIGRATE, autocommit=True) as conn:
        conn.execute("UPDATE mail_accounts SET token_expires_at = now() + interval '10 seconds' WHERE provider = 'gmail'")
    owner.post(f"/v1/mail/accounts/{_account_id(owner)}/sync")
    assert google.refresh_count == 1
    owner.post(f"/v1/mail/accounts/{_account_id(owner)}/sync")
    assert google.refresh_count == 1


def test_disconnect_clears_tokens_revokes_and_shows_banner(google) -> None:
    owner = _login(OWNER)
    _connect(owner, google)
    account = _account_id(owner)
    assert _login(DISPATCHER).post(f"/v1/mail/accounts/{account}/disconnect").status_code == 403
    assert owner.post(f"/v1/mail/accounts/{account}/disconnect").status_code == 200
    assert ("POST", gmail.REVOKE) in google.calls
    with psycopg.connect(MIGRATE) as conn:
        assert conn.execute("SELECT access_token, refresh_token FROM mail_accounts WHERE provider = 'gmail'").fetchone() == ("", "")
    shown = owner.get("/v1/mail/overview").json()["accounts"][0]
    assert shown["disconnected"] is True and shown["failed"] is True
    assert owner.post(f"/v1/mail/accounts/{account}/sync").status_code == 409


def test_connecting_the_same_address_again_keeps_one_account(google) -> None:
    owner = _login(OWNER)
    _connect(owner, google)
    google.refresh_token_given = False
    _connect(owner, google)
    assert len(owner.get("/v1/mail/overview").json()["accounts"]) == 1


def test_parsers_and_reply_builder() -> None:
    parsed = gmail.parse_message(_message("x", "A <a@b.test>", ADDRESS, "Hi", "<style>p{}</style><p>Hello</p>", 1_700_000_000, html=True), ADDRESS)
    assert parsed["body"] == "Hello" and parsed["direction"] == "in" and parsed["other_email"] == "a@b.test"
    out = gmail.parse_message(_message("y", "Me <x@y.test>", "B <b@c.test>", "Yo", "ok", 1_700_000_000, labels=["SENT"]), ADDRESS)
    assert out["direction"] == "out" and out["other_email"] == "b@c.test"
    with pytest.raises(gmail.GmailError):
        gmail.build_reply(ADDRESS, "a@b.test", "Hi\nBcc: evil@x.test", "body")
