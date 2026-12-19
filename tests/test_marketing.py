"""Lead forms and email marketing."""

import os
import re

import psycopg
import pytest
from fastapi.testclient import TestClient
from northcrest_sales import marketing

os.environ.setdefault("NORTHCREST_ENV", "local")
os.environ.setdefault("SESSION_SECRET", "local-dev-only-change-me")
os.environ.setdefault("DATABASE_URL", "postgresql://northcrest_app:northcrest_app@localhost:5432/northcrest")
os.environ.setdefault("DATABASE_URL_MIGRATE", "postgresql://postgres:postgres@localhost:5432/northcrest")
os.environ.setdefault("DEMO_PASSWORD", "summit-peak-demo")

from northcrest_api import marketing_routes  # noqa: E402
from northcrest_api.main import app  # noqa: E402

MIGRATE = os.environ["DATABASE_URL_MIGRATE"]


def _login(email: str = "jordan.hale@summitpeak.example") -> TestClient:
    client = TestClient(app)
    assert client.post("/v1/session/login", json={"email": email, "password": "summit-peak-demo"}).status_code == 200
    return client


class FakeMailer:
    sent: list = []

    def send(self, to: str, subject: str, body: str) -> None:
        if to.startswith("broken"):
            raise RuntimeError("smtp down")
        FakeMailer.sent.append((to, subject, body))


@pytest.fixture(autouse=True)
def _clean(monkeypatch):
    FakeMailer.sent = []
    monkeypatch.setattr(marketing_routes.SmtpMailer, "from_env", classmethod(lambda cls: FakeMailer()))
    yield
    with psycopg.connect(MIGRATE, autocommit=True) as conn:
        conn.execute("DELETE FROM campaign_sends")
        conn.execute("DELETE FROM email_campaigns")
        conn.execute("DELETE FROM marketing_subscribers")
        conn.execute("DELETE FROM leads WHERE source LIKE 'mkt-test%'")
        conn.execute("DELETE FROM lead_forms")
        conn.execute("UPDATE tenants SET config = config - 'mailing_address'")


# plain rules ----------------------------------------------------------------------------------------------


def test_lines_are_read_and_bad_ones_reported() -> None:
    people, bad = marketing.parse_subscriber_lines("a@x.com\nB@X.com, Bee Lee\nCy <c@x.com>\nnot an email\na@x.com\n\n")
    assert people == [("a@x.com", ""), ("b@x.com", "Bee Lee"), ("c@x.com", "Cy")]
    assert bad == ["not an email"]


def test_email_carries_the_footer_and_first_name() -> None:
    text = marketing.render_email("Hi {first_name}, spring sale.", "Dana Whitaker", "Summit Peak", "1 Main St, Reno NV", "https://x.test/u/t")
    assert text.startswith("Hi Dana, spring sale.")
    assert "Summit Peak, 1 Main St, Reno NV" in text and "Unsubscribe: https://x.test/u/t" in text
    assert marketing.render_email("Hi {first_name}", "", "C", "A", "u").startswith("Hi there")


def test_submission_checks() -> None:
    form = {"ask_phone": True, "ask_message": True, "offer_updates": True, "source": "web form"}
    assert marketing.clean_submission(form, {"website": "spam"})[1] == "bot"
    assert "name" in marketing.clean_submission(form, {"email": "a@x.com"})[1]
    assert "email or a phone" in marketing.clean_submission(form, {"name": "A"})[1]
    assert "email" in marketing.clean_submission(form, {"name": "A", "email": "nope", "phone": "5551234567"})[1]
    fields, reason = marketing.clean_submission(form, {"name": "A B", "email": "A@X.com", "updates": "on", "message": "Need heat"})
    assert reason == "" and fields["email"] == "a@x.com" and fields["updates"] is True and fields["problem"] == "Need heat"
    quiet = {**form, "offer_updates": False}
    assert marketing.clean_submission(quiet, {"name": "A", "email": "a@x.com", "updates": "on"})[0]["updates"] is False


def test_form_page_escapes_text_and_hides_unused_fields() -> None:
    form = {"title": "<b>Hi</b>", "intro": "", "ask_phone": False, "ask_message": False, "offer_updates": False}
    html = marketing.form_html(form, "Co", "/post")
    assert "&lt;b&gt;" in html and "name='phone'" not in html and "name='message'" not in html


# the owner's side and the public side ---------------------------------------------------------------------


def _form(owner: TestClient, **extra) -> dict:
    body = {"name": "Website", "source": "mkt-test web", "offer_updates": True, **extra}
    response = owner.post("/v1/forms", json=body)
    assert response.status_code == 200, response.text
    return response.json()


def test_a_form_creates_a_lead_and_a_subscriber() -> None:
    owner = _login()
    form = _form(owner)
    token = form["token"]
    assert "/v1/f/" in form["link"] and "<iframe" in form["embed"]
    anon = TestClient(app)
    assert "Website" in anon.get(f"/v1/f/{token}").text
    posted = anon.post(f"/v1/f/{token}", data={"name": "Dana Whitaker", "email": "dana@example.test", "updates": "on", "message": "No heat"})
    assert posted.status_code == 200 and "Thank you" in posted.text
    with psycopg.connect(MIGRATE) as conn:
        lead = conn.execute("SELECT problem FROM leads WHERE source = 'mkt-test web'").fetchone()
        assert lead and lead[0] == "No heat"
        assert conn.execute("SELECT count(*) FROM marketing_subscribers WHERE email = 'dana@example.test'").fetchone()[0] == 1
    assert owner.get("/v1/forms").json()["items"][0]["submissions"] == 1


