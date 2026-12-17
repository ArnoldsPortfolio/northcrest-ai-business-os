"""Salesforce, Jobber, QuickBooks and the Plaid bank feed. Every outside call is simulated; no real account is touched."""

import os
from urllib.parse import parse_qs, urlparse

import psycopg
import pytest
from fastapi.testclient import TestClient

os.environ.setdefault("NORTHCREST_ENV", "local")
os.environ.setdefault("SESSION_SECRET", "local-dev-only-change-me")
os.environ.setdefault("DATABASE_URL", "postgresql://northcrest_app:northcrest_app@localhost:5432/northcrest")
os.environ.setdefault("DATABASE_URL_MIGRATE", "postgresql://postgres:postgres@localhost:5432/northcrest")
os.environ.setdefault("DEMO_PASSWORD", "summit-peak-demo")

from northcrest_adapters import jobber, plaid, quickbooks, salesforce  # noqa: E402
from northcrest_api.main import app  # noqa: E402
from northcrest_imports.crm import records_csv  # noqa: E402

MIGRATE = os.environ["DATABASE_URL_MIGRATE"]
KEYS = {
    "SALESFORCE_CLIENT_ID": "sf", "SALESFORCE_CLIENT_SECRET": "sfs", "JOBBER_CLIENT_ID": "jb", "JOBBER_CLIENT_SECRET": "jbs",
    "QUICKBOOKS_CLIENT_ID": "qb", "QUICKBOOKS_CLIENT_SECRET": "qbs", "PLAID_CLIENT_ID": "pl", "PLAID_SECRET": "pls",
}  # fmt: skip


def _login(email: str) -> TestClient:
    client = TestClient(app)
    assert client.post("/v1/session/login", json={"email": email, "password": "summit-peak-demo"}).status_code == 200
    return client


@pytest.fixture()
def owner() -> TestClient:
    return _login("jordan.hale@summitpeak.example")


@pytest.fixture(autouse=True)
def _env(monkeypatch):
    monkeypatch.setenv("PUBLIC_BASE_URL", "https://api.example.test")
    monkeypatch.setenv("WEB_BASE_URL", "https://desk.example.test")
    monkeypatch.setenv("CONNECTOR_SECRET", "a-long-private-phrase-for-tests")
    for key, value in KEYS.items():
        monkeypatch.setenv(key, value)
    yield
    with psycopg.connect(MIGRATE, autocommit=True) as conn:
        conn.execute("DELETE FROM crm_connections")
        conn.execute("DELETE FROM payments WHERE invoice_id IN (SELECT id FROM invoices WHERE title LIKE 'Connect test%')")
        conn.execute("DELETE FROM invoice_events WHERE subject_id IN (SELECT id FROM invoices WHERE title LIKE 'Connect test%')")
        conn.execute("DELETE FROM invoices WHERE title LIKE 'Connect test%'")
        conn.execute("DELETE FROM bank_lines WHERE description LIKE 'Plaid test%'")


def _state(owner: TestClient, provider: str) -> str:
    url = owner.post(f"/v1/connections/{provider}/start").json()["url"]
    return parse_qs(urlparse(url).query)["state"][0]


def test_the_picker_lists_every_provider_and_whether_it_is_ready(owner: TestClient) -> None:
    items = {item["provider"]: item for item in owner.get("/v1/connections").json()["items"]}
    assert {"hubspot", "salesforce", "jobber", "quickbooks"} <= set(items)
    assert items["salesforce"]["configured"] and not items["salesforce"]["connected"]


def test_sign_in_links_point_at_the_right_provider_without_secrets(owner: TestClient) -> None:
    sf = owner.post("/v1/connections/salesforce/start").json()["url"]
    assert sf.startswith("https://login.salesforce.com/") and "sfs" not in sf
    jb = owner.post("/v1/connections/jobber/start").json()["url"]
    assert jb.startswith("https://api.getjobber.com/") and "jbs" not in jb
    qb = owner.post("/v1/connections/quickbooks/start").json()["url"]
    assert qb.startswith("https://appcenter.intuit.com/") and "accounting" in qb
    assert owner.post("/v1/connections/nope/start").status_code == 404


