"""Self-serve texting numbers: dry-run provisioning, EIN sealing, hosted policy, and tenant isolation."""

import json
import os
from unittest.mock import MagicMock

import psycopg
import pytest
from fastapi.testclient import TestClient
from northcrest_adapters.dry_run_numbers import DryRunNumberProvisioning
from northcrest_adapters.signalwire_numbers import SignalWireNumberProvisioning
from northcrest_adapters.sms_provisioning_factory import number_provisioner
from northcrest_core.sealed import unseal
from northcrest_core.sms_onboarding import hosted_policy_url, registration_payload, webhook_urls
from northcrest_db.session import tenant_connection

os.environ.setdefault("NORTHCREST_ENV", "local")
os.environ.setdefault("SESSION_SECRET", "local-dev-only-change-me")
os.environ.setdefault("DATABASE_URL", "postgresql://northcrest_app:northcrest_app@localhost:5432/northcrest")
os.environ.setdefault("DATABASE_URL_MIGRATE", "postgresql://postgres:postgres@localhost:5432/northcrest")
os.environ.setdefault("DATABASE_URL_PLATFORM", "postgresql://northcrest_platform:northcrest_platform@localhost:5432/northcrest")
os.environ.setdefault("DEMO_PASSWORD", "summit-peak-demo")
os.environ.setdefault("PLATFORM_ADMIN_PASSWORD", "ci-platform-admin")

from northcrest_api.main import app  # noqa: E402

from staff_login import StaffLogin  # noqa: E402

MIGRATE = os.environ["DATABASE_URL_MIGRATE"]
APP = os.environ["DATABASE_URL"]
OWNER = "jordan.hale@summitpeak.example"
B_OWNER = "taylor.ortiz@redmesa.example"
TECH = "riley.brooks@summitpeak.example"
ADMIN = "admin@test.com"
BASE = "https://desk.example.test"
EIN = "123456789"


def _client(email: str) -> TestClient:
    client = TestClient(app)
    response = client.post("/v1/session/login", json={"email": email, "password": StaffLogin().password_for(email)})
    assert response.status_code == 200, response.text
    return client


@pytest.fixture()
def owner() -> TestClient:
    return _client(OWNER)


@pytest.fixture()
def anon() -> TestClient:
    return TestClient(app)


@pytest.fixture(autouse=True)
def _clean(monkeypatch):
    monkeypatch.setenv("PUBLIC_BASE_URL", BASE)
    monkeypatch.setenv("CONNECTOR_SECRET", "a-long-private-phrase-for-tests")
    monkeypatch.delenv("SIGNALWIRE_LIVE_PROVISIONING", raising=False)
    monkeypatch.delenv("SIGNALWIRE_PROJECT_ID", raising=False)
    yield
    with psycopg.connect(MIGRATE, autocommit=True) as conn:
        conn.execute("DELETE FROM tenant_sms_onboarding")
        conn.execute("UPDATE texting_settings SET from_number = ''")


def _profile(**extra) -> dict:
    body = {
        "number_type": "local",
        "preferred_area_code": "303",
        "phone_number": "+13035550101",
        "legal_business_name": "Summit Peak Heating LLC",
        "ein": "12-3456789",
        "business_address": "100 Market Street, Denver, CO 80202",
        "website_url": "https://summitpeak.example",
        "contact_name": "Jordan Hale",
        "contact_email": "jordan.hale@summitpeak.example",
        "contact_phone": "3035550100",
    }
    body.update(extra)
    return body


def test_available_local_and_toll_free_numbers_are_listed(owner: TestClient) -> None:
    local = owner.get("/v1/settings/texting/numbers/available", params={"type": "local", "area_code": "303"})
    assert local.status_code == 200, local.text
    assert local.json()["live"] is False
    assert local.json()["items"][0]["phone_number"].startswith("+1303")
    toll = owner.get("/v1/settings/texting/numbers/available", params={"type": "toll_free"})
    assert toll.status_code == 200, toll.text
    assert toll.json()["items"][0]["phone_number"].startswith("+1833")


def test_live_flag_off_keeps_the_dry_run_provisioner(monkeypatch) -> None:
    monkeypatch.setenv("SIGNALWIRE_PROJECT_ID", "proj")
    monkeypatch.setenv("SIGNALWIRE_API_TOKEN", "token")
    monkeypatch.setenv("SIGNALWIRE_SPACE", "acme")
    monkeypatch.delenv("SIGNALWIRE_LIVE_PROVISIONING", raising=False)
    assert isinstance(number_provisioner(), DryRunNumberProvisioning)


