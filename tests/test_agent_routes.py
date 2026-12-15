"""The API harness entry runs the three agents without a paid model or a send."""

from northcrest_api.harness_routes import _run
from northcrest_harness.session import StaffSession

_SESSION = StaffSession("tenant-summit", "owner", "user-1")


def test_voice_route_does_not_book() -> None:
    result = _run("F3", {"text": "Tuesday at 9"}, _SESSION)
    assert result.status == "succeeded"
    assert "not booked" in result.output["reply"].lower()


def test_assistant_route_is_read_only() -> None:
    result = _run("personal_assistant", {"text": "how many leads"}, _SESSION)
    assert result.status == "succeeded"
    assert result.output["reply"] == "Here is the read-only count."


def test_open_follow_up_keeps_the_catalog_price() -> None:
    result = _run(
        "F13",
        {"text": "hello", "plan_eligible": True, "catalog_price_cents": 9900, "reply": "what is included"},
        _SESSION,
    )
    assert result.output["price_cents"] == 9900
    assert result.output["reply"].startswith("Thanks")
