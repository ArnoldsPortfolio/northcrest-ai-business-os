"""Model usage: token counts are recorded per turn and read back for the owner."""

import os
from types import SimpleNamespace

import psycopg
import pytest
from fastapi.testclient import TestClient
from northcrest_adapters.openai_stream import OpenAITokenStream

os.environ.setdefault("NORTHCREST_ENV", "local")
os.environ.setdefault("SESSION_SECRET", "local-dev-only-change-me")
os.environ.setdefault("DATABASE_URL", "postgresql://northcrest_app:northcrest_app@localhost:5432/northcrest")
os.environ.setdefault("DATABASE_URL_MIGRATE", "postgresql://postgres:postgres@localhost:5432/northcrest")
os.environ.setdefault("DEMO_PASSWORD", "summit-peak-demo")

from northcrest_api.main import app  # noqa: E402

MIGRATE = os.environ["DATABASE_URL_MIGRATE"]


def _login(email: str = "jordan.hale@summitpeak.example") -> TestClient:
    client = TestClient(app)
    assert client.post("/v1/session/login", json={"email": email, "password": "summit-peak-demo"}).status_code == 200
    return client


@pytest.fixture(autouse=True)
def _clean():
    yield
    with psycopg.connect(MIGRATE, autocommit=True) as conn:
        conn.execute("DELETE FROM model_usage")


def test_the_stream_counts_one_turn_across_calls_and_tags_followups() -> None:
    seen: list = []
    stream = OpenAITokenStream("key", "model-x")
    stream.attach_usage(lambda *row: seen.append(row))
    stream.begin_turn("11111111-1111-1111-1111-111111111111")
    stream._count("reply", SimpleNamespace(prompt_tokens=1200, completion_tokens=80))
    stream.kind = "followups"
    stream._count(stream.kind, SimpleNamespace(prompt_tokens=300, completion_tokens=40))
    stream._count("reply", None)  # a chunk with no usage is ignored
    assert [(row[2], row[4], row[5]) for row in seen] == [("reply", 1200, 80), ("followups", 300, 40)]
    assert seen[0][0] == seen[1][0] and seen[0][3] == "model-x"


def test_a_broken_counter_never_stops_a_reply() -> None:
    stream = OpenAITokenStream("key", "m")

    def boom(*_row) -> None:
        raise RuntimeError("db down")

    stream.attach_usage(boom)
    stream._count("reply", SimpleNamespace(prompt_tokens=1, completion_tokens=1))
    OpenAITokenStream("key", "m")._count("reply", SimpleNamespace(prompt_tokens=1, completion_tokens=1))  # no sink at all


def test_the_owner_reads_measured_totals_and_others_are_refused() -> None:
    with psycopg.connect(MIGRATE, autocommit=True) as conn:
        tenant = conn.execute("SELECT tenant_id FROM users WHERE email = 'jordan.hale@summitpeak.example'").fetchone()[0]
        for turn, kind, p, c in (("a", "reply", 1000, 100), ("a", "reply", 1500, 50), ("a", "followups", 200, 30), ("b", "reply", 800, 60)):
            conn.execute(
                "INSERT INTO model_usage (tenant_id, turn_id, kind, model, prompt_tokens, completion_tokens) VALUES (%s, md5(%s)::uuid, %s, 'm', %s, %s)",
                (tenant, turn, kind, p, c),
            )
    owner = _login()
    out = owner.get("/v1/insights/model-usage?days=7").json()
    assert out["turns"] == 2 and out["model_calls"] == 4
    assert out["prompt_tokens"] == 3500 and out["completion_tokens"] == 240
    assert out["per_turn"] == {"model_calls": 2.0, "prompt_tokens": 1750, "completion_tokens": 120}
    assert {row["kind"]: row["calls"] for row in out["by_kind"]} == {"reply": 3, "followups": 1}
    assert len(out["per_day"]) == 1 and out["per_day"][0]["tokens"] == 3740
    assert _login("casey.nguyen@summitpeak.example").get("/v1/insights/model-usage").status_code == 403


def test_an_empty_week_has_no_averages() -> None:
    out = _login().get("/v1/insights/model-usage?days=1000").json()
    assert out["days"] == 90 and out["turns"] == 0 and out["per_turn"]["prompt_tokens"] is None
