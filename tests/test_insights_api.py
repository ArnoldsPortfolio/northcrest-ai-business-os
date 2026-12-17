import os

import psycopg
import pytest
from fastapi.testclient import TestClient

os.environ.setdefault("NORTHCREST_ENV", "local")
os.environ.setdefault("SESSION_SECRET", "local-dev-only-change-me")
os.environ.setdefault("DATABASE_URL", "postgresql://northcrest_app:northcrest_app@localhost:5432/northcrest")
os.environ.setdefault("DATABASE_URL_MIGRATE", "postgresql://postgres:postgres@localhost:5432/northcrest")
os.environ.setdefault("DEMO_PASSWORD", "summit-peak-demo")

from northcrest_api.main import app  # noqa: E402

from staff_login import StaffLogin  # noqa: E402

MIGRATE = os.environ["DATABASE_URL_MIGRATE"]
OWNER = "jordan.hale@summitpeak.example"


@pytest.fixture()
def client() -> TestClient:
    return TestClient(app)


def _login(client: TestClient, email: str) -> None:
    response = client.post("/v1/session/login", json={"email": email, "password": StaffLogin().password_for(email)})
    assert response.status_code == 200, response.text


def _forget_vendors() -> None:
    with psycopg.connect(MIGRATE, autocommit=True) as conn:
        conn.execute("DELETE FROM vendors WHERE name LIKE 'Test Vendor%'")


@pytest.fixture(autouse=True)
def _clean_briefings():
    yield
    with psycopg.connect(MIGRATE, autocommit=True) as conn:
        conn.execute("DELETE FROM briefings")
        conn.execute("DELETE FROM briefing_email_optin")


def test_the_owner_sees_the_overview_and_details(client: TestClient) -> None:
    _login(client, OWNER)
    overview = client.get("/v1/insights/overview")
    assert overview.status_code == 200, overview.text
    body = overview.json()
    assert body["briefing"]["kind"] in {"morning", "evening"} and body["briefing"]["text"]
    again = client.get("/v1/insights/overview").json()
    assert again["briefing"] == body["briefing"]  # written once, then read back
    assert isinstance(body["recommendations"], list)
    details = client.get("/v1/insights/details").json()
    assert set(details) >= {"inbox", "finance", "sales", "reputation", "vendors", "recommendations"}
    assert set(details["finance"]["aging"]) == {"current", "1-30", "31-60", "60+"}


def test_a_vendor_is_added_validated_watched_and_ended(client: TestClient) -> None:
    _login(client, OWNER)
    try:
        assert client.post("/v1/insights/vendors", json={"name": ""}).status_code == 400
        assert client.post("/v1/insights/vendors", json={"name": "Test Vendor", "contract_end": "soon"}).status_code == 400
        soon = client.post("/v1/insights/vendors", json={"name": "Test Vendor A", "monthly_cost": 120, "contract_end": "2099-01-01"})
        assert soon.status_code == 200, soon.text
        listing = client.get("/v1/insights/vendors").json()
        assert any(item["name"] == "Test Vendor A" for item in listing["items"])
        assert client.post(f"/v1/insights/vendors/{soon.json()['id']}/end").status_code == 200
        assert client.post("/v1/insights/vendors/not-an-id/end").status_code == 404
    finally:
        _forget_vendors()


def test_signed_out_and_technician_are_refused(client: TestClient) -> None:
    assert client.get("/v1/insights/overview").status_code in {401, 403}
    _login(client, "riley.brooks@summitpeak.example")
    assert client.get("/v1/insights/overview").status_code == 403
    assert client.post("/v1/insights/vendors", json={"name": "Test Vendor B"}).status_code == 403


def test_the_owner_turns_the_briefing_email_on_and_off(client: TestClient) -> None:
    _login(client, OWNER)
    assert client.get("/v1/insights/briefing-email").json() == {"enabled": False}
    assert client.put("/v1/insights/briefing-email", json={"enabled": True}).json() == {"enabled": True}
    assert client.put("/v1/insights/briefing-email", json={"enabled": True}).status_code == 200  # twice is fine
    assert client.get("/v1/insights/briefing-email").json() == {"enabled": True}
    assert client.put("/v1/insights/briefing-email", json={"enabled": False}).status_code == 200
    assert client.get("/v1/insights/briefing-email").json() == {"enabled": False}
