"""Inbound email webhook: owner makes a key, a service posts mail with it, mail lands in the inbox, and the walls hold."""

import os

import psycopg
import pytest
from fastapi.testclient import TestClient
from northcrest_adapters.mail_inbound import InboundRejected, normalize_subject, parse_inbound

os.environ.setdefault("NORTHCREST_ENV", "local")
os.environ.setdefault("SESSION_SECRET", "local-dev-only-change-me")
os.environ.setdefault("DATABASE_URL", "postgresql://northcrest_app:northcrest_app@localhost:5432/northcrest")
os.environ.setdefault("DATABASE_URL_MIGRATE", "postgresql://postgres:postgres@localhost:5432/northcrest")
os.environ.setdefault("DEMO_PASSWORD", "summit-peak-demo")

from northcrest_api.main import app  # noqa: E402

from staff_login import StaffLogin  # noqa: E402

MIGRATE = os.environ["DATABASE_URL_MIGRATE"]
OWNER = "jordan.hale@summitpeak.example"
DISPATCHER = "casey.nguyen@summitpeak.example"
ADDRESS = "inbox@summitpeak.example"


@pytest.fixture(autouse=True)
def clean():
    with psycopg.connect(MIGRATE, autocommit=True) as conn:
        tenant = conn.execute("SELECT id FROM tenants WHERE slug = 'summit-peak'").fetchone()
        if tenant is None:
            pytest.skip("seed data is not loaded")

        def wipe() -> None:
            for table in ("mail_events", "mail_notes", "mail_messages", "mail_threads", "mail_accounts"):
                conn.execute(f"DELETE FROM {table} WHERE tenant_id = %s", (tenant[0],))

        wipe()
        yield
        wipe()


def _login(email: str) -> TestClient:
    client = TestClient(app)
    assert client.post("/v1/session/login", json={"email": email, "password": StaffLogin().password_for(email)}).status_code == 200
    return client


def _make(client: TestClient, address: str = ADDRESS) -> dict:
    response = client.post("/v1/mail/webhook/connect", json={"address": address})
    assert response.status_code == 200, response.text
    return response.json()


def _post(key: str | None, body: dict, **headers):
    return TestClient(app).post("/v1/webhooks/mail", json=body, headers={"x-mail-key": key, **headers} if key else headers)


def _threads(client: TestClient) -> list[dict]:
    return client.get("/v1/mail/threads").json()["threads"]


EMAIL = {
    "from": "Dana Cole <dana@customer.test>",
    "to": ADDRESS,
    "subject": "Quote for the water heater",
    "text": "Can you send me a quote this week?",
    "message_id": "<a1@customer.test>",
}


def test_parser_accepts_plain_and_provider_shaped_bodies() -> None:
    plain = parse_inbound(EMAIL, ADDRESS)
    assert (plain["from_email"], plain["from_name"], plain["direction"]) == ("dana@customer.test", "Dana Cole", "in")
    postmark = parse_inbound(
        {"From": "sam@customer.test", "To": ADDRESS, "Subject": "Hi", "HtmlBody": "<p>Hello<br>there &amp; you</p>", "MessageID": "x1"}, ADDRESS
    )
    assert postmark["body"] == "Hello\nthere & you"
    assert postmark["rfc_message_id"] == "<x1>"
    sent = parse_inbound({"from": ADDRESS, "to": "dana@customer.test", "subject": "Re: Quote", "text": "On it"}, ADDRESS)
    assert (sent["direction"], sent["other_email"]) == ("out", "dana@customer.test")
    files = parse_inbound({**EMAIL, "attachments": [{"filename": "photo.jpg"}, "plan.pdf"], "date": "2026-12-20T10:00:00Z"}, ADDRESS)
    assert files["attachments"] == ["photo.jpg", "plan.pdf"] and files["sent_at"].day == 20
    with pytest.raises(InboundRejected):
        parse_inbound({"subject": "no sender", "text": "x"}, ADDRESS)
    assert normalize_subject("RE: Fwd: Quote ") == "quote"


def test_owner_makes_an_inbox_and_posted_mail_shows_up() -> None:
    owner = _login(OWNER)
    made = _make(owner)
    assert made["key"].startswith("ncm_") and made["endpoint"].endswith("/v1/webhooks/mail")
    posted = _post(made["key"], EMAIL)
    assert posted.status_code == 200 and posted.json()["outcome"] == "added"
    threads = _threads(owner)
    assert len(threads) == 1
    thread = owner.get(f"/v1/mail/threads/{threads[0]['id']}").json()
    assert thread["subject"] == "Quote for the water heater" and thread["contact_email"] == "dana@customer.test"
    assert thread["account_provider"] == "webhook" and thread["needs_reply"] is True
    assert thread["messages"][0]["body"].startswith("Can you send me a quote")
    account = next(item for item in owner.get("/v1/mail/overview").json()["accounts"] if item["id"] == made["id"])
    assert account["provider"] == "webhook" and account["last_synced_at"]


