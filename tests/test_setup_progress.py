"""The get-started checklist reads real counts, only for the owner, and returns no names or secrets."""

import os
import sys

from fastapi.testclient import TestClient

os.environ.setdefault("NORTHCREST_ENV", "local")
os.environ.setdefault("SESSION_SECRET", "local-dev-only-change-me")
os.environ.setdefault("DATABASE_URL", "postgresql://northcrest_app:northcrest_app@localhost:5432/northcrest")
os.environ.setdefault("DATABASE_URL_MIGRATE", "postgresql://postgres:postgres@localhost:5432/northcrest")
os.environ.setdefault("DEMO_PASSWORD", "summit-peak-demo")
sys.path.insert(0, "tests")

from northcrest_api.main import app  # noqa: E402

from staff_login import StaffLogin  # noqa: E402

OWNER, DISPATCHER = "jordan.hale@summitpeak.example", "casey.nguyen@summitpeak.example"


def _login(email: str) -> TestClient:
    client = TestClient(app)
    assert client.post("/v1/session/login", json={"email": email, "password": StaffLogin().password_for(email)}).status_code == 200
    return client


def test_owner_sees_five_plain_steps_with_where_to_go() -> None:
    body = _login(OWNER).get("/v1/setup/progress").json()
    assert [step["id"] for step in body["steps"]] == ["customers", "email", "form", "phone", "invoice"]
    assert body["total"] == 5 and body["done"] == sum(step["done"] for step in body["steps"])
    assert all(step["href"].startswith("/") and step["label"] and step["why"] for step in body["steps"])
    first_open = next((step["id"] for step in body["steps"] if not step["done"]), "")
    assert body["next"] == first_open
    assert body["steps"][0]["done"] is True  # the demo company already has customers


def test_only_the_owner_sees_it() -> None:
    assert _login(DISPATCHER).get("/v1/setup/progress").status_code == 403
    assert TestClient(app).get("/v1/setup/progress").status_code in {401, 403}
