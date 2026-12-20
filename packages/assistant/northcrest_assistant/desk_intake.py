"""Checks and tool descriptions for what chat can save: contacts, companies, tasks, quotes, invoices and goals."""

from datetime import date, datetime, timezone
from decimal import Decimal

from northcrest_assistant.calendar_intake import zone_of
from northcrest_assistant.email_check import normalize_email, valid_email
from northcrest_assistant.lead_intake import _PHONE, parse_money
from northcrest_assistant.schemas import ToolSpec

_STATUSES = ("planned", "on_track", "at_risk", "done")
_MAX_LINES = 20


def _text(value, limit: int) -> str:
    return " ".join(str(value or "").split())[:limit]


def _props(**kinds: str) -> dict:
    return {name: ({"type": kind} if isinstance(kind, str) else kind) for name, kind in kinds.items()}


def _spec(name: str, description: str, properties: dict, required: list[str]) -> ToolSpec:
    return ToolSpec(name, description, {"type": "object", "properties": properties, "required": required, "additionalProperties": False})


_LINES = {
    "type": "array",
    "items": {
        "type": "object",
        "properties": {"description": {"type": "string"}, "qty": {"type": "integer"}, "unit_price": {"type": "number"}},
        "required": ["description", "unit_price"],
    },
}

SPECS = {
    "add_contact": _spec(
        "add_contact",
        "Save a person as a contact. If a company is given it is added or linked on the Companies page.",
        _props(name="string", email="string", phone="string", company="string"),
        ["name"],
    ),
    "add_company": _spec(
        "add_company",
        "Add a company to the Companies page, with its main contact if the owner has one.",
        _props(
            name="string",
            industry="string",
            city="string",
            stage="string",
            deal_value="number",
            contact_name="string",
            email="string",
            phone="string",
            notes="string",
        ),
        ["name"],
    ),
    "create_task": _spec(
        "create_task",
        "Create a task or reminder for the owner. It shows on the Calendar page under Tasks.",
        {**_props(title="string"), "due_at": {"type": "string", "description": "ISO 8601 local time or date. Optional."}},
        ["title"],
    ),
    "create_quote": _spec(
        "create_quote",
        "Save a draft quote for a customer. It is not sent. Give lines, or one total.",
        {**_props(title="string", customer="string", email="string", phone="string", total="number"), "lines": _LINES},
        ["title", "customer"],
    ),
    "create_invoice": _spec(
        "create_invoice",
        "Save a draft invoice for a customer. It is not sent.",
        {**_props(customer="string", email="string", phone="string", total="number", due_on="string", description="string"), "lines": _LINES},
        ["customer"],
    ),
    "add_vendor": _spec(
        "add_vendor",
        "Add a vendor or supplier the owner pays, with the monthly cost and when the contract ends. Shows on the Vendors page.",
        _props(name="string", category="string", contact_email="string", monthly_cost="number", contract_end="string", notes="string"),
        ["name"],
    ),
    "add_goal": _spec(
        "add_goal",
        "Add a quarterly goal to the Calendar page under Quarterly goals. Year and quarter default to this quarter.",
        _props(title="string", detail="string", year="integer", quarter="integer", status="string", progress="integer"),
        ["title"],
    ),
}

RULES = {
    "add_contact": "Contacts: ask for the name, then email, phone and company. Name is required.",
    "add_company": "Companies: ask for the company name, then industry, city, main contact, email, phone, stage and deal value. Name is required.",
    "create_task": "Tasks: ask what it is and when it is due if the owner did not say. Times are in the company time zone.",
    "create_quote": (
        "Quotes: call create_quote only when the owner asked to draft or make a quote. "
        "A follow-up task to send a quote is a task, not a quote. Save a quote as a draft. Never send it."
    ),
    "create_invoice": (
        "Invoices: ask who it is for and the amount. Call create_invoice only when the owner asked for an invoice. "
        "The first call waits for a Yes and does not save. Never send it. Never say it was created while it is waiting."
    ),
    "add_vendor": "Vendors: ask who the vendor is, what they supply, the monthly cost and when the contract ends (YYYY-MM-DD). Name is required.",
    "add_goal": "Goals: ask what the goal is. Use this quarter unless the owner names another.",
}


def clean_person(args: dict) -> tuple[dict, str]:
    email = normalize_email(args.get("email"))
    phone = str(args.get("phone") or "").strip()
    if email and not valid_email(email):
        return {}, "That email address does not look right. Ask the owner to check it, or leave it out."
    if phone and not _PHONE.match(phone):
        return {}, "That phone number does not look right. Ask the owner to check it, or leave it out."
    return {"email": email, "phone": phone}, ""


def clean_contact(args: dict) -> tuple[dict, str]:
    name = _text(args.get("name"), 120)
    if not name:
        return {}, "A name is needed. Ask the owner for the contact's name."
    person, reason = clean_person(args)
    if reason:
        return {}, reason
    return {"name": name, **person, "company": _text(args.get("company"), 160)}, ""


def clean_company(args: dict) -> tuple[dict, str]:
    name = _text(args.get("name"), 160)
    if not name:
        return {}, "A company name is needed. Ask the owner for it."
    person, reason = clean_person(args)
    if reason:
        return {}, reason
    value, why = parse_money(args.get("deal_value"))
    if why:
        return {}, why.replace("budget", "deal value")
    return {
        "name": name,
        "industry": _text(args.get("industry"), 80),
        "city": _text(args.get("city"), 80),
        "stage": _text(args.get("stage"), 40) or "New",
        "deal_value": value,
        "contact_name": _text(args.get("contact_name"), 120),
        "notes": str(args.get("notes") or "").strip()[:1000],
        **person,
    }, ""


