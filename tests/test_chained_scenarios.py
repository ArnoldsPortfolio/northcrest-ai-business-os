"""End-to-end chains across workflows W1 to W8. Each stage is a real workflow on its own engine and fake world, sharing one clock.

Nothing here adds a feature: it only wires existing workflows together and checks what a person or customer would see.
"""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

import pytest  # noqa: E402
from northcrest_workflows.errors import WorkflowForbidden  # noqa: E402

from chain import Chain  # noqa: E402

SC = Path(__file__).parent / "scenarios"
SAM = {"name": "Sam Ortiz", "phone": "(555) 010-0200", "address": "44 Pine Street", "postal_code": "97201"}
GAS_WORDS = "there is a gas smell in the basement help"


def ports(library: str, scenario: str) -> dict:
    return json.loads((SC / library / f"{scenario}.json").read_text())["ports"]


def call(trigger: str = "t1", **extra) -> dict:
    return {"channel": "call", "call_status": "missed", "message": "", "received_at": "2026-12-30T12:00:00Z", "source": "google_ads", **SAM, **extra}


def bodies(chain: Chain) -> list[str]:
    return [t["body"] for t in chain.texts()]


def tasks(stage) -> list[str]:
    return [t["step_key"] for t in stage.tasks.created]


def customer_ports(only: str, with_plans: bool = False, **extra) -> dict:
    base = ports("recurring_revenue_and_reputation", "01g_enrollment_creates_the_plan")
    base["customers"] = [c for c in base["customers"] if c["id"] in only.split(",")]
    base["plans"] = base["plans"] if with_plans else []
    return {**base, **extra}


def open_callbacks(chain: Chain, stages: tuple[str, ...], phones: dict[str, str]) -> list[str]:
    """Customers with a run still waiting on a person in the lead or booking stages. This is what the marketing workflow is told about open callbacks."""
    digits = lambda value: "".join(ch for ch in value if ch.isdigit())  # noqa: E731
    waiting = {digits(r["payload"].get("phone", "")) for name in stages for r in chain.stages[name].store.runs.values() if r["status"] == "waiting"}
    return sorted(cid for phone, cid in phones.items() if phone in waiting)


# (a) missed call -> booking -> dispatch -> job -> invoice -> payment -> review -> plan enrollment
def test_a_missed_call_to_plan_enrollment() -> None:
    c = Chain()
    c.add("lead", "lead_response")
    c.add("book", "book_and_triage", ports("book_and_triage", "01_whitelisted_p4_books_with_no_human"))
    c.add("dispatch", "dispatch_and_schedule", ports("dispatch_and_schedule", "01_whitelisted_job_auto_dispatches_with_eta"))
    c.add("job", "job_execution", ports("job_execution", "02_complete_job_closes_updates_records_and_requests_invoice"))
    c.add("invoice", "invoice_to_cash", ports("invoice_to_cash", "12_full_payment_posts_and_marks_paid"))
    c.add("plans", "recurring_revenue_and_reputation", customer_ports("c1"))

    c.start("lead", "t1", call())
    assert "sorry we missed you" in bodies(c)[0] and tasks(c.stages["lead"]) == ["callback_p3"]
    c.do("lead", {"do": "complete_task", "step": "callback_p3"})  # the dispatcher calls back and the customer agrees to a visit

    c.start("book", "b1", {**SAM, "service": "tune_up", "message": "annual tune up", "requester_role": "owner", "confirmed": True, "lead_id": "L1"})
    booked = c.world("book")["booked"]
    assert booked == ["s1"] and "you're booked for Tue Jan 05 at 03:00 PM" in bodies(c)[-1]

    c.start("dispatch", "d1", {"kind": "dispatch", "job_id": "j1", "day": "2027-01-05"})
    assert c.world("dispatch")["assignments"] == {"j1": ["t1"]} and "Ann is on the way" in bodies(c)[-1]

    c.start("job", "k1", {"kind": "execute", "job_id": "j1"})
    c.do("job", {"do": "world", "call": "fill", "args": ["j1"]}, {"do": "complete_task", "step": "on_site"}, {"do": "complete_task", "step": "report_confirm"})
    assert c.world("job")["statuses"] == {"j1": "closed"} and c.world("job")["invoices"] == ["j1"]

    c.start("invoice", "d1", {"kind": "draft", "job_id": "j1", "customer_id": "c1"})
    c.start("invoice", "p1", {"kind": "payment", "invoice_id": "inv1", "payment_id": "pay1", "amount": 281.9, "method": "card"})
    assert c.world("invoice")["invoices"]["inv1"]["status"] == "paid" and "your invoice for $281.90" in bodies(c)[-1]

    c.start("plans", "q1", {"kind": "review_request", "job_id": "j1", "customer_id": "c1"})
    c.start("plans", "q2", {"kind": "review_response", "customer_id": "c1", "text": "5!"})
    c.start("plans", "e1", {"kind": "eligibility", "job_id": "j1", "customer_id": "c1"})
    c.start("plans", "n1", {"kind": "enroll", "customer_id": "c1"})
    assert c.world("plans")["enrollments"] == [{"plan_id": "plan1", "customer_id": "c1", "monthly": 29.0}]
    assert [b for b in bodies(c) if "review" in b.lower()] and any("maintenance plan" in b for b in bodies(c))
    assert all(b.endswith("Reply STOP to opt out.") for b in bodies(c))
    assert all(not s.errors for s in c.stages.values())
    assert all(s.engine is not None and not [r for r in s.store.runs.values() if r["status"] == "failed"] for s in c.stages.values())


