"""Department agents stay inside the session tenant. Personal chat still works."""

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
os.environ["OPENAI_API_KEY"] = ""
os.environ["ELEVENLABS_API_KEY"] = ""

from northcrest_api.main import app  # noqa: E402
from northcrest_db.session import tenant_connection  # noqa: E402

MIGRATE = os.environ["DATABASE_URL_MIGRATE"]
APP = os.environ["DATABASE_URL"]
OWNER = "jordan.hale@summitpeak.example"
TECHNICIAN = "riley.brooks@summitpeak.example"
OTHER = "taylor.ortiz@redmesa.example"


@pytest.fixture()
def client() -> TestClient:
    return TestClient(app)


def _login(client: TestClient, email: str) -> None:
    response = client.post("/v1/session/login", json={"email": email, "password": "summit-peak-demo"})
    assert response.status_code == 200, response.text


def test_owner_enables_sales_and_the_other_tenant_does_not_see_it(client: TestClient) -> None:
    _login(client, OWNER)
    client.put("/v1/assistant/departments", json={"enabled": []})
    listed = client.get("/v1/assistant/agents")
    assert listed.status_code == 200, listed.text
    assert listed.json()["personal"]["name"] == "Personal Assistant Agent"
    assert all(row["enabled"] is False for row in listed.json()["departments"])
    blocked = client.post("/v1/assistant/threads", json={"channel": "text", "agent_key": "sales", "tenant_id": "ignored"})
    assert blocked.status_code == 403
    saved = client.put("/v1/assistant/departments", json={"enabled": ["sales"], "tenant_id": "00000000-0000-0000-0000-000000000099"})
    assert saved.status_code == 200, saved.text
    opened = client.post("/v1/assistant/threads", json={"channel": "text", "agent_key": "sales-quotes"})
    assert opened.status_code == 200, opened.text
    assert opened.json()["agent_key"] == "sales-quotes"
    profile = client.get("/v1/assistant/agents/sales-quotes/profile")
    assert profile.status_code == 200, profile.text
    assert profile.json()["health"]["error_rate"] is None
    assert profile.json()["tasks"]["recent"] == []
    with psycopg.connect(MIGRATE, row_factory=dict_row) as conn:
        red = conn.execute("SELECT id FROM tenants WHERE slug = 'red-mesa'").fetchone()
    with tenant_connection(APP, str(red["id"])) as conn:
        visible = conn.execute("SELECT department_key FROM assistant_department_access").fetchall()
    assert visible == []


def test_technician_cannot_open_the_catalog(client: TestClient) -> None:
    _login(client, TECHNICIAN)
    assert client.get("/v1/assistant/agents").status_code == 403
    other = TestClient(app)
    _login(other, OTHER)
    assert other.get("/v1/assistant/agents").json()["departments"]
    assert all(row["enabled"] is False for row in other.get("/v1/assistant/agents").json()["departments"])


def test_personal_chat_still_quotes_the_fleet(client: TestClient) -> None:
    _login(client, OWNER)
    created = client.post("/v1/assistant/threads", json={"channel": "text"})
    assert created.status_code == 200, created.text
    sent = client.post(
        f"/v1/assistant/threads/{created.json()['id']}/messages",
        json={"text": "What should I look at?", "modality": "text"},
    )
    assert sent.status_code == 200, sent.text
    assert sent.json()["brain"] == "harness"
    assert "isn't configured" in sent.json()["reply"]["body"]