def test_the_same_email_twice_is_stored_once() -> None:
    owner = _login(OWNER)
    key = _make(owner)["key"]
    assert _post(key, EMAIL).json()["outcome"] == "added"
    assert _post(key, EMAIL).json()["outcome"] == "duplicate"
    thread = owner.get(f"/v1/mail/threads/{_threads(owner)[0]['id']}").json()
    assert len(thread["messages"]) == 1


def test_replies_join_their_conversation() -> None:
    owner = _login(OWNER)
    key = _make(owner)["key"]
    _post(key, EMAIL)
    by_id = {**EMAIL, "message_id": "<a2@customer.test>", "subject": "totally different", "text": "Also, how much?", "in_reply_to": "<a1@customer.test>"}
    by_subject = {**EMAIL, "message_id": "<a3@customer.test>", "subject": "RE: Quote for the water heater", "text": "Thanks!"}
    other = {**EMAIL, "message_id": "<b1@other.test>", "from": "lee@other.test", "text": "Different person, same subject"}
    for body in (by_id, by_subject, other):
        assert _post(key, body).status_code == 200
    threads = _threads(owner)
    assert len(threads) == 2
    counts = sorted(len(owner.get(f"/v1/mail/threads/{item['id']}").json()["messages"]) for item in threads)
    assert counts == [1, 3]


def test_bad_keys_and_bad_bodies_are_refused() -> None:
    owner = _login(OWNER)
    key = _make(owner)["key"]
    assert _post(None, EMAIL).status_code == 401
    assert _post("ncm_wrong", EMAIL).status_code == 401
    assert _post(key, {"subject": "no sender"}).status_code == 422
    assert TestClient(app).post("/v1/webhooks/mail", content=b"not json", headers={"x-mail-key": key}).status_code == 400
    assert TestClient(app).post("/v1/webhooks/mail", content=b"[1]", headers={"x-mail-key": key}).status_code == 400
    assert TestClient(app).post("/v1/webhooks/mail", content=b"x" * (600 * 1024), headers={"x-mail-key": key}).status_code == 413
    bearer = TestClient(app).post("/v1/webhooks/mail", json=EMAIL, headers={"authorization": f"Bearer {key}"})
    assert bearer.status_code == 200
    assert _threads(owner) and len(_threads(owner)) == 1


def test_rotate_and_disconnect_stop_the_old_key() -> None:
    owner = _login(OWNER)
    made = _make(owner)
    fresh = owner.post(f"/v1/mail/webhook/{made['id']}/rotate").json()["key"]
    assert _post(made["key"], EMAIL).status_code == 401
    assert _post(fresh, EMAIL).status_code == 200
    assert owner.post(f"/v1/mail/accounts/{made['id']}/disconnect").status_code == 200
    assert _post(fresh, {**EMAIL, "message_id": "<z@x.test>"}).status_code == 401
    assert len(_threads(owner)) == 1  # mail already received stays


def test_only_an_owner_connects_and_a_dispatcher_can_read() -> None:
    dispatcher = _login(DISPATCHER)
    assert dispatcher.post("/v1/mail/webhook/connect", json={"address": ADDRESS}).status_code == 403
    owner = _login(OWNER)
    made = _make(owner)
    assert dispatcher.post(f"/v1/mail/webhook/{made['id']}/rotate").status_code == 403
    assert dispatcher.get("/v1/mail/webhook/info").json()["endpoint"].endswith("/v1/webhooks/mail")
    assert TestClient(app).get("/v1/mail/webhook/info").status_code == 401
    assert owner.post("/v1/mail/webhook/connect", json={"address": ADDRESS}).status_code == 409
    assert owner.post("/v1/mail/webhook/connect", json={"address": "not-an-address"}).status_code == 400


def test_a_key_only_reaches_its_own_company() -> None:
    owner = _login(OWNER)
    key = _make(owner)["key"]
    with psycopg.connect(MIGRATE, autocommit=True) as conn:
        other = conn.execute("SELECT id FROM tenants WHERE slug <> 'summit-peak' LIMIT 1").fetchone()
    _post(key, EMAIL)
    with psycopg.connect(MIGRATE, autocommit=True) as conn:
        rows = conn.execute("SELECT DISTINCT tenant_id FROM mail_threads").fetchall()
        mine = conn.execute("SELECT id FROM tenants WHERE slug = 'summit-peak'").fetchone()
    assert [row[0] for row in rows] == [mine[0]]
    assert other is None or other[0] != mine[0]


def test_replying_from_the_dashboard_is_refused_with_a_plain_reason() -> None:
    owner = _login(OWNER)
    _post(_make(owner)["key"], EMAIL)
    thread_id = _threads(owner)[0]["id"]
    response = owner.post(f"/v1/mail/threads/{thread_id}/reply", json={"body": "Sure, Tuesday works.", "follow_up_days": 0})
    assert response.status_code in (400, 409, 422)
    assert "only receives mail" in response.text
