"""Owner-confirmed actions: the model proposes, nothing runs until the owner confirms."""

from contextlib import nullcontext
from datetime import datetime, timezone

import pytest
from northcrest_assistant import actions
from northcrest_assistant.action_service import NO_EMAIL, ActionService, present_action
from northcrest_assistant.errors import AssistantForbidden, AssistantRejected
from northcrest_assistant.tools import ToolRunner
from tests.assistant_fakes import FixedFleet

NOW = datetime(2026, 12, 17, 15, 0, tzinfo=timezone.utc)


class Store:
    def __init__(self, own_email: str = "owner@example.com") -> None:
        self.rows: dict[str, dict] = {}
        self.writes: list[tuple] = []
        self.own_email = own_email

    def insert(self, thread_id, kind, args, summary, created_by):
        row = {"id": f"a{len(self.rows)}", "thread_id": thread_id, "kind": kind, "args": args, "summary": summary, "status": "proposed", "result": {}}
        self.rows[row["id"]] = row
        return dict(row)

    def attempt(self):
        return nullcontext()

    def lock(self, action_id):
        return dict(self.rows[action_id]) if action_id in self.rows else None

    def finish(self, action_id, status, result):
        self.rows[action_id].update(status=status, result=result)
        return dict(self.rows[action_id])

    def add_contact(self, fields):
        self.writes.append(("contact", fields))

    def add_meeting(self, fields, created_by):
        self.writes.append(("meeting", fields))

    def add_task(self, fields, created_by):
        self.writes.append(("task", fields))

    def owner_email(self, user_id):
        return self.own_email


class Outbound:
    def __init__(self, sent: bool = True) -> None:
        self.sent, self.calls, self.own = sent, [], 0

    def confirm(self, role, channel, address, body, confirmed):
        self.calls.append(address)
        return {"sent": self.sent, "reason": "No consent is recorded for that channel. Nothing was sent."}

    def log_own(self, body):
        self.own += 1


class Mailer:
    def __init__(self) -> None:
        self.sent: list[tuple] = []

    def send(self, to, subject, body):
        self.sent.append((to, subject, body))


def propose(store: Store, kind: str, args: dict) -> str:
    cleaned = actions.clean(kind, args, NOW)
    assert cleaned is not None
    return store.insert("t1", kind, cleaned, actions.summary(kind, cleaned), "u1")["id"]


def test_parse_keeps_only_valid_actions_and_caps_the_batch():
    raw = (
        'Here: {"actions": ['
        '{"kind": "add_contact", "args": {"full_name": "Valerie Michaels", "email": "val@example.com"}},'
        '{"kind": "add_contact", "args": {"full_name": "No Good", "email": "not-an-email"}},'
        '{"kind": "create_meeting", "args": {"title": "Deal", "starts_at": "2026-12-18T13:00:00-05:00"}},'
        '{"kind": "create_meeting", "args": {"title": "No time"}},'
        '{"kind": "delete_everything", "args": {}}]}'
    )
    found = actions.parse(raw, NOW)
    assert [item["kind"] for item in found] == ["add_contact", "create_meeting"]
    assert found[1]["args"]["duration_minutes"] == 60
    assert actions.parse("no json here", NOW) == []
    many = '{"actions": [' + ",".join('{"kind": "create_task", "args": {"title": "t"}}' for _ in range(20)) + "]}"
    assert len(actions.parse(many, NOW)) == actions.MAX_PER_TURN


def test_plain_questions_skip_the_extra_model_call():
    assert not actions.wants_action("What should I look at today?")
    assert actions.wants_action("Add a contact named Valerie and schedule a meeting")


def test_nothing_is_written_until_confirm_and_confirm_runs_once():
    store = Store()
    service = ActionService(store, Outbound(), Mailer())
    action_id = propose(store, "add_contact", {"full_name": "Valerie Michaels", "email": "val@example.com"})
    assert store.writes == []
    first = service.confirm("owner", "u1", action_id)
    second = service.confirm("owner", "u1", action_id)
    assert first["status"] == "done" and second["status"] == "done"
    assert len(store.writes) == 1