def test_live_purchase_sends_webhook_urls(monkeypatch) -> None:
    captured: dict = {}

    class FakeHttp:
        def post_form(self, path: str, form: dict) -> dict:
            captured["path"] = path
            captured["form"] = form
            return {"sid": "PN123", "phone_number": form["PhoneNumber"]}

    adapter = SignalWireNumberProvisioning(FakeHttp(), "proj")  # type: ignore[arg-type]
    hooks = webhook_urls(BASE)
    bought = adapter.purchase("+13035550101", hooks)
    assert bought["sid"] == "PN123"
    assert captured["form"]["SmsUrl"] == f"{BASE}/v1/webhooks/signalwire/sms"
    assert captured["form"]["VoiceUrl"] == f"{BASE}/v1/webhooks/signalwire/voice"
    assert captured["form"]["StatusCallback"] == f"{BASE}/v1/webhooks/signalwire/status"


def test_onboarding_seals_ein_and_never_returns_it(owner: TestClient) -> None:
    empty = owner.get("/v1/settings/texting/onboarding")
    assert empty.status_code == 200
    assert empty.json()["registration_status"] == "not_started"
    saved = owner.post("/v1/settings/texting/onboarding", json=_profile())
    assert saved.status_code == 200, saved.text
    body = saved.json()
    dumped = json.dumps(body)
    assert EIN not in dumped
    assert "12-3456789" not in dumped
    assert "ein" not in body
    assert body["ein_last4"] == "6789"
    assert body["registration_status"] == "submitted"
    assert body["provisioned_phone_number"] == "+13035550101"
    assert body["hosted_policy_url"].startswith(f"{BASE}/sms-policy/")
    assert body["webhooks"]["sms_url"] == f"{BASE}/v1/webhooks/signalwire/sms"
    assert body["webhooks"]["voice_url"] == f"{BASE}/v1/webhooks/signalwire/voice"
    assert body["webhooks"]["status_url"] == f"{BASE}/v1/webhooks/signalwire/status"
    settings = owner.get("/v1/texting/status").json()["settings"]
    assert settings["from_number"] == "13035550101"
    with psycopg.connect(MIGRATE) as conn:
        row = conn.execute("SELECT ein_sealed, ein_last4 FROM tenant_sms_onboarding").fetchone()
    assert row[1] == "6789"
    assert row[0] != EIN
    assert unseal(row[0]) == EIN


def test_toll_free_onboarding_and_public_policy(owner: TestClient, anon: TestClient) -> None:
    saved = owner.post(
        "/v1/settings/texting/onboarding",
        json=_profile(number_type="toll_free", preferred_area_code="833", phone_number="+18335550101"),
    )
    assert saved.status_code == 200, saved.text
    slug = saved.json()["opt_in_slug"]
    page = anon.get(f"/v1/sms-policy/{slug}")
    assert page.status_code == 200, page.text
    data = page.json()
    assert data["legal_business_name"] == "Summit Peak Heating LLC"
    assert data["consent_checked"] is False
    assert "Reply STOP to opt out, HELP for help. Message and data rates may apply." in data["consent_disclosure"]
    assert "Mobile opt-in data will not be shared with third parties or affiliates for marketing or promotional purposes." in data["privacy_clause"]
    assert "ein" not in data
    missing = anon.get("/v1/sms-policy/does-not-exist")
    assert missing.status_code == 404


def test_validation_errors(owner: TestClient) -> None:
    bad_type = owner.get("/v1/settings/texting/numbers/available", params={"type": "short_code", "area_code": "303"})
    assert bad_type.status_code == 400
    no_area = owner.get("/v1/settings/texting/numbers/available", params={"type": "local"})
    assert no_area.status_code == 400
    bad_ein = owner.post("/v1/settings/texting/onboarding", json=_profile(ein="123"))
    assert bad_ein.status_code == 400
    mismatch = owner.post("/v1/settings/texting/onboarding", json=_profile(phone_number="+18335550101"))
    assert mismatch.status_code == 400
    http_site = owner.post("/v1/settings/texting/onboarding", json=_profile(website_url="http://summitpeak.example"))
    assert http_site.status_code == 400


def test_technician_cannot_read_onboarding() -> None:
    tech = _client(TECH)
    assert tech.get("/v1/settings/texting/onboarding").status_code == 403


