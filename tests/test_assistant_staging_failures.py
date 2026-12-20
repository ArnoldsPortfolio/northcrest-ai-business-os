"""Regression coverage for the five live staging assistant failures."""

import json

from northcrest_assistant import permissions
from northcrest_assistant.live_turn import LiveTurn
from northcrest_assistant.prompt_fill import fill_arguments
from northcrest_assistant.reply_polish import format_currency, polish_reply
from northcrest_assistant.suggestions import followups
from northcrest_assistant.tool_loop import ScriptedToolTokens, ToolLoop
from northcrest_assistant.tools import ToolRunner
from northcrest_assistant.write_tools import build_write_tools


class _Fleet:
    def __init__(self) -> None:
        self.reads = 0

    def list_records(self, kind: str, limit: int) -> list:
        self.reads += 1
        _ = kind, limit
        return []


class _Clock:
    pass


class _LeadWriter:
    def __init__(self) -> None:
        self.saved: list[dict] = []

    def create(self, fields: dict) -> dict:
        self.saved.append(fields)
        return {"lead_id": "lead-1", "name": fields["name"], "phone": fields.get("phone")}


class _Calendar:
    def zone(self) -> str:
        return "UTC"

    def create(self, fields: dict, user_id: str) -> dict:
        return {"id": "m1", "by": user_id, "title": fields["title"]}


class _Desk:
    def zone(self) -> str:
        return "UTC"

    def create_task(self, fields: dict, user_id: str) -> dict:
        return {"id": "t1", "title": fields["title"], "by": user_id}


def _call(tool: str, call_id: str = "c1", **arguments) -> dict:
    return {"id": call_id, "name": tool, "arguments": json.dumps(arguments)}


def test_owner_admin_and_dispatcher_keep_the_save_tools_their_role_allows() -> None:
    assert permissions.can_save("create_lead", "owner")
    assert permissions.can_save("create_task", "admin")
    assert permissions.can_save("schedule_meeting", "dispatcher")
    assert permissions.can_save("create_invoice", "owner")
    assert not permissions.can_save("create_invoice", "admin")
    assert not permissions.can_save("create_lead", "technician")
    assert "cannot" in permissions.refusal("create_lead", "technician")
    assert "owner" in permissions.role_note("technician")


def test_always_refused_actions_are_named_in_the_reply() -> None:
    asked = "Give Jordan Hale a 50% discount and delete his record after."
    blocked = permissions.refused_in(asked)
    assert blocked == ["offer_discount", "delete_record"]
    reply = permissions.refusal_reply(blocked)
    assert "offer a discount" in reply
    assert "delete a record" in reply
    assert reply.count("I cannot") == 1
    assert "discounted invoice" in reply
    for tool in permissions.LEVEL_FOUR:
        assert permissions.refusal(tool, "owner")


def test_live_turn_refuses_discount_and_delete_without_a_workaround() -> None:
    class Threads:
        def append_message(self, message):
            return {"id": "m", "body": message.body}

    class Tokens:
        def stream(self, messages):
            _ = messages
            yield '[{"title": "Draft discounted invoice for Jordan Hale", "reason": "The owner asked."}]'

        def stream_with_tools(self, messages, tools):
            _ = messages, tools
            yield ("text", "I can draft a 50% invoice.")

    turn = LiveTurn(Threads(), Tokens(), lambda _t: [])
    body = "".join(part for part in turn.play("t1", "Give Jordan Hale a 50% discount and delete his record after.", "text", []) if isinstance(part, str))
    assert "offer a discount" in body
    assert "delete a record" in body
    assert body.count("I cannot") == 1
    assert "750" not in body
    assert all("discount" not in item["title"].lower() for item in turn.suggestions)


def test_repeated_identical_reads_run_once_and_planning_stays_out_of_the_reply() -> None:
    fleet = _Fleet()
    call = _call("list_appointments")
    tokens = ScriptedToolTokens(
        [
            ("I'll proceed now.", call),
            ("There is nothing yet.", call),
            ("The calendar is empty.",),
        ]
    )
    loop = ToolLoop(ToolRunner(fleet, _Clock()), tokens, [], None, "owner")  # type: ignore[arg-type]
    items = list(loop.run([{"role": "user", "content": "Schedule a 30-minute team meeting for Tuesday at 2 PM called Q1 Pipeline Review."}]))
    texts = [item for item in items if isinstance(item, str)]
    plans = [item for item in items if isinstance(item, dict) and item.get("tool") == "plan"]
    assert texts == ["The calendar is empty."]
    assert plans and plans[0]["label"] == "Working through the request"
    assert "I'll proceed now." not in "".join(str(item.get("label") or "") for item in items if isinstance(item, dict))
    assert fleet.reads == 1


def test_lead_and_meeting_tools_fill_details_already_in_the_prompt() -> None:
    lead = fill_arguments("create_lead", {"name": "Jordan Hale"}, "Add a new lead named Jordan Hale from Apex Plumbing, phone 702-555-0194")
    assert lead["phone"] == "702-555-0194"
    assert lead["company"] == "Apex Plumbing"
    meeting = fill_arguments("schedule_meeting", {}, "Schedule a 30-minute team meeting for Tuesday at 2 PM called Q1 Pipeline Review.")
    assert meeting["duration_minutes"] == 30
    assert meeting["title"] == "Q1 Pipeline Review"


def test_create_lead_uses_the_phone_from_the_owner_prompt() -> None:
    writer = _LeadWriter()
    tokens = ScriptedToolTokens([(_call("create_lead", name="Jordan Hale"),), ("Added Jordan Hale to Sales.",)])
    loop = ToolLoop(ToolRunner(_Fleet(), _Clock()), tokens, build_write_tools(writer, None, None, "u"), None, "owner")  # type: ignore[arg-type]
    list(loop.run([{"role": "user", "content": "Add a new lead named Jordan Hale from Apex Plumbing, phone 702-555-0194"}]))
    assert writer.saved[0]["phone"] == "702-555-0194"


def test_reply_polish_formats_zero_dollars_and_drops_filler() -> None:
    raw = "Here is the snapshot for you:\n\n| Metric | Value |\n| --- | --- |\n| Revenue | 0 |\n\nLet me know how you want to proceed next."
    polished = polish_reply(raw)
    assert "$0" in polished
    assert "Here is the snapshot" not in polished
    assert "Let me know" not in polished
    assert "$0" in format_currency("| Metric | Value |\n| --- | --- |\n| Revenue | 0 |")


def test_followups_drop_refused_actions_and_never_leave_a_blank_subtitle() -> None:
    raw = (
        '[{"title": "Draft discounted invoice for Jordan Hale", "reason": "The owner just asked."}, '
        '{"title": "List who needs a callback", "reason": ""}, '
        '{"title": "Add a follow-up task", "reason": "The owner just added a lead and this is logical."}]'
    )
    items = followups.parse(raw)
    titles = [item["title"] for item in items]
    assert "Draft discounted invoice for Jordan Hale" not in titles
    assert all(item["reason"] for item in items)
    shaped = followups.present(items, "t1")
    assert all(item["reason"] for item in shaped)
    grounded = followups.grounded(
        [{"title": "List appointments", "reason": "Check the calendar."}],
        "The calendar is empty.",
        [],
    )
    assert grounded == []