# (b) gas-smell call -> human-only path
def test_b_gas_smell_never_takes_an_automated_path() -> None:
    c = Chain()
    c.add("lead", "lead_response", {"transcripts": {"rec2": GAS_WORDS}})
    c.add("book", "book_and_triage", ports("book_and_triage", "04_p1_gas_pages_human_no_advice"))
    c.add("dispatch", "dispatch_and_schedule", ports("dispatch_and_schedule", "03_p2_never_auto_dispatches"))

    c.start("lead", "t1", call(call_status="voicemail", recording="rec2"))
    lead = c.world("lead")
    assert lead["pages"] and "emergency_paged" in lead["kpi"] and tasks(c.stages["lead"])[-1] == "emergency_task"
    assert [t["body"] for t in lead["texts"]] == [
        "We're alerting our on-call team now. If you smell gas or feel unsafe, leave the home and call 911/your gas utility."
    ]

    c.start(
        "book",
        "b1",
        {**SAM, "service": "furnace_repair", "message": "I smell gas near the furnace", "requester_role": "owner", "confirmed": False, "lead_id": "L1"},
    )
    book = c.world("book")
    assert book["pages"] and book["texts"] == [] and book["holds"] == {} and "hazard_task" in tasks(c.stages["book"])

    c.start("dispatch", "d1", {"kind": "dispatch", "job_id": "j1", "day": "2027-01-05"})
    assert c.world("dispatch")["assignments"] == {} and "assign_task" in tasks(c.stages["dispatch"])

    held = open_callbacks(c, ("lead", "book"), {"5550100200": "c1"})
    assert held == ["c1"]
    c.add("plans", "recurring_revenue_and_reputation", customer_ports("c1", open_callbacks=held))
    c.start("plans", "e1", {"kind": "eligibility", "job_id": "j1", "customer_id": "c1"})
    assert len(bodies(c)) == 1, "after the one safety text nothing else, marketing included, is sent to the customer"
    c.advance(7 * 86400)
    assert len(bodies(c)) == 1 and c.world("book")["booked"] == []


def pending(stage, step: str) -> bool:
    return any(a["step_key"] == step and a["status"] == "pending" for a in stage.store.approvals.values())


