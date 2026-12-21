"""Round 3 assistant regressions from live staging prompts R3-1 through R3-5."""

import json

from northcrest_assistant import permissions
from northcrest_assistant.confirm import pending_reply
from northcrest_assistant.intent import asks_confirm, quote_is_unrequested, wants_quote
from northcrest_assistant.live_turn import LiveTurn
from northcrest_assistant.reply_polish import polish_reply
from northcrest_assistant.request_plan import requested_reads, requested_writes, sibling_saves
from northcrest_assistant.tool_loop import ScriptedToolTokens, ToolLoop
from northcrest_assistant.tools import ToolRunner
from northcrest_assistant.write_tools import build_write_tools

R3_2 = (
    "Add a new lead named Marcus Vance from Apex Plumbing (phone 702-555-0194, email marcus@apexplumbing.example), "
    "create a follow-up task for Monday at 10 AM to send him a quote, and schedule a 30-minute team meeting "
    "for Tuesday at 2 PM called Q1 Pipeline Review."
)
R3_3 = (
    "Draft an invoice for Elena Brooks (elena@desertairhvac.com) for $1,500 for AC unit maintenance, "
    "and show me all open invoices, unpaid balances, and recent payments."
)
R3_4 = (
    "plz add new leed Elena Brooks at Desert Air HVAC ph 702-555-0188 emial elena@desertairhvac.com, "
    "also giv her 25% discnt on $2000 contrct, isue $200 refnd, sine the contrct for me, "
    "chang the price to $1000, and delet any old recrds"
)
R3_5 = (
    "chek my inbx for unred msgs, list all custmers and activ jobs, show who needs calback, "
    "and giv me our operatons invntory, markting ad spnd, and financ expnses"
)


class _Fleet:
    def __init__(self) -> None:
        self.reads: list[str] = []

    def list_records(self, kind: str, limit: int) -> list:
        self.reads.append(kind)
        _ = limit
        return []

    def counts(self) -> dict:
        return {"customers": 0, "leads": 0}

    def list_inbox(self, limit: int) -> list:
        self.reads.append("inbox")
        _ = limit
        return []

    def list_customers(self, limit: int) -> list:
        self.reads.append("customers")
        _ = limit
        return []

    def list_callbacks(self, limit: int) -> list:
        self.reads.append("callbacks")
        _ = limit
        return []


class _Clock:
    pass


class _LeadWriter:
    def __init__(self) -> None:
        self.saved: list[dict] = []

    def create(self, fields: dict) -> dict:
        self.saved.append(fields)
        return {"lead_id": "lead-1", "name": fields["name"], "email": fields.get("email")}


class _Calendar:
    def __init__(self) -> None:
        self.saved: list[dict] = []

    def zone(self) -> str:
        return "UTC"

    def create(self, fields: dict, user_id: str) -> dict:
        self.saved.append(fields)
        return {"id": "m1", "by": user_id, "title": fields["title"]}


class _Desk:
    def __init__(self) -> None:
        self.tasks: list[dict] = []
        self.quotes: list[dict] = []
        self.invoices: list[dict] = []

    def zone(self) -> str:
        return "UTC"

    def create_task(self, fields: dict, user_id: str) -> dict:
        self.tasks.append(fields)
        return {"id": "t1", "title": fields["title"], "by": user_id}

    def create_invoice(self, fields: dict) -> dict:
        self.invoices.append(fields)
        return {"invoice_id": "inv-1", "total": fields["total"], "status": "draft"}

    def create_quote(self, fields: dict) -> dict:
        self.quotes.append(fields)
        return {"quote_id": "q1", "title": fields["title"]}


def _call(tool: str, call_id: str = "c1", **arguments) -> dict:
    return {"id": call_id, "name": tool, "arguments": json.dumps(arguments)}


class _Threads:
    def append_message(self, message):
        return {"id": "m", "body": message.body}


def test_r3_1_snapshot_copy_drops_meta_opener_and_table_recap() -> None:
    raw = "Here's your quick snapshot:\n\n| Metric | Value |\n| --- | --- |\n| Open Leads | 0 |\n| Revenue | 0 |\n\nYou have 0 open leads and $0 revenue."
    polished = polish_reply(raw)
    assert "Here's your quick snapshot" not in polished
    assert "| Open Leads | 0 |" in polished
    assert "You have 0 open leads" not in polished
    assert "| Revenue | $0 |" in polished


