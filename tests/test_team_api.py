"""Team invitations and role boundaries. Mail stays on the outbox."""

import os
from uuid import uuid4

import psycopg
import pytest
from fastapi.testclient import TestClient
from psycopg.errors import CheckViolation
from psycopg.rows import dict_row

os.environ.setdefault("NORTHCREST_ENV", "local")
os.environ.setdefault("SESSION_SECRET", "local-dev-only-change-me")
os.environ.setdefault("DATABASE_URL", "postgresql://northcrest_app:northcrest_app@localhost:5432/northcrest")
os.environ.setdefault("DATABASE_URL_MIGRATE", "postgresql://postgres:postgres@localhost:5432/northcrest")
os.environ.setdefault("DEMO_PASSWORD", "summit-peak-demo")

from northcrest_api.main import app  # noqa: E402

MIGRATE = os.environ["DATABASE_URL_MIGRATE"]
PASSWORD = "harbor-light-4421"
OWNER = "jordan.hale@summitpeak.example"
TECHNICIAN = "riley.brooks@summitpeak.example"
DISPATCHER = "casey.nguyen@summitpeak.example"
OTHER_OWNER = "taylor.ortiz@redmesa.example"
RED_TENANT = "00000000-0000-0000-0000-000000000099"


@pytest.fixture()
def client() -> TestClient:
    return TestClient(app)


def test_invite_is_queued_once_and_joins_the_same_company(client: TestClient) -> None:
    _login(client, OWNER)
    email = _email("admin")
    created = _invite(client, email, "admin")
    letter = _letter(created["id"])
    assert letter["kind"] == "staff.invite"
    assert letter["email"] == email
    assert "token" in letter["accept_path"]
    assert created.get("token") is None
    assert "/join?token=" in created["accept_url"]
    assert created["emailed"] is False
    joined = _accept(letter["accept_path"].split("token=", 1)[1], "Avery Admin")
    me = joined.get("/v1/me")
    assert me.status_code == 200
    assert me.json()["role"] == "admin"
    owner = client.get("/v1/me").json()
    assert me.json()["tenant_id"] == owner["tenant_id"]
    assert me.json()["tenant_id"] != RED_TENANT
    again = joined.post(
        "/v1/session/login",
        json={"email": email, "password": PASSWORD},
    )
    assert again.status_code == 200
    leads = joined.get("/v1/leads")
    assert leads.status_code == 200
    assert any(row["problem"] == "Water heater leaking" for row in leads.json()["items"])


def test_expired_and_reused_and_revoked_invites_are_rejected(client: TestClient) -> None:
    _login(client, OWNER)
    reused = _email("reuse")
    first = _invite(client, reused, "technician")
    token = _token(first["id"])
    _accept(token, "First Use")
    second = TestClient(app).post("/v1/team/accept", json={"token": token, "password": PASSWORD, "full_name": "Again"})
    assert second.status_code == 400
    assert "already used" in second.json()["detail"]

    expired_email = _email("expired")
    expired = _invite(client, expired_email, "technician")
    _expire(expired["id"])
    stale = TestClient(app).post(
        "/v1/team/accept",
        json={"token": _token(expired["id"]), "password": PASSWORD, "full_name": "Late"},
    )
    assert stale.status_code == 400
    assert "expired" in stale.json()["detail"]

    revoked_email = _email("revoked")
    revoked = _invite(client, revoked_email, "admin")
    assert client.post(f"/v1/team/invites/{revoked['id']}/revoke").status_code == 200
    blocked = TestClient(app).post(
        "/v1/team/accept",
        json={"token": _token(revoked["id"]), "password": PASSWORD, "full_name": "Nope"},
    )
    assert blocked.status_code == 400
    assert "revoked" in blocked.json()["detail"]


