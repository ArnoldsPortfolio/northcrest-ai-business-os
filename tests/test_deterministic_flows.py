"""Scripted flows. No model, and every send-shaped result stays mocked or unsent."""

from northcrest_harness.registry import default_tools
from northcrest_harness.session import StaffSession
from northcrest_workflows.flows.runner import run_flow

_SESSION = StaffSession("tenant-summit", "owner", "user-1")


class _Crm:
    def __init__(self) -> None:
        self.rows: dict[str, str] = {}

    def find(self, external: str) -> str | None:
        return self.rows.get(external)

    def create(self, external: str, _name: str) -> str:
        self.rows[external] = external or "lead-1"
        return self.rows[external]


class _Calendar:
    def offer(self, _limit: int) -> list[dict]:
        return [{"id": "slot-1"}]

    def hold(self, command: dict) -> dict:
        if command.get("id") != "slot-1":
            return {"ok": False}
        return {"ok": True, "appointment_id": "apt-1"}


class _Field:
    def match(self, skill: str, area: str) -> str:
        if skill == "hvac" and area == "89101":
            return "tech-1"
        return ""


class _Payments:
    def link(self, _command: dict) -> dict:
        return {"id": "pay-mock-1", "paid": True, "mocked": True}


def _tools() -> dict:
    tools = default_tools()
    tools["CrmPort"] = _Crm()
    tools["CalendarPort"] = _Calendar()
    tools["FieldPort"] = _Field()
    tools["PaymentsPort"] = _Payments()
    return tools


def _run(flow: str, payload: dict, tools: dict | None = None):
    return run_flow(flow, payload, _SESSION, tools or _tools())


def test_routing_rejects_a_blank_source_and_hands_off_a_new_lead() -> None:
    assert _run("F1", {}).output["status"] == "rejected"
    created = _run("F1", {"source": "web", "external_id": "ext-1", "name": "Casey", "sms_consent": True})
    assert created.output["handoff"] == "F2"
    assert created.output["lead_id"] == "ext-1"
    again = _run("F1", {"source": "web", "external_id": "ext-1"}, _tools_with_existing("ext-1"))
    assert again.output["handoff"] == "F4"
    live = _run("F1", {"source": "call", "external_id": "ext-2", "live_call": True})
    assert live.output["handoff"] == "F3"


def test_score_uses_the_domain_scorer() -> None:
    rich = _run(
        "F4",
        {
            "postal_code": "89101",
            "timeline": "this_week",
            "budget_cents": 20_000,
            "decision_maker": True,
            "phone": "7025550100",
            "name": "Casey",
            "urgency": "standard",
        },
    )
    assert rich.output["tier"] == "A"
    assert rich.output["handoff"] == "F5"
    cold = _run("F4", {"postal_code": "89101"})
    assert cold.output["tier"] == "C"
    assert cold.output["handoff"] == "F13"
    outside = _run("F4", {"postal_code": "00000", "service_areas": ["89101"]})
    assert outside.output["tier"] == "out"


def test_booking_holds_only_an_offered_slot() -> None:
    held = _run("F5", {"slot_id": "slot-1"})
    assert held.output["held"] is True
    assert held.output["handoff"] == "F6"
    refused = _run("F5", {"slot_id": "slot-9"})
    assert refused.output["held"] is False


def test_reminder_reads_a_natural_yes_and_still_escalates_noise() -> None:
    assert _run("F6", {"reply": "yes", "sms_consent": True}).output["handoff"] == "F9"
    natural = _run("F6", {"reply": "yeah Tuesday is fine", "sms_consent": True})
    assert natural.output["label"] == "confirm"
    assert natural.output["slot"] == "tuesday"
    unclear = _run("F6", {"reply": "the dog is loud", "sms_consent": True})
    assert unclear.output["label"] == "unclear"
    assert unclear.output["handoff"] == "F22"
    assert _run("F6", {"minutes_past": 20}).output["label"] == "no_show"


def test_quote_price_comes_from_the_catalog() -> None:
    priced = _run("F7", {"lines": [{"sku": "AC-SVC", "qty": 1}]})
    assert priced.output["total_cents"] == 15_000
    assert priced.output["handoff"] == "F8"
    unknown = _run("F7", {"lines": [{"sku": "NOPE", "qty": 1}]})
    assert unknown.output["status"] == "needs_owner"
    waiting = _run("F7", {"lines": [{"sku": "AC-SVC", "qty": 1}], "approval_threshold_cents": 10_000})
    assert waiting.output["status"] == "needs_approval"
    assert waiting.output["sent"] is False