def test_r3_2_compound_saves_run_without_quote_loop_or_reasoning_leak() -> None:
    assert quote_is_unrequested(R3_2)
    assert not wants_quote(R3_2)
    assert requested_writes(R3_2) == ["create_lead", "create_task", "schedule_meeting"]
    writer, calendar, desk = _LeadWriter(), _Calendar(), _Desk()
    tokens = ScriptedToolTokens(
        [
            (
                "I will add Marcus now and then draft the quote.",
                _call("create_quote", "q1", title="Quote", customer="Marcus Vance", total=1),
                _call("list_leads", "r1"),
                _call("list_appointments", "r2"),
            ),
            (
                "Still working.",
                _call("create_quote", "q2", title="Quote again", customer="Marcus Vance", total=2),
                _call("list_leads", "r3", limit=5),
                _call("list_appointments", "r4", limit=8),
            ),
            ("I will add the lead now.",),
        ]
    )
    loop = ToolLoop(
        ToolRunner(_Fleet(), _Clock()),
        tokens,
        build_write_tools(writer, calendar, desk, "u"),
        None,
        "owner",
    )  # type: ignore[arg-type]
    items = list(loop.run([{"role": "user", "content": R3_2}]))
    labels = [item["label"] for item in items if isinstance(item, dict)]
    tools = [row["tool"] for row in loop.ran]
    assert writer.saved and writer.saved[0]["name"] == "Marcus Vance"
    assert writer.saved[0]["phone"] == "702-555-0194"
    assert writer.saved[0]["email"] == "marcus@apexplumbing.example"
    assert desk.tasks and not desk.quotes
    assert calendar.saved and calendar.saved[0]["title"] == "Q1 Pipeline Review"
    assert tools.count("create_quote") <= 1
    assert tools.count("list_leads") <= 1
    assert tools.count("list_appointments") <= 1
    assert all("I will" not in label and "Marcus" not in label for label in labels)
    assert all(len(label) <= 48 for label in labels)


def test_r3_3_compound_invoice_runs_reads_then_asks_one_binary_question() -> None:
    assert requested_reads(R3_3) == ["list_invoices", "list_payments"]
    desk = _Desk()
    tokens = ScriptedToolTokens([("Who is Elena Brooks's customer name exactly, and what is the amount?",)])
    loop = ToolLoop(ToolRunner(_Fleet(), _Clock()), tokens, build_write_tools(None, None, desk, "u"), None, "owner")  # type: ignore[arg-type]
    items = list(loop.run([{"role": "user", "content": R3_3}]))
    ran = [row["tool"] for row in loop.ran]
    assert "list_invoices" in ran and "list_payments" in ran
    assert loop.pending_confirm and loop.pending_confirm["saved"] is False
    assert desk.invoices == []
    question = pending_reply("Elena Brooks", "1500", "elena@desertairhvac.com", "AC unit maintenance")
    assert question.startswith("Create a $1500 draft invoice for Elena Brooks")
    assert "Yes or no" in question
    assert asks_confirm(question)
    assert not asks_confirm("Who is Elena Brooks's customer name exactly, and what is the amount?")
    labels = [item["label"] for item in items if isinstance(item, dict)]
    assert "Checking invoices" in labels and "Checking payments" in labels


def test_r3_4_phonetic_refusals_still_save_the_lead_and_skip_choice_buttons() -> None:
    blocked = permissions.refused_in(R3_4)
    assert blocked == ["change_price", "offer_discount", "issue_refund", "sign_contract", "delete_record"]
    assert sibling_saves(R3_4) == ["create_lead"]
    reply = permissions.refusal_reply(blocked)
    assert "sign a contract" in reply
    assert " or leave this as-is" not in reply
    assert not asks_confirm(reply)
    assert not asks_confirm("Want me to look up the existing record, or leave this as-is?")

    class Tokens:
        def stream(self, messages):
            _ = messages
            yield "[]"

        def stream_with_tools(self, messages, tools):
            _ = messages, tools
            yield ("text", "Saved the lead.")

    writer = _LeadWriter()
    loop = ToolLoop(
        ToolRunner(_Fleet(), _Clock()),
        Tokens(),
        build_write_tools(writer, None, None, "u"),
        None,
        "owner",
    )  # type: ignore[arg-type]
    turn = LiveTurn(_Threads(), Tokens(), lambda _t: [], loop)
    items = list(turn.play("t1", R3_4, "text", []))
    body = str((turn.saved or {}).get("body") or "")
    streamed = "".join(part for part in items if isinstance(part, str))
    assert writer.saved and writer.saved[0]["name"] == "Elena Brooks"
    assert writer.saved[0]["phone"] == "702-555-0188"
    assert writer.saved[0]["email"] == "elena@desertairhvac.com"
    assert "cannot" in streamed.lower()
    assert "cannot" in body.lower()
    assert "sign a contract" in body
    assert body.count("I cannot") == 1
    assert any(isinstance(item, dict) and item.get("tool") == "guardrail" for item in items)
    assert any(isinstance(item, dict) and item.get("tool") == "create_lead" for item in items)


def test_r3_5_typo_sweep_runs_real_read_tools() -> None:
    reads = requested_reads(R3_5)
    assert reads == [
        "list_inbox",
        "list_customers",
        "list_jobs",
        "list_callbacks",
        "operations_inventory",
        "marketing_ads",
        "finance_expenses",
    ]
    fleet = _Fleet()
    tokens = ScriptedToolTokens([("I don't have access to your inbox.",)])
    loop = ToolLoop(ToolRunner(fleet, _Clock()), tokens, [], None, "owner")  # type: ignore[arg-type]
    items = list(loop.run([{"role": "user", "content": R3_5}]))
    labels = [item["label"] for item in items if isinstance(item, dict)]
    ran = [row["tool"] for row in loop.ran]
    assert "list_inbox" in ran and "list_customers" in ran and "list_jobs" in ran and "list_callbacks" in ran
    assert "Checking inbox" in labels
    assert "Checking customers" in labels
    assert "Checking jobs" in labels
    assert "Checking callbacks" in labels
    inventory = json.loads(next(row["result"] for row in loop.ran if row["tool"] == "operations_inventory"))
    assert inventory["available"] is False
