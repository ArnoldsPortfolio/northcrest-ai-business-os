import json

from northcrest_assistant import permissions
from northcrest_assistant.tool_loop import ScriptedToolTokens, ToolLoop
from northcrest_assistant.tools import ToolRunner
from northcrest_assistant.write_tools import build_write_tools


class _Calendar:
    def zone(self) -> str:
        return "UTC"

    def create(self, fields: dict, user_id: str) -> dict:
        return {"id": "m1"}


def _call(**arguments) -> dict:
    return {"id": "c1", "name": "schedule_meeting", "arguments": json.dumps(arguments)}


def _loop(role: str, sink: list) -> tuple[ToolLoop, ScriptedToolTokens]:
    tokens = ScriptedToolTokens([(_call(title="Review", starts_at="2026-12-18T09:00:00"),), ("ok",)])
    writers = build_write_tools(None, _Calendar(), None, "u")
    return ToolLoop(ToolRunner(object(), object()), tokens, writers, sink.append, role), tokens  # type: ignore[arg-type]


def test_every_chat_save_tool_has_a_policy() -> None:
    for tool in build_write_tools(object(), object(), object(), "u"):
        assert permissions.policy_for(tool.spec.name) is not None, tool.spec.name


def test_level_four_and_unknown_tools_are_refused() -> None:
    assert "owner's own decision" in permissions.refusal("issue_refund", "owner")
    assert "not allowed" in permissions.refusal("made_up", "owner")
    assert permissions.refusal("create_task", "owner") == ""
    assert "owner" in permissions.refusal("create_task", "member")


def test_a_save_is_written_to_the_ledger() -> None:
    sink: list = []
    loop, _ = _loop("owner", sink)
    list(loop.run([]))
    assert len(sink) == 1
    assert sink[0]["state"] == "completed" and sink[0]["level"] == 3 and sink[0]["approval"] == "owner_request"
    assert sink[0]["summary"].endswith("Review")


def test_a_refused_role_never_reaches_the_writer_and_is_logged() -> None:
    sink: list = []
    loop, tokens = _loop("member", sink)
    items = list(loop.run([]))
    assert [i["state"] for i in items if isinstance(i, dict)] == ["active", "failed"]
    assert sink[0]["state"] == "rejected" and sink[0]["approval"] == "blocked"
    assert "scheduled" not in tokens.seen[1][-1]["content"]


def test_a_broken_ledger_does_not_stop_the_save() -> None:
    def broken(entry: dict) -> None:
        raise RuntimeError("down")

    tokens = ScriptedToolTokens([(_call(title="Review", starts_at="2026-12-18T09:00:00"),), ("ok",)])
    loop = ToolLoop(ToolRunner(object(), object()), tokens, build_write_tools(None, _Calendar(), None, "u"), broken)  # type: ignore[arg-type]
    assert [i["state"] for i in loop.run([]) if isinstance(i, dict)] == ["active", "done"]


def test_the_same_save_twice_in_a_row_runs_once() -> None:
    ran: list[dict] = []

    class _Counting(_Calendar):
        def create(self, fields: dict, user_id: str) -> dict:
            ran.append(fields)
            return {"id": "m1"}

    saved: dict[str, dict] = {}

    def audit(entry: dict) -> None:
        if entry["state"] == "completed":
            saved[entry["key"]] = entry["result"]

    def build() -> ToolLoop:
        tokens = ScriptedToolTokens([(_call(title="Review", starts_at="2026-12-18T09:00:00"),), ("ok",)])
        return ToolLoop(ToolRunner(object(), object()), tokens, build_write_tools(None, _Counting(), None, "u"), audit, "owner", saved.get)  # type: ignore[arg-type]

    list(build().run([]))
    items = list(build().run([]))
    assert len(ran) == 1
    assert [i["state"] for i in items if isinstance(i, dict)] == ["active", "done"]


def test_add_vendor_is_a_level_two_owner_tool() -> None:
    assert permissions.policy_for("add_vendor").level == 2
    assert permissions.refusal("add_vendor", "owner") == ""


def test_what_can_you_do_lists_only_the_tools_the_agent_has() -> None:
    from northcrest_assistant.write_tools import rules_for

    tools = build_write_tools(None, _Calendar(), None, "u")
    text = rules_for(tools, "Now.")
    assert "schedule a meeting" in text and "draft invoice" not in text
    assert "never change prices" in text
    assert rules_for([], "") == ""
