"""Personal Assistant Agent HTTP tests. The body cannot choose the tenant."""

import os
from datetime import date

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

from northcrest_api.main import app  # noqa: E402
from northcrest_db.platform_admin import PlatformAdminAccount  # noqa: E402

from staff_login import StaffLogin  # noqa: E402

MIGRATE = os.environ["DATABASE_URL_MIGRATE"]


@pytest.fixture()
def client(monkeypatch: pytest.MonkeyPatch) -> TestClient:
    monkeypatch.setenv("OPENAI_API_KEY", "")
    return TestClient(app)


def _login(client: TestClient, email: str) -> TestClient:
    response = client.post("/v1/session/login", json={"email": email, "password": StaffLogin().password_for(email)})
    assert response.status_code == 200, response.text
    return client


def test_owner_can_chat_and_the_reply_uses_fleet_money(client: TestClient) -> None:
    _login(client, "jordan.hale@summitpeak.example")
    status = client.get("/v1/assistant/status")
    assert status.status_code == 200, status.text
    body = status.json()
    assert body["mode"] == "mock"
    assert body["model"] == "gpt-6-luna"
    assert body["assistant_name"] == "Personal Assistant Agent"
    assert body["brain"] == "harness"
    assert "sk-" not in status.text
    created = client.post("/v1/assistant/threads", json={"channel": "text", "tenant_id": "00000000-0000-0000-0000-000000000000"})
    assert created.status_code == 200, created.text
    thread_id = created.json()["id"]
    sent = client.post(
        f"/v1/assistant/threads/{thread_id}/messages",
        json={"text": "What should I look at?", "modality": "text", "tenant_id": "00000000-0000-0000-0000-000000000099"},
    )
    assert sent.status_code == 200, sent.text
    payload = sent.json()
    assert payload["brain"] == "harness"
    assert "isn't configured" in payload["reply"]["body"]
    assert "".join(payload["chunks"]) == payload["reply"]["body"]
    assert payload["mode"] == "mock"
    assert payload["memories_proposed"] == []
    detail = client.get(f"/v1/assistant/threads/{thread_id}")
    assert detail.status_code == 200, detail.text
    roles = [item["role"] for item in detail.json()["messages"]]
    assert roles == ["owner", "assistant"]
    with psycopg.connect(MIGRATE, row_factory=dict_row) as conn:
        row = conn.execute(
            """
            SELECT t.slug
            FROM assistant_threads th
            JOIN tenants t ON t.id = th.tenant_id
            WHERE th.id = %s
            """,
            (thread_id,),
        ).fetchone()
    assert row["slug"] == "summit-peak"