def clean_task(args: dict, zone: str) -> tuple[dict, str]:
    title = _text(args.get("title"), 200)
    if not title:
        return {}, "A title is needed. Ask the owner what the task is."
    raw = str(args.get("due_at") or "").strip()
    due = None
    if raw:
        try:
            due = datetime.fromisoformat(raw.replace("Z", "+00:00"))
        except ValueError:
            return {}, "The due time was not understood. Ask the owner for the day and time, or leave it out."
        if due.tzinfo is None:
            due = due.replace(tzinfo=zone_of(zone))
    return {"title": title, "due_at": due}, ""


def _lines(args: dict) -> tuple[list[dict], Decimal | None, str]:
    raw = args.get("lines")
    lines: list[dict] = []
    for item in (raw if isinstance(raw, list) else [])[:_MAX_LINES]:
        if not isinstance(item, dict):
            continue
        price, why = parse_money(item.get("unit_price"))
        if why or price is None:
            return [], None, "A line price is not a number. Ask the owner for the price."
        try:
            qty = max(int(item.get("qty") or 1), 1)
        except (TypeError, ValueError):
            qty = 1
        lines.append({"sku": _text(item.get("description"), 120) or "Item", "qty": qty, "unit_price": price})
    if lines:
        return lines, sum((line["unit_price"] * line["qty"] for line in lines), Decimal("0.00")), ""
    total, why = parse_money(args.get("total"))
    if why:
        return [], None, why.replace("budget", "total")
    return [], total, ""


def _customer(args: dict) -> tuple[dict, str]:
    name = _text(args.get("customer"), 120)
    if not name:
        return {}, "Who is it for? Ask the owner for the customer's name."
    person, reason = clean_person(args)
    if reason:
        return {}, reason
    return {"name": name, **person}, ""


def clean_quote(args: dict) -> tuple[dict, str]:
    title = _text(args.get("title"), 160)
    if not title:
        return {}, "A title is needed. Ask the owner what the quote is for."
    customer, reason = _customer(args)
    if reason:
        return {}, reason
    lines, total, why = _lines(args)
    if why:
        return {}, why
    if total is None or total <= 0:
        return {}, "The quote needs items with prices, or a total. Ask the owner for them."
    return {"title": title, "customer": customer, "lines": lines or [{"sku": title[:120], "qty": 1, "unit_price": total}], "total": total}, ""


def clean_invoice(args: dict) -> tuple[dict, str]:
    customer, reason = _customer(args)
    if reason:
        return {}, reason
    lines, total, why = _lines(args)
    if why:
        return {}, why
    if total is None or total <= 0:
        return {}, "The invoice needs an amount. Ask the owner for it."
    due = None
    raw = str(args.get("due_on") or "").strip()
    if raw:
        try:
            due = date.fromisoformat(raw[:10])
        except ValueError:
            return {}, "The due date was not understood. Ask the owner for a date, or leave it out."
    return {"customer": customer, "total": total, "due_on": due}, ""


def clean_goal(args: dict) -> tuple[dict, str]:
    title = _text(args.get("title"), 160)
    if not title:
        return {}, "A title is needed. Ask the owner what the goal is."
    now = datetime.now(timezone.utc)
    year = _whole(args.get("year"), now.year)
    quarter = _whole(args.get("quarter"), (now.month - 1) // 3 + 1)
    status = _text(args.get("status"), 20).lower().replace(" ", "_") or "planned"
    progress = _whole(args.get("progress"), 0)
    if not 2000 <= year <= 2100 or quarter not in (1, 2, 3, 4):
        return {}, "The year or quarter is not right. Ask the owner which quarter."
    if status not in _STATUSES:
        return {}, "Status must be planned, on track, at risk or done."
    if not 0 <= progress <= 100:
        return {}, "Progress is a number from 0 to 100."
    detail = str(args.get("detail") or "").strip()[:4000]
    return {"title": title, "detail": detail, "goal_year": year, "quarter": quarter, "status": status, "progress": progress}, ""


def _whole(value, default: int) -> int:
    try:
        return int(value) if value not in (None, "") else default
    except (TypeError, ValueError):
        return -1


def clean_vendor(body: dict) -> tuple[dict, str]:
    """Returns the fields to save, or a reason in plain words."""
    name = str(body.get("name") or "").strip()
    if not name:
        return {}, "A vendor needs a name."
    end_text = str(body.get("contract_end") or "").strip()
    end: date | None = None
    if end_text:
        try:
            end = date.fromisoformat(end_text)
        except ValueError:
            return {}, "The contract end date should look like 2027-03-31."
    try:
        cost = float(body.get("monthly_cost") or 0)
    except (TypeError, ValueError):
        return {}, "Monthly cost should be a number."
    if cost < 0:
        return {}, "Monthly cost cannot be negative."
    email = normalize_email(body.get("contact_email"))[:200]
    if email and not valid_email(email):
        return {}, "That email address does not look right."
    return {
        "name": name[:120],
        "category": str(body.get("category") or "").strip()[:60],
        "contact_email": email,
        "monthly_cost": cost,
        "contract_end": end,
        "notes": str(body.get("notes") or "").strip()[:500],
    }, ""
