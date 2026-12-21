"""Tools that save something into the app from chat. Asking for it is the owner's permission, so there is no confirm card."""

import json
from collections.abc import Callable
from dataclasses import dataclass

from northcrest_assistant import automation_tools, calendar_intake, desk_intake, lead_intake, nova_tools
from northcrest_assistant.schemas import ToolSpec


class Rejected(Exception):
    """A detail was missing or wrong. The reason goes back to the model so it can ask the owner again."""

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


@dataclass(frozen=True)
class WriteTool:
    spec: ToolSpec
    label: str
    limit: int
    run: Callable[[dict], dict]


GENERAL_RULES = (
    "Saving things from chat: you can add leads, contacts, companies, tasks, meetings, goals, vendors, and draft quotes and invoices with your tools. "
    "Asking for it is the permission for leads, contacts, tasks, meetings, goals, vendors and draft quotes. "
    "Never ask the owner to confirm those, and never say Confirm to proceed. "
    "Use every detail the owner already gave, including phone, company, day, time, duration and title. Do not ask for those again. "
    "If a key detail is missing, ask for it in one short yes/no or two-option question. "
    "Never make up a detail, and never say something was saved unless the tool returned success. "
    "After saving, say what was saved and where the owner can see it. "
    "If one request holds several jobs (for example add a contact, book a meeting, add a task and email a summary), do every one in the same turn, "
    "calling the tools one after another without stopping to ask in between. "
    "When you need several lookups that do not depend on each other (for example today's jobs, open invoices and new leads), "
    "ask for all of them in the same step instead of one after another. "
    "On a compound request that asks for reads and a gated invoice, run every requested read first, "
    "then ask one Yes/No question using the details already given. "
    "Do not re-ask for a name, email, amount or description the owner already typed. "
    "Never draft a quote unless the owner asked to draft or create a quote. A task to send a quote is not a quote request. "
    "If a tool is blocked or already ran, do not call it again. "
    "Never say you will save something later in this turn. Report only what the tools already did. "
    "Then finish with a short recap: one short line per job, saying what was done and what could not be done. "
    "When the owner asks how many customers they have, use the customers count from fleet_counts. That number matches the Customers page. "
    "When the owner asks to look someone up, call find_person with their name. Do not say they were not found unless find_person returned no matches."
)


def build_write_tools(leads, calendar, desk, user_id: str, mail=None, home=None, automation=None) -> list[WriteTool]:
    """Only the tools whose writers are present. Each runs one save and returns a result for the model."""
    tools: list[WriteTool] = []
    if leads is not None:
        tools.append(WriteTool(lead_intake.SPEC, "Adding the lead to the CRM", 1, lambda args: _lead(leads, args)))
    if calendar is not None:
        tools.append(WriteTool(calendar_intake.SPEC, "Adding it to the calendar", 3, lambda args: _meeting(calendar, user_id, args)))
    if desk is not None:
        tools.extend(_desk_tools(desk, user_id))
    if mail is not None:
        tools.append(WriteTool(nova_tools.EMAIL_SPEC, "Emailing you", 2, lambda args: _email_me(mail, user_id, args)))
    if home is not None:
        tools.append(WriteTool(nova_tools.GOAL_SPEC, "Saving the revenue goal", 2, lambda args: _goal_set(home, args)))
    if automation is not None:
        tools.append(WriteTool(automation_tools.SPEC, "Saving the automation schedule", 1, lambda args: _automation(automation, args)))
    return tools


CAN_DO = {
    "create_lead": "add a lead to the CRM",
    "add_contact": "add a contact",
    "add_company": "add a company",
    "create_task": "create a task or reminder",
    "schedule_meeting": "schedule a meeting on the calendar",
    "add_goal": "add a quarterly goal",
    "add_vendor": "add a vendor and its contract end date",
    "create_quote": "save a draft quote",
    "create_invoice": "save a draft invoice",
    "email_me": "email the owner their schedule, a summary or anything else",
    "set_revenue_goal": "save the monthly revenue goal",
    "update_automation_schedule": "change briefing times, appointment reminders, and the hours automatic texts may send",
}


def what_you_can_do(names: set[str]) -> str:
    """The honest answer to 'What can you do?': only the tools this turn really has."""
    items = [text for name, text in CAN_DO.items() if name in names]
    if not items:
        return ""
    return (
        "If the owner asks what you can do, answer with a short bulleted list in plain words: look up live numbers from their own records; "
        + "; ".join(items)
        + ". Add that anything to do with email or money going out waits for their tap, "
        "and that you never change prices, refunds, contracts or delete records. "
        "Do not claim abilities that are not in this list."
    )


