"""One-click CRM connections and the setup checklist. HubSpot is simulated; no real account is touched."""

import os
import time

import psycopg
import pytest
from fastapi.testclient import TestClient

os.environ.setdefault("NORTHCREST_ENV", "local")
os.environ.setdefault("SESSION_SECRET", "local-dev-only-change-me")
os.environ.setdefault("DATABASE_URL", "postgresql://northcrest_app:northcrest_app@localhost:5432/northcrest")
os.environ.setdefault("DATABASE_URL_MIGRATE", "postgresql://postgres:postgres@localhost:5432/northcrest")
os.environ.setdefault("DEMO_PASSWORD", "summit-peak-demo")

from northcrest_api import connection_routes  # noqa: E402
from northcrest_api.main import app  # noqa: E402
from northcrest_core.sealed import SealError, seal, unseal  # noqa: E402
from northcrest_imports.crm import hubspot_csv  # noqa: E402

MIGRATE = os.environ["DATABASE_URL_MIGRATE"]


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
    monkeypatch.setenv("HUBSPOT_CLIENT_ID", "client-id")
    monkeypatch.setenv("HUBSPOT_CLIENT_SECRET", "client-secret")
    monkeypatch.setenv("CONNECTOR_SECRET", "a-long-private-phrase-for-tests")
    yield
    with psycopg.connect(MIGRATE, autocommit=True) as conn:
        conn.execute("DELETE FROM crm_connections")


def _state(owner: TestClient) -> str:
    url = owner.post("/v1/connections/hubspot/start").json()["url"]
    return url.split("state=")[1].split("&")[0]


def test_tokens_are_sealed_and_need_the_secret(monkeypatch) -> None:
    sealed = seal("tok-123")
    assert "tok-123" not in sealed and unseal(sealed) == "tok-123"
    monkeypatch.setenv("CONNECTOR_SECRET", "a-different-long-private-phrase")
    with pytest.raises(SealError):
        unseal(sealed)
    monkeypatch.delenv("CONNECTOR_SECRET")
    with pytest.raises(SealError):
        seal("x")


def test_hubspot_contacts_become_the_same_csv_a_person_would_export() -> None:
    rows = [
        {
            "id": "7",
            "firstname": "Ana",
            "lastname": "Ortiz",
            "email": "ana@example.test",
            "mobilephone": "3035550151",
            "hs_lead_status": "ATTEMPTED_TO_CONTACT",
            "company": "Ortiz Co",
        },
        {"id": "8", "firstname": "Bo", "lifecyclestage": "evangelist", "phone": "3035550152"},
    ]
    lines = hubspot_csv(rows).splitlines()
    assert lines[0].startswith("First Name,Last Name,Email,Phone,Lead Status")
    assert "ana@example.test,3035550151,contacted,,Company: Ortiz Co,hubspot-7" in lines[1]
    assert lines[2].split(",")[4] == ""


def test_the_sign_in_link_is_signed_and_expires() -> None:
    state = connection_routes.sign_state("t1", "u1", "hubspot", now=1000)
    assert connection_routes.read_state(state, now=1100)["u"] == "u1"
    assert connection_routes.read_state(state, now=1000 + 11 * 60) is None
    assert connection_routes.read_state(state[:-2] + "00", now=1100) is None
    assert connection_routes.read_state("junk", now=1100) is None


