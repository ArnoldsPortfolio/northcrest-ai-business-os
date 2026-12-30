"""estimate_and_pricing live on Postgres: an estimate is a quote, a discount waits for approval and makes a new version, and expiry is swept."""

import os
from datetime import UTC, datetime, timedelta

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


def _login(email: str = OWNER) -> TestClient:
    client = TestClient(app)
    response = client.post("/v1/session/login", json={"email": email, "password": StaffLogin().password_for(email)})
    if response.status_code != 200:
        pytest.skip("seed data is not loaded")
    return client


def _clean(admin) -> None:
    ids = "(SELECT id FROM engine_runs WHERE workflow_key = 'estimate_and_pricing')"
    for sql in (
        f"DELETE FROM tasks WHERE run_id IN {ids}",
        f"DELETE FROM engine_approvals WHERE run_id IN {ids}",
        f"DELETE FROM engine_steps WHERE run_id IN {ids}",
        "DELETE FROM engine_runs WHERE workflow_key = 'estimate_and_pricing'",
        "DELETE FROM job_records",
        "UPDATE quotes SET supersedes = NULL WHERE title LIKE 'Estimate:%'",
        "DELETE FROM quotes WHERE title LIKE 'Estimate:%'",
        "DELETE FROM price_books",
        "DELETE FROM jobs WHERE title = 'Test capacitor hums'",
        "DELETE FROM consent_records WHERE phone = '+17025550177'",
        "DELETE FROM contacts WHERE full_name = 'Test Sam'",
        "DELETE FROM action_log WHERE tool LIKE 'workflow:estimate_and_pricing%'",
        "DELETE FROM events WHERE name LIKE 'estimate_%'",
    ):
        admin.execute(sql)
    admin.commit()


@pytest.fixture()
def ids():
    with psycopg.connect(MIGRATE) as admin:
        _clean(admin)
        tenant = str(admin.execute("SELECT id FROM tenants WHERE slug = 'summit-peak'").fetchone()[0])
        contact = str(
            admin.execute("INSERT INTO contacts (tenant_id, full_name, phone) VALUES (%s, 'Test Sam', '+17025550177') RETURNING id", (tenant,)).fetchone()[0]
        )
        admin.execute("INSERT INTO consent_records (tenant_id, phone, channel, granted, source) VALUES (%s, '+17025550177', 'sms', true, 'test')", (tenant,))
        job = str(
            admin.execute(
                "INSERT INTO jobs (tenant_id, contact_id, title, status, priority) "
                "VALUES (%s, %s, 'Test capacitor hums', 'scheduled', 'standard') RETURNING id",
                (tenant, contact),
            ).fetchone()[0]
        )
        admin.commit()
        yield {"job": job, "customer": contact}
    with psycopg.connect(MIGRATE) as admin:
        _clean(admin)


def _start(client: TestClient, key: str, **payload) -> dict:
    response = client.post("/v1/engine/estimates/runs", json={"idempotency_key": key, "payload": payload})
    assert response.status_code == 201, response.text
    return response.json()


def _build(client: TestClient, ids: dict, key: str, **extra) -> dict:
    return _start(client, key, kind="build", job_id=ids["job"], customer_id=ids["customer"], tech="t1", **extra)


def _quotes() -> list[tuple]:
    with psycopg.connect(MIGRATE) as admin:
        return admin.execute(
            "SELECT status, version, total_amount, (supersedes IS NOT NULL) FROM quotes WHERE title LIKE 'Estimate:%' ORDER BY version, created_at"
        ).fetchall()


def test_a_small_estimate_is_built_from_the_job_and_sent_with_no_person(ids: dict) -> None:
    run = _build(_login(), ids, "live-1")
    assert run["status"] == "waiting"  # it now waits out the follow-up cadence
    ((status, version, total, _),) = _quotes()
    assert (status, version) == ("sent", 1) and float(total) > 0
    with psycopg.connect(MIGRATE) as admin:
        doc = admin.execute("SELECT doc FROM quotes WHERE title LIKE 'Estimate:%'").fetchone()[0]
    assert [o["tier"] for o in doc["options"]] == ["good", "better", "best"] and "/e/" in doc["link"]


def test_the_same_key_builds_one_estimate(ids: dict) -> None:
    client = _login()
    assert _build(client, ids, "live-2")["run_id"] == _build(client, ids, "live-2")["run_id"]
    assert len(_quotes()) == 1


def test_a_discount_waits_for_an_owner_and_the_old_version_is_kept(ids: dict) -> None:
    client = _login()
    run = _build(client, ids, "live-3", discount_pct=0.1)
    assert _quotes()[0][0] == "awaiting_approval"
    approval = next(a for a in client.get("/v1/engine/approvals").json()["items"] if a["run_id"] == run["run_id"])
    assert approval["step_key"] == "discount_gate"
    assert client.post(f"/v1/engine/approvals/{approval['id']}/decide", json={"approved": True, "seen_hash": approval["payload_hash"]}).status_code == 200
    assert _quotes()[0][0] == "sent"


def test_a_requested_discount_makes_a_new_version_only_after_approval(ids: dict) -> None:
    client = _login()
    _build(client, ids, "live-4")
    with psycopg.connect(MIGRATE) as admin:
        est = str(admin.execute("SELECT id FROM quotes WHERE title LIKE 'Estimate:%'").fetchone()[0])
    run = _start(client, "live-5", kind="discount_request", customer_id=ids["customer"], estimate_id=est, discount_pct=0.1, requested_by="tech t1")
    assert len(_quotes()) == 1  # logged, nothing changed yet
    approval = next(a for a in client.get("/v1/engine/approvals").json()["items"] if a["run_id"] == run["run_id"])
    client.post(f"/v1/engine/approvals/{approval['id']}/decide", json={"approved": True, "seen_hash": approval["payload_hash"]})
    rows = _quotes()
    assert [r[1] for r in rows] == [1, 2] and rows[0][0] == "superseded" and rows[1][3] is True and rows[1][2] < rows[0][2]


def test_a_dispatcher_cannot_approve_a_discount(ids: dict) -> None:
    owner = _login()
    run = _build(owner, ids, "live-6", discount_pct=0.1)
    approval = next(a for a in owner.get("/v1/engine/approvals").json()["items"] if a["run_id"] == run["run_id"])
    dispatcher = _login("casey.nguyen@summitpeak.example")
    assert dispatcher.post(f"/v1/engine/approvals/{approval['id']}/decide", json={"approved": True, "seen_hash": approval["payload_hash"]}).status_code == 403


def test_the_sweep_expires_a_sent_estimate_past_its_date(ids: dict) -> None:
    client = _login()
    _build(client, ids, "live-7")
    with psycopg.connect(MIGRATE) as admin:
        admin.execute(
            "UPDATE quotes SET doc = jsonb_set(doc, '{valid_until}', to_jsonb(%s::text)) WHERE title LIKE 'Estimate:%%'",
            ((datetime.now(UTC) - timedelta(days=1)).isoformat(),),
        )
        admin.commit()
    assert client.post("/v1/engine/sweep").json()["estimates_expired"] == 1
    assert _quotes()[0][0] == "expired"
