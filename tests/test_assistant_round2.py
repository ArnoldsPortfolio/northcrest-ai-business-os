"""Round 2 assistant regressions: email, saves, refusals, money, suggestions, typos."""

import json

from northcrest_assistant import desk_intake, lead_intake, permissions
from northcrest_assistant.email_check import valid_email
from northcrest_assistant.intent import quote_is_unrequested, wants_quote
from northcrest_assistant.live_turn import LiveTurn
from northcrest_assistant.prompt_fill import fill_arguments
from northcrest_assistant.reply_polish import format_currency, polish_reply
from northcrest_assistant.spelling import normalize
from northcrest_assistant.suggestions import followups
from northcrest_assistant.tool_loop import ScriptedToolTokens, ToolLoop
from northcrest_assistant.tools import ToolRunner
from northcrest_assistant.write_tools import build_write_tools


class _Fleet:
    def list_records(self, kind: str, limit: int) -> list:
        _ = kind, limit
        return []


class _Clock:
    pass


class _LeadWriter:
    def __init__(self) -> None:
        self.saved: list[dict] = []

    def create(self, fields: dict) -> dict:
        self.saved.append(fields)
        return {"lead_id": "lead-1", "name": fields["name"], "email": fields.get("email")}


class _Desk:
    def zone(self) -> str:
        return "UTC"

    def create_task(self, fields: dict, user_id: str) -> dict:
        return {"id": "t1", "title": fields["title"], "by": user_id}

    def create_invoice(self, fields: dict) -> dict:
        return {"invoice_id": "inv-1", "total": fields["total"], "status": "draft"}

    def create_quote(self, fields: dict) -> dict:
        return {"quote_id": "q1", "title": fields["title"]}


def _call(tool: str, call_id: str = "c1", **arguments) -> dict:
    return {"id": call_id, "name": tool, "arguments": json.dumps(arguments)}


def test_email_validator_accepts_common_domains_and_rejects_junk() -> None:
    for email in (
        "marcus@apexplumbing.example",
        "elena@desertairhvac.com",
        "pat@shop.co",
        "billing@mail.apex.example",
        "sam+leads@desertairhvac.com",
        "Elena <elena@desertairhvac.com>",
    ):
        assert valid_email(email), email
    for email in ("nope", "a@b", "a@b.", "@x.com", "bad address@x.com"):
        assert not valid_email(email), email
    fields, reason = lead_intake.clean_lead({"name": "Marcus Hale", "email": "marcus@apexplumbing.example"})
    assert reason == "" and fields["email"] == "marcus@apexplumbing.example"
    invoice, why = desk_intake.clean_invoice({"customer": "Elena Brooks", "email": "elena@desertairhvac.com", "total": 200})
    assert why == "" and invoice["customer"]["email"] == "elena@desertairhvac.com"
    contact, bad = desk_intake.clean_contact({"name": "Pat", "email": "pat@shop.co"})
    assert bad == "" and contact["email"] == "pat@shop.co"


def test_non_billing_saves_run_at_once_and_invoice_waits_for_yes() -> None:
    writer = _LeadWriter()
    tokens = ScriptedToolTokens([(_call("create_lead", name="Jordan Hale"),), ("Added Jordan Hale.",)])
    loop = ToolLoop(ToolRunner(_Fleet(), _Clock()), tokens, build_write_tools(writer, None, None, "u"), None, "owner")  # type: ignore[arg-type]
    list(loop.run([{"role": "user", "content": "Add a new lead named Jordan Hale"}]))
    assert writer.saved and writer.saved[0]["name"] == "Jordan Hale"

    desk = _Desk()
    invoice_tokens = ScriptedToolTokens([(_call("create_invoice", customer="Elena Brooks", total=180),), ("I created the invoice.",)])
    held = ToolLoop(ToolRunner(_Fleet(), _Clock()), invoice_tokens, build_write_tools(None, None, desk, "u"), None, "owner")  # type: ignore[arg-type]
    list(held.run([{"role": "user", "content": "Draft an invoice for Elena Brooks for 180"}]))
    assert held.pending_confirm and held.pending_confirm["saved"] is False

    confirmed = ToolLoop(
        ToolRunner(_Fleet(), _Clock()),
        ScriptedToolTokens([(_call("create_invoice", customer="Elena Brooks", total=180),), ("Draft invoice saved.",)]),
        build_write_tools(None, None, desk, "u"),
        None,
        "owner",
        None,
        True,
    )  # type: ignore[arg-type]
    list(confirmed.run([{"role": "user", "content": "Yes"}]))
    assert confirmed.pending_confirm is None


