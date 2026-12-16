"""Desk replies when no model is connected. Drafts are text. Nothing is sent from here."""

from northcrest_assistant.agent_catalog import PERSONAL_KEY, AgentSpec
from northcrest_assistant.formatting import METRICS_AS_TABLE

_SEND_WORDS = ("send", "text them", "email them", "call them")


def system_for(spec: AgentSpec, personality: str) -> str:
    note = personality.strip()
    base = (
        f"{spec.persona} "
        "Answer the owner from the desk rows you are given. "
        "Do not invent customers, prices, or consent. "
        "Do not send, text, email, or call. A draft stays in the chat until the owner confirms it. "
        f"{METRICS_AS_TABLE}"
    )
    if not note:
        return base
    return f"{base}\n\n{note}"


def offline_reply(spec: AgentSpec, user_text: str, fleet: dict) -> str:
    asked = (user_text or "").strip()
    if spec.key == "cs-voice-receptionist":
        return _receptionist(asked, fleet)
    if spec.key == "sales-lead-follow-up":
        return _sales(asked, fleet)
    if spec.key == PERSONAL_KEY:
        return ""
    return _default(spec, asked, fleet)


def outbound_draft(user_text: str) -> dict | None:
    """A proposal only. The send port runs later, after the owner confirms."""
    lowered = (user_text or "").lower()
    if not any(word in lowered for word in _SEND_WORDS):
        return None
    channel = "email" if "email" in lowered else "voice" if "call" in lowered else "sms"
    return {
        "channel": channel,
        "body": "Draft only. Nothing has been sent. Confirm the address before it can go out.",
    }


def draft_from_reply(body: str) -> dict | None:
    """The sentence after Draft: is the message the owner can confirm. It is not a send."""
    marker = "Draft:"
    if marker not in (body or ""):
        return None
    sentence = body.split(marker, 1)[1]
    if "Nothing is sent" in sentence:
        sentence = sentence.split("Nothing is sent", 1)[0]
    cleaned = sentence.strip()
    if not cleaned:
        return None
    return {"channel": "sms", "body": cleaned}


def merge_draft(proposed: dict | None, reply: str) -> dict | None:
    found = draft_from_reply(reply)
    if found is None:
        return proposed
    channel = proposed.get("channel") if proposed else found["channel"]
    return {"channel": channel, "body": found["body"]}


def _receptionist(asked: str, fleet: dict) -> str:
    lines = ["This is Alex, the Voice Receptionist."]
    if _role_play(asked):
        lines.append("Thanks for calling. How can I help today? I will not place a real call from this chat.")
    appointments = fleet.get("appointments") or []
    activity = [row for row in fleet.get("activity") or [] if _front_desk(row)]
    if not appointments and not activity:
        lines.append("No calls or messages are stored on this desk yet.")
    else:
        lines.append(f"Appointments on file: {len(appointments)}. Recent front-desk notes: {len(activity)}.")
        for row in activity[:3]:
            lines.append(str(row.get("summary") or row.get("actor_name") or "A note"))
    if outbound_draft(asked):
        lines.append("I can draft a message. It does not go out until you confirm, and only with consent on that channel.")
    return " ".join(lines)


def _sales(asked: str, fleet: dict) -> str:
    leads = fleet.get("leads") or []
    quotes = fleet.get("quotes") or []
    lines = [f"This is Sales. Open leads: {len(leads)}. Quotes on file: {len(quotes)}."]
    waiting = [row for row in quotes if row.get("needs_review") or row.get("status") == "needs_review"]
    if waiting:
        title = waiting[0].get("title") or "A quote"
        lines.append(f"One quote still needs a look: {title}.")
    else:
        lines.append("No quote is marked needs review.")
    if "draft" in asked.lower() or outbound_draft(asked):
        lines.append("Draft: Hi, just checking in on the open quote. Want me to hold a time? Nothing is sent until you confirm.")
    return " ".join(lines)


def _default(spec: AgentSpec, asked: str, fleet: dict) -> str:
    count = sum(len(rows) for rows in fleet.values() if isinstance(rows, list))
    line = f"This is {spec.name}. Desk rows in view: {count}. I will not send a message from this chat."
    if asked:
        return f"{line} You asked: {asked[:160]}"
    return line


def _role_play(text: str) -> bool:
    lowered = text.lower()
    return "role-play" in lowered or "role play" in lowered or "caller" in lowered


def _front_desk(row: dict) -> bool:
    blob = f"{row.get('actor_name') or ''} {row.get('summary') or ''}".lower()
    return any(word in blob for word in ("call", "message", "sms", "receptionist", "follow-up"))
