"""Home page cards: revenue against the monthly goal, what is coming up, and the lead feed."""

import os

import pytest
from fastapi.testclient import TestClient

os.environ.setdefault("NORTHCREST_ENV", "local")
os.environ.setdefault("SESSION_SECRET", "local-dev-only-change-me")
os.environ.setdefault("DATABASE_URL", "postgresql://northcrest_app:northcrest_app@localhost:5432/northcrest")
os.environ.setdefault("DATABASE_URL_MIGRATE", "postgresql://postgres:postgres@localhost:5432/northcrest")
os.environ.setdefault("DEMO_PASSWORD", "summit-peak-demo")

from northcrest_api.main import app  # noqa: E402


def _login(email: str) -> TestClient:
    client = TestClient(app)
    assert client.post("/v1/session/login", json={"email": email, "password": "summit-peak-demo"}).status_code == 200
    return client


@pytest.fixture(autouse=True)
def _reset_goal():
    yield
    _login("jordan.hale@summitpeak.example").put("/v1/home/revenue-goal", json={"amount": None})


def test_owner_sees_the_month_and_sets_a_goal() -> None:
    owner = _login("jordan.hale@summitpeak.example")
    first = owner.get("/v1/home/overview").json()
    assert first["month"]["goal"] is None and first["month"]["percent_of_goal"] is None
    assert set(first) == {"month", "upcoming", "lead_feed"}
    assert owner.put("/v1/home/revenue-goal", json={"amount": 50000}).json() == {"goal": "50000.00"}
    again = owner.get("/v1/home/overview").json()["month"]
    assert again["goal"] == "50000.00" and isinstance(again["percent_of_goal"], int)
    assert owner.put("/v1/home/revenue-goal", json={"amount": -4}).status_code == 422


def test_lead_feed_names_the_source() -> None:
    feed = _login("jordan.hale@summitpeak.example").get("/v1/home/overview").json()["lead_feed"]
    assert feed and all("source" in item and "created_at" in item for item in feed)


def test_dispatcher_gets_no_money_and_cannot_set_the_goal() -> None:
    dispatcher = _login("casey.nguyen@summitpeak.example")
    month = dispatcher.get("/v1/home/overview").json()["month"]
    assert month["revenue"] is None and month["goal"] is None
    assert dispatcher.put("/v1/home/revenue-goal", json={"amount": 10}).status_code == 403


def test_technician_is_refused() -> None:
    assert _login("riley.brooks@summitpeak.example").get("/v1/home/overview").status_code == 403


def test_admin_sees_overview_without_money() -> None:
    import os

    import psycopg
    from northcrest_db.passwords import hash_password

    email = "morgan.ellis.admin@summitpeak.example"
    with psycopg.connect(os.environ["DATABASE_URL_MIGRATE"]) as conn:
        tenant = conn.execute("SELECT id FROM tenants WHERE slug = 'summit-peak'").fetchone()
        conn.execute("SELECT set_config('app.tenant_id', %s, true)", (str(tenant[0]),))
        exists = conn.execute("SELECT 1 FROM users WHERE email = %s", (email,)).fetchone()
        if exists is None:
            conn.execute(
                "INSERT INTO users (tenant_id, email, full_name, role, password_hash) VALUES (%s, %s, %s, 'admin', %s)",
                (tenant[0], email, "Morgan Ellis", hash_password("summit-peak-demo")),
            )
        conn.commit()
    admin = _login(email)
    picture = admin.get("/v1/home/overview")
    assert picture.status_code == 200
    month = picture.json()["month"]
    assert month["revenue"] is None and month["goal"] is None
    assert admin.put("/v1/home/revenue-goal", json={"amount": 10}).status_code == 403
