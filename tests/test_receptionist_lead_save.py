"""A call's details reach the CRM once, with the same shape the Gather script saves, and a failed save is never spoken as saved."""

from northcrest_sales.receptionist.lead_sink import MemoryLeadSink, build_lead
from northcrest_sales.receptionist.session import CallSession


def _session(sink, **extra) -> CallSession:
    session = CallSession("tenant-1", lead_sink=sink, call_sid="CA1", from_number="+13035550123", **extra)
    session.slots.apply(
        {
            "problem_summary": "furnace blowing cold air",
            "trade": "heating",
            "caller_name": "Dana Reyes",
            "street_address": "42 Maple Street 80301",
            "zip_or_area": "80301",
        }
    )
    return session


def test_a_take_message_saves_one_lead_with_the_collected_details():
    sink = MemoryLeadSink()
    session = _session(sink)
    session.slots.apply({"caller_confirmed": "yes"})
    first = session.run_tool("take_message", {"reason": "callback", "summary": "x", "callback_number": ""})
    again = session.run_tool("take_message", {"reason": "callback", "summary": "x", "callback_number": ""})
    assert first["lead_saved"] is True and again["lead_saved"] is True
    assert list(sink.leads) == ["call:CA1"]
    lead = sink.leads["call:CA1"]
    assert lead["name"] == "Dana Reyes" and lead["phone"] == "+13035550123" and lead["postal_code"] == "80301"
    assert "heating: furnace blowing cold air" in lead["problem"] and "Where: 42 Maple Street 80301" in lead["problem"]
    assert "did not confirm" not in lead["problem"]


def test_an_unconfirmed_call_is_marked_for_the_callback():
    lead = build_lead("CA2", "+13035550123", _session(MemoryLeadSink()).slots, urgent=False, confirmed=False)
    assert "did not confirm" in lead["problem"]


def test_a_failed_save_is_reported_as_failed_so_no_one_says_it_was_saved():
    session = _session(MemoryLeadSink(ok=False))
    result = session.run_tool("take_message", {"reason": "callback", "summary": "x", "callback_number": ""})
    assert result["saved"] is False and result["status"] == "save_failed" and result["lead_saved"] is False


def test_a_failed_save_can_be_tried_again():
    sink = MemoryLeadSink(ok=False)
    session = _session(sink)
    assert session.save_lead(True)["saved"] is False
    sink.ok = True
    assert session.save_lead(True)["saved"] is True


def test_an_emergency_call_saves_the_lead_as_urgent():
    session = _session(MemoryLeadSink())
    session.hear("I smell gas in the kitchen")
    assert session.emergency_active
    lead = build_lead("CA3", "+13035550123", session.slots, urgent=session.emergency_active, confirmed=True)
    assert lead["problem"].startswith("URGENT: ")
