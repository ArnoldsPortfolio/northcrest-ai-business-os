"""Actions the owner can ask the Personal Assistant to take. The model only proposes them. Nothing runs until the owner confirms."""

import hashlib
import json
import re
from datetime import datetime, timedelta, timezone

from northcrest_assistant.email_check import normalize_email, valid_email
from northcrest_assistant.plain_text import NO_PLEASE_RULE

KINDS = ("add_contact", "create_meeting", "create_task", "send_email")
MAX_PER_TURN = 6
# A cheap gate. Plain questions skip the extra model call entirely.
_INTENT = re.compile(
    r"\b(add|create|schedule|book|set up|remind|email|e-mail|send|put|make|log|save|new contact|new task)\b",
    re.IGNORECASE,
)
_ASK = (
    "You turn the owner's message into actions for their business desk. "
    "Allowed kinds and args: "
    'add_contact {"full_name","email","phone"}; '
    'create_meeting {"title","starts_at","duration_minutes","location","notes"}; '
    'create_task {"title","due_at"}; '
    'send_email {"to","subject","body"} ("to" empty means the owner). '
    "Times are ISO 8601 with a UTC offset. Use the current time given to resolve words like tomorrow. "
    "Only include an action the owner clearly asked for. Never invent an email address, phone number or time. "
    "If a required value is missing, leave that action out. "
    'Reply with only JSON: {"actions":[{"kind":"...","args":{...}}]}. If nothing was asked, reply {"actions":[]}.'
    f" {NO_PLEASE_RULE}"
)


def wants_action(text: str) -> bool:
    return bool(_INTENT.search(text or ""))


def wants_agenda(text: str) -> bool:
    return bool(re.search(r"\b(calendar|agenda|schedule|week|appointments?|meetings?)\b", text or "", re.IGNORECASE))


def build_messages(history: list[dict[str, str]], text: str, now: datetime, agenda: list[str]) -> list[dict[str, str]]:
    lines = [f"Current time: {now.astimezone(timezone.utc).isoformat()}"]
    if agenda:
        lines.append("Next 7 days on the calendar:\n" + "\n".join(agenda))
    lines += [f"{item.get('role', 'user')}: {item.get('content', '')}" for item in history[-4:]]
    lines.append(f"owner: {text}")
    return [{"role": "system", "content": _ASK}, {"role": "user", "content": "\n".join(lines)}]


def parse(raw: str, now: datetime) -> list[dict]:
    """Model text to checked actions. Anything unusable is dropped, never raised."""
    match = re.search(r"\{.*\}", raw or "", re.DOTALL)
    if match is None:
        return []
    try:
        items = json.loads(match.group(0)).get("actions") or []
    except (ValueError, AttributeError):
        return []
    found = []
    for item in items if isinstance(items, list) else []:
        if not isinstance(item, dict):
            continue
        args = clean(str(item.get("kind") or ""), item.get("args") if isinstance(item.get("args"), dict) else {}, now)
        if args is not None:
            found.append({"kind": str(item["kind"]), "args": args})
    return found[:MAX_PER_TURN]


def payload_hash(kind: str, args: dict) -> str:
    """A fingerprint of exactly what the owner is asked to approve. Confirming checks it again."""
    return hashlib.sha256(json.dumps({"kind": kind, "args": args}, sort_keys=True, default=str).encode()).hexdigest()


def clean(kind: str, args: dict, now: datetime) -> dict | None:
    """Validate and normalise one action. None means it cannot run as asked."""
    if kind == "add_contact":
        return _contact(args)
    if kind == "create_meeting":
        return _meeting(args)
    if kind == "create_task":
        return _task(args, now)
    if kind == "send_email":
        return _mail(args)
    if kind == "create_quote":
        return _quote(args)
    return None


def summary(kind: str, args: dict) -> str:
    if kind == "add_contact":
        return f"Add contact {args['full_name']}"
    if kind == "create_meeting":
        return f"Schedule {args['title']}"
    if kind == "create_task":
        return f"Create task: {args['title']}"
    if kind == "create_quote":
        return f"Draft quote: {args.get('title') or 'Quote'}"
    return f"Email: {args['subject']}"


def details(kind: str, args: dict) -> dict[str, str]:
    """The lines the confirm card shows. Only what will be written."""
    if kind == "add_contact":
        return _present({"Name": args["full_name"], "Email": args["email"], "Phone": args["phone"]})
    if kind == "create_meeting":
        return _present({"When": args["starts_at"], "Minutes": str(args["duration_minutes"]), "Where": args["location"], "Notes": args["notes"]})
    if kind == "create_task":
        return _present({"Due": args["due_at"] or ""})
    if kind == "create_quote":
        return _present({"For": str(args.get("customer") or ""), "Total": quote_total(args)})
    return _present({"To": args["to"] or "You", "Subject": args["subject"], "Body": args["body"]})


def _quote(args: dict) -> dict | None:
    """A quote waiting for a yes keeps the model's own arguments. They are checked again when the quote is saved."""
    from northcrest_assistant import desk_intake

    _, reason = desk_intake.clean_quote(args)
    return None if reason else dict(args)


def quote_total(args: dict) -> str:
    from northcrest_assistant import desk_intake

    fields, reason = desk_intake.clean_quote(args)
    return "" if reason else f"${fields['total']:,.2f}"


def _present(rows: dict[str, str]) -> dict[str, str]:
    return {label: value for label, value in rows.items() if value}


def _text(value, limit: int) -> str:
    return str(value or "").strip()[:limit]


def _instant(value, now: datetime) -> datetime | None:
    try:
        parsed = datetime.fromisoformat(str(value).strip().replace("Z", "+00:00"))
    except ValueError:
        return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)


def _contact(args: dict) -> dict | None:
    name = _text(args.get("full_name"), 160)
    email = normalize_email(args.get("email"))[:200]
    if not name or (email and not valid_email(email)):
        return None
    return {"full_name": name, "email": email, "phone": _text(args.get("phone"), 40)}


def _meeting(args: dict) -> dict | None:
    title = _text(args.get("title"), 160)
    start = _instant(args.get("starts_at"), datetime.now(timezone.utc))
    if not title or start is None:
        return None
    try:
        minutes = min(max(int(args.get("duration_minutes") or 60), 15), 480)
    except (TypeError, ValueError):
        minutes = 60
    return {
        "title": title,
        "starts_at": start.isoformat(),
        "duration_minutes": minutes,
        "location": _text(args.get("location"), 160),
        "notes": _text(args.get("notes"), 4000),
    }


def _task(args: dict, now: datetime) -> dict | None:
    title = _text(args.get("title"), 200)
    if not title:
        return None
    due = _instant(args.get("due_at"), now) if args.get("due_at") else None
    return {"title": title, "due_at": due.isoformat() if due else ""}


def _mail(args: dict) -> dict | None:
    to = normalize_email(args.get("to"))[:200]
    subject = _text(args.get("subject"), 200)
    body = _text(args.get("body"), 4000)
    if not subject or not body or (to and not valid_email(to)):
        return None
    return {"to": to, "subject": subject, "body": body}


def meeting_end(args: dict) -> datetime:
    return datetime.fromisoformat(args["starts_at"]) + timedelta(minutes=int(args["duration_minutes"]))