def test_salesforce_connects_and_exports_leads_and_contacts_as_a_csv(owner: TestClient, monkeypatch) -> None:
    monkeypatch.setattr(
        salesforce,
        "exchange_code",
        lambda c, code, extra: {"access_token": "A", "refresh_token": "R", "expires_in": 1800, "meta": {"instance_url": "https://x.my.salesforce.com"}},
    )
    done = owner.get(f"/v1/connections/salesforce/callback?code=c&state={_state(owner, 'salesforce')}", follow_redirects=False)
    assert done.status_code == 303 and done.headers["location"].endswith("/import?connected=salesforce")
    seen = {}
    lead = {"id": "00Q1", "first": "Ana", "last": "Ortiz", "email": "ana@example.test", "phone": "3035550151", "stage": "Working - Contacted"}
    monkeypatch.setattr(
        salesforce,
        "fetch_records",
        lambda token, meta, limit: seen.update(token=token, meta=meta) or [{**lead, "zip": "80302", "notes": "Ortiz Co", "message": ""}],
    )
    exported = owner.get("/v1/connections/salesforce/export")
    assert exported.status_code == 200 and "salesforce-00Q1" in exported.text and "Ana,Ortiz" in exported.text
    assert seen["token"] == "A" and seen["meta"]["instance_url"].startswith("https://")
    assert owner.post("/v1/connections/salesforce/disconnect").status_code == 200
    assert owner.get("/v1/connections/salesforce/export").status_code == 409


def test_a_forged_or_other_providers_state_is_refused(owner: TestClient) -> None:
    assert owner.get("/v1/connections/jobber/callback?code=c&state=nope", follow_redirects=False).status_code == 400
    wrong = _state(owner, "salesforce")
    assert owner.get(f"/v1/connections/jobber/callback?code=c&state={wrong}", follow_redirects=False).status_code == 400


def test_only_an_owner_connects_and_quickbooks_cannot_export_people(owner: TestClient) -> None:
    assert _login("casey.nguyen@summitpeak.example").post("/v1/connections/jobber/start").status_code == 403
    assert owner.get("/v1/connections/quickbooks/export").status_code == 404


def test_records_become_the_import_csv_and_unknown_stage_words_are_dropped() -> None:
    rows = [
        {
            "id": "9",
            "first": "Lee",
            "last": "Park",
            "email": "lee@example.test",
            "phone": "3035550100",
            "stage": "Open - Not Contacted",
            "zip": "80301",
            "notes": "",
            "message": "needs a quote",
        }
    ]
    lines = records_csv(rows, "jobber").splitlines()
    assert lines[0].startswith("First Name,Last Name") and "jobber-9" in lines[1] and "needs a quote" in lines[1]


def test_jobber_picks_the_primary_email_and_phone() -> None:
    assert jobber._primary([{"address": "a@x.test", "primary": False}, {"address": "b@x.test", "primary": True}], "address") == "b@x.test"
    assert jobber._primary([], "number") == ""


def _invoice(owner: TestClient, paid: bool) -> str:
    people = owner.get("/v1/billing/sources").json()["contacts"]
    contact = next(c["id"] for c in people if c.get("email"))
    made = owner.post("/v1/billing/receivables", json={"contact_id": contact, "title": "Connect test job", "amount": 250}).json()["invoice"]
    owner.post(f"/v1/billing/receivables/{made['id']}/send", json={"online_payment": False})
    if paid:
        owner.post(f"/v1/billing/receivables/{made['id']}/payments", json={"amount": 250, "kind": "final", "method": "bank"})
    return made["id"]


def test_quickbooks_gets_each_invoice_once_and_the_payment_when_paid(owner: TestClient, monkeypatch) -> None:
    monkeypatch.setattr(
        quickbooks,
        "exchange_code",
        lambda c, code, extra: {"access_token": "A", "refresh_token": "R", "expires_in": 3600, "meta": {"realm_id": extra["realmId"]}},
    )
    done = owner.get(f"/v1/connections/quickbooks/callback?code=c&realmId=555&state={_state(owner, 'quickbooks')}", follow_redirects=False)
    assert done.headers["location"].endswith("/settings/setup?connected=quickbooks")
    calls: list[tuple] = []
    monkeypatch.setattr(quickbooks, "ensure_customer", lambda config, token, realm, name, email, phone: calls.append(("customer", realm)) or "C1")
    monkeypatch.setattr(quickbooks, "create_invoice", lambda config, token, realm, customer, inv: calls.append(("invoice", inv["title"])) or "QB-INV")
    monkeypatch.setattr(quickbooks, "create_payment", lambda config, token, realm, customer, invoice_id, amount: calls.append(("payment", amount)) or "QB-PAY")
    _invoice(owner, paid=True)
    first = owner.post("/v1/connections/quickbooks/sync").json()
    assert first["failed"] == 0 and first["sent"] >= 1 and ("payment", 250.0) in calls and ("customer", "555") in calls
    again = owner.post("/v1/connections/quickbooks/sync").json()
    assert again["sent"] == 0
    with psycopg.connect(MIGRATE) as conn:
        row = conn.execute("SELECT quickbooks_id, quickbooks_paid FROM invoices WHERE title = 'Connect test job'").fetchone()
    assert row == ("QB-INV", True)


