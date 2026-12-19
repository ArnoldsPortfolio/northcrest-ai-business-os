import os

import psycopg
import pytest
from fastapi.testclient import TestClient

os.environ.setdefault("NORTHCREST_ENV", "local")
os.environ.setdefault("SESSION_SECRET", "local-dev-only-change-me")
os.environ.setdefault("DATABASE_URL", "postgresql://northcrest_app:northcrest_app@localhost:5432/northcrest")
os.environ.setdefault("DATABASE_URL_MIGRATE", "postgresql://postgres:postgres@localhost:5432/northcrest")
os.environ.setdefault("DEMO_PASSWORD", "summit-peak-demo")

from northcrest_api.main import app  # noqa: E402
from northcrest_db.platform_admin import PlatformAdminAccount  # noqa: E402
from northcrest_sales.applications import ApplicationRejected, clean_application  # noqa: E402

from staff_login import StaffLogin  # noqa: E402

MIGRATE = os.environ["DATABASE_URL_MIGRATE"]
GOOD = {"company_name": "Test Roofing Co", "contact_name": "Sam Test", "email": "Sam.Test@Example.test", "wants": "Answer calls"}


def _wipe() -> None:
    """Remove test companies: every table that points at the company goes first."""
    with psycopg.connect(MIGRATE, autocommit=True) as conn:
        conn.execute("DELETE FROM signup_applications WHERE email LIKE '%@example.test'")
        tables = [r[0] for r in conn.execute("SELECT table_name FROM information_schema.columns WHERE column_name = 'tenant_id' AND table_schema = 'public'")]
        for (tenant,) in conn.execute("SELECT id FROM tenants WHERE slug LIKE 'test-roofing-co%'").fetchall():
            conn.execute("SELECT set_config('app.tenant_id', %s, false)", (str(tenant),))
            for _ in range(3):  # tables point at each other, so retry the ones that were blocked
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


def _login(client: TestClient, email: str) -> None:
    assert client.post("/v1/session/login", json={"email": email, "password": StaffLogin().password_for(email)}).status_code == 200


def _count() -> int:
    with psycopg.connect(MIGRATE, autocommit=True) as conn:
        return conn.execute("SELECT count(*) FROM signup_applications WHERE email LIKE '%@example.test'").fetchone()[0]


def test_checking_needs_company_name_and_email():
    assert clean_application(GOOD)["email"] == "sam.test@example.test"
    for bad in ({**GOOD, "company_name": " "}, {**GOOD, "contact_name": ""}, {**GOOD, "email": "nope"}):
        with pytest.raises(ApplicationRejected):
            clean_application(bad)
    assert len(clean_application({**GOOD, "wants": "x" * 5000})["wants"]) == 1500


def test_a_visitor_with_no_session_can_apply():
    anon = TestClient(app)
    response = anon.post("/v1/apply", json=GOOD)
    assert response.status_code == 200 and response.json() == {"received": True}
    assert _count() == 1


def test_the_same_email_twice_in_a_day_saves_once():
    anon = TestClient(app)
    anon.post("/v1/apply", json=GOOD)
    anon.post("/v1/apply", json={**GOOD, "company_name": "Other"})
    assert _count() == 1


def test_a_filled_hidden_field_saves_nothing():
    anon = TestClient(app)
    assert anon.post("/v1/apply", json={**GOOD, "website": "http://spam.test"}).status_code == 200
    assert _count() == 0


def test_an_incomplete_form_is_refused_in_plain_words():
    response = TestClient(app).post("/v1/apply", json={**GOOD, "email": "nope"})
    assert response.status_code == 400 and "email" in response.json()["detail"].lower()


def test_a_huge_form_is_refused():
    assert TestClient(app).post("/v1/apply", content=b"{" + b" " * 20000 + b"}").status_code == 413


def test_only_the_platform_admin_can_review():
    TestClient(app).post("/v1/apply", json=GOOD)
    anon = TestClient(app)
    assert anon.get("/v1/platform/applications").status_code == 401
    owner = TestClient(app)
    _login(owner, "jordan.hale@summitpeak.example")
    assert owner.get("/v1/platform/applications").status_code == 403
    admin = TestClient(app)
    _login(admin, PlatformAdminAccount.EMAIL)
    rows = admin.get("/v1/platform/applications").json()["applications"]
    mine = [row for row in rows if row["email"] == "sam.test@example.test"]
    assert len(mine) == 1 and mine[0]["status"] == "new"
    done = admin.put(f"/v1/platform/applications/{mine[0]['id']}", json={"status": "contacted", "notes": "Called Tuesday"})
    assert done.status_code == 200 and done.json()["status"] == "contacted" and done.json()["notes"] == "Called Tuesday"
    assert admin.put(f"/v1/platform/applications/{mine[0]['id']}", json={"status": "bogus"}).status_code == 400
    assert admin.get("/v1/platform/applications?status=contacted").json()["applications"]


def test_the_app_role_cannot_read_applications_directly():
    TestClient(app).post("/v1/apply", json=GOOD)
    with psycopg.connect(os.environ["DATABASE_URL"]) as conn:
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            conn.execute("SELECT * FROM signup_applications")


def _first_application(admin: TestClient) -> str:
    rows = admin.get("/v1/platform/applications").json()["applications"]
    return next(row["id"] for row in rows if row["email"] == "sam.test@example.test")


