"""Owner setup steps stay plain. Internal checks stay with the platform admin."""

from northcrest_onboarding.guide import GuideFacts, guide_for

_OWNER = GuideFacts(
    business_name="Silver Mesa Landscapes",
    city="Las Vegas",
    trade="landscaping",
    offer_id="leads",
    workflow_id="wf-1",
    go_live=False,
    vertical="home_services",
    telephony="mock",
    has_customer_message=True,
)


def test_a_finished_company_is_done_except_going_live() -> None:
    shown = {step["id"]: step for step in guide_for(_OWNER, "owner")["steps"]}
    assert shown["company"]["state"] == "done"
    assert shown["job"]["state"] == "done"
    assert shown["board"]["href"] == "/workflows/wf-1"
    assert shown["inbox"]["state"] == "done"
    assert shown["customers"]["state"] == "pending"
    assert guide_for(_OWNER, "owner")["note"] == ""
    assert all(step["internal"] is False for step in shown.values())


def test_a_new_owner_sees_pending_steps_and_no_internal_checks() -> None:
    steps = guide_for(GuideFacts(), "owner")["steps"]
    assert [step["state"] for step in steps] == ["pending", "pending", "pending", "pending", "pending"]
    assert {step["id"] for step in steps} == {"company", "job", "board", "inbox", "customers"}
    spoken = " ".join(step["label"] for step in steps).lower()
    assert "row-level" not in spoken
    assert "go-live" not in spoken
    assert "mock number" not in spoken


def test_a_platform_admin_still_sees_the_internal_checks_and_the_practice_note() -> None:
    body = guide_for(_OWNER, "platform_admin")
    internal = [step for step in body["steps"] if step["internal"]]
    assert [step["id"] for step in internal] == ["tenant", "rls", "pack", "number", "go_live"]
    assert {step["id"]: step["state"] for step in internal}["pack"] == "done"
    assert {step["id"]: step["state"] for step in internal}["go_live"] == "pending"
    assert body["note"].startswith("Telephony is mocked.")


def test_a_dispatcher_does_not_receive_internal_checks() -> None:
    body = guide_for(GuideFacts(vertical="home_services", telephony="mock"), "dispatcher")
    assert body["note"] == ""
    assert all(step["internal"] is False for step in body["steps"])
