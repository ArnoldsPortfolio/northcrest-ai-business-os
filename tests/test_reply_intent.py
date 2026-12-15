"""F6 understands a natural reply, speaks a template, and escalates when unsure."""

from northcrest_harness.session import StaffSession
from northcrest_workflows.flows.reply_intent import interpret
from northcrest_workflows.flows.runner import run_flow

_SESSION = StaffSession("tenant-summit", "owner", "user-1")


def test_yeah_tuesday_works_confirms_from_a_template() -> None:
    read = interpret("yeah Tuesday works", free_form=False)
    assert read["label"] == "confirm"
    assert read["slot"] == "tuesday"
    assert read["escalate"] is False
    assert "confirmed" in read["reply"].lower()
    assert read["reply"] != "yeah Tuesday works"


def test_low_confidence_escalates_and_stop_never_reaches_the_model() -> None:
    unsure = interpret("maybe later", free_form=True)
    assert unsure["escalate"] is True
    result = run_flow("F6", {"reply": "STOP", "sms_consent": True}, _SESSION, {})
    assert result.output["label"] == "stop"
    assert result.output["sent"] is False


def test_free_form_is_off_unless_the_tenant_flag_is_on() -> None:
    natural = run_flow("F6", {"reply": "yeah Tuesday works", "sms_consent": True}, _SESSION, {})
    assert natural.output["free_form"] is False
    assert natural.output["handoff"] == "F9"
    flagged = run_flow("F6", {"reply": "yeah Tuesday works", "sms_consent": True, "free_form_replies": True}, _SESSION, {})
    assert flagged.output["free_form"] is True
    assert flagged.output["reply"] == "yeah tuesday works"


def test_unclear_goes_to_staff() -> None:
    result = run_flow("F6", {"reply": "the dog is loud", "sms_consent": True}, _SESSION, {})
    assert result.output["escalate"] is True
    assert result.output["handoff"] == "F22"