def test_technician_is_blocked_from_owner_and_admin_actions(client: TestClient) -> None:
    _login(client, TECHNICIAN)
    assert client.get("/v1/invoices").status_code == 403
    assert client.get("/v1/quotes").status_code == 403
    assert client.get("/v1/leads").status_code == 403
    assert client.post("/v1/team/invites", json={"email": _email("x"), "role": "admin"}).status_code == 403
    assert client.post("/v1/workflows", json={"name": "Nope", "nodes": [], "edges": []}).status_code == 403
    assert client.post("/v1/simulator/leads", json=_lead()).status_code == 403
    meeting = client.post("/v1/dispatch/meetings", json=_meeting("Tech huddle"))
    assert meeting.status_code == 403
    own = _job("AC not cooling")
    other = _job("Water heater")
    try:
        updated = client.post(f"/v1/jobs/{own['id']}/status", json={"status": "arrived", "tenant_id": RED_TENANT})
        assert updated.status_code == 200, updated.text
        assert updated.json()["status"] == "arrived"
        refused = client.post(f"/v1/jobs/{other['id']}/status", json={"status": "completed"})
        assert refused.status_code == 403
        assert _job("Water heater")["status"] == other["status"]
    finally:
        _restore_job(own["id"], own["status"])


def test_admin_cannot_invite_or_open_money_and_can_work_leads(client: TestClient) -> None:
    _login(client, OWNER)
    email = _email("office")
    token = _token(_invite(client, email, "admin")["id"])
    admin = _accept(token, "Office Admin")
    assert admin.get("/v1/invoices").status_code == 403
    assert admin.get("/v1/quotes").status_code == 403
    assert admin.post("/v1/team/invites", json={"email": _email("nope"), "role": "technician"}).status_code == 403
    assert admin.patch("/v1/team/members/00000000-0000-0000-0000-000000000001", json={"role": "owner"}).status_code == 403
    assert admin.post("/v1/workflows", json={"name": "Admin draft", "nodes": [], "edges": []}).status_code == 403
    assert admin.get("/v1/workflows/nodes").status_code == 200
    assert admin.get("/v1/leads").status_code == 200
    created = admin.post("/v1/dispatch/meetings", json=_meeting(f"Admin huddle {uuid4().hex[:8]}"))
    assert created.status_code == 200, created.text
    other = TestClient(app)
    _login(other, OTHER_OWNER)
    assert "Water heater leaking" not in {row["problem"] for row in other.get("/v1/leads").json()["items"]}
    summit_job = _job("AC not cooling")
    missed = other.post(f"/v1/jobs/{summit_job['id']}/status", json={"status": "completed"})
    assert missed.status_code == 404
    assert _job("AC not cooling")["status"] == summit_job["status"]
    directory = other.get("/v1/team").json()
    assert email not in {row["email"] for row in directory["members"]}
    hidden = _invite(client, _email("hidden"), "technician")
    assert admin.post(f"/v1/team/invites/{hidden['id']}/revoke").status_code == 403
    assert other.post(f"/v1/team/invites/{hidden['id']}/revoke").status_code == 404


def test_last_owner_cannot_be_removed_and_role_changes_apply_immediately(client: TestClient) -> None:
    _login(client, OWNER)
    jordan_id = _member_id(client, OWNER)
    assert client.patch(f"/v1/team/members/{jordan_id}", json={"role": "admin"}).status_code == 409
    assert client.delete(f"/v1/team/members/{jordan_id}").status_code == 409
    assert client.get("/v1/me").json()["role"] == "owner"
    email = _email("second-owner")
    token = _token(_invite(client, email, "owner")["id"])
    second = _accept(token, "Second Owner")
    second_id = _member_id(client, email)
    demoted = client.patch(f"/v1/team/members/{second_id}", json={"role": "technician", "tenant_id": RED_TENANT})
    assert demoted.status_code == 200, demoted.text
    assert second.get("/v1/me").json()["role"] == "technician"
    assert second.get("/v1/leads").status_code == 403
    assert client.patch(f"/v1/team/members/{jordan_id}", json={"role": "technician"}).status_code == 409
    removed = client.delete(f"/v1/team/members/{second_id}")
    assert removed.status_code == 200, removed.text
    assert second.get("/v1/me").status_code == 401


