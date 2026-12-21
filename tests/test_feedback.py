"""Signed-in desk feedback: validation, auth, rate limit, optional alert mail, and two-tenant isolation."""

import os
from uuid import uuid4

import psycopg
import pytest
from fastapi.testclient import TestClient
from northcrest_core.feedback import FeedbackDraft, FeedbackRejected
from northcrest_db.session import tenant_connection
from psycopg.rows import dict_row

os.environ.setdefault("NORTHCREST_ENV", "local")
os.environ.setdefault("SESSION_SECRET", "local-dev-only-change-me")
os.environ.setdefault("DATABASE_URL", "postgresql://northcrest_app:northcrest_app@localhost:5432/northcrest")
os.environ.setdefault("DATABASE_URL_MIGRATE", "postgresql://postgres:postgres@localhost:5432/northcrest")
os.environ.setdefault("DEMO_PASSWORD", "summit-peak-demo")
os.environ.setdefault("AUTH_RATE_STORE", "postgres")

from northcrest_api.main import app  # noqa: E402

from staff_login import StaffLogin  # noqa: E402

MIGRATE = os.environ["DATABASE_URL_MIGRATE"]
APP = os.environ["DATABASE_URL"]
A_OWNER = "jordan.hale@summitpeak.example"
A_DISPATCH = "casey.nguyen@summitpeak.example"
B_OWNER = "taylor.ortiz@redmesa.example"
NOTE = "The pay link on invoices is easy to send."


def _login(email: str) -> TestClient:
    client = TestClient(app)
    password = StaffLogin().password_for(email)
    response = client.post("/v1/session/login", json={"email": email, "password": password})
    assert response.status_code == 200, response.text
    return client


def _clear_limits() -> None:
    with psycopg.connect(MIGRATE) as conn:
        conn.execute("DELETE FROM auth_rate_windows")
        conn.commit()


def _wipe_notes() -> None:
    with psycopg.connect(MIGRATE) as conn:
        conn.execute("DELETE FROM product_feedback WHERE message LIKE %s", ("%isolation%",))
        conn.execute("DELETE FROM product_feedback WHERE message = %s", (NOTE,))
        conn.execute("DELETE FROM product_feedback WHERE message LIKE %s", ("Rate limit note%",))
        conn.execute("DELETE FROM product_feedback WHERE message LIKE %s", ("Dispatch board%",))
        conn.execute("DELETE FROM product_feedback WHERE message LIKE %s", ("Mail can fail%",))
        conn.commit()


@pytest.fixture(autouse=True)
def _clean():
    _clear_limits()
    _wipe_notes()
    yield
    _clear_limits()
    _wipe_notes()


def test_blank_short_and_long_notes_are_rejected() -> None:
    assert FeedbackDraft.from_raw({"message": "  Clear pay links  "}).message == "Clear pay links"
    assert FeedbackDraft.from_raw({"message": NOTE, "rating": ""}).rating is None
    for bad in ({"message": ""}, {"message": "hey"}, {"message": "x" * 2001}, {"message": NOTE, "rating": 9}, {"message": NOTE, "category": "other"}):
        with pytest.raises(FeedbackRejected):
            FeedbackDraft.from_raw(bad)


def test_feedback_requires_a_session() -> None:
    anon = TestClient(app)
    assert anon.get("/v1/feedback").status_code == 401
    assert anon.post("/v1/feedback", json={"message": NOTE}).status_code == 401


def test_a_signed_in_user_can_send_and_read_their_note() -> None:
    owner = _login(A_OWNER)
    created = owner.post("/v1/feedback", json={"message": NOTE, "rating": 5, "category": "experience"})
    assert created.status_code == 201, created.text
    item = created.json()["item"]
    assert item["message"] == NOTE
    assert item["rating"] == 5
    listed = owner.get("/v1/feedback")
    assert listed.status_code == 200
    assert listed.json()["scope"] == "company"
    assert any(row["id"] == item["id"] for row in listed.json()["items"])


def test_body_tenant_and_user_ids_are_ignored() -> None:
    owner = _login(A_OWNER)
    other = str(uuid4())
    created = owner.post(
        "/v1/feedback",
        json={"message": NOTE, "tenant_id": other, "user_id": other},
    )
    assert created.status_code == 201, created.text
    with psycopg.connect(MIGRATE, row_factory=dict_row) as conn:
        row = conn.execute("SELECT tenant_id, user_id FROM product_feedback WHERE id = %s", (created.json()["item"]["id"],)).fetchone()
        summit = conn.execute("SELECT id FROM tenants WHERE slug = 'summit-peak'").fetchone()
        jordan = conn.execute("SELECT id FROM users WHERE email = %s", (A_OWNER,)).fetchone()
    assert str(row["tenant_id"]) == str(summit["id"])
    assert str(row["user_id"]) == str(jordan["id"])