def test_legacy_graph_flag_still_grounds_the_quote(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ASSISTANT_LEGACY_GRAPH", "1")
    _login(client, "jordan.hale@summitpeak.example")
    thread_id = client.post("/v1/assistant/threads", json={"channel": "text"}).json()["id"]
    sent = client.post(f"/v1/assistant/threads/{thread_id}/messages", json={"text": "What should I look at?", "modality": "text"})
    assert sent.status_code == 200, sent.text
    assert "6800.00" in sent.json()["reply"]["body"]


def test_dispatcher_technician_and_platform_admin_can_open_a_thread(client: TestClient) -> None:
    _login(client, "casey.nguyen@summitpeak.example")
    created = client.post("/v1/assistant/threads", json={"channel": "text"})
    assert created.status_code == 200, created.text
    sent = client.post(
        f"/v1/assistant/threads/{created.json()['id']}/messages",
        json={"text": "What is open?", "modality": "text"},
    )
    assert sent.status_code == 200, sent.text
    technician = TestClient(app)
    _login(technician, "riley.brooks@summitpeak.example")
    assert technician.get("/v1/assistant/status").status_code == 200
    admin = TestClient(app)
    _login(admin, PlatformAdminAccount.EMAIL)
    assert admin.get("/v1/assistant/threads").status_code == 200


def test_another_tenant_cannot_read_the_thread(client: TestClient) -> None:
    _login(client, "jordan.hale@summitpeak.example")
    thread_id = client.post("/v1/assistant/threads", json={"channel": "text"}).json()["id"]
    client.post(f"/v1/assistant/threads/{thread_id}/messages", json={"text": "Summit only", "modality": "text"})
    client.post(f"/v1/assistant/threads/{thread_id}/voice", json={})
    other = TestClient(app)
    _login(other, "taylor.ortiz@redmesa.example")
    assert other.get(f"/v1/assistant/threads/{thread_id}").status_code == 404
    assert other.get("/v1/assistant/threads").json()["items"] == []


def test_a_streamed_reply_uses_the_model_tokens(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    from northcrest_assistant.live_turn import ScriptedTokens

    monkeypatch.setattr("northcrest_api.assistant_wiring.build_token_stream", lambda: ScriptedTokens(("Plan", " the day")))
    _login(client, "jordan.hale@summitpeak.example")
    thread_id = client.post("/v1/assistant/threads", json={"channel": "text"}).json()["id"]
    with client.stream("POST", f"/v1/assistant/threads/{thread_id}/stream", json={"text": "Hello", "modality": "text"}) as response:
        assert response.status_code == 200, response.read()
        body = "".join(response.iter_text())
    assert "Plan" in body
    assert " the day" in body
    detail = client.get(f"/v1/assistant/threads/{thread_id}")
    assert [item["body"] for item in detail.json()["messages"] if item["role"] == "assistant"] == ["Plan the day"]


def test_a_streamed_chat_reports_lookups_and_an_edit_replaces_the_line(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    import json

    from northcrest_assistant.tool_loop import ScriptedToolTokens

    call = {"id": "c1", "name": "fleet_counts", "arguments": "{}"}
    rounds = [(call,), ("Counted.",), ("Fresh answer.",)]
    monkeypatch.setattr("northcrest_api.assistant_wiring.build_token_stream", lambda: ScriptedToolTokens(rounds))
    _login(client, "jordan.hale@summitpeak.example")
    thread_id = client.post("/v1/assistant/threads", json={"channel": "text"}).json()["id"]
    url = f"/v1/assistant/threads/{thread_id}/stream"

    def events(payload: dict) -> list[dict]:
        with client.stream("POST", url, json=payload) as response:
            assert response.status_code == 200, response.read()
            body = "".join(response.iter_text())
        return [json.loads(block[5:]) for block in body.split("\n\n") if block.startswith("data:")]

    first = events({"text": "How busy are we?", "modality": "text"})
    assert [event["activity"]["state"] for event in first if "activity" in event] == ["done", "active", "done"]
    done = first[-1]
    assert done["done"] and done["owner_message_id"]
    second = events({"text": "How busy is today?", "modality": "text", "edit_message_id": done["owner_message_id"]})
    assert second[-1]["done"]
    detail = client.get(f"/v1/assistant/threads/{thread_id}").json()
    assert [item["body"] for item in detail["messages"] if item["role"] == "owner"] == ["How busy is today?"]
    missing = events({"text": "x", "modality": "text", "edit_message_id": "00000000-0000-0000-0000-000000000000"})
    assert "error" in missing[-1]


def test_chat_adds_a_lead_to_the_crm_once_the_owner_says_that_is_all(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    import json

    from northcrest_assistant.tool_loop import ScriptedToolTokens

    call = {"id": "c1", "name": "create_lead", "arguments": json.dumps({"name": "Pat Chatlead", "phone": "555-010-7788", "need": "Chat lead check"})}
    rounds = [("Got it. ", call), ("Added Pat to the CRM.",)]
    monkeypatch.setattr("northcrest_api.assistant_wiring.build_token_stream", lambda: ScriptedToolTokens(rounds))
    _login(client, "jordan.hale@summitpeak.example")
    thread_id = client.post("/v1/assistant/threads", json={"channel": "text"}).json()["id"]
    with client.stream("POST", f"/v1/assistant/threads/{thread_id}/stream", json={"text": "That's all I have", "modality": "text"}) as response:
        body = "".join(response.iter_text())
    assert '"state": "done"' in body and "Adding the lead to the CRM" in body
    with psycopg.connect(MIGRATE, row_factory=dict_row) as conn:
        row = conn.execute(
            "SELECT l.stage, l.source, c.full_name, c.phone FROM leads l JOIN contacts c ON c.id = l.contact_id "
            "WHERE l.problem = 'Chat lead check' AND l.deleted_at IS NULL"
        ).fetchall()
    assert [(r["full_name"], r["phone"], r["stage"], r["source"]) for r in row] == [("Pat Chatlead", "555-010-7788", "new", "assistant")]


def test_chat_lead_keeps_phone_and_email_from_the_owner_prompt(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    import json

    from northcrest_assistant.tool_loop import ScriptedToolTokens

    name = "Riley Chatlead"
    prompt = f"Add a new lead named {name}, phone 702-555-0144, email riley.chatlead@example.test"
    call = {"id": "c1", "name": "create_lead", "arguments": json.dumps({"name": name})}
    monkeypatch.setattr(
        "northcrest_api.assistant_wiring.build_token_stream",
        lambda: ScriptedToolTokens([(call,), (f"Added {name} to the CRM.",)]),
    )
    with psycopg.connect(MIGRATE, autocommit=True) as conn:
        conn.execute("DELETE FROM leads WHERE contact_id IN (SELECT id FROM contacts WHERE full_name = %s)", (name,))
        conn.execute("DELETE FROM contacts WHERE full_name = %s", (name,))
    _login(client, "jordan.hale@summitpeak.example")
    thread_id = client.post("/v1/assistant/threads", json={"channel": "text"}).json()["id"]
    try:
        with client.stream("POST", f"/v1/assistant/threads/{thread_id}/stream", json={"text": prompt, "modality": "text"}) as response:
            body = "".join(response.iter_text())
        assert '"state": "done"' in body and "Adding the lead to the CRM" in body
        with psycopg.connect(MIGRATE, row_factory=dict_row) as conn:
            row = conn.execute(
                "SELECT c.full_name, c.email, c.phone FROM leads l JOIN contacts c ON c.id = l.contact_id "
                "WHERE c.full_name = %s AND l.deleted_at IS NULL AND c.deleted_at IS NULL",
                (name,),
            ).fetchone()
        assert row == {"full_name": name, "email": "riley.chatlead@example.test", "phone": "702-555-0144"}
    finally:
        with psycopg.connect(MIGRATE, autocommit=True) as conn:
            conn.execute("DELETE FROM leads WHERE contact_id IN (SELECT id FROM contacts WHERE full_name = %s)", (name,))
            conn.execute("DELETE FROM contacts WHERE full_name = %s", (name,))


def test_a_meeting_made_in_chat_shows_on_the_calendar_page(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    import json

    from northcrest_assistant.tool_loop import ScriptedToolTokens

    args = {"title": "Chat calendar check", "starts_at": "2026-12-18T13:00:00", "duration_minutes": 30}
    call = {"id": "c1", "name": "schedule_meeting", "arguments": json.dumps(args)}
    monkeypatch.setattr("northcrest_api.assistant_wiring.build_token_stream", lambda: ScriptedToolTokens([(call,), ("Scheduled.",)]))
    _login(client, "jordan.hale@summitpeak.example")
    thread_id = client.post("/v1/assistant/threads", json={"channel": "text"}).json()["id"]
    with client.stream("POST", f"/v1/assistant/threads/{thread_id}/stream", json={"text": "Schedule a meeting tomorrow at 1", "modality": "text"}) as response:
        body = "".join(response.iter_text())
    assert "Adding it to the calendar" in body and '"state": "done"' in body
    board = client.get("/v1/dispatch/calendar", params={"anchor": "2026-12-18", "view": "week"})
    assert board.status_code == 200, board.text
    assert "Chat calendar check" in [meeting["title"] for meeting in board.json()["meetings"]]


def test_chat_saves_into_companies_tasks_goals_quotes_and_invoices(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    import json

    from northcrest_assistant.tool_loop import ScriptedToolTokens

    def call(tool: str, **args) -> dict:
        return {"id": f"c-{tool}", "name": tool, "arguments": json.dumps(args)}

    calls = (
        call("add_company", name="Chat Desk Co", industry="Dental", city="Reno", contact_name="Riley Chat", email="riley@chatdesk.example", deal_value=9000),
        call("add_contact", name="Sam Chatcontact", company="Chat Desk Co"),
        call("create_task", title="Chat desk follow-up", due_at="2026-12-18T09:00:00"),
        call("add_goal", title="Chat desk goal", progress=10),
        call("create_quote", title="Chat desk quote", customer="Riley Chat", lines=[{"description": "Service", "qty": 2, "unit_price": 150}]),
        call("create_invoice", customer="Riley Chat", total=300),
    )
    monkeypatch.setattr("northcrest_api.assistant_wiring.build_token_stream", lambda: ScriptedToolTokens([calls, ("All saved.",)]))
    _login(client, "jordan.hale@summitpeak.example")
    thread_id = client.post("/v1/assistant/threads", json={"channel": "text"}).json()["id"]
    with client.stream(
        "POST", f"/v1/assistant/threads/{thread_id}/stream", json={"text": "Set up Chat Desk Co and draft an invoice", "modality": "text"}
    ) as response:
        body = "".join(response.iter_text())
    try:
        invoices = client.get("/v1/invoices").json()["items"]
        assert not any(row["status"] == "draft" and str(row["total_amount"]).startswith("300") for row in invoices)
        monkeypatch.setattr(
            "northcrest_api.assistant_wiring.build_token_stream",
            lambda: ScriptedToolTokens([(_invoice_call(),), ("Draft invoice saved.",)]),
        )
        with client.stream("POST", f"/v1/assistant/threads/{thread_id}/stream", json={"text": "Yes", "modality": "text"}) as response:
            yes_body = "".join(response.iter_text())
        _check_chat_saves(client, body + yes_body)
    finally:
        _forget_chat_saves()


def _invoice_call() -> dict:
    import json

    return {"id": "c-create_invoice", "name": "create_invoice", "arguments": json.dumps({"customer": "Riley Chat", "total": 300})}


def _forget_chat_saves() -> None:
    """Other tests count quotes and invoices, so what this one saved is removed again."""
    with psycopg.connect(MIGRATE, autocommit=True) as conn:
        conn.execute("DELETE FROM action_log")
        conn.execute("DELETE FROM quote_lines WHERE quote_id IN (SELECT id FROM quotes WHERE title = 'Chat desk quote')")
        conn.execute("DELETE FROM quotes WHERE title = 'Chat desk quote'")
        conn.execute("DELETE FROM invoices WHERE contact_id IN (SELECT id FROM contacts WHERE full_name = 'Riley Chat')")
        conn.execute("DELETE FROM companies WHERE name = 'Chat Desk Co'")
        conn.execute("DELETE FROM tasks WHERE title = 'Chat desk follow-up'")
        conn.execute("DELETE FROM quarterly_goals WHERE title = 'Chat desk goal'")
        conn.execute("DELETE FROM contacts WHERE full_name IN ('Riley Chat', 'Sam Chatcontact')")


def _check_chat_saves(client: TestClient, body: str) -> None:
    assert body.count('"state": "done"') >= 6, body
    ledger = client.get("/v1/assistant/approvals").json()
    assert ledger["pending"] == [] or all(item["status"] == "proposed" for item in ledger["pending"])
    done = [row for row in ledger["recent"] if row["state"] == "completed"]
    assert {row["tool"] for row in done} >= {"add_company", "create_task", "add_goal", "create_quote", "create_invoice"}
    assert all(row["approval"] == "owner_request" for row in done)
    companies = client.get("/v1/sales/companies").json()["companies"]
    mine = [row for row in companies if row["name"] == "Chat Desk Co"]
    assert len(mine) == 1 and mine[0]["contact_name"] == "Riley Chat" and mine[0]["city"] == "Reno"
    board = client.get("/v1/dispatch/calendar", params={"anchor": "2026-12-18", "view": "week"}).json()
    task = next(item for item in board["tasks"] if item["title"] == "Chat desk follow-up")
    today = client.get("/v1/dispatch/calendar", params={"anchor": date.today().isoformat(), "view": "week"}).json()  # goals belong to the current quarter
    assert "Chat desk goal" in [goal["title"] for goal in today["goals"]]
    assert client.post(f"/v1/dispatch/tasks/{task['id']}/done").status_code == 200
    board = client.get("/v1/dispatch/calendar", params={"anchor": "2026-12-18", "view": "week"}).json()
    assert "Chat desk follow-up" not in [item["title"] for item in board["tasks"]]
    assert "Chat desk quote" in [row["title"] for row in client.get("/v1/quotes").json()["items"]]
    invoices = client.get("/v1/invoices").json()["items"]
    assert any(row["status"] == "draft" and str(row["total_amount"]).startswith("300") for row in invoices)


def test_voice_without_a_key_stays_typed(client: TestClient) -> None:
    _login(client, "jordan.hale@summitpeak.example")
    thread_id = client.post("/v1/assistant/threads", json={"channel": "text"}).json()["id"]
    voice = client.post(f"/v1/assistant/threads/{thread_id}/voice", json={})
    assert voice.status_code == 200, voice.text
    assert voice.json()["available"] is False
    assert "type instead" in voice.json()["message"]
    assert voice.json()["transcript"] == []


def test_each_company_has_a_personal_assistant(client: TestClient) -> None:
    _ = client
    with psycopg.connect(MIGRATE, row_factory=dict_row) as conn:
        rows = conn.execute(
            """
            SELECT t.slug
            FROM tenants t
            JOIN agent_metrics m ON m.tenant_id = t.id
            WHERE m.agent_key = 'personal-assistant' AND m.deleted_at IS NULL AND t.deleted_at IS NULL
            ORDER BY t.slug
            """
        ).fetchall()
    slugs = [row["slug"] for row in rows]
    assert "north-crest" in slugs
    assert "red-mesa" in slugs
    assert "summit-peak" in slugs


def test_suggestions_survive_a_reload(client: TestClient) -> None:
    _login(client, "jordan.hale@summitpeak.example")
    thread_id = client.post("/v1/assistant/threads", json={"channel": "text"}).json()["id"]
    client.post(f"/v1/assistant/threads/{thread_id}/messages", json={"text": "Next", "modality": "text"})
    client.post(f"/v1/assistant/threads/{thread_id}/messages", json={"text": "Again", "modality": "text"})
    listed = client.get("/v1/assistant/suggestions")
    assert listed.status_code == 200
    keys = [item["dedupe_key"] for item in listed.json()["items"]]
    assert len(keys) == len(set(keys))
    assert any(key.startswith("quote_needs_review:") for key in keys)