def test_a_quickbooks_failure_is_reported_and_retried_later(owner: TestClient, monkeypatch) -> None:
    monkeypatch.setattr(
        quickbooks, "exchange_code", lambda c, code, extra: {"access_token": "A", "refresh_token": "R", "expires_in": 3600, "meta": {"realm_id": "1"}}
    )
    owner.get(f"/v1/connections/quickbooks/callback?code=c&realmId=1&state={_state(owner, 'quickbooks')}", follow_redirects=False)
    from northcrest_adapters.oauth_http import ConnectorError

    def boom(*args):
        raise ConnectorError("QuickBooks did not accept that.")

    monkeypatch.setattr(quickbooks, "ensure_customer", boom)
    _invoice(owner, paid=False)
    result = owner.post("/v1/connections/quickbooks/sync").json()
    assert result["failed"] >= 1 and "did not accept" in result["message"]
    with psycopg.connect(MIGRATE) as conn:
        assert conn.execute("SELECT quickbooks_id FROM invoices WHERE title = 'Connect test job'").fetchone() == (None,)


def test_the_bank_feed_links_syncs_and_imports_settled_transactions(owner: TestClient, monkeypatch) -> None:
    assert owner.get("/v1/bank-feed/status").json() == {"configured": True, "connected": False, "last_synced": None}
    monkeypatch.setattr(plaid, "hosted_link", lambda config, user, company, ret: {"link_token": "link-1", "url": "https://hosted.plaid.test/x"})
    assert owner.post("/v1/bank-feed/link").json()["url"] == "https://hosted.plaid.test/x"
    assert owner.get("/v1/bank-feed/status").json()["connected"] is False
    assert owner.post("/v1/bank-feed/sync").status_code == 409
    from northcrest_api.connection_routes import sign_state

    with psycopg.connect(MIGRATE) as conn:
        tenant, user = conn.execute("SELECT tenant_id, id FROM users WHERE email = 'jordan.hale@summitpeak.example'").fetchone()
    state = sign_state(str(tenant), str(user), "plaid")
    monkeypatch.setattr(plaid, "public_token", lambda config, link: "public-1" if link == "link-1" else "")
    monkeypatch.setattr(plaid, "exchange", lambda config, public: "access-1")
    done = owner.get(f"/v1/bank-feed/callback?state={state}", follow_redirects=False)
    assert done.headers["location"].endswith("/settings/setup?bank=connected")
    assert owner.get("/v1/bank-feed/status").json()["connected"] is True
    sent = {}
    monkeypatch.setattr(
        plaid, "sync",
        lambda config, access, cursor: sent.update(access=access, cursor=cursor) or {
            "added": [
                {"date": "2026-12-10", "name": "Plaid test deposit", "amount": -310.5, "pending": False},
                {"date": "2026-12-11", "name": "Plaid test pending", "amount": 20.0, "pending": True},
            ],
            "cursor": "c2",
        },
    )  # fmt: skip
    first = owner.post("/v1/bank-feed/sync").json()
    assert first["added"] == 1 and sent["access"] == "access-1"
    owner.post("/v1/bank-feed/sync")
    assert sent["cursor"] == "c2"
    again = owner.post("/v1/bank-feed/sync").json()
    assert again["added"] == 0 and again["duplicates"] == 1
    assert owner.post("/v1/bank-feed/disconnect").status_code == 200


def test_plaid_amounts_flip_sign_and_pending_items_wait() -> None:
    text = plaid.statement_text(
        [
            {"date": "2026-12-01", "name": "ACH, Cascade Supply", "amount": 640.0, "pending": False},
            {"date": "2026-12-02", "merchant_name": "Customer Pay", "amount": -300.0, "pending": False},
            {"date": "2026-12-03", "name": "Hold", "amount": 5.0, "pending": True},
        ]
    )
    assert text.splitlines() == ["2026-12-01, ACH Cascade Supply, -640.00", "2026-12-02, Customer Pay, 300.00"]


def test_the_setup_checklist_lists_the_new_services_without_values(owner: TestClient) -> None:
    items = {item["id"]: item for item in owner.get("/v1/setup/status").json()["items"]}
    for key in ("salesforce", "jobber", "quickbooks", "plaid", "stripe", "voice"):
        assert key in items
    assert items["plaid"]["ready"] is True and "pls" not in str(items)