def test_bots_and_bad_input_and_closed_forms() -> None:
    owner = _login()
    form = _form(owner)
    anon = TestClient(app)
    url = f"/v1/f/{form['token']}"
    assert anon.post(url, data={"name": "Bot", "email": "b@x.com", "website": "http://spam"}).status_code == 200
    assert anon.post(url, data={"name": "A"}).status_code == 422
    with psycopg.connect(MIGRATE) as conn:
        assert conn.execute("SELECT count(*) FROM leads WHERE source = 'mkt-test web'").fetchone()[0] == 0
    assert owner.post(f"/v1/forms/{form['id']}/active", json={"active": False}).status_code == 200
    assert anon.get(url).status_code == 404 and anon.post(url, data={"name": "A", "email": "a@x.com"}).status_code == 404
    assert anon.get("/v1/f/" + "x" * 30).status_code == 404


def test_only_the_owner_manages_forms_and_marketing() -> None:
    dispatcher = _login("casey.nguyen@summitpeak.example")
    assert dispatcher.get("/v1/forms").status_code == 403
    assert dispatcher.get("/v1/marketing").status_code == 403
    assert TestClient(app).get("/v1/marketing").status_code in (401, 403)


def test_subscribers_need_the_permission_box_and_unsubscribe_sticks() -> None:
    owner = _login()
    assert owner.post("/v1/marketing/subscribers", json={"lines": "a@x.com"}).status_code == 422
    done = owner.post("/v1/marketing/subscribers", json={"lines": "a@x.com, Ann\nbad line", "permission": True}).json()
    assert done["added"] == 1 and done["not_usable"] == ["bad line"]
    token = psycopg.connect(MIGRATE).execute("SELECT token FROM marketing_subscribers WHERE email = 'a@x.com'").fetchone()[0]
    anon = TestClient(app)
    assert "Unsubscribe" in anon.get(f"/v1/unsubscribe/{token}").text
    assert "unsubscribed" in anon.post(f"/v1/unsubscribe/{token}").text
    again = owner.post("/v1/marketing/subscribers", json={"lines": "a@x.com", "permission": True}).json()
    assert again["added"] == 0 and owner.get("/v1/marketing").json()["subscribed"] == 0
    assert anon.get("/v1/unsubscribe/" + "y" * 30).status_code == 404


def test_a_campaign_needs_an_address_and_reaches_only_subscribers_once() -> None:
    owner = _login()
    owner.post("/v1/marketing/subscribers", json={"lines": "a@x.com, Ann\nb@x.com\nbroken@x.com", "permission": True})
    campaign = owner.post("/v1/marketing/campaigns", json={"name": "Spring", "subject": "Spring sale", "body": "Hi {first_name}!"}).json()
    assert owner.post("/v1/marketing/campaigns", json={"name": "", "subject": "s", "body": "b"}).status_code == 422
    send = f"/v1/marketing/campaigns/{campaign['id']}/send"
    assert owner.post(send).status_code == 422  # no mailing address yet
    owner.put("/v1/marketing/settings", json={"mailing_address": "1 Main St, Reno NV"})
    result = owner.post(send).json()
    assert result == {"sent": 2, "failed": 1, "more_waiting": False}
    ann = next(item for item in FakeMailer.sent if item[0] == "a@x.com")
    assert ann[2].startswith("Hi Ann!") and "1 Main St, Reno NV" in ann[2] and re.search(r"/v1/unsubscribe/\S{20,}", ann[2])
    assert owner.post(send).status_code == 409
    shown = owner.get("/v1/marketing").json()["campaigns"][0]
    assert shown["status"] == "sent" and shown["sent_count"] == 2 and shown["failed_count"] == 1


def test_test_send_goes_to_the_owner_and_mail_off_is_explained(monkeypatch) -> None:
    owner = _login()
    campaign = owner.post("/v1/marketing/campaigns", json={"name": "T", "subject": "Sub", "body": "Body"}).json()
    sent = owner.post(f"/v1/marketing/campaigns/{campaign['id']}/test").json()
    assert sent["sent_to"] == "jordan.hale@summitpeak.example" and FakeMailer.sent[0][1] == "[Test] Sub"
    match = re.search(r"/v1/unsubscribe/(\S+)", FakeMailer.sent[0][2])
    assert match and match.group(1) != "example"
    token = match.group(1)
    anon = TestClient(app)
    assert "Unsubscribe" in anon.get(f"/v1/unsubscribe/{token}").text
    assert "unsubscribed" in anon.post(f"/v1/unsubscribe/{token}").text
    listed = owner.get("/v1/marketing").json()
    assert listed["unsubscribed"] >= 1
    monkeypatch.setattr(marketing_routes.SmtpMailer, "from_env", classmethod(lambda cls: None))
    off = owner.post(f"/v1/marketing/campaigns/{campaign['id']}/test")
    assert off.status_code == 503 and "not set up" in off.json()["detail"]
    assert owner.get("/v1/marketing").json()["email_ready"] is False
