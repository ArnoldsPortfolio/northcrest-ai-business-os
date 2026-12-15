"""The sales follow-up agent speaks only on an open reply. The price stays the catalog."""

from northcrest_harness.session import StaffSession
from northcrest_workflows.flows.follow_up import run_follow_up

_SESSION = StaffSession("tenant-summit", "owner", "user-1")


class _Snapshot:
    def read(self, _arguments: dict) -> str:
        return "plan price is catalog"


class _Model:
    def next_action(self, message: str, observations: tuple[str, ...]) -> dict:
        _ = message
        if observations:
            return {"type": "final", "text": "I can book the plan you already priced."}
        return {"type": "tool", "name": "snapshot", "arguments": {}}


def test_a_closed_reply_never_enters_the_agent() -> None:
    result = run_follow_up(
        {"plan_eligible": True, "catalog_price_cents": 9900, "reply": "yes"},
        _SESSION,
        _Model(),
        {"snapshot": _Snapshot()},
    )
    assert result.output["open_reply"] is False
    assert result.output["price_cents"] == 9900
    assert all(event.step_id != "snapshot" for event in result.events)


def test_an_open_reply_uses_the_agent_and_keeps_the_price() -> None:
    result = run_follow_up(
        {"plan_eligible": True, "catalog_price_cents": 9900, "reply": "can you tell me what is included"},
        _SESSION,
        _Model(),
        {"snapshot": _Snapshot()},
    )
    assert result.status == "succeeded"
    assert result.output["price_cents"] == 9900
    assert result.output["reply"] == "I can book the plan you already priced."


def test_an_ineligible_contact_is_not_offered_a_plan() -> None:
    result = run_follow_up({"plan_eligible": False, "reply": "hello"}, _SESSION, _Model(), {})
    assert result.output["status"] == "ineligible"
    assert result.output["price_cents"] == 0
