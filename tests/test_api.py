"""API tests. The body cannot choose the tenant."""

import os

import psycopg
import pytest
from fastapi.testclient import TestClient
from psycopg.rows import dict_row

os.environ.setdefault("NORTHCREST_ENV", "local")
os.environ.setdefault("SESSION_SECRET", "local-dev-only-change-me")
os.environ.setdefault("DATABASE_URL", "postgresql://northcrest_app:northcrest_app@localhost:5432/northcrest")
os.environ.setdefault("DATABASE_URL_MIGRATE", "postgresql://postgres:postgres@localhost:5432/northcrest")
os.environ.setdefault("DEMO_PASSWORD", "summit-peak-demo")

from northcrest_api.main import app  # noqa: E402


@pytest.fixture()
def client() -> TestClient:
    return TestClient(app)


def _login(client: TestClient, email: str) -> TestClient:
    response = client.post(
        "/v1/session/login",
        json={"email": email, "password": "summit-peak-demo"},
    )
    assert response.status_code == 200, response.text
    return client


def test_login_and_dashboard(client: TestClient) -> None:
    _login(client, "jordan.hale@summitpeak.example")
    desk = client.get("/v1/dashboard")
    assert desk.status_code == 200
    body = desk.json()
    assert body["counts"]["leads"] >= 2
    assert any(row["agent_key"] == "quoting" for row in body["metrics"])


def test_technician_cannot_see_invoice_amounts(client: TestClient) -> None:
    _login(client, "riley.brooks@summitpeak.example")
    payload = client.get("/v1/invoices").json()
    assert payload["items"]
    assert all(row["total_amount"] is None for row in payload["items"])
    assert all(row["money_hidden"] is True for row in payload["items"])


def test_simulated_lead_ignores_body_tenant(client: TestClient) -> None:
    _login(client, "jordan.hale@summitpeak.example")
    created = client.post(
        "/v1/simulator/leads",
        json={
            "name": "Drew Patel",
            "phone": "7025550177",
            "problem": "Thermostat blank",
            "postal_code": "89117",
            "budget_amount": "220.00",
            "tenant_id": "00000000-0000-0000-0000-000000000000",
        },
    )
    assert created.status_code == 200, created.text
    with psycopg.connect(os.environ["DATABASE_URL_MIGRATE"], row_factory=dict_row) as conn:
        row = conn.execute(
            """
            SELECT t.slug
            FROM leads l
            JOIN tenants t ON t.id = l.tenant_id
            WHERE l.problem = 'Thermostat blank'
            """
        ).fetchone()
        message = conn.execute(
            """
            SELECT blocked, block_reason
            FROM messages
            WHERE body LIKE '%Drew Patel%'
            ORDER BY created_at DESC
            LIMIT 1
            """
        ).fetchone()
    assert row["slug"] == "summit-peak"
    assert message["blocked"] is True
    assert message["block_reason"] == "no_consent"


def test_simulated_lead_with_a_grant_can_text(client: TestClient) -> None:
    _login(client, "jordan.hale@summitpeak.example")
    created = client.post(
        "/v1/simulator/leads",
        json={
            "name": "Morgan Ellis",
            "phone": "7025550101",
            "problem": "AC not cooling again",
            "postal_code": "89101",
            "budget_amount": "240.00",
        },
    )
    assert created.status_code == 200, created.text
    assert created.json()["tier"] == "A"
    with psycopg.connect(os.environ["DATABASE_URL_MIGRATE"], row_factory=dict_row) as conn:
        message = conn.execute(
            """
            SELECT blocked, block_reason
            FROM messages
            WHERE body LIKE '%Morgan Ellis%'
            ORDER BY created_at DESC
            LIMIT 1
            """
        ).fetchone()
    assert message["blocked"] is False
    activity = client.get("/v1/dashboard").json()["activity"]
    assert any("f4_qualification_and_scoring" in item["summary"] for item in activity)


def test_studio_requires_session(client: TestClient) -> None:
    assert client.get("/v1/studio").status_code == 401
    _login(client, "jordan.hale@summitpeak.example")
    studio = client.get("/v1/studio")
    assert studio.status_code == 200
    assert any(node["id"] == "f1" for node in studio.json()["nodes"])
