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
    body = "".join(part for part in turn.play("t", "What calls did you handle?", "text", [], "", "", "This is Alex.") if isinstance(part, str))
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


def test_personal_assistant_gets_the_executive_prompt_with_the_hard_limits_after_it() -> None:
    from northcrest_assistant.agent_prompts import PERSONAL_ASSISTANT_LIMITS, PERSONAL_ASSISTANT_PROMPT
    from northcrest_assistant.context import ContextBuilder
    from northcrest_assistant.formatting import METRICS_AS_TABLE

    text = ContextBuilder().instructions({"open_leads": 2}, policy_prompt="POLICY FIRST", personality="Warm and brief.")
    assert PERSONAL_ASSISTANT_PROMPT.startswith("SYSTEM PROMPT: AUTONOMOUS EXECUTIVE PERSONAL ASSISTANT AGENT")
    assert PERSONAL_ASSISTANT_PROMPT.rstrip().endswith("business growth, and leadership.")
    assert "15. FINAL MISSION" in PERSONAL_ASSISTANT_PROMPT
    order = [text.index(part) for part in ("POLICY FIRST", "1. IDENTITY", PERSONAL_ASSISTANT_LIMITS, METRICS_AS_TABLE, "Warm and brief.", '{"open_leads": 2}')]
    assert order == sorted(order)
    assert "Do not send messages, change prices, book work, refund money, or edit settings." in text
    assert "BUSINESS INTELLIGENCE & EXECUTIVE SALES ASSISTANT" not in text


def test_sales_agent_gets_the_sales_intelligence_prompt_and_the_receptionist_does_not() -> None:
    from northcrest_assistant.agent_prompts import SALES_AGENT_LIMITS, SALES_AGENT_PROMPT
    from northcrest_assistant.context import ContextBuilder
    from northcrest_assistant.formatting import METRICS_AS_TABLE

    catalog = AgentCatalog()
    sales = catalog.get("sales-lead-follow-up")
    assert SALES_AGENT_PROMPT.startswith("SYSTEM PROMPT: BUSINESS INTELLIGENCE & EXECUTIVE SALES ASSISTANT")
    assert SALES_AGENT_PROMPT.rstrip().endswith("operate more intelligently, efficiently, and profitably.")
    assert sales.persona == f"{SALES_AGENT_PROMPT}\n\n{SALES_AGENT_LIMITS}"
    text = ContextBuilder().for_agent(sales.persona, {"open_leads": 2}, False, "POLICY FIRST")
    assert text.index("POLICY FIRST") < text.index("1. IDENTITY AND ROLE") < text.index(SALES_AGENT_LIMITS) < text.index(METRICS_AS_TABLE)
    assert "Do not send messages, change prices" in text
    receptionist = catalog.get("cs-voice-receptionist").persona
    assert receptionist.startswith("You are the Voice Receptionist")
    assert "BUSINESS INTELLIGENCE" not in receptionist


def test_every_agent_is_told_to_start_a_tapped_suggestion_and_the_mock_starts_it() -> None:
    from northcrest_assistant.agent_catalog import AgentCatalog
    from northcrest_assistant.context import ContextBuilder
    from northcrest_assistant.formatting import START_ON_SUGGESTION
    from northcrest_assistant.mock_replies import MockReplyWriter

    assert "go-ahead" in START_ON_SUGGESTION
    catalog = AgentCatalog()
    assert START_ON_SUGGESTION in ContextBuilder().instructions({"open_leads": 2})
    sales = catalog.get("sales-lead-follow-up")
    assert START_ON_SUGGESTION in ContextBuilder().for_agent(sales.persona, {}, False)
    assert START_ON_SUGGESTION in system_for(catalog.get("cs-voice-receptionist"), "")
    fleet = {"counts": {"leads": 2, "quotes_waiting": 1, "open_jobs": 1, "open_escalations": 0}}
    reply = MockReplyWriter().write("Start now: Review quote waiting for approval", fleet)
    assert reply.startswith("Started: Review quote waiting for approval.")
    assert "Nothing was sent or changed." in reply
    assert "You asked" not in reply
    assert "You asked" in MockReplyWriter().write("How many leads?", fleet)


def test_next_steps_follow_the_topic_of_the_conversation():
    from decimal import Decimal

    from northcrest_assistant.suggestions.chat_steps import ChatNextSteps

    fleet = {
        "quotes": [{"id": "q1", "title": "Water heater", "needs_review": True, "total_amount": "6800"}],
        "invoices": [{"id": "i1", "status": "open", "balance_amount": "420"}],
        "leads": [{"id": "l1", "status": "open", "problem": "Leak"}],
    }
    steps = ChatNextSteps(limit=3)
    plain = [item.rule_key for item in steps.propose(fleet, "t1")]
    about_invoices = [item.rule_key for item in steps.propose(fleet, "t1", "Which invoice is overdue? The unpaid balance matters.")]
    assert plain[0] == "quote_needs_review"
    assert about_invoices[0] == "invoice_unpaid"
    assert Decimal("0") < steps.propose(fleet, "t1", "invoice")[0].score  # stored score is untouched by topic


def test_followups_come_from_the_conversation_and_skip_asked_tasks():
    from northcrest_assistant.suggestions import followups

    raw = (
        'Sure: [{"title": "Draft invoice reminder", "reason": "The 420 balance is open."}, '
        '{"title": "Which leads called?", "reason": "x"}, {"title": "", "reason": "y"}]'
    )
    items = followups.parse(raw, asked=["which leads called?"])
    assert [item["title"] for item in items] == ["Draft invoice reminder"]
    shaped = followups.present(items, "t1")[0]
    assert shaped["prompt"] == "Draft invoice reminder" and shaped["action_kind"] == "follow_up" and shaped["gate_kind"] == "none"
    assert followups.parse("not json at all") == []


def test_live_turn_uses_model_followups_and_falls_back_to_desk():
    from northcrest_assistant.live_turn import LiveTurn, TokenSource

    class Tokens(TokenSource):
        def __init__(self) -> None:
            self.calls = 0

        def stream(self, messages):
            self.calls += 1
            yield "Reply text." if self.calls == 1 else '[{"title": "Check the water heater quote", "reason": "It was just discussed."}]'

    class Threads:
        def append_message(self, message):
            return {"id": "m", "body": message.body}

    turn = LiveTurn(Threads(), Tokens(), lambda thread_id: [{"title": "desk", "action_kind": "open_quote_review"}])
    list(turn.play("t1", "Tell me about the quote", "text", []))
    assert [item["title"] for item in turn.suggestions] == ["Check the water heater quote"]