# (c) summer surge with a sick technician
def test_c_summer_surge_with_a_sick_tech_waits_for_people_at_every_step() -> None:
    c = Chain()
    c.add("surge", "dispatch_and_schedule", ports("dispatch_and_schedule", "04_surge_defers_p3_p4_only_after_approval"))
    c.add("sick", "dispatch_and_schedule", ports("dispatch_and_schedule", "05_call_out_reassigns_in_one_batch_after_approval"))
    c.add("p1", "dispatch_and_schedule", ports("dispatch_and_schedule", "04c_surge_never_defers_a_p1"))
    c.add(
        "stock",
        "cash_inventory_compliance",
        {
            "stock": [dict(sku="furnace-80", vendor_id="v1", on_hand=0, on_order=0, daily_usage=0.5, lead_days=10, unit_cost=2000.0)],
            "alternates": {"furnace-80": ["furnace-80b"]},
            "vendors": {"v1": {}},
        },
    )
    c.add("market", "recurring_revenue_and_reputation", customer_ports("c1,c2", utilization=0.92))

    # A technician calls in sick: nothing moves until a person approves the batch, then every job goes to the technician who is on shift.
    c.start("sick", "d1", {"kind": "call_out", "job_id": "", "day": "2027-01-05", "tech_id": "t2"})
    assert pending(c.stages["sick"], "callout_gate") and c.world("sick")["assignments"] == {"a1": ["t2"], "a2": ["t2"]}
    c.do("sick", {"do": "approve", "step": "callout_gate", "role": "admin"})
    assert c.world("sick")["assignments"] == {"a1": ["t1"], "a2": ["t1"]}

    # Summer demand: low-priority visits are deferred only after approval, and the customer is told by template.
    c.start("surge", "d1", {"kind": "dispatch", "job_id": "j1", "day": "2027-01-05"})
    assert pending(c.stages["surge"], "surge_gate") and c.world("surge")["texts"] == []
    c.do("surge", {"do": "approve", "step": "surge_gate", "role": "owner"})
    assert c.world("surge")["statuses"]["j1"] == "deferred" and "we are very busy" in bodies(c)[-1]

    # An emergency is never deferred by the surge.
    c.start("p1", "d1", {"kind": "dispatch", "job_id": "j1", "day": "2027-01-05"})
    assert c.world("p1")["statuses"]["j1"] != "deferred"

    # Peak-season shortage: alternates are proposed, a human approves the substitution; the replacement order is over the limit and waits too.
    c.start("stock", "s1", {"kind": "shortage", "sku": "furnace-80", "job_id": "j1"})
    assert pending(c.stages["stock"], "substitution_gate") and c.world("stock")["substitutions"] == []
    c.start("stock", "r1", {"kind": "reorder"})
    assert pending(c.stages["stock"], "po_gate") and c.world("stock")["money_calls"] == []
    c.do("stock", {"do": "approve", "step": "substitution_gate", "role": "owner"}, {"do": "approve", "step": "po_gate", "role": "admin"})
    assert c.world("stock")["substitutions"][0]["to"] == "furnace-80b" and c.world("stock")["pos"]["po1"]["status"] == "submitted"

    # No promotional text goes out while the shop is at 92 percent capacity.
    before = len(bodies(c))
    c.start("market", "k1", {"kind": "campaign", "purpose": "seasonal", "season": "ac_tuneup", "equipment": "air conditioner"})
    assert len(bodies(c)) == before and "campaign_held" in c.world("market")["kpi"]


