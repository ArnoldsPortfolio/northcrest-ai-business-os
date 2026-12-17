"""Sales board HTTP. Tenant comes from the session."""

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
    response = client.post("/v1/session/login", json={"email": email, "password": "summit-peak-demo"})
    assert response.status_code == 200, response.text
    return client


def test_technician_cannot_open_sales(client: TestClient) -> None:
    _login(client, "riley.brooks@summitpeak.example")
    assert client.get("/v1/sales").status_code == 403


def test_owner_sees_this_company_only(client: TestClient) -> None:
    _login(client, "jordan.hale@summitpeak.example")
    board = client.get("/v1/sales")
    assert board.status_code == 200, board.text
    body = board.json()
    sources = {row["source"]: row["count"] for row in body["kpis"]["by_source"]}
    assert sources.get("web") == 1
    assert sources.get("call") == 1
    assert "web_form" not in sources
    assert body["kpis"]["collected"] == "1589.00"
    assert body["kpis"]["pipeline"] == "6800.00"
    assert all(row["stage"] == "new" for row in body["leads"])
    assert all(lead["name"] != "Alex Morgan" for lead in body["leads"])


def test_lost_without_a_reason_is_rejected(client: TestClient) -> None:
    _login(client, "jordan.hale@summitpeak.example")
    lead_id = client.get("/v1/sales").json()["leads"][0]["id"]
    denied = client.post(f"/v1/sales/leads/{lead_id}/stage", json={"stage": "lost", "lost_reason": "", "tenant_id": "other"})
    assert denied.status_code == 400
    with psycopg.connect(os.environ["DATABASE_URL_MIGRATE"], row_factory=dict_row) as conn:
        row = conn.execute("SELECT stage, status, closed_at FROM leads WHERE id = %s", (lead_id,)).fetchone()
    assert row["stage"] == "new"
    assert row["status"] in {"open", "qualified"}
    assert row["closed_at"] is None


def test_won_keeps_capture_status_and_links_a_quote(client: TestClient) -> None:
    _login(client, "casey.nguyen@summitpeak.example")
    board = client.get("/v1/sales").json()
    lead_id = board["leads"][0]["id"]
    moved = client.post(f"/v1/sales/leads/{lead_id}/stage", json={"stage": "won", "tenant_id": "00000000-0000-0000-0000-000000000000"})
    assert moved.status_code == 200, moved.text
    with psycopg.connect(os.environ["DATABASE_URL_MIGRATE"], row_factory=dict_row) as conn:
        quote = conn.execute(
            "SELECT id FROM quotes WHERE tenant_id = (SELECT tenant_id FROM leads WHERE id = %s) AND deleted_at IS NULL LIMIT 1",
            (lead_id,),
        ).fetchone()
        status = conn.execute("SELECT status, stage, closed_at FROM leads WHERE id = %s", (lead_id,)).fetchone()
    linked = client.post(f"/v1/sales/quotes/{quote['id']}/lead", json={"lead_id": lead_id})
    assert linked.status_code == 200, linked.text
    assert status["stage"] == "won"
    assert status["status"] in {"open", "qualified"}
    assert status["closed_at"] is not None
