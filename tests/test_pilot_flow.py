"""Integration: a brand-new company goes from sign-up to a first lead, and the get-started checklist follows along.

Pieces under test together: self-signup, the session cookie, forms, the public form page, leads in Sales, the checklist, and tenant walls.
"""

import os

import psycopg
import pytest
from fastapi.testclient import TestClient

os.environ.setdefault("NORTHCREST_ENV", "local")
os.environ.setdefault("SESSION_SECRET", "local-dev-only-change-me")
os.environ.setdefault("DATABASE_URL", "postgresql://northcrest_app:northcrest_app@localhost:5432/northcrest")
os.environ.setdefault("DATABASE_URL_MIGRATE", "postgresql://postgres:postgres@localhost:5432/northcrest")
os.environ.setdefault("DEMO_PASSWORD", "summit-peak-demo")
os.environ.setdefault("AUTH_RATE_STORE", "postgres")

from northcrest_api.main import app  # noqa: E402

from test_self_signup import GOOD, OTHER, _signup, _wipe  # noqa: E402


@pytest.fixture(autouse=True)
def _clean():
    _wipe()
    yield
    _wipe()


def _turn_on(feature: str, slug_like: str) -> None:
    with psycopg.connect(os.environ["DATABASE_URL_MIGRATE"], autocommit=True) as conn:
        conn.execute(
            "INSERT INTO tenant_entitlements (tenant_id, feature_overrides) "
            "SELECT id, jsonb_build_object(%s::text, true) FROM tenants WHERE slug LIKE %s "
            "ON CONFLICT (tenant_id) DO UPDATE SET feature_overrides = tenant_entitlements.feature_overrides || EXCLUDED.feature_overrides",
            (feature, slug_like),
        )


def _progress(client: TestClient) -> dict:
    response = client.get("/v1/setup/progress")
    assert response.status_code == 200, response.text
    return response.json()


def test_a_new_company_follows_the_checklist_from_empty_to_first_lead() -> None:
    owner = TestClient(app)
    assert _signup(owner).status_code == 200

    start = _progress(owner)
    assert start["done"] == 0 and start["next"] == "customers"
    assert "form" not in [step["id"] for step in start["steps"]], "a plan without Marketing must not point at a locked page"

    _turn_on("marketing", "pinecrest-heating%")
    unlocked = _progress(owner)
    assert unlocked["total"] == start["total"] + 1 and "form" in [step["id"] for step in unlocked["steps"]]

    made = owner.post("/v1/forms", json={"name": "Website contact form", "title": "Ask us anything"})
    assert made.status_code == 200, made.text
    form = made.json()
    assert form["link"].endswith(f"/v1/f/{form['token']}")
    assert {step["id"]: step["done"] for step in _progress(owner)["steps"]}["form"] is True

    visitor = TestClient(app)
    sent = visitor.post(
        f"/v1/f/{form['token']}", json={"name": "Jamie Cole", "email": "jamie.cole@example.test", "phone": "7755550123", "message": "Fence repair quote"}
    )
    assert sent.status_code == 200 and "We got your message" in sent.text

    board = owner.get("/v1/sales")
    assert board.status_code == 200
    assert "Jamie Cole" in board.text

    after = _progress(owner)
    assert after["done"] >= 1 and "form" not in [step["id"] for step in after["steps"] if not step["done"]]


def test_the_checklist_and_the_leads_stay_inside_each_company() -> None:
    first = TestClient(app)
    assert _signup(first, GOOD).status_code == 200
    _turn_on("marketing", "pinecrest-heating%")
    form = first.post("/v1/forms", json={"name": "Contact"}).json()
    TestClient(app).post(
        f"/v1/f/{form['token']}", json={"name": "Private Person", "email": "private.person@example.test", "phone": "7755550199", "message": "Hello"}
    )

    second = TestClient(app)
    assert _signup(second, OTHER).status_code == 200
    other = _progress(second)
    assert other["done"] == 0 and other["next"] == "customers"
    assert "Private Person" not in second.get("/v1/sales").text
    with psycopg.connect(os.environ["DATABASE_URL_MIGRATE"]) as conn:
        assert conn.execute("SELECT count(*) FROM tenants WHERE slug LIKE 'pinecrest-heating%' OR slug LIKE 'lakeside-plumbing%'").fetchone()[0] == 2
