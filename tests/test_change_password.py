import os

import psycopg
from fastapi.testclient import TestClient

os.environ.setdefault("NORTHCREST_ENV", "local")
os.environ.setdefault("SESSION_SECRET", "local-dev-only-change-me")
os.environ.setdefault("DATABASE_URL", "postgresql://northcrest_app:northcrest_app@localhost:5432/northcrest")
os.environ.setdefault("DATABASE_URL_MIGRATE", "postgresql://postgres:postgres@localhost:5432/northcrest")
os.environ.setdefault("DEMO_PASSWORD", "summit-peak-demo")

from northcrest_api.main import app  # noqa: E402

from staff_login import StaffLogin  # noqa: E402

MIGRATE = os.environ["DATABASE_URL_MIGRATE"]
EMAIL = "riley.brooks@summitpeak.example"
NEW = "a-brand-new-password-1"


def _login(password: str) -> tuple[TestClient, int]:
    client = TestClient(app)
    return client, client.post("/v1/session/login", json={"email": EMAIL, "password": password}).status_code


def test_changing_my_password_checks_the_old_one_and_switches_to_the_new_one():
    old = StaffLogin().password_for(EMAIL)
    client, status = _login(old)
    assert status == 200
    put = lambda current, new: client.put("/v1/account/password", json={"current_password": current, "new_password": new})  # noqa: E731
    try:
        assert put("not-my-password", NEW).status_code == 403
        assert put(old, "short").status_code == 400
        assert put(old, "has some spaces in it").status_code == 400
        assert put(old, old).status_code == 400
        assert _login(old)[1] == 200  # nothing changed yet
        assert put(old, NEW).status_code == 200
        assert _login(old)[1] == 401
        assert _login(NEW)[1] == 200
        with psycopg.connect(MIGRATE) as conn:
            logged = conn.execute("SELECT count(*), bool_or(args::text LIKE %s) FROM action_log WHERE tool = 'change_password'", (f"%{NEW}%",)).fetchone()
        assert logged[0] >= 1 and not logged[1]
    finally:
        back, status = _login(NEW)
        if status == 200:
            back.put("/v1/account/password", json={"current_password": NEW, "new_password": old})
    assert _login(old)[1] == 200


def test_changing_a_password_needs_a_sign_in():
    assert TestClient(app).put("/v1/account/password", json={"current_password": "x", "new_password": NEW}).status_code == 401
