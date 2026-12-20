"""Creating a lead from chat. The owner asking for it is the permission, so there is no second confirmation."""

import re
from decimal import Decimal, InvalidOperation
from typing import Protocol

from northcrest_assistant.email_check import normalize_email, valid_email
from northcrest_assistant.schemas import ToolSpec

TOOL = "create_lead"
_PHONE = re.compile(r"^[0-9+()\-.\s]{7,25}$")

RULES = (
    "Creating a lead: when the owner asks you to create or add a lead and gives a name, call create_lead at once with the details they gave. "
    "Only the name is required. Phone, email, company, budget, ZIP code and source stay optional. "
    "Do not ask for those optional details unless the owner already started giving them. "
    "If a person with that name is already on file, still call create_lead: it reuses that contact instead of making a second one. "
    "Do not ask the owner to confirm before creating it: asking for the lead is the permission. "
    "Never make up a detail. Leave out anything the owner did not give. "
    "After create_lead succeeds, say the lead was added to the CRM and name the key details. "
    "Create each lead once. If it is already created, do not create it again."
)

SPEC = ToolSpec(
    TOOL,
    "Add one new lead to the CRM. Call it as soon as you have a name. Other details are optional.",
    {
        "type": "object",
        "properties": {
            "name": {"type": "string", "description": "Person's full name. Required."},
            "phone": {"type": "string"},
            "email": {"type": "string"},
            "company": {"type": "string"},
            "need": {"type": "string", "description": "What they need, in the owner's words."},
            "budget": {"type": "number"},
            "postal_code": {"type": "string"},
            "source": {"type": "string", "description": "Where the lead came from."},
            "notes": {"type": "string"},
        },
        "required": ["name"],
        "additionalProperties": False,
    },
)


class LeadWriter(Protocol):
    def create(self, fields: dict) -> dict: ...


def clean_lead(args: dict) -> tuple[dict, str]:
    """Returns the fields to save, or a plain reason the model can use to ask again."""
    name = " ".join(str(args.get("name") or "").split())
    if not name:
        return {}, "A name is needed. Ask the owner for the lead's name."
    if len(name) > 120:
        return {}, "That name is too long. Ask the owner for the lead's name again."
    email = normalize_email(args.get("email"))
    if email and not valid_email(email):
        return {}, "That email address does not look right. Ask the owner to check it, or leave it out."
    phone = str(args.get("phone") or "").strip()
    if phone and not _PHONE.match(phone):
        return {}, "That phone number does not look right. Ask the owner to check it, or leave it out."
    budget, why = parse_money(args.get("budget"))
    if why:
        return {}, why
    need = " ".join(str(args.get("need") or "").split())
    notes = " ".join(str(args.get("notes") or "").split())
    company = " ".join(str(args.get("company") or "").split())
    problem = " ".join(part for part in (need, f"Company: {company}." if company else "", notes) if part)[:1000]
    return {
        "name": name,
        "email": email,
        "phone": phone,
        "problem": problem,
        "budget": budget,
        "postal_code": str(args.get("postal_code") or "").strip()[:12],
        "source": (" ".join(str(args.get("source") or "").split())[:60]) or "assistant",
    }, ""


def parse_money(raw) -> tuple[Decimal | None, str]:
    if raw in (None, ""):
        return None, ""
    try:
        value = Decimal(str(raw).replace(",", "").replace("$", ""))
    except InvalidOperation:
        return None, "That budget is not a number. Ask the owner for a dollar amount, or leave it out."
    if value < 0 or value > Decimal("100000000"):
        return None, "That budget is out of range. Ask the owner for a dollar amount, or leave it out."
    return value.quantize(Decimal("0.01")), ""


_LEAD = re.compile(r"\blead\b", re.IGNORECASE)


def in_lead_talk(history: list[dict[str, str]], text: str) -> bool:
    """True while the owner is mid-way through adding a lead, so no second, card-based path also fires."""
    recent = [item.get("content", "") for item in history[-6:]]
    return any(_LEAD.search(line) for line in [*recent, text])