def test_refresh_and_platform_override(owner: TestClient) -> None:
    saved = owner.post("/v1/settings/texting/onboarding", json=_profile())
    assert saved.status_code == 200, saved.text
    refreshed = owner.post("/v1/settings/texting/onboarding/refresh")
    assert refreshed.status_code == 200, refreshed.text
    assert refreshed.json()["registration_status"] == "in_review"
    admin = _client(ADMIN)
    listing = admin.get("/v1/platform/sms-onboarding")
    assert listing.status_code == 200, listing.text
    tenant_id = listing.json()["items"][0]["tenant_id"]
    assert "ein_sealed" not in json.dumps(listing.json())
    updated = admin.put(
        f"/v1/platform/sms-onboarding/{tenant_id}",
        json={"registration_status": "approved", "rejection_reason": ""},
    )
    assert updated.status_code == 200, updated.text
    assert owner.get("/v1/settings/texting/onboarding").json()["registration_status"] == "approved"
    refused = owner.put(
        f"/v1/platform/sms-onboarding/{tenant_id}",
        json={"registration_status": "rejected", "rejection_reason": "no"},
    )
    assert refused.status_code == 403


def test_tenant_a_cannot_read_tenant_b_onboarding() -> None:
    b = _client(B_OWNER)
    saved = b.post(
        "/v1/settings/texting/onboarding",
        json=_profile(
            legal_business_name="Red Mesa Plumbing LLC",
            website_url="https://redmesa.example",
            contact_email="taylor.ortiz@redmesa.example",
            phone_number="+13035550102",
        ),
    )
    assert saved.status_code == 200, saved.text
    a = _client(OWNER)
    seen = a.get("/v1/settings/texting/onboarding").json()
    assert seen["registration_status"] == "not_started"
    assert seen["legal_business_name"] == ""
    summit = _tenant("summit-peak")
    red = _tenant("red-mesa")
    with tenant_connection(APP, summit) as conn:
        rows = conn.execute("SELECT legal_business_name FROM tenant_sms_onboarding").fetchall()
    assert rows == []
    with tenant_connection(APP, red) as conn:
        own = conn.execute("SELECT legal_business_name FROM tenant_sms_onboarding").fetchone()
    assert own["legal_business_name"] == "Red Mesa Plumbing LLC"


def test_carrier_payload_includes_hosted_policy_url() -> None:
    profile = {
        "legal_business_name": "Summit Peak Heating LLC",
        "business_address": "100 Market Street",
        "website_url": "https://summitpeak.example",
        "contact_name": "Jordan Hale",
        "contact_email": "jordan.hale@summitpeak.example",
        "contact_phone": "+13035550100",
    }
    url = hosted_policy_url(BASE, "summit-peak-abc123")
    payload = registration_payload(profile, EIN, "local", "+13035550101", url)
    assert payload["kind"] == "a2p_10dlc"
    assert payload["privacy_url"] == url
    assert url in payload["campaign"]["message_flow"]
    toll = registration_payload(profile, EIN, "toll_free", "+18335550101", url)
    assert toll["kind"] == "toll_free_verification"
    assert toll["opt_in_url"] == url


def test_live_search_reads_signalwire(monkeypatch) -> None:
    monkeypatch.setenv("SIGNALWIRE_LIVE_PROVISIONING", "1")
    monkeypatch.setenv("SIGNALWIRE_PROJECT_ID", "proj")
    monkeypatch.setenv("SIGNALWIRE_API_TOKEN", "token")
    monkeypatch.setenv("SIGNALWIRE_SPACE", "acme")

    def fake_urlopen(request, timeout=0):
        payload = {"available_phone_numbers": [{"phone_number": "+13035550999", "friendly_name": "(303) 555-0999", "region": "CO"}]}
        response = MagicMock()
        response.read.return_value = json.dumps(payload).encode()
        response.__enter__.return_value = response
        response.__exit__.return_value = False
        return response

    monkeypatch.setattr("northcrest_adapters.signalwire_http.urllib.request.urlopen", fake_urlopen)
    items = number_provisioner().search("local", "303")
    assert items[0]["phone_number"] == "+13035550999"


def _tenant(slug: str) -> str:
    with psycopg.connect(MIGRATE) as conn:
        row = conn.execute("SELECT id FROM tenants WHERE slug = %s", (slug,)).fetchone()
    if row is None:
        pytest.skip("seed data is not loaded")
    return str(row[0])
