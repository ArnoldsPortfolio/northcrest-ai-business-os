"""Self-signup creates a company, opens a session, and keeps tenants apart."""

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
os.environ.setdefault("AUTH_RATE_STORE", "postgres")

from northcrest_api.main import app  # noqa: E402

MIGRATE = os.environ["DATABASE_URL_MIGRATE"]
PASSWORD = "pinecrest-owner-1"
GOOD = {
    "email": "Casey.Rivera@Pinecrest.Example.Test",
    "password": PASSWORD,
    "full_name": "Casey Rivera",
    "company_name": "Pinecrest Heating",
}
OTHER = {
    "email": "morgan.ellis@lakeside.example.test",
    "password": "lakeside-owner-1",
    "full_name": "Morgan Ellis",
    "company_name": "Lakeside Plumbing",
}


def _wipe() -> None:
    with psycopg.connect(MIGRATE, autocommit=True) as conn:
        conn.execute("DELETE FROM auth_rate_windows")
        tables = [r[0] for r in conn.execute("SELECT table_name FROM information_schema.columns WHERE column_name = 'tenant_id' AND table_schema = 'public'")]
        slugs = conn.execute("SELECT id FROM tenants WHERE slug LIKE 'pinecrest-heating%' OR slug LIKE 'lakeside-plumbing%'").fetchall()
        for (tenant,) in slugs:
            conn.execute("SELECT set_config('app.tenant_id', %s, false)", (str(tenant),))
            for _ in range(3):
                for table in tables:
                    try:
                        conn.execute(f'DELETE FROM "{table}" WHERE tenant_id = %s', (tenant,))
                    except psycopg.errors.ForeignKeyViolation:
                        pass
            conn.execute("DELETE FROM tenants WHERE id = %s", (tenant,))


@pytest.fixture(autouse=True)
def _clean():
    _wipe()
    yield
    _wipe()


def _signup(client: TestClient, body: dict | None = None):
    return client.post("/v1/auth/signup", json=body or GOOD)


def test_signup_opens_a_session_and_lands_in_the_new_company() -> None:
    client = TestClient(app)
    response = _signup(client)
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["full_name"] == "Casey Rivera"
    assert body["role"] == "owner"
    assert body["email"] == "casey.rivera@pinecrest.example.test"
    assert body["company_name"] == "Pinecrest Heating"
    cookie = response.headers.get("set-cookie") or ""
    assert "nc_session=" in cookie
    assert "HttpOnly" in cookie
    me = client.get("/v1/me")
    assert me.status_code == 200
    assert me.json()["role"] == "owner"
    assert me.json()["full_name"] == "Casey Rivera"
    login = TestClient(app).post("/v1/session/login", json={"email": "casey.rivera@pinecrest.example.test", "password": PASSWORD})
    assert login.status_code == 200, login.text


def test_signup_cookie_sets_secure_on_forwarded_https() -> None:
    client = TestClient(app)
    response = client.post("/v1/auth/signup", json=GOOD, headers={"X-Forwarded-Proto": "https"})
    assert response.status_code == 200, response.text
    cookie = response.headers.get("set-cookie") or ""
    assert "Secure" in cookie
    assert "HttpOnly" in cookie


def test_a_new_company_cannot_read_another_company() -> None:
    first = TestClient(app)
    second = TestClient(app)
    assert _signup(first).status_code == 200
    assert _signup(second, OTHER).status_code == 200
    created = first.post(
        "/v1/simulator/leads",
        json={"name": "Riley Guest", "phone": "7025550199", "email": "riley.guest@example.test", "problem": "No heat"},
    )
    assert created.status_code == 200, created.text
    lead_id = created.json()["lead_id"]
    first_ids = {str(row["id"]) for row in first.get("/v1/leads").json()["items"]}
    second_ids = {str(row["id"]) for row in second.get("/v1/leads").json()["items"]}
    assert lead_id in first_ids
    assert lead_id not in second_ids
    summit = TestClient(app)
    assert summit.post("/v1/session/login", json={"email": "jordan.hale@summitpeak.example", "password": "summit-peak-demo"}).status_code == 200
    summit_ids = {str(row["id"]) for row in summit.get("/v1/leads").json()["items"]}
    assert lead_id not in summit_ids
    assert first.get("/v1/me").json()["tenant_id"] != second.get("/v1/me").json()["tenant_id"]
    assert first.get("/v1/me").json()["tenant_id"] != summit.get("/v1/me").json()["tenant_id"]


