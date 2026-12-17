"""Import HTTP. An imported person is not consented on any channel."""

import json
import os

import psycopg
import pytest
from fastapi.testclient import TestClient
from northcrest_db.consent_records import ConsentRepository
from northcrest_db.session import tenant_connection
from northcrest_governance.engine import PolicyEngine
from northcrest_governance.models import CandidateAction
from northcrest_harness.registry import MockChannel
from psycopg.rows import dict_row

os.environ.setdefault("NORTHCREST_ENV", "local")
os.environ.setdefault("SESSION_SECRET", "local-dev-only-change-me")
os.environ.setdefault("DATABASE_URL", "postgresql://northcrest_app:northcrest_app@localhost:5432/northcrest")
os.environ.setdefault("DATABASE_URL_MIGRATE", "postgresql://postgres:postgres@localhost:5432/northcrest")
os.environ.setdefault("DEMO_PASSWORD", "summit-peak-demo")

from northcrest_api.main import app  # noqa: E402

_MAP = json.dumps({"name": "full_name", "phone": "phone", "email": "email", "consent": "consent"})


@pytest.fixture()
def client() -> TestClient:
    return TestClient(app)


def _login(client: TestClient, email: str) -> TestClient:
    response = client.post("/v1/session/login", json={"email": email, "password": "summit-peak-demo"})
    assert response.status_code == 200, response.text
    return client


def _file(body: str, name: str = "leads.csv"):
    return {"file": (name, body.encode(), "text/csv")}


def test_technician_cannot_import(client: TestClient) -> None:
    _login(client, "riley.brooks@summitpeak.example")
    response = client.post("/v1/imports/preview", files=_file("name,phone\nPat,7025550199\n"), data={"target": "leads", "mapping": _MAP})
    assert response.status_code == 403