def test_approving_creates_a_company_whose_owner_can_sign_in():
    TestClient(app).post("/v1/apply", json=GOOD)
    admin = TestClient(app)
    _login(admin, PlatformAdminAccount.EMAIL)
    application = _first_application(admin)
    made = admin.post(f"/v1/platform/applications/{application}/create-company")
    assert made.status_code == 201
    body = made.json()
    assert body["owner_email"] == "sam.test@example.test" and len(body["temporary_password"]) >= 12
    owner = TestClient(app)
    login = owner.post("/v1/session/login", json={"email": body["owner_email"], "password": body["temporary_password"]})
    assert login.status_code == 200
    assert owner.get("/v1/me").json()["role"] == "owner"
    rows = admin.get("/v1/platform/applications?status=approved").json()["applications"]
    assert any(row["id"] == application and row["tenant_id"] == body["tenant_id"] for row in rows)


def test_a_company_is_made_only_once_and_only_by_the_platform_admin():
    TestClient(app).post("/v1/apply", json=GOOD)
    admin = TestClient(app)
    _login(admin, PlatformAdminAccount.EMAIL)
    application = _first_application(admin)
    owner = TestClient(app)
    _login(owner, "jordan.hale@summitpeak.example")
    assert owner.post(f"/v1/platform/applications/{application}/create-company").status_code == 403
    assert TestClient(app).post(f"/v1/platform/applications/{application}/create-company").status_code == 401
    assert admin.post(f"/v1/platform/applications/{application}/create-company").status_code == 201
    again = admin.post(f"/v1/platform/applications/{application}/create-company")
    assert again.status_code == 409 and "already" in again.json()["detail"]
    assert admin.post("/v1/platform/applications/not-an-id/create-company").status_code == 404


def test_the_app_role_cannot_call_the_create_function():
    with psycopg.connect(os.environ["DATABASE_URL"]) as conn:
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            conn.execute("SELECT platform_create_company(gen_random_uuid(), '{}'::jsonb, 'x', ARRAY[]::text[], 'x')")


class _Mailer:
    def __init__(self) -> None:
        self.sent: list[tuple[str, str, str]] = []

    def send(self, to: str, subject: str, body: str) -> None:
        self.sent.append((to, subject, body))


def test_a_new_application_emails_only_the_platform_admin(monkeypatch):
    from northcrest_api import application_routes

    mailer = _Mailer()
    monkeypatch.setattr(application_routes.SmtpMailer, "from_env", classmethod(lambda cls: mailer))
    monkeypatch.setenv("APPLICATION_ALERT_EMAIL", "boss@example.test")
    monkeypatch.setenv("PUBLIC_BASE_URL", "https://app.example.test")
    assert TestClient(app).post("/v1/apply", json=GOOD).status_code == 200
    assert [m[0] for m in mailer.sent] == ["boss@example.test"]
    assert "Test Roofing Co" in mailer.sent[0][1] and "https://app.example.test/applications" in mailer.sent[0][2]


def test_no_alert_address_or_no_mail_server_means_no_email_and_the_form_still_works(monkeypatch):
    from northcrest_api import application_routes

    mailer = _Mailer()
    monkeypatch.setattr(application_routes.SmtpMailer, "from_env", classmethod(lambda cls: mailer))
    monkeypatch.delenv("APPLICATION_ALERT_EMAIL", raising=False)
    assert TestClient(app).post("/v1/apply", json=GOOD).status_code == 200
    assert mailer.sent == []
    monkeypatch.setenv("APPLICATION_ALERT_EMAIL", "boss@example.test")
    monkeypatch.setattr(application_routes.SmtpMailer, "from_env", classmethod(lambda cls: None))
    assert TestClient(app).post("/v1/apply", json={**GOOD, "email": "other@example.test"}).status_code == 200


def test_a_mail_failure_never_blocks_the_form(monkeypatch):
    from northcrest_api import application_routes

    class Broken:
        def send(self, *_):
            raise OSError("smtp down")

    monkeypatch.setattr(application_routes.SmtpMailer, "from_env", classmethod(lambda cls: Broken()))
    monkeypatch.setenv("APPLICATION_ALERT_EMAIL", "boss@example.test")
    assert TestClient(app).post("/v1/apply", json=GOOD).status_code == 200


def test_creating_the_company_emails_the_owner_their_sign_in_details(monkeypatch):
    from northcrest_api import application_routes

    mailer = _Mailer()
    monkeypatch.setattr(application_routes.SmtpMailer, "from_env", classmethod(lambda cls: mailer))
    monkeypatch.delenv("APPLICATION_ALERT_EMAIL", raising=False)
    monkeypatch.setenv("PUBLIC_BASE_URL", "https://app.example.test")
    TestClient(app).post("/v1/apply", json=GOOD)
    admin = TestClient(app)
    _login(admin, PlatformAdminAccount.EMAIL)
    made = admin.post(f"/v1/platform/applications/{_first_application(admin)}/create-company").json()
    assert made["emailed"] is True
    to, subject, body = mailer.sent[0]
    assert to == "sam.test@example.test" and "Test Roofing Co" in subject
    assert made["temporary_password"] in body and "https://app.example.test/login" in body
