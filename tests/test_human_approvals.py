"""Human approvals: which planned actions wait for a person, who may answer, and what "always allow" can and cannot cover."""

import os
import sys
from contextlib import nullcontext
from decimal import Decimal
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from northcrest_assistant import actions
from northcrest_assistant.action_service import ActionService
from northcrest_assistant.approval_gate import hold_for_approval
from northcrest_assistant.approval_policy import MONEY_LIMIT, RULE_CEILING, can_approve, hold_reason, rule_amount, rule_covers
from northcrest_assistant.errors import AssistantForbidden

os.environ.setdefault("NORTHCREST_ENV", "local")
os.environ.setdefault("SESSION_SECRET", "local-dev-only-change-me")
os.environ.setdefault("DATABASE_URL", "postgresql://northcrest_app:northcrest_app@localhost:5432/northcrest")
os.environ.setdefault("DATABASE_URL_MIGRATE", "postgresql://postgres:postgres@localhost:5432/northcrest")
os.environ.setdefault("DEMO_PASSWORD", "summit-peak-demo")

from northcrest_api.main import app  # noqa: E402

sys.path.insert(0, str(Path(__file__).parent))
from staff_login import StaffLogin  # noqa: E402

QUOTE = {"title": "Roof repair", "customer": "Pat Lee", "total": "800"}


class Store:
    def __init__(self) -> None:
        self.rows: dict[str, dict] = {}

    def insert(self, thread_id, kind, args, summary, created_by):
        row = {"id": f"a{len(self.rows)}", "kind": kind, "args": args, "summary": summary, "status": "proposed", "result": {}}
        self.rows[row["id"]] = row
        return dict(row)

    def attempt(self):
        return nullcontext()

    def lock(self, action_id):
        return dict(self.rows[action_id]) if action_id in self.rows else None

    def finish(self, action_id, status, result):
        self.rows[action_id].update(status=status, result=result)
        return dict(self.rows[action_id])


class Rules:
    def __init__(self, held: dict | None = None) -> None:
        self.held = held or {}

    def rules(self):
        return self.held


class Desk:
    def __init__(self) -> None:
        self.quotes: list[dict] = []

    def create_quote(self, fields):
        self.quotes.append(fields)
        return {}


def test_a_quote_at_or_above_the_line_waits_and_one_below_does_not():
    assert hold_reason("create_quote", Decimal("500"))
    assert hold_reason("create_quote", Decimal("499.99")) == ""
    assert hold_reason("create_task", Decimal("9000")) == ""
    assert MONEY_LIMIT == Decimal("500")


def test_who_may_answer_follows_the_role():
    assert can_approve("owner", "send_email") and can_approve("admin", "send_email")
    assert not can_approve("dispatcher", "send_email")
    assert can_approve("dispatcher", "create_quote") and not can_approve("technician", "create_quote")
    assert can_approve("dispatcher", "create_meeting") and not can_approve("technician", "create_task")
    assert not can_approve("owner", "issue_refund") and not can_approve("owner", "delete_record")
    assert not can_approve("owner", "made_up")


def test_an_always_allow_rule_is_capped_and_never_covers_other_amounts():
    rules = {"create_quote": Decimal("1000")}
    assert rule_covers("create_quote", Decimal("900"), rules) and not rule_covers("create_quote", Decimal("1001"), rules)
    assert not rule_covers("create_quote", Decimal("900"), {})
    assert not rule_covers("create_quote", Decimal("900"), {"create_quote": None})
    assert rule_covers("create_quote", Decimal("9000"), {"create_quote": Decimal("99999")}) is False
    assert rule_covers("create_task", None, {"create_task": None})
    assert rule_amount("create_quote", Decimal("812")) == Decimal("900")
    assert rule_amount("create_quote", Decimal("90000")) == RULE_CEILING
    assert rule_amount("create_task", None) is None


def test_the_gate_parks_a_big_quote_and_lets_small_or_covered_ones_run():
    store = Store()
    parked = hold_for_approval(store, Rules(), "create_quote", QUOTE, "u1", "")
    assert parked and parked["pending_approval"] and parked["saved"] is False
    assert [row["kind"] for row in store.rows.values()] == ["create_quote"]
    assert hold_for_approval(store, Rules(), "create_quote", {**QUOTE, "total": "120"}, "u1", "") is None
    assert hold_for_approval(store, Rules({"create_quote": Decimal("1000")}), "create_quote", QUOTE, "u1", "") is None
    assert hold_for_approval(store, Rules(), "create_task", {"title": "x"}, "u1", "") is None
    assert hold_for_approval(store, Rules(), "create_quote", {"title": "no customer"}, "u1", "") is None
    assert len(store.rows) == 1


def test_a_dispatcher_approves_the_parked_quote_and_a_technician_cannot():
    store, desk = Store(), Desk()
    hold_for_approval(store, Rules(), "create_quote", QUOTE, "u1", "")
    service = ActionService(store, None, None, None, desk)
    with pytest.raises(AssistantForbidden):
        service.confirm("technician", "u2", "a0")
    assert desk.quotes == []
    receipt = service.confirm("dispatcher", "u2", "a0")
    assert receipt["status"] == "done" and "not sent" in receipt["note"] and len(desk.quotes) == 1
    assert service.confirm("dispatcher", "u2", "a0")["status"] == "done" and len(desk.quotes) == 1


def test_the_card_shows_what_will_be_saved():
    cleaned = actions.clean("create_quote", QUOTE, None)
    assert cleaned and actions.summary("create_quote", cleaned) == "Draft quote: Roof repair"
    assert actions.details("create_quote", cleaned) == {"For": "Pat Lee", "Total": "$800.00"}


@pytest.fixture(scope="module")
def desk() -> TestClient:
    owner = "jordan.hale@summitpeak.example"
    client = TestClient(app)
    client.post("/v1/session/login", json={"email": owner, "password": StaffLogin().password_for(owner)}).raise_for_status()
    return client


def test_pending_items_last_thirty_days_and_rules_can_be_set_and_removed(desk: TestClient) -> None:
    import psycopg

    with psycopg.connect(os.environ["DATABASE_URL_MIGRATE"]) as conn:
        default = conn.execute(
            "SELECT column_default FROM information_schema.columns WHERE table_name = 'assistant_actions' AND column_name = 'expires_at'"
        ).fetchone()
    assert default and "30 days" in default[0]
    allowed = desk.post("/v1/assistant/approval-rules", json={"kind": "create_task"})
    assert allowed.status_code == 200 and [rule["kind"] for rule in allowed.json()["rules"]] == ["create_task"]
    assert desk.get("/v1/assistant/approvals").json()["rules"][0]["kind"] == "create_task"
    assert desk.post("/v1/assistant/approval-rules", json={"kind": "issue_refund"}).status_code == 403
    assert desk.delete("/v1/assistant/approval-rules/create_task").json()["rules"] == []