def test_connect_import_and_disconnect(owner: TestClient, monkeypatch) -> None:
    listed = owner.get("/v1/connections").json()["items"][0]
    assert listed["configured"] is True and listed["connected"] is False
    url = owner.post("/v1/connections/hubspot/start").json()["url"]
    assert url.startswith("https://app.hubspot.com/oauth/authorize?") and "crm.objects.contacts.read" in url and "client-secret" not in url
    assert owner.get("/v1/connections/hubspot/export").status_code == 409
    bad = owner.get("/v1/connections/hubspot/callback?code=c&state=nope", follow_redirects=False)
    assert bad.status_code == 400
    monkeypatch.setattr(connection_routes, "exchange_code", lambda config, code: {"access_token": "ACCESS-1", "refresh_token": "REFRESH-1", "expires_in": 1800})
    done = owner.get(f"/v1/connections/hubspot/callback?code=abc&state={_state(owner)}", follow_redirects=False)
    assert done.status_code == 303 and done.headers["location"] == "https://desk.example.test/import?connected=hubspot"
    with psycopg.connect(MIGRATE) as conn:
        stored = conn.execute("SELECT access_token, refresh_token FROM crm_connections WHERE deleted_at IS NULL").fetchone()
    assert "ACCESS-1" not in stored[0] and "REFRESH-1" not in stored[1]
    assert owner.get("/v1/connections").json()["items"][0]["connected"] is True
    seen = {}
    monkeypatch.setattr(
        connection_routes,
        "fetch_contacts",
        lambda token, limit: seen.update(token=token) or [{"id": "7", "firstname": "Ana", "lastname": "Ortiz", "phone": "3035550151"}],
    )
    exported = owner.get("/v1/connections/hubspot/export")
    assert exported.status_code == 200 and "Ana,Ortiz" in exported.text and seen["token"] == "ACCESS-1"
    found = owner.post("/v1/imports/detect", files={"file": ("hubspot.csv", exported.content, "text/csv")}).json()["sheets"][0]
    assert found["mapping"]["Full name"] == "full_name" and found["mapping"]["Phone"] == "phone" and found["target"] == "leads"
    assert owner.post("/v1/connections/hubspot/disconnect").status_code == 200
    assert owner.get("/v1/connections").json()["items"][0]["connected"] is False


def test_an_expired_token_is_refreshed_before_use(owner: TestClient, monkeypatch) -> None:
    monkeypatch.setattr(connection_routes, "exchange_code", lambda config, code: {"access_token": "OLD", "refresh_token": "R", "expires_in": 1800})
    owner.get(f"/v1/connections/hubspot/callback?code=abc&state={_state(owner)}", follow_redirects=False)
    with psycopg.connect(MIGRATE, autocommit=True) as conn:
        conn.execute("UPDATE crm_connections SET expires_at = now() - interval '1 hour'")
    monkeypatch.setattr(connection_routes, "refresh", lambda config, token: {"access_token": "NEW", "refresh_token": "", "expires_in": 1800})
    seen = {}
    monkeypatch.setattr(connection_routes, "fetch_contacts", lambda token, limit: seen.update(token=token) or [])
    assert owner.get("/v1/connections/hubspot/export").status_code == 200
    assert seen["token"] == "NEW"
    with psycopg.connect(MIGRATE) as conn:
        expires = conn.execute("SELECT extract(epoch from expires_at) FROM crm_connections").fetchone()[0]
    assert expires > time.time()


def test_connecting_needs_setup_and_an_owner(owner: TestClient, monkeypatch) -> None:
    assert _login("casey.nguyen@summitpeak.example").post("/v1/connections/hubspot/start").status_code == 403
    assert _login("riley.brooks@summitpeak.example").get("/v1/connections").status_code == 403
    monkeypatch.delenv("HUBSPOT_CLIENT_ID")
    refused = owner.post("/v1/connections/hubspot/start")
    assert refused.status_code == 503 and "Export a file" in refused.json()["detail"]
    assert owner.get("/v1/connections").json()["items"][0]["configured"] is False


def test_setup_checklist_shows_what_is_missing_without_values(owner: TestClient, monkeypatch) -> None:
    monkeypatch.delenv("SIGNALWIRE_PROJECT_ID", raising=False)
    monkeypatch.setenv("SIGNALWIRE_SIGNING_KEY", "super-secret-value")
    body = owner.get("/v1/setup/status")
    assert "super-secret-value" not in body.text
    items = {item["id"]: item for item in body.json()["items"]}
    signalwire = {entry["name"]: entry["set"] for entry in items["signalwire"]["env"]}
    assert signalwire["SIGNALWIRE_SIGNING_KEY"] is True and signalwire["SIGNALWIRE_PROJECT_ID"] is False and items["signalwire"]["ready"] is False
    assert items["signalwire"]["urls"][0]["value"] == "https://api.example.test/v1/webhooks/signalwire/sms"
    assert items["hubspot"]["ready"] is True
    assert items["hubspot"]["urls"][0]["value"].endswith("/v1/connections/hubspot/callback")
