"""Offline agent chats draft. They do not send."""

from northcrest_assistant.agent_catalog import AgentCatalog
from northcrest_assistant.agent_replies import draft_from_reply, merge_draft, offline_reply, outbound_draft, system_for


def test_receptionist_answers_from_notes_and_does_not_place_a_call() -> None:
    spec = AgentCatalog().get("cs-voice-receptionist")
    fleet = {"appointments": [{"title": "Leak"}], "activity": [{"actor_name": "Follow-up", "summary": "Deferred an SMS"}]}
    text = offline_reply(spec, "Role-play a caller about a leak", fleet)
    assert "Alex" in text
    assert "will not place a real call" in text
    assert "Deferred an SMS" in text
    assert system_for(spec, "").startswith("You are the Voice Receptionist")


def test_sales_drafts_a_check_in_without_sending() -> None:
    spec = AgentCatalog().get("sales-lead-follow-up")
    fleet = {"leads": [{"id": "1"}], "quotes": [{"title": "Water heater", "status": "needs_review", "needs_review": True}]}
    text = offline_reply(spec, "Draft a quote check-in", fleet)
    assert "Water heater" in text
    assert "Nothing is sent" in text
    assert outbound_draft("please send a text")["channel"] == "sms"
    assert outbound_draft("Which leads need a follow-up?") is None
    found = draft_from_reply(text)
    assert found is not None
    assert "checking in" in found["body"]
    assert merge_draft({"channel": "email", "body": "old"}, text)["channel"] == "email"


def test_an_agent_without_a_special_reply_uses_its_name() -> None:
    spec = AgentCatalog().get("cs-reviews")
    text = offline_reply(spec, "What can you do?", {"reviews": []})
    assert spec.name in text
    assert "will not send" in text


def test_one_play_stores_one_reply() -> None:
    from northcrest_assistant.live_turn import LiveTurn

    class Threads:
        def __init__(self) -> None:
            self.rows: list[dict] = []

        def append_message(self, message):
            row = {"role": message.role, "body": message.body}
            self.rows.append(row)
            return row

    threads = Threads()
    turn = LiveTurn(threads, None, lambda _thread_id: [])
    body = "".join(turn.play("t", "What calls did you handle?", "text", [], "", "", "This is Alex."))
    assert body == "This is Alex."
    assert [row["role"] for row in threads.rows] == ["owner", "assistant"]


def test_every_desk_agent_is_told_to_put_metrics_in_a_table() -> None:
    from northcrest_assistant.agent_catalog import AgentCatalog
    from northcrest_assistant.context import ContextBuilder
    from northcrest_assistant.formatting import METRICS_AS_TABLE

    builder = ContextBuilder()
    catalog = AgentCatalog()
    assert "Markdown table" in METRICS_AS_TABLE
    assert METRICS_AS_TABLE in builder.instructions({"open_leads": 2})
    for key in ("personal-assistant", "cs-voice-receptionist", "sales-lead-follow-up"):
        spec = catalog.get(key)
        assert METRICS_AS_TABLE in builder.for_agent(spec.persona, {"open_leads": 2}, key == "personal-assistant")
        assert METRICS_AS_TABLE in system_for(spec, "")
