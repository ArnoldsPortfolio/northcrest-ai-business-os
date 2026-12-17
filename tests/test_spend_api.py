"""Spend HTTP. Another company cannot see the row."""

import os

import pytest
from fastapi.testclient import TestClient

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
    response = client.post("/v1/session/login", json={"email": email, "password": "summit-peak-demo"})
    assert response.status_code == 200, response.text
    return client


def test_negative_spend_is_rejected(client: TestClient) -> None:
    _login(client, "jordan.hale@summitpeak.example")
    denied = client.post("/v1/spend", json={"channel": "web", "spent_on": "2026-12-01", "amount": "-1", "tenant_id": "other"})
    assert denied.status_code == 400


def test_same_external_id_is_one_row_and_other_company_cannot_see_it(client: TestClient) -> None:
    _login(client, "jordan.hale@summitpeak.example")
    first = client.post(
        "/v1/spend",
        json={"channel": "web", "campaign": "summer-ac", "spent_on": "2026-12-01", "amount": "100.00", "external_id": "summer-web"},
    )
    second = client.post(
        "/v1/spend",
        json={"channel": "web", "campaign": "summer-ac", "spent_on": "2026-12-02", "amount": "50.00", "external_id": "summer-web"},
    )
    assert first.status_code == 200, first.text
    assert second.json()["id"] == first.json()["id"]
    listing = client.get("/v1/spend").json()
    match = [row for row in listing["ratios"] if row["channel"] == "web" and row["campaign"] == "summer-ac"]
    assert match[0]["spend"] == "100.00"
    assert match[0]["cac"] is None
    client.post("/v1/session/logout")
    _login(client, "taylor.ortiz@redmesa.example")
    hidden = client.get("/v1/spend").json()
    assert all(row["channel"] != "web" or row["campaign"] != "summer-ac" or row["spend"] != "100.00" for row in hidden["ratios"])


def test_sales_board_shows_what_is_still_owed(client: TestClient) -> None:
    _login(client, "jordan.hale@summitpeak.example")
    board = client.get("/v1/sales").json()
    assert board["kpis"]["outstanding"] == "4804.00"
    assert board["kpis"]["speed_to_lead_hours"] is None