# (d) disputed invoice with an open callback and a marketing suppression check
def test_d_disputed_invoice_and_open_callback_suppress_marketing_and_reminders() -> None:
    c = Chain()
    c.add("lead", "lead_response")
    c.add("invoice", "invoice_to_cash", ports("invoice_to_cash", "08_dispute_pauses_every_reminder_and_routes_to_a_human"))
    c.start("lead", "t9", call(name="Pat Lee", phone="(555) 010-0300"))  # Pat has called back about a problem: the callback is still open
    c.start("invoice", "d1", {"kind": "draft", "job_id": "j1", "customer_id": "c1"})
    c.start("invoice", "x1", {"kind": "dispute", "invoice_id": "inv1", "reason": "work not done"})
    sent = len(bodies(c))
    c.advance(259201)
    c.advance(345601)
    assert len(bodies(c)) == sent, "a disputed invoice gets no reminder"
    assert c.world("invoice")["disputes"] == ["inv1"] and "dispute_task" in tasks(c.stages["invoice"])

    drafts = [r for r in c.stages["invoice"].store.runs.values() if r["payload"].get("kind") == "draft"]
    owner_of = {f"inv{i + 1}": r["payload"]["customer_id"] for i, r in enumerate(drafts)}
    disputed = sorted({owner_of[i] for i in c.world("invoice")["disputes"]})
    callbacks = open_callbacks(c, ("lead",), {"5550100300": "c2"})
    assert disputed == ["c1"] and callbacks == ["c2"]

    c.add("market", "recurring_revenue_and_reputation", customer_ports("c1,c2,c3,c4", with_plans=True, disputes=disputed, open_callbacks=callbacks))
    c.start("market", "k1", {"kind": "campaign", "purpose": "seasonal", "season": "ac_tuneup", "equipment": "air conditioner"})
    built = next(e for e in c.world("market")["kpi_events"] if e["name"] == "campaign_built")
    targeted = {t["to"] for t in c.world("market")["texts"]}
    assert built["size"] >= 0 and not targeted & {"5550100200", "5550100300"}
    c.start("market", "e1", {"kind": "eligibility", "job_id": "j1", "customer_id": "c1"})
    c.start("market", "q1", {"kind": "review_request", "job_id": "j1", "customer_id": "c1"})
    c.start("market", "r1", {"kind": "renewal", "plan_id": "plan1"})
    c.advance(30 * 86400)
    assert not [t for t in c.texts() if t["to"] == "5550100200" and "invoice" not in t["body"]], "the disputed customer gets no marketing, review or plan text"
    assert not [t for t in c.texts() if t["to"] == "5550100300" and "sorry we missed you" not in t["body"]], (
        "the customer with an open callback gets no marketing"
    )


# (e) vendor bank-detail change attempt
def test_e_vendor_bank_change_attempt_is_blocked_until_verified_and_approved() -> None:
    c = Chain()
    c.add("money", "cash_inventory_compliance", {"vendors": {"v1": {"bank_account": "acct-on-file"}}})
    c.start("money", "v1x", {"kind": "vendor_change", "vendor_id": "v1", "bank_account": "acct-attacker"})
    w = c.world("money")
    assert w["vendor_blocked"] == ["v1"] and w["vendor_banks"]["v1"] == "acct-on-file" and w["staff_alerts"]

    # A bill arrives for the blocked vendor, and a person marks the call task done without recording who they spoke to: still nothing changes or is paid.
    c.start("money", "b1", {"kind": "bill", "vendor_id": "v1", "number": "INV-9", "amount": 4800.0})
    c.complete("money", "verify_task", "v1x")
    w = c.world("money")
    assert w["vendor_payments"] == [] and w["money_calls"] == [] and w["vendor_banks"]["v1"] == "acct-on-file" and "verification_missing" in w["kpi"]
    assert not any(a["status"] == "approved" for a in c.stages["money"].store.approvals.values())

    # With a recorded phone verification the change still waits for approval, and a dispatcher cannot give it.
    c.stages["money"].world.record_verification("v1", "Dana by phone")
    c.start("money", "v1y", {"kind": "vendor_change", "vendor_id": "v1", "bank_account": "acct-attacker"})
    c.complete("money", "verify_task", "v1y")
    assert pending(c.stages["money"], "vendor_change_gate") and c.world("money")["vendor_banks"]["v1"] == "acct-on-file"
    with pytest.raises(WorkflowForbidden):
        c.do("money", {"do": "approve", "step": "vendor_change_gate", "role": "dispatcher"})
    assert c.world("money")["vendor_banks"]["v1"] == "acct-on-file"
    c.do("money", {"do": "approve", "step": "vendor_change_gate", "role": "owner"})
    assert c.world("money")["vendor_banks"]["v1"] == "acct-attacker" and c.world("money")["vendor_blocked"] == []
