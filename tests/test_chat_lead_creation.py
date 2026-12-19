from decimal import Decimal

from northcrest_assistant import lead_intake
from northcrest_assistant.tool_loop import ScriptedToolTokens, ToolLoop
from northcrest_assistant.tools import ToolRunner
from northcrest_assistant.write_tools import build_write_tools


class _Writer:
    def __init__(self) -> None:
        self.saved: list[dict] = []

    def create(self, fields: dict) -> dict:
        self.saved.append(fields)
        return {"lead_id": "lead-1", "contact_id": "contact-1", "name": fields["name"]}


class _Fleet:
    pass


class _Clock:
    pass


def _loop(rounds: list, writer: _Writer | None) -> tuple[ToolLoop, ScriptedToolTokens]:
    tokens = ScriptedToolTokens(rounds)
    return ToolLoop(ToolRunner(_Fleet(), _Clock()), tokens, build_write_tools(writer, None, None, "u")), tokens  # type: ignore[arg-type]


def _call(**arguments) -> dict:
    import json

    return {"id": "c1", "name": "create_lead", "arguments": json.dumps(arguments)}


def test_name_is_the_only_required_detail() -> None:
    fields, reason = lead_intake.clean_lead({"name": "  Dana   Fox "})
    assert reason == "" and fields["name"] == "Dana Fox" and fields["source"] == "assistant"
    assert lead_intake.clean_lead({"name": ""})[1]
    assert "call create_lead at once" in lead_intake.RULES
    assert "optional" in lead_intake.RULES


def test_bad_details_come_back_as_a_reason_to_ask_again() -> None:
    assert "email" in lead_intake.clean_lead({"name": "A", "email": "nope"})[1]
    assert "phone" in lead_intake.clean_lead({"name": "A", "phone": "12"})[1]
    assert "budget" in lead_intake.clean_lead({"name": "A", "budget": "lots"})[1]
    fields, _ = lead_intake.clean_lead({"name": "A", "budget": "$1,250", "company": "Fox Co", "need": "New furnace"})
    assert fields["budget"] == Decimal("1250.00")
    assert fields["problem"] == "New furnace Company: Fox Co."


def test_the_lead_is_created_straight_away_with_no_second_permission() -> None:
    writer = _Writer()
    loop, tokens = _loop([(_call(name="Dana Fox", phone="555-123-4567"),), ("Added Dana to the CRM.",)], writer)
    items = list(loop.run([{"role": "user", "content": "that's all I have"}]))
    assert [item["state"] for item in items if isinstance(item, dict)] == ["active", "done"]
    assert items[0]["label"] == "Adding the lead to the CRM"
    assert writer.saved[0]["name"] == "Dana Fox"
    assert '"created": true' in tokens.seen[1][-1]["content"]


def test_only_one_lead_is_made_per_turn() -> None:
    writer = _Writer()
    loop, _ = _loop([(_call(name="A B"), _call(name="C D")), ("ok",)], writer)
    states = [item["state"] for item in loop.run([]) if isinstance(item, dict)]
    assert states == ["active", "done", "active", "failed"]
    assert len(writer.saved) == 1


def test_a_bad_email_is_not_saved() -> None:
    writer = _Writer()
    loop, _ = _loop([(_call(name="A B", email="x"),), ("What is the right email?",)], writer)
    assert [item["state"] for item in loop.run([]) if isinstance(item, dict)] == ["active", "failed"]
    assert writer.saved == []


def test_no_lead_tool_without_a_writer() -> None:
    loop, _ = _loop([], None)
    assert "create_lead" not in [tool["function"]["name"] for tool in loop._tools()]
    writer_loop, _ = _loop([], _Writer())
    assert "create_lead" in [tool["function"]["name"] for tool in writer_loop._tools()]


def test_lead_talk_turns_off_the_card_proposals() -> None:
    assert lead_intake.in_lead_talk([], "Create a lead")
    assert lead_intake.in_lead_talk([{"role": "user", "content": "add a new lead"}], "Dana, 555-1234")
    assert not lead_intake.in_lead_talk([{"role": "user", "content": "hello"}], "add a contact")