def test_duplicate_email_is_refused_without_opening_a_second_company() -> None:
    client = TestClient(app)
    assert _signup(client).status_code == 200
    again = TestClient(app).post("/v1/auth/signup", json={**GOOD, "company_name": "Other Heating"})
    assert again.status_code == 409
    assert again.json()["detail"] == "That email already has an account. Sign in or use another email."
    assert "password" not in again.text.lower()
    with psycopg.connect(MIGRATE, row_factory=dict_row) as conn:
        count = conn.execute(
            "SELECT count(*) AS n FROM users WHERE lower(email) = %s AND deleted_at IS NULL",
            ("casey.rivera@pinecrest.example.test",),
        ).fetchone()
    assert count["n"] == 1


def test_existing_demo_email_cannot_self_signup() -> None:
    response = TestClient(app).post(
        "/v1/auth/signup",
        json={**GOOD, "email": "jordan.hale@summitpeak.example"},
    )
    assert response.status_code == 409
    assert "already has an account" in response.json()["detail"]


def test_weak_password_and_missing_fields_are_rejected() -> None:
    client = TestClient(app)
    weak = client.post("/v1/auth/signup", json={**GOOD, "password": "short"})
    assert weak.status_code == 400
    assert weak.json()["detail"] == "Use at least 10 characters."
    spaced = client.post("/v1/auth/signup", json={**GOOD, "password": "has spaces here"})
    assert spaced.status_code == 400
    assert spaced.json()["detail"] == "Passwords cannot include spaces."
    missing = client.post("/v1/auth/signup", json={**GOOD, "company_name": " "})
    assert missing.status_code == 400
    assert missing.json()["detail"] == "Add your company name."
    bad_email = client.post("/v1/auth/signup", json={**GOOD, "email": "nope"})
    assert bad_email.status_code == 400
    assert "email" in bad_email.json()["detail"].lower()
    assert client.get("/v1/me").status_code == 401


def test_signup_is_rate_limited(monkeypatch) -> None:
    monkeypatch.setenv("AUTH_SIGNUP_RATE_LIMIT", "2")
    client = TestClient(app)
    body = {**GOOD, "password": "short"}
    assert client.post("/v1/auth/signup", json=body).status_code == 400
    assert client.post("/v1/auth/signup", json=body).status_code == 400
    blocked = client.post("/v1/auth/signup", json=body)
    assert blocked.status_code == 429
    assert blocked.headers.get("retry-after")
    assert blocked.json() == {"detail": "Too many attempts. Try again later."}


def test_signup_from_one_ip_is_capped_even_with_new_emails(monkeypatch) -> None:
    monkeypatch.setenv("AUTH_SIGNUP_RATE_LIMIT", "2")
    client = TestClient(app)
    first = client.post("/v1/auth/signup", json={**GOOD, "email": "one@pinecrest.example.test", "password": "short"})
    second = client.post("/v1/auth/signup", json={**GOOD, "email": "two@pinecrest.example.test", "password": "short"})
    blocked = client.post("/v1/auth/signup", json={**GOOD, "email": "three@pinecrest.example.test", "password": "short"})
    assert first.status_code == 400
    assert second.status_code == 400
    assert blocked.status_code == 429


def test_the_app_role_cannot_insert_a_tenant_directly() -> None:
    with psycopg.connect(os.environ["DATABASE_URL"]) as conn:
        with pytest.raises(psycopg.Error):
            conn.execute("INSERT INTO tenants (slug, name) VALUES ('should-fail', 'Should Fail')")