def test_dispatcher_sees_only_their_own_notes() -> None:
    owner = _login(A_OWNER)
    dispatcher = _login(A_DISPATCH)
    owner_note = owner.post("/v1/feedback", json={"message": NOTE}).json()["item"]["id"]
    mine = dispatcher.post("/v1/feedback", json={"message": "Dispatch board loads quickly enough."}).json()["item"]["id"]
    listed = dispatcher.get("/v1/feedback").json()
    assert listed["scope"] == "mine"
    ids = {row["id"] for row in listed["items"]}
    assert mine in ids
    assert owner_note not in ids
    company = {row["id"] for row in owner.get("/v1/feedback").json()["items"]}
    assert owner_note in company
    assert mine in company


def test_short_message_returns_a_plain_400() -> None:
    owner = _login(A_OWNER)
    response = owner.post("/v1/feedback", json={"message": "no"})
    assert response.status_code == 400
    assert "little more" in response.json()["detail"]


def test_feedback_submit_is_rate_limited(monkeypatch) -> None:
    monkeypatch.setenv("FEEDBACK_RATE_LIMIT", "2")
    owner = _login(A_OWNER)
    assert owner.post("/v1/feedback", json={"message": "Rate limit note one"}).status_code == 201
    assert owner.post("/v1/feedback", json={"message": "Rate limit note two"}).status_code == 201
    blocked = owner.post("/v1/feedback", json={"message": "Rate limit note three"})
    assert blocked.status_code == 429
    assert blocked.headers.get("retry-after")
    assert blocked.json()["detail"] == "Too many attempts. Try again later."


def test_alert_email_is_optional_and_never_fails_the_save(monkeypatch) -> None:
    from northcrest_api import feedback_routes

    class Mailer:
        def __init__(self) -> None:
            self.sent: list[tuple[str, str, str]] = []

        def send(self, to: str, subject: str, body: str) -> None:
            self.sent.append((to, subject, body))

    mailer = Mailer()
    monkeypatch.setattr(feedback_routes.SmtpMailer, "from_env", classmethod(lambda cls: mailer))
    monkeypatch.setenv("APPLICATION_ALERT_EMAIL", "boss@example.test")
    monkeypatch.setenv("PUBLIC_BASE_URL", "https://app.example.test")
    owner = _login(A_OWNER)
    assert owner.post("/v1/feedback", json={"message": NOTE, "category": "bug_report"}).status_code == 201
    assert [item[0] for item in mailer.sent] == ["boss@example.test"]
    assert "https://app.example.test/feedback" in mailer.sent[0][2]

    class Broken:
        def send(self, *_args: object) -> None:
            raise OSError("smtp down")

    monkeypatch.setattr(feedback_routes.SmtpMailer, "from_env", classmethod(lambda cls: Broken()))
    assert owner.post("/v1/feedback", json={"message": "Mail can fail and the note still saves."}).status_code == 201


def test_tenant_a_cannot_read_tenant_b_feedback() -> None:
    b = _login(B_OWNER)
    created = b.post("/v1/feedback", json={"message": "isolation note from red mesa"})
    assert created.status_code == 201, created.text
    b_id = created.json()["item"]["id"]
    a = _login(A_OWNER)
    a_ids = {row["id"] for row in a.get("/v1/feedback").json()["items"]}
    assert b_id not in a_ids
    assert b_id in {row["id"] for row in b.get("/v1/feedback").json()["items"]}

    summit = _tenant("summit-peak")
    red = _tenant("red-mesa")
    with tenant_connection(APP, summit) as conn:
        seen = conn.execute("SELECT id FROM product_feedback WHERE id = %s", (b_id,)).fetchall()
        stolen = conn.execute("UPDATE product_feedback SET message = 'stolen isolation' WHERE id = %s", (b_id,)).rowcount
    assert seen == []
    assert stolen == 0
    with tenant_connection(APP, red) as conn:
        own = conn.execute("SELECT message FROM product_feedback WHERE id = %s", (b_id,)).fetchone()
    assert own["message"] == "isolation note from red mesa"


def _tenant(slug: str) -> str:
    with psycopg.connect(MIGRATE, row_factory=dict_row) as conn:
        row = conn.execute("SELECT id FROM tenants WHERE slug = %s", (slug,)).fetchone()
    if row is None:
        pytest.skip("seed data is not loaded")
    return str(row["id"])
