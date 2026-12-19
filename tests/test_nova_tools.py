"""Email to the owner, the revenue goal, the schedule and revenue lookups, and one request that holds several jobs."""

import json
from datetime import datetime, timezone
from decimal import Decimal

from northcrest_assistant import nova_tools
from northcrest_assistant.tool_loop import ScriptedToolTokens, ToolLoop
from northcrest_assistant.tools import ToolRunner
from northcrest_assistant.write_tools import build_write_tools, rules_for


class _Mail:
    def __init__(self, ready: bool = True, fail: bool = False) -> None:
        self.ready, self.fail, self.sent = ready, fail, []

    def configured(self) -> bool:
        return self.ready

    def owner_email(self, user_id: str) -> str:
        return "owner@example.test"

    def send(self, to: str, subject: str, body: str) -> None:
        if self.fail:
            raise RuntimeError("smtp down")
        self.sent.append((to, subject, body))


class _Home:
    def __init__(self) -> None:
        self.goal = None

    def set_goal(self, amount: Decimal | None) -> None:
        self.goal = amount


class _Fleet:
    def upcoming(self, start, end, limit):
        return [{"kind": "meeting", "title": "Deal with Val", "when": "Friday Dec 19, 1:00 PM", "where": "", "zone": "UTC"}]

    def revenue_snapshot(self, start, end):
        return {"revenue": "1200.00", "sales": 3, "new_leads": 9, "monthly_goal": "5000", "percent_of_goal": 24}


class _Clock:
    def now(self) -> datetime:
        return datetime(2026, 12, 18, 12, 0, tzinfo=timezone.utc)


class _Desk:
    def zone(self) -> str:
        return "UTC"

    def add_contact(self, fields: dict) -> dict:
        return {"contact_id": "c1", "name": fields["name"]}

    def create_task(self, fields: dict, user_id: str) -> dict:
        return {"task_id": "t1", "title": fields["title"]}


class _Calendar:
    def zone(self) -> str:
        return "UTC"

    def create(self, fields: dict, user_id: str) -> dict:
        return {"id": "m1"}


def _call(call_id: str, tool: str, **arguments) -> dict:
    return {"id": call_id, "name": tool, "arguments": json.dumps(arguments)}


def _run(rounds: list, mail=None, home=None):
    tokens = ScriptedToolTokens(rounds)
    writers = build_write_tools(None, _Calendar(), _Desk(), "u", mail, home)
    loop = ToolLoop(ToolRunner(_Fleet(), _Clock()), tokens, writers, None, "owner")  # type: ignore[arg-type]
    items = list(loop.run([]))
    return items, tokens


def test_email_and_goal_input_is_checked() -> None:
    assert "subject" in nova_tools.clean_email({"body": "x"})[1]
    assert "body" in nova_tools.clean_email({"subject": "x"})[1]
    assert nova_tools.clean_email({"subject": " Hi  there ", "body": "text"})[0]["subject"] == "Hi there"
    assert nova_tools.clean_goal({"amount": 50000})[0] == Decimal("50000.00")
    for bad in (0, -5, "lots", None, "nan"):
        assert nova_tools.clean_goal({"amount": bad})[1]


def test_email_me_goes_to_the_owners_own_address() -> None:
    mail = _Mail()
    items, tokens = _run([(_call("a", "email_me", subject="Your week", body="Mon: call Val"),), ("done",)], mail=mail)
    assert mail.sent == [("owner@example.test", "Your week", "Mon: call Val")]
    assert '"sent": true' in tokens.seen[1][-1]["content"]
    assert [i["state"] for i in items if isinstance(i, dict)] == ["active", "done"]


def test_email_me_says_so_when_mail_is_not_set_up_or_fails() -> None:
    off = _Mail(ready=False)
    _, tokens = _run([(_call("a", "email_me", subject="s", body="b"),), ("ok",)], mail=off)
    assert off.sent == [] and '"sent": false' in tokens.seen[1][-1]["content"] and "not set up" in tokens.seen[1][-1]["content"]
    broken = _Mail(fail=True)
    _, tokens = _run([(_call("a", "email_me", subject="s", body="b"),), ("ok",)], mail=broken)
    assert '"sent": false' in tokens.seen[1][-1]["content"]


def test_goal_is_saved_and_the_tools_appear_only_when_wired() -> None:
    home = _Home()
    _run([(_call("a", "set_revenue_goal", amount=50000),), ("ok",)], home=home)
    assert home.goal == Decimal("50000.00")
    names = {t.spec.name for t in build_write_tools(None, None, None, "u")}
    assert "email_me" not in names and "set_revenue_goal" not in names
    assert {"email_me", "set_revenue_goal"} <= {t.spec.name for t in build_write_tools(None, None, None, "u", _Mail(), _Home())}


def test_schedule_and_revenue_lookups() -> None:
    runner = ToolRunner(_Fleet(), _Clock())  # type: ignore[arg-type]
    names = {s.name for s in runner.definitions()}
    assert {"upcoming_schedule", "revenue_snapshot"} <= names
    schedule = runner.run("upcoming_schedule", {"days": 500})
    assert schedule["days"] == 31 and schedule["items"][0]["title"] == "Deal with Val"
    snap = runner.run("revenue_snapshot", {})
    assert snap["percent_of_goal"] == 24 and snap["sales"] == 3
    assert runner.run("revenue_snapshot", {"start": "2026-12-10", "end": "2026-12-01"})["error"] == "bad_period"


def test_one_request_can_do_five_jobs_and_recap() -> None:
    mail = _Mail()
    rounds = [
        (
            _call("1", "add_contact", name="Valerie Michaels", email="val@example.test"),
            _call("2", "schedule_meeting", title="Deal with Val", starts_at="2026-12-19T13:00:00"),
            _call("3", "create_task", title="Make proposal"),
        ),
        (_call("4", "upcoming_schedule", days=7),),
        (_call("5", "email_me", subject="Your week", body="1 meeting"),),
        (_call("6", "revenue_snapshot"),),
        ("Done. Added Val, booked 1 PM, task made, emailed you, revenue is $1,200.",),
    ]
    items, tokens = _run(rounds, mail=mail, home=_Home())
    states = [i["state"] for i in items if isinstance(i, dict) and i["state"] != "active"]
    assert states == ["done"] * 6
    assert len(mail.sent) == 1 and tokens.rounds == []
    assert any(isinstance(i, str) and "Done." in i for i in items)


def test_rules_tell_the_model_to_batch_and_recap() -> None:
    rules = rules_for(build_write_tools(None, _Calendar(), _Desk(), "u", _Mail(), _Home()), "Current time: x.")
    assert "recap" in rules and "email_me" in rules and "set_revenue_goal" in rules


def test_several_lookups_in_one_round_cost_one_model_round() -> None:
    lookups = (_call("a", "list_jobs"), _call("b", "list_invoices"), _call("c", "list_leads"))
    _, tokens = _run([lookups, ("done",)])
    assert len(tokens.seen) == 2


def test_prompt_asks_for_independent_lookups_together() -> None:
    from northcrest_assistant.write_tools import GENERAL_RULES

    assert "same step" in GENERAL_RULES
