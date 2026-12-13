"""Agent chats persist per tenant. Another company cannot read, rename, or delete them."""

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
OTHER = "taylor.ortiz@redmesa.example"


@pytest.fixture()
def client() -> TestClient:
    return TestClient(app)


def _login(client: TestClient, email: str) -> None:
    response = client.post("/v1/session/login", json={"email": email, "password": "summit-peak-demo"})
    assert response.status_code == 200, response.text


def test_a_chat_persists_for_one_agent_and_can_be_reopened(client: TestClient) -> None:
    _login(client, OWNER)
    client.put("/v1/assistant/departments", json={"enabled": ["sales"]})
    personal = client.post("/v1/assistant/threads", json={"channel": "text", "tenant_id": "ignored"})
    assert personal.status_code == 200, personal.text
    quotes = client.post("/v1/assistant/threads", json={"channel": "text", "agent_key": "sales-quotes"})
    assert quotes.status_code == 200, quotes.text
    thread_id = quotes.json()["id"]
    sent = client.post(f"/v1/assistant/threads/{thread_id}/messages", json={"text": "What quotes are waiting?", "modality": "text"})
    assert sent.status_code == 200, sent.text
    assert "This is Quotes." in sent.json()["reply"]["body"]
    reloaded = TestClient(app)
    _login(reloaded, OWNER)
    detail = reloaded.get(f"/v1/assistant/threads/{thread_id}")
    assert detail.status_code == 200, detail.text
    assert [item["role"] for item in detail.json()["messages"]] == ["owner", "assistant"]
    listed = reloaded.get("/v1/assistant/threads", params={"agent_key": "sales-quotes"})
    assert thread_id in [item["id"] for item in listed.json()["items"]]
    assert personal.json()["id"] not in [item["id"] for item in listed.json()["items"]]
    renamed = reloaded.patch(
        f"/v1/assistant/threads/{thread_id}",
        json={"title": "Open quotes", "tenant_id": "00000000-0000-0000-0000-000000000099"},
    )
    assert renamed.status_code == 200, renamed.text
    assert renamed.json()["title"] == "Open quotes"
    removed = reloaded.delete(f"/v1/assistant/threads/{thread_id}")
    assert removed.status_code == 200, removed.text
    assert reloaded.get(f"/v1/assistant/threads/{thread_id}").status_code == 404
    with psycopg.connect(MIGRATE, row_factory=dict_row) as conn:
        row = conn.execute(
            """
            SELECT t.slug, th.title, th.deleted_at IS NOT NULL AS gone
            FROM assistant_threads th
            JOIN tenants t ON t.id = th.tenant_id
            WHERE th.id = %s
            """,
            (thread_id,),
        ).fetchone()
        index = conn.execute("SELECT indexname FROM pg_indexes WHERE indexname = 'assistant_threads_history'").fetchone()
        messages = conn.execute(
            "SELECT count(*) AS n FROM assistant_messages WHERE thread_id = %s AND deleted_at IS NULL",
            (thread_id,),
        ).fetchone()
    assert row["slug"] == "summit-peak"
    assert row["title"] == "Open quotes"
    assert row["gone"] is True
    assert index is not None
    assert messages["n"] == 0


def test_another_tenant_cannot_read_or_change_the_chat(client: TestClient) -> None:
    _login(client, OWNER)
    created = client.post("/v1/assistant/threads", json={"channel": "text"})
    thread_id = created.json()["id"]
    client.post(f"/v1/assistant/threads/{thread_id}/messages", json={"text": "Summit only", "modality": "text"})
    other = TestClient(app)
    _login(other, OTHER)
    assert other.get(f"/v1/assistant/threads/{thread_id}").status_code == 404
    assert other.patch(f"/v1/assistant/threads/{thread_id}", json={"title": "Theirs"}).status_code == 404
    assert other.delete(f"/v1/assistant/threads/{thread_id}").status_code == 404
    assert other.get("/v1/assistant/threads").json()["items"] == []
    with psycopg.connect(MIGRATE, row_factory=dict_row) as conn:
        red = conn.execute("SELECT id FROM tenants WHERE slug = 'red-mesa'").fetchone()
    with tenant_connection(APP, str(red["id"])) as conn:
        visible = conn.execute("SELECT id FROM assistant_threads WHERE id = %s", (thread_id,)).fetchall()
    assert visible == []