def test_database_refuses_to_remove_the_last_owner() -> None:
    with psycopg.connect(MIGRATE, row_factory=dict_row) as conn:
        with pytest.raises(CheckViolation):
            conn.execute("UPDATE users SET role = 'technician' WHERE email = %s", (OWNER,))
        conn.rollback()


def test_invitation_ignores_a_company_id_in_the_body(client: TestClient) -> None:
    _login(client, OWNER)
    email = _email("placed")
    created = _invite(client, email, "technician")
    with psycopg.connect(MIGRATE, row_factory=dict_row) as conn:
        row = conn.execute(
            """
            SELECT t.slug
            FROM staff_invites i
            JOIN tenants t ON t.id = i.tenant_id
            WHERE i.id = %s
            """,
            (created["id"],),
        ).fetchone()
    assert row["slug"] == "summit-peak"
    dispatcher = TestClient(app)
    _login(dispatcher, DISPATCHER)
    assert dispatcher.get("/v1/invoices").status_code == 200


def _member_id(client: TestClient, email: str) -> str:
    members = client.get("/v1/team").json()["members"]
    return next(row["id"] for row in members if row["email"] == email)


def _login(client: TestClient, email: str, password: str = "summit-peak-demo") -> None:
    response = client.post("/v1/session/login", json={"email": email, "password": password})
    assert response.status_code == 200, response.text


def _email(label: str) -> str:
    return f"{label}-{uuid4().hex[:8]}@summitpeak.example"


def _invite(client: TestClient, email: str, role: str) -> dict:
    created = client.post(
        "/v1/team/invites",
        json={"email": email, "role": role, "full_name": email.split("@", 1)[0], "tenant_id": RED_TENANT},
    )
    assert created.status_code == 201, created.text
    return created.json()


def _letter(invite_id: str) -> dict:
    with psycopg.connect(MIGRATE, row_factory=dict_row) as conn:
        row = conn.execute(
            "SELECT topic, payload FROM outbox WHERE idempotency_key = %s",
            (f"staff.invite:{invite_id}",),
        ).fetchone()
    assert row["topic"] == "staff.invite"
    return row["payload"]


def _token(invite_id: str) -> str:
    return _letter(invite_id)["accept_path"].split("token=", 1)[1]


def _accept(token: str, full_name: str) -> TestClient:
    guest = TestClient(app)
    response = guest.post(
        "/v1/team/accept",
        json={"token": token, "password": PASSWORD, "full_name": full_name, "tenant_id": RED_TENANT},
    )
    assert response.status_code == 200, response.text
    return guest


def _expire(invite_id: str) -> None:
    with psycopg.connect(MIGRATE, row_factory=dict_row) as conn:
        conn.execute("UPDATE staff_invites SET expires_at = now() - interval '1 day' WHERE id = %s", (invite_id,))


def _job(title: str) -> dict:
    with psycopg.connect(MIGRATE, row_factory=dict_row) as conn:
        row = conn.execute(
            """
            SELECT j.id::text AS id, j.status
            FROM jobs j
            JOIN tenants t ON t.id = j.tenant_id
            WHERE t.slug = 'summit-peak' AND j.title = %s AND j.deleted_at IS NULL
            ORDER BY j.created_at
            LIMIT 1
            """,
            (title,),
        ).fetchone()
    assert row is not None
    return row


def _restore_job(job_id: str, status: str) -> None:
    with psycopg.connect(MIGRATE, row_factory=dict_row) as conn:
        conn.execute("UPDATE jobs SET status = %s WHERE id = %s", (status, job_id))


def _lead() -> dict:
    return {"name": "Drew Patel", "phone": "7025550177", "problem": "Thermostat blank", "postal_code": "89117"}


def _meeting(title: str) -> dict:
    return {
        "title": title,
        "location": "Shop office",
        "notes": "",
        "starts_at": "2026-06-04T15:00:00Z",
        "ends_at": "2026-06-04T15:30:00Z",
        "tenant_id": RED_TENANT,
    }