def rules_for(tools: list[WriteTool], zone_line: str) -> str:
    if not tools:
        return ""
    names = {tool.spec.name for tool in tools}
    parts = [GENERAL_RULES, what_you_can_do(names)]
    if lead_intake.TOOL in names:
        parts.append(lead_intake.RULES)
    if calendar_intake.TOOL in names:
        parts.append(f"{zone_line} {calendar_intake.RULES}")
    if nova_tools.EMAIL_TOOL in names:
        parts.append(nova_tools.EMAIL_RULES)
    if nova_tools.GOAL_TOOL in names:
        parts.append(nova_tools.GOAL_RULES)
    if automation_tools.TOOL in names:
        parts.append(automation_tools.RULES)
    if names & set(desk_intake.RULES):
        parts.extend(text for name, text in desk_intake.RULES.items() if name in names)
    return "".join(f"\n\n{part}" for part in parts if part)


def _lead(writer, args: dict) -> dict:
    fields, reason = lead_intake.clean_lead(args)
    if reason:
        raise Rejected(reason)
    return {"created": True, **writer.create(fields)}


def _meeting(writer, user_id: str, args: dict) -> dict:
    zone = writer.zone()
    fields, reason = calendar_intake.clean_meeting(args, zone)
    if reason:
        raise Rejected(reason)
    saved = writer.create(fields, user_id)
    when = fields["starts_at"].astimezone(calendar_intake.zone_of(zone)).strftime("%A %Y-%m-%d %H:%M")
    return {"scheduled": True, "title": fields["title"], "starts": when, "zone": zone, "id": str(saved.get("id", ""))}


def _desk_tools(desk, user_id: str) -> list[WriteTool]:
    def tool(name: str, label: str, limit: int, save: Callable[[dict], dict]) -> WriteTool:
        return WriteTool(desk_intake.SPECS[name], label, limit, save)

    return [
        tool("add_contact", "Adding the contact", 2, lambda a: _clean_save(desk_intake.clean_contact, a, desk.add_contact)),
        tool("add_company", "Adding the company", 2, lambda a: _clean_save(desk_intake.clean_company, a, desk.add_company)),
        tool("create_task", "Creating the task", 5, lambda a: _task(desk, user_id, a)),
        tool("create_quote", "Drafting the quote", 1, lambda a: _clean_save(desk_intake.clean_quote, a, desk.create_quote)),
        tool("create_invoice", "Drafting the invoice", 1, lambda a: _clean_save(desk_intake.clean_invoice, a, desk.create_invoice)),
        tool("add_vendor", "Adding the vendor", 3, lambda a: _clean_save(desk_intake.clean_vendor, a, desk.add_vendor)),
        tool("add_goal", "Adding the goal", 3, lambda a: _goal(desk, user_id, a)),
    ]


def _clean_save(clean: Callable[[dict], tuple[dict, str]], args: dict, save: Callable[[dict], dict]) -> dict:
    fields, reason = clean(args)
    if reason:
        raise Rejected(reason)
    return {"saved": True, **save(fields)}


def _task(desk, user_id: str, args: dict) -> dict:
    fields, reason = desk_intake.clean_task(args, desk.zone())
    if reason:
        raise Rejected(reason)
    return {"saved": True, **desk.create_task(fields, user_id)}


def _goal(desk, user_id: str, args: dict) -> dict:
    fields, reason = desk_intake.clean_goal(args)
    if reason:
        raise Rejected(reason)
    return {"saved": True, **desk.add_goal(fields, user_id)}


def _email_me(mail, user_id: str, args: dict) -> dict:
    fields, reason = nova_tools.clean_email(args)
    if reason:
        raise Rejected(reason)
    if not mail.configured():
        return {"sent": False, "reason": "Email is not set up for this company yet. An owner can connect it in Railway (the EMAIL settings)."}
    to = mail.owner_email(user_id)
    if not to:
        return {"sent": False, "reason": "There is no email address on the owner's account."}
    try:
        mail.send(to, fields["subject"], fields["body"])
    except Exception as exc:
        if exc.__class__.__name__ == "PilotCapExceeded":
            return {"sent": False, "reason": str(exc)}
        return {"sent": False, "reason": "The email did not go through. Try again in a moment."}
    return {"sent": True, "to": to, "subject": fields["subject"]}


def _automation(store, args: dict) -> dict:
    result = automation_tools.apply_update(store, args)
    if not result.get("saved"):
        raise Rejected(str(result.get("reason") or "The automation schedule could not be saved."))
    return result


def _goal_set(home, args: dict) -> dict:
    amount, reason = nova_tools.clean_goal(args)
    if reason or amount is None:
        raise Rejected(reason)
    home.set_goal(amount)
    return {"saved": True, "goal": str(amount), "seen_in": "Home page, revenue card"}


def as_json(result: dict) -> str:
    return json.dumps(result, default=str)