def test_preview_does_not_write_a_lead(client: TestClient) -> None:
    _login(client, "jordan.hale@summitpeak.example")
    before = _count("leads")
    response = client.post(
        "/v1/imports/preview",
        files=_file("name,phone,email,consent\nPat Lee,7025550199,pat@example.com,yes\n"),
        data={"target": "leads", "mapping": _MAP, "tenant_id": "other-company"},
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["rows"][0]["claim"] == "yes"
    assert body["rows"][0]["outcome"] == "valid"
    assert _count("leads") == before


def test_import_blocks_sms_email_and_calls(client: TestClient) -> None:
    _login(client, "jordan.hale@summitpeak.example")
    csv = "name,phone,email,consent\nPat Lee,7025550199,pat@example.com,yes\n"
    dry = client.post("/v1/imports/dry-run", files=_file(csv), data={"target": "leads", "mapping": _MAP})
    assert dry.status_code == 200, dry.text
    committed = client.post("/v1/imports/commit", json={"batch_id": dry.json()["batch_id"]})
    assert committed.status_code == 200, committed.text
    assert committed.json()["imported"] == 1
    again = client.post("/v1/imports/dry-run", files=_file(csv), data={"target": "leads", "mapping": _MAP})
    replay = client.post("/v1/imports/commit", json={"batch_id": again.json()["batch_id"]})
    assert replay.json()["replayed"] is True
    tenant = _tenant()
    with tenant_connection(os.environ["DATABASE_URL"], tenant) as conn:
        records = ConsentRepository(conn)
        assert records.granted("sms", "7025550199") is False
        assert records.granted("email", "pat@example.com") is False
        assert records.granted("voice", "7025550199") is False
        grants = conn.execute("SELECT count(*) AS n FROM consent_records WHERE phone IN ('7025550199', 'pat@example.com')").fetchone()
        assert grants["n"] == 0
        engine = PolicyEngine(records)
        for kind, channel, address in (
            ("send_sms", "sms", "7025550199"),
            ("send_email", "email", "pat@example.com"),
            ("outbound_call", "voice", "7025550199"),
        ):
            decision = engine.decide(_candidate(kind, channel, address))
            assert decision.outcome == "deny"
        for name, address in (("sms", "7025550199"), ("email", "pat@example.com"), ("voice", "7025550199")):
            channel = MockChannel(name, records=records)
            assert channel.send({"to": address, "body": "hello"})["reason"] == "no_consent"
            assert channel.sent == []


def test_same_phone_is_one_person_and_a_leading_one_is_not(client: TestClient) -> None:
    _login(client, "casey.nguyen@summitpeak.example")
    csv = "name,phone,external_id\nAnn,7025550188,ann-1\nAnn again,7025550188,ann-2\nOther,17025550188,other-1\n"
    mapping = json.dumps({"name": "full_name", "phone": "phone", "external_id": "external_id"})
    dry = client.post("/v1/imports/dry-run", files=_file(csv), data={"target": "leads", "mapping": mapping})
    committed = client.post("/v1/imports/commit", json={"batch_id": dry.json()["batch_id"]})
    assert committed.json()["imported"] == 3
    with psycopg.connect(os.environ["DATABASE_URL_MIGRATE"], row_factory=dict_row) as conn:
        people = conn.execute(
            "SELECT phone FROM contacts WHERE phone IN ('7025550188', '17025550188') AND deleted_at IS NULL"
        ).fetchall()
    assert {row["phone"] for row in people} == {"7025550188", "17025550188"}


def test_overlapping_visits_are_reported_not_overwritten(client: TestClient) -> None:
    _login(client, "jordan.hale@summitpeak.example")
    csv = (
        "technician,starts,ends,title\n"
        "Riley Brooks,2027-03-01T15:00:00+00:00,2027-03-01T17:00:00+00:00,First\n"
        "Riley Brooks,2027-03-01T16:00:00+00:00,2027-03-01T18:00:00+00:00,Second\n"
    )
    mapping = json.dumps({"technician": "technician_name", "starts": "starts_at", "ends": "ends_at", "title": "title"})
    dry = client.post("/v1/imports/dry-run", files=_file(csv, "visits.csv"), data={"target": "appointments", "mapping": mapping})
    assert dry.status_code == 200, dry.text
    outcomes = {row["row"]: row["outcome"] for row in dry.json()["rows"]}
    assert outcomes[2] == "valid"
    assert outcomes[3] == "conflict"
    committed = client.post("/v1/imports/commit", json={"batch_id": dry.json()["batch_id"]})
    assert committed.json()["imported"] == 1
    with psycopg.connect(os.environ["DATABASE_URL_MIGRATE"], row_factory=dict_row) as conn:
        visits = conn.execute(
            "SELECT title, starts_at FROM appointments WHERE title IN ('First', 'Second') AND deleted_at IS NULL"
        ).fetchall()
    assert [row["title"] for row in visits] == ["First"]


def test_a_file_over_ten_megabytes_is_rejected(client: TestClient) -> None:
    _login(client, "jordan.hale@summitpeak.example")
    blob = "name,phone\n" + ("Pat,7025550199\n" * 50)
    blob = blob + ("x" * 10_000_001)
    response = client.post("/v1/imports/preview", files=_file(blob), data={"target": "leads", "mapping": _MAP})
    assert response.status_code == 400


def _count(table: str) -> int:
    with psycopg.connect(os.environ["DATABASE_URL_MIGRATE"], row_factory=dict_row) as conn:
        return int(conn.execute(f"SELECT count(*) AS n FROM {table}").fetchone()["n"])


def _tenant() -> str:
    with psycopg.connect(os.environ["DATABASE_URL_MIGRATE"], row_factory=dict_row) as conn:
        return str(conn.execute("SELECT id FROM tenants WHERE slug = 'summit-peak'").fetchone()["id"])


def _candidate(kind: str, channel: str, address: str) -> CandidateAction:
    arguments = {"channel": channel, "to": address}
    if channel == "email":
        arguments["email"] = address
    else:
        arguments["phone"] = address
    return CandidateAction(
        agent_key="follow_up",
        action_kind=kind,
        role="owner",
        arguments=arguments,
        schema={},
        session_tenant_id="ignored",
        text="hello",
        facts={"sms_consent": True, "email_consent": True, "owner_approves": True},
    )