def test_meeting_task_and_cancel():
    store = Store()
    service = ActionService(store, Outbound(), Mailer())
    meeting = propose(store, "create_meeting", {"title": "Deal with Val", "starts_at": "2026-12-18T13:00:00+00:00", "duration_minutes": 30})
    task = propose(store, "create_task", {"title": "Make proposal", "due_at": "2026-12-17T23:00:00+00:00"})
    skipped = propose(store, "create_task", {"title": "Skip me"})
    receipt = service.confirm("owner", "u1", meeting)
    service.confirm("owner", "u1", task)
    cancelled = service.cancel("owner", skipped)
    assert receipt["href"] == "/dispatch" and cancelled["status"] == "cancelled"
    assert [kind for kind, _ in store.writes] == ["meeting", "task"]
    assert store.writes[0][1]["ends_at"] - datetime.fromisoformat("2026-12-18T13:00:00+00:00") == actions.timedelta(minutes=30)


def test_each_role_confirms_only_what_its_role_covers():
    store = Store()
    task = propose(store, "create_task", {"title": "x"})
    mail = propose(store, "send_email", {"to": "", "subject": "s", "body": "b"})
    service = ActionService(store, Outbound(), Mailer())
    with pytest.raises(AssistantForbidden):
        service.confirm("technician", "u1", task)
    with pytest.raises(AssistantForbidden):
        service.confirm("dispatcher", "u1", mail)
    assert store.writes == []
    assert service.confirm("dispatcher", "u1", task)["status"] == "done"


def test_email_to_the_owner_needs_no_consent_and_others_do():
    store, mailer, outbound = Store(), Mailer(), Outbound(sent=False)
    service = ActionService(store, outbound, mailer)
    own = service.confirm("owner", "u1", propose(store, "send_email", {"to": "", "subject": "Week", "body": "Your week."}))
    assert own["status"] == "done" and mailer.sent == [("owner@example.com", "Week", "Your week.")] and outbound.own == 1
    other = service.confirm("owner", "u1", propose(store, "send_email", {"to": "cust@example.com", "subject": "Hi", "body": "Hello"}))
    assert other["status"] == "failed" and "No consent" in other["note"] and len(mailer.sent) == 1


def test_email_without_a_provider_says_so_and_sends_nothing():
    store = Store()
    receipt = ActionService(store, Outbound(), None).confirm("owner", "u1", propose(store, "send_email", {"to": "", "subject": "Week", "body": "Hi"}))
    assert receipt["status"] == "failed" and receipt["note"] == NO_EMAIL


def test_card_shows_what_will_be_written():
    store = Store()
    action_id = propose(store, "add_contact", {"full_name": "Valerie Michaels", "email": "val@example.com"})
    card = present_action(store.rows[action_id])
    assert card["summary"] == "Add contact Valerie Michaels" and card["details"] == {"Name": "Valerie Michaels", "Email": "val@example.com"}


def test_sales_summary_tool_defaults_to_this_month_and_rejects_bad_periods():
    class Clock:
        def now(self):
            return NOW

    runner = ToolRunner(FixedFleet(), Clock())
    month = runner.run("sales_summary", {})
    assert month["period"]["start"] == "2026-12-01" and month["revenue"] == "0"
    assert runner.run("sales_summary", {"start": "2025-01-01", "end": "2026-12-31"})["error"] == "bad_period"
    assert any(spec.name == "sales_summary" for spec in runner.definitions())


def test_live_turn_runs_what_the_owner_asked_for_at_once_and_none_for_a_question():
    import sys

    sys.path.insert(0, "tests")
    from northcrest_adapters.mock_model import MockModelAdapter
    from northcrest_assistant.clock import SystemClock
    from northcrest_assistant.graph import AssistantGraph
    from northcrest_assistant.service import AssistantService

    from assistant_fakes import MemorySuggestions, MemoryThreads

    class Tokens:
        def stream(self, messages):
            if messages[0]["content"].startswith("You turn the owner's message"):
                yield '{"actions": [{"kind": "add_contact", "args": {"full_name": "Valerie Michaels", "email": "val@example.com"}}]}'
            elif messages[0]["content"].startswith("You write the next three"):
                yield "[]"
            else:
                yield "Done, I lined that up."

    fleet, threads, suggestions = FixedFleet(), MemoryThreads(), MemorySuggestions()
    graph = AssistantGraph(model=MockModelAdapter(), fleet=fleet, threads=threads, suggestions=suggestions, tools=ToolRunner(fleet, SystemClock()))
    store = Store()
    service = AssistantService(
        graph=graph,
        threads=threads,
        suggestions=suggestions,
        mode="mock",
        model_name="m",
        voice_mode="push_to_talk",
        fleet=fleet,
        tokens=Tokens(),
        action_store=store,
        action_runner=ActionService(store, Outbound(), None),
    )
    opened = service.open_thread("owner", "user-1", "text")
    asked = service.send("owner", "user-1", opened["id"], "Add a contact named Valerie Michaels, val@example.com", "text")
    assert [card["summary"] for card in asked["actions"]] == ["Add contact Valerie Michaels"]
    assert asked["actions"][0]["status"] == "done" and [kind for kind, _ in store.writes] == ["contact"]
    question = service.send("owner", "user-1", opened["id"], "What should I look at today?", "text")
    assert question["actions"] == []
    other = service.open_thread("dispatcher", "user-9", "text")
    assert service.send("dispatcher", "user-9", other["id"], "Add a contact named X", "text")["actions"] == []