def test_deposit_link_is_mocked_and_three_failures_escalate() -> None:
    paid = _run("F8", {"accepted": True, "deposit_required": True, "quote_id": "q1"})
    assert paid.output["mocked"] is True
    assert paid.output["handoff"] == "F9"
    failed = _run("F8", {"accepted": True, "deposit_required": True, "payment_failures": 3})
    assert failed.output["handoff"] == "F22"
    objection = _run("F8", {"objection": "too high", "accepted": True})
    assert objection.output["price_changed"] is False
    assert objection.output["handoff"] == "F7"


def test_dispatch_matches_skill_and_area() -> None:
    matched = _run("F9", {"skill": "hvac", "area": "89101"})
    assert matched.output["technician_id"] == "tech-1"
    missed = _run("F9", {"skill": "plumbing", "area": "89101"})
    assert missed.output["assigned"] is False


def test_invoice_credits_the_deposit_and_collections_do_not_write_off_alone() -> None:
    invoice = _run("F10", {"subtotal_cents": 20_000, "deposit_cents": 5_000, "tax_bps": 0})
    assert invoice.output["balance_cents"] == 15_000
    assert invoice.output["handoff"] == "F11"
    paid = _run("F10", {"subtotal_cents": 5_000, "deposit_cents": 5_000, "tax_bps": 0})
    assert paid.output["handoff"] == "F12"
    ladder = _run("F11", {"day": 7})
    assert ladder.output["next"] == "day_7"
    settled = _run("F11", {"paid": True})
    assert settled.output["handoff"] == "F12"
    blocked = _run("F11", {"write_off": True})
    assert blocked.output["status"] == "needs_owner"
    allowed = _run("F11", {"write_off": True, "owner_approves": True})
    assert allowed.output["status"] == "written_off"


def test_reviews_keep_a_low_score_private() -> None:
    high = _run("F12", {"rating": 5, "sms_consent": True})
    assert high.output["public"] is True
    low = _run("F12", {"rating": 2, "sms_consent": True})
    assert low.output["public"] is False
    assert low.output["handoff"] == "F22"


def test_referral_credit_requires_a_paid_job_and_a_different_person() -> None:
    opened = _run("F14", {"program_on": True, "referrer_id": "a", "referred_id": "b"})
    assert opened.output["handoff"] == "F1"
    assert opened.output["credit"] is False
    same = _run("F14", {"program_on": True, "referrer_id": "a", "referred_id": "a", "job_paid": True})
    assert same.output["credit"] is False
    paid = _run("F14", {"program_on": True, "referrer_id": "a", "referred_id": "b", "job_paid": True})
    assert paid.output["credit"] is True


def test_campaign_and_payroll_wait_for_the_owner() -> None:
    paused = _run("F15", {"spend_cents": 500, "cap_cents": 400, "launch": True, "owner_approves": True})
    assert paused.output["status"] == "paused"
    held = _run("F15", {"launch": True, "cap_cents": 1000})
    assert held.output["status"] == "needs_owner"
    launched = _run("F15", {"launch": True, "cap_cents": 1000, "owner_approves": True})
    assert launched.output["mocked"] is True
    payroll = _run("F16", {"submit_payroll": True})
    assert payroll.output["status"] == "needs_owner"
    books = _run("F16", {"expected_cents": 1000, "actual_cents": 1000})
    assert books.output["status"] == "reconciled"


def test_hiring_onboarding_deletion_and_digest_stay_scripts() -> None:
    assert _run("F17", {"hired": True}).output["roster"] is False
    assert _run("F17", {"hired": True, "review_passed": True, "person_id": "p1"}).output["roster"] is True
    assert _run("F18", {"isolation_passed": False}).output["go_live"] is False
    assert _run("F18", {"isolation_passed": True, "test_call_passed": True}).output["go_live"] is True
    chat = _run("F20", {"from_chat": True, "verified": True})
    assert chat.output["deleted"] is False
    gone = _run("F20", {"verified": True})
    assert gone.output["deleted"] is True
    assert "name" not in gone.output["audit"]
    digest = _run("F21", {"leads": 3, "bookings": 1, "open_invoices": 2})
    assert digest.output["lines"] == ["leads: 3", "bookings: 1", "open_invoices: 2"]
    assert digest.output["urgent"] is False


def _tools_with_existing(external: str) -> dict:
    tools = _tools()
    tools["CrmPort"].create(external, "Casey")
    return tools
