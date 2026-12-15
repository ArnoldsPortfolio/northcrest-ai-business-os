"""Offline agent chats draft. They do not send."""

from northcrest_assistant.agent_catalog import AgentCatalog
from northcrest_assistant.agent_replies import offline_reply, outbound_draft, system_for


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


def test_an_agent_without_a_special_reply_uses_its_name() -> None:
    spec = AgentCatalog().get("cs-reviews")
    text = offline_reply(spec, "What can you do?", {"reviews": []})
    assert spec.name in text
    assert "will not send" in text
