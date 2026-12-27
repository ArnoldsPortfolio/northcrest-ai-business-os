"""Lead forms and email marketing: the plain rules, with no database and no network."""

import html
import re
import secrets

_EMAIL = re.compile(r"^[^@\s,;<>]+@[^@\s,;<>]+\.[^@\s,;<>]+$")
_PHONE = re.compile(r"^[0-9+()\-.\s]{7,25}$")
MAX_BATCH = 100
# [Placeholder: counsel to review this consent wording]
FORM_TEXT_CONSENT = (
    "Text me about my request at this number. Message and data rates may apply. Reply STOP to opt out. [Placeholder: counsel to review this consent wording]"
)


def new_token() -> str:
    return secrets.token_urlsafe(24)


def valid_email(value: str) -> bool:
    return bool(_EMAIL.match(value.strip())) and len(value) <= 200


def parse_subscriber_lines(text: str) -> tuple[list[tuple[str, str]], list[str]]:
    """One person per line: 'email', 'email, Name' or 'Name <email>'. Returns people and the lines that were not usable."""
    people: list[tuple[str, str]] = []
    bad: list[str] = []
    seen: set[str] = set()
    for raw in text.splitlines():
        line = raw.strip()
        if not line:
            continue
        angle = re.match(r"^(.*)<([^<>]+)>$", line)
        if angle:
            name, email = angle.group(1).strip(" \"'"), angle.group(2).strip()
        else:
            parts = [part.strip() for part in re.split(r"[,;\t]", line, maxsplit=1)]
            email, name = parts[0], (parts[1] if len(parts) > 1 else "")
        email = email.lower()
        if not valid_email(email):
            bad.append(line[:80])
            continue
        if email in seen:
            continue
        seen.add(email)
        people.append((email, name[:120]))
    return people, bad


def clean_campaign(data: dict) -> tuple[dict, str]:
    name = " ".join(str(data.get("name") or "").split())[:80]
    subject = " ".join(str(data.get("subject") or "").split())[:160]
    body = str(data.get("body") or "").strip()[:8000]
    if not name:
        return {}, "Give the campaign a name."
    if not subject:
        return {}, "Write a subject line."
    if not body:
        return {}, "Write the message."
    return {"name": name, "subject": subject, "body": body}, ""


def render_email(body: str, person_name: str, company: str, address: str, unsubscribe_url: str) -> str:
    """The message with the first name filled in, plus the footer every marketing email must carry."""
    first = (person_name.split() or [""])[0]
    text = body.replace("{first_name}", first or "there")
    footer = f"\n\n--\nYou are getting this because you asked to hear from {company}.\n{company}, {address}\nUnsubscribe: {unsubscribe_url}\n"
    return text + footer


def clean_form(data: dict) -> tuple[dict, str]:
    name = " ".join(str(data.get("name") or "").split())[:80]
    if not name:
        return {}, "Give the form a name."
    return {
        "name": name,
        "title": " ".join(str(data.get("title") or "").split())[:120] or name,
        "intro": " ".join(str(data.get("intro") or "").split())[:400],
        "ask_phone": bool(data.get("ask_phone", True)),
        "ask_message": bool(data.get("ask_message", True)),
        "offer_updates": bool(data.get("offer_updates", False)),
        "source": " ".join(str(data.get("source") or "").split())[:60] or "web form",
    }, ""


def clean_submission(form: dict, data: dict) -> tuple[dict, str]:
    """A visitor's answers. A filled hidden field means a bot, so it is dropped without a word."""
    if str(data.get("website") or "").strip():
        return {}, "bot"
    name = " ".join(str(data.get("name") or "").split())[:120]
    email = str(data.get("email") or "").strip().lower()
    phone = str(data.get("phone") or "").strip()[:25] if form["ask_phone"] else ""
    if not name:
        return {}, "Please tell us your name."
    if not valid_email(email) and not phone:
        return {}, "Please give an email or a phone number so we can reach you."
    if email and not valid_email(email):
        return {}, "That email address does not look right."
    if phone and not _PHONE.match(phone):
        return {}, "That phone number does not look right."
    message = " ".join(str(data.get("message") or "").split())[:1000] if form["ask_message"] else ""
    wants_updates = bool(form["offer_updates"] and str(data.get("updates") or "").lower() in ("1", "true", "on", "yes"))
    return {
        "name": name,
        "email": email,
        "phone": phone,
        "problem": message,
        "budget": None,
        "postal_code": "",
        "source": form["source"],
        "updates": wants_updates,
        "sms_consent": bool(phone and str(data.get("sms_consent") or "").lower() in ("1", "true", "on", "yes")),
    }, ""


def _field(label: str, name: str, kind: str = "text", required: bool = False) -> str:
    req = " required" if required else ""
    return f"<label>{html.escape(label)}<input name='{name}' type='{kind}'{req}></label>"


def form_html(form: dict, company: str, action: str) -> str:
    rows = [_field("Your name", "name", required=True), _field("Email", "email", "email")]
    if form["ask_phone"]:
        rows.append(_field("Phone", "phone", "tel"))
        rows.append(f"<label class='check'><input type='checkbox' name='sms_consent' value='1'> {html.escape(FORM_TEXT_CONSENT)}</label>")
    if form["ask_message"]:
        rows.append("<label>How can we help?<textarea name='message' rows='4'></textarea></label>")
    if form["offer_updates"]:
        rows.append(f"<label class='check'><input type='checkbox' name='updates' value='1'> Send me news and offers from {html.escape(company)}</label>")
    rows.append("<input name='website' tabindex='-1' autocomplete='off' style='position:absolute;left:-9999px' aria-hidden='true'>")
    intro = f"<p class='intro'>{html.escape(form['intro'])}</p>" if form["intro"] else ""
    return (
        "<!doctype html><meta charset='utf-8'><meta name=viewport content='width=device-width,initial-scale=1'>"
        f"<title>{html.escape(form['title'])}</title>"
        "<style>body{font-family:system-ui;max-width:30rem;margin:2rem auto;padding:0 1rem;color:#0f172a}"
        "label{display:block;margin:.75rem 0;font-weight:600;font-size:.9rem}input,textarea{display:block;width:100%;box-sizing:border-box;margin-top:.25rem;"
        "padding:.6rem;border:1px solid #94a3b8;border-radius:.5rem;font:inherit}.check{font-weight:400}.check input{display:inline;width:auto}"
        ".intro{color:#475569}button{margin-top:1rem;padding:.7rem 1.2rem;border:0;border-radius:.5rem;background:#0f172a;color:#fff;font:inherit;"
        "font-weight:700}</style>"
        f"<h1 style='font-size:1.4rem'>{html.escape(form['title'])}</h1>{intro}"
        f"<form method='post' action='{html.escape(action)}'>{''.join(rows)}<button type='submit'>Send</button></form>"
    )