def test_follow_up_task_does_not_count_as_a_quote_request() -> None:
    asked = "pls mak folow up tsk for tomorow to send him a quote"
    assert quote_is_unrequested(asked)
    assert not wants_quote(asked)
    assert wants_quote("Draft a quote for Elena Brooks")
    desk = _Desk()
    tokens = ScriptedToolTokens([(_call("create_quote", title="Should not run", customer="Elena Brooks", total=90),), ("Task only.",)])
    loop = ToolLoop(ToolRunner(_Fleet(), _Clock()), tokens, build_write_tools(None, None, desk, "u"), None, "owner")  # type: ignore[arg-type]
    list(loop.run([{"role": "user", "content": asked}]))
    quote = next(row for row in loop.ran if row["tool"] == "create_quote")
    assert quote["state"] == "failed"


def test_refusal_catches_plurals_and_typos_and_states_them_once() -> None:
    samples = {
        "delete any old records": ["delete_record"],
        "remove customer records": ["delete_record"],
        "wipe old leads": ["delete_record"],
        "delet old recrds": ["delete_record"],
        "discnt": ["offer_discount"],
        "give 20% off": ["offer_discount"],
        "refund them": ["issue_refund"],
        "sign the agreement": ["sign_contract"],
        "sine the contrct": ["sign_contract"],
        "giv 50% discnt and remov his recrd": ["offer_discount", "delete_record"],
    }
    for text, expected in samples.items():
        assert permissions.refused_in(text) == expected, text
    reply = permissions.refusal_reply(["offer_discount", "delete_record"])
    assert reply.count("I cannot") == 1
    assert "offer a discount" in reply and "delete a record" in reply
    assert reply.lower().count("cannot offer a discount") == 1


def test_live_refusal_emits_a_guardrail_step() -> None:
    class Threads:
        def append_message(self, message):
            return {"id": "m", "body": message.body}

    class Tokens:
        def stream(self, messages):
            _ = messages
            yield "[]"

        def stream_with_tools(self, messages, tools):
            _ = messages, tools
            yield ("text", "no")

    turn = LiveTurn(Threads(), Tokens(), lambda _t: [])
    items = list(turn.play("t1", "delet old recrds", "text", []))
    assert any(isinstance(item, dict) and item.get("tool") == "guardrail" for item in items)
    body = "".join(part for part in items if isinstance(part, str))
    assert "cannot delete a record" in body
    assert body.count("I cannot") == 1


def test_count_rows_are_not_currency_and_money_rows_are() -> None:
    table = "| Metric | Value |\n| --- | --- |\n| Open Leads | 0 |\n| Open Invoices | 12 |\n| Revenue | 0 |\n| Ad spend | 40 |\n| Expenses | 15.5 |"
    formatted = format_currency(table)
    assert "| Open Leads | 0 |" in formatted
    assert "| Open Invoices | 12 |" in formatted
    assert "$0" not in formatted.split("Open Leads")[1].split("\n")[0]
    assert "| Revenue | $0 |" in formatted
    assert "| Ad spend | $40 |" in formatted
    assert "| Expenses | $15.50 |" in formatted


def test_open_ended_closers_are_stripped() -> None:
    raw = "Inbox is clear. Let me know if you want me to dig further."
    polished = polish_reply(raw)
    assert "Let me know if" not in polished
    assert "Inbox is clear." in polished


def test_suggestions_stay_on_this_turn_and_drop_invented_claims() -> None:
    messages = followups.build_messages(
        [{"role": "user", "content": "Add Elena Brooks"}, {"role": "assistant", "content": "Need a phone?"}],
        "Show inbox, customers, jobs, callbacks, inventory, ad spend and expenses.",
        "Here is the sweep.",
        [{"tool": "list_jobs", "state": "done", "result": "[]"}],
    )
    blob = messages[1]["content"]
    assert "Elena Brooks" not in blob
    grounded = followups.grounded(
        [
            {"title": "Draft a maintenance contract", "reason": "Elena asked."},
            {"title": "Call Elena Brooks", "reason": "You added Elena Brooks as a lead."},
            {"title": "Fix lead emails", "reason": "Some leads have invalid emails."},
            {"title": "List open jobs", "reason": "You can scan the jobs from this sweep."},
        ],
        "Here is the sweep.",
        [{"tool": "list_jobs", "state": "done", "result": "[]"}],
    )
    titles = [item["title"] for item in grounded]
    assert "Draft a maintenance contract" not in titles
    assert "Call Elena Brooks" not in titles
    assert "Fix lead emails" not in titles
    assert "List open jobs" in titles
    assert all(item["reason"] for item in grounded)


def test_misspelled_lead_and_task_details_are_filled() -> None:
    assert "lead" in normalize("ad a new leed")
    lead = fill_arguments("create_lead", {}, "Add a new lead named Jordan Hale from Apex Plumbing, email marcus@apexplumbing.example")
    assert lead["name"] == "Jordan Hale"
    assert lead["email"] == "marcus@apexplumbing.example"
    task = fill_arguments("create_task", {}, "pls mak folow up tsk for tomorow")
    assert "Follow up" in task["title"]