class BoundStore(Store):
    """Like the real store: each proposal carries a hash of what was shown, an expiry and a snooze."""

    def insert(self, thread_id, kind, args, summary, created_by):
        row = super().insert(thread_id, kind, args, summary, created_by)
        stored = self.rows[row["id"]]
        stored.update(payload_hash=actions.payload_hash(kind, args), expires_at="2999-01-01T00:00:00+00:00", deferred_until=None)
        return dict(stored)

    def revise(self, action_id, args, summary):
        row = self.rows[action_id]
        row.update(args=args, summary=summary, payload_hash=actions.payload_hash(row["kind"], args))
        return dict(row)

    def defer(self, action_id, hours):
        self.rows[action_id]["deferred_until"] = f"+{hours}h"
        return dict(self.rows[action_id])


def test_edit_and_approve_runs_the_edited_text_and_rebinds_approval():
    store = BoundStore()
    service = ActionService(store, Outbound(), Mailer())
    action_id = propose(store, "create_task", {"title": "Call Val", "due_at": ""})
    done = service.confirm("owner", "u1", action_id, {"title": "Call Val about the quote"})
    assert done["status"] == "done"
    assert store.writes == [("task", {"title": "Call Val about the quote", "due_at": None})]
    assert store.rows[action_id]["payload_hash"] == actions.payload_hash("create_task", store.rows[action_id]["args"])


def test_a_bad_edit_is_refused_and_nothing_runs():
    store = BoundStore()
    service = ActionService(store, Outbound(), Mailer())
    action_id = propose(store, "create_task", {"title": "Call Val"})
    with pytest.raises(AssistantRejected):
        service.confirm("owner", "u1", action_id, {"title": "   "})
    assert store.writes == [] and store.rows[action_id]["status"] == "proposed"


def test_an_expired_proposal_is_not_run():
    store = BoundStore()
    service = ActionService(store, Outbound(), Mailer())
    action_id = propose(store, "create_task", {"title": "Call Val"})
    store.rows[action_id]["expires_at"] = "2000-01-01T00:00:00+00:00"
    assert service.confirm("owner", "u1", action_id)["status"] == "expired"
    assert store.writes == []


def test_a_changed_payload_is_not_run():
    store = BoundStore()
    service = ActionService(store, Outbound(), Mailer())
    action_id = propose(store, "create_task", {"title": "Call Val"})
    store.rows[action_id]["args"] = {"title": "Something else", "due_at": ""}  # changed behind the owner's back
    result = service.confirm("owner", "u1", action_id)
    assert result["status"] == "failed" and "changed" in result["note"]
    assert store.writes == []


def test_defer_keeps_it_open_and_only_the_owner_may_do_it():
    store = BoundStore()
    service = ActionService(store, Outbound(), Mailer())
    action_id = propose(store, "create_task", {"title": "Call Val"})
    assert service.defer("owner", action_id, 999)["status"] == "proposed"
    assert store.rows[action_id]["deferred_until"] == "+168h"
    with pytest.raises(AssistantForbidden):
        service.defer("technician", action_id)


def test_only_invoices_and_payments_still_wait_for_a_second_tap():
    from northcrest_assistant.permissions import CARD_POLICIES, CONFIRM_FIRST

    assert CONFIRM_FIRST == {"send_invoice", "make_payment", "create_invoice"}
    # Quotes are the one card that waits for a person, and only from $500 up (see approval_policy).
    assert {kind for kind, policy in CARD_POLICIES.items() if policy.approval == "card"} == {"create_quote"}
    assert not CONFIRM_FIRST & set(actions.KINDS)


def test_assistant_prompt_never_asks_to_confirm_a_requested_action():
    from northcrest_assistant.agent_prompts import PERSONAL_ASSISTANT_LIMITS

    assert "Confirm card" not in PERSONAL_ASSISTANT_LIMITS and "never ask them to confirm" in PERSONAL_ASSISTANT_LIMITS
