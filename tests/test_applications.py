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


@pytest.fixture(autouse=True)
def _clean():
    with psycopg.connect(MIGRATE, autocommit=True) as conn:
        conn.execute("DELETE FROM signup_applications WHERE email LIKE '%@example.test'")
    yield
    with psycopg.connect(MIGRATE, autocommit=True) as conn:
        conn.execute("DELETE FROM signup_applications WHERE email LIKE '%@example.test'")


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
