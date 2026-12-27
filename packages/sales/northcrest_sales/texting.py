"""Two-way texting from the CRM. Consent comes first: a number with no opt-in, or one that said STOP, is never texted.

The provider (a mock, or SignalWire once its keys are set) is passed in, so the rules here run the same either way.
"""

import re
from datetime import datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

from northcrest_core.consent import ConsentGate, QuietHours
from northcrest_core.pilot import PilotCapExceeded
from northcrest_core.sms import SmsSendError

from northcrest_sales.access import SalesAccess
from northcrest_sales.errors import SalesForbidden, SalesNotFound, SalesRejected
from northcrest_sales.intake import clean_phone

STOP_WORDS = frozenset({"stop", "stopall", "unsubscribe", "cancel", "end", "quit"})
START_WORDS = frozenset({"start", "unstop"})
HELP_WORDS = frozenset({"help", "info"})
FIELDS = ("first_name", "company", "next_step")
MAX_BODY = 320
NEW_LEAD_BODY = "Hi {first_name}, this is {company}. Thanks for reaching out. {next_step} Reply STOP to opt out."
BOOKED_BODY = "Hi {first_name}, this is {company}. {next_step} Reply here if you need to change it. Reply STOP to opt out."
ASK_DAY = "What day works best for a visit?"
DEFAULTS = [
    {
        "key": "new_lead",
        "label": "First reply to a new lead",
        "body": NEW_LEAD_BODY,
        "delay": 0,
    },
    {
        "key": "booked",
        "label": "Confirmation when a visit is booked",
        "body": BOOKED_BODY,
        "delay": 0,
    },
    {
        "key": "follow_up",
        "label": "Follow-up when there is no reply",
        "body": "Hi {first_name}, {company} here. Just checking in on your request. Reply here and we will get you scheduled. Reply STOP to opt out.",
        "delay": 1440,
    },
]
_CONSENT_WORD = {True: "granted", False: "stopped", None: "none"}
_TOKEN = re.compile(r"\{([a-z_]+)\}")
_STATUS = {"queued": "sent", "accepted": "sent", "sending": "sent", "sent": "sent", "delivered": "delivered", "undelivered": "failed", "failed": "failed"}


def visit_sentence(visit: dict | None, zone: str) -> str:
    """Restates the booked visit in the company's time zone, or asks for a day when nothing is booked yet."""
    if not visit:
        return ASK_DAY
    local = visit["starts_at"].astimezone(ZoneInfo(zone or "America/Los_Angeles"))
    when = f"{local.strftime('%A, %B')} {local.day} at {local.strftime('%I:%M %p').lstrip('0')}"
    who = str(visit.get("technician_name") or "").split()
    return f"Your visit is booked for {when}" + (f" with {who[0]}." if who else ".")


def render(body: str, name: str, company: str, next_step: str = ASK_DAY) -> str:
    first = (name or "").split()[0] if (name or "").strip() else "there"
    values = {"first_name": first, "company": company or "our team", "next_step": next_step}
    return _TOKEN.sub(lambda found: values.get(found.group(1), found.group(0)), body)


def next_open(now: datetime, zone: str, quiet: QuietHours) -> datetime:
    """The first moment texting is allowed: now, or the end of quiet hours in the business's time zone."""
    tz = ZoneInfo(zone or "America/Los_Angeles")
    local = now.astimezone(tz)
    if not quiet.contains(local):
        return now
    opens = local.replace(hour=quiet.end.hour, minute=quiet.end.minute, second=0, microsecond=0)
    if opens <= local:
        opens += timedelta(days=1)
    return opens.astimezone(timezone.utc)


def _clock(value: object, label: str) -> time:
    try:
        hour, minute = str(value).split(":")[:2]
        return time(int(hour), int(minute))
    except (ValueError, TypeError):
        raise SalesRejected(f"{label} must look like 08:00") from None


class TextingService:
    def __init__(self, store, provider, now=None, base_url: str = "", notify=None, pilot=None) -> None:
        self._store = store
        self._notify = notify or (lambda title, body, href: None)
        self._provider = provider
        self._access = SalesAccess()
        self._now = now or (lambda: datetime.now(timezone.utc))
        self._base = base_url.rstrip("/")
        self._pilot = pilot

    # access ---------------------------------------------------------------------------------

    def _allow(self, role: str, owner_only: bool = False) -> None:
        reason = self._access.refusal(role)
        if reason:
            raise SalesForbidden(reason)
        if owner_only and role != "owner":
            raise SalesForbidden("Only an owner can change texting settings")

    def _setup(self) -> tuple[dict, dict]:
        self._store.ensure_texting(DEFAULTS)
        return self._store.texting_settings(), self._store.tenant()

    def _quiet(self, settings: dict) -> QuietHours:
        return QuietHours(settings["quiet_start"], settings["quiet_end"])

    # settings ---------------------------------------------------------------------------------

    def status(self, role: str) -> dict:
        self._allow(role)
        settings, tenant = self._setup()
        live = self._provider.name != "mock"
        return {
            "provider": self._provider.name,
            "live": live,
            "note": "Texts are really sent." if live else "No text provider is connected, so nothing is sent. Messages are recorded as sent to try the flow.",
            "settings": {
                "from_number": settings["from_number"],
                "quiet_start": settings["quiet_start"].strftime("%H:%M"),
                "quiet_end": settings["quiet_end"].strftime("%H:%M"),
                "business_name": settings["business_name"] or tenant["name"],
                "help_reply": settings["help_reply"],
                "timezone": tenant["timezone"],
            },
            "automations": self._store.automations(),
            "webhooks": {"incoming": f"{self._base}/v1/webhooks/signalwire/sms", "status": f"{self._base}/v1/webhooks/signalwire/status"},
            "fields": list(FIELDS),
        }

    def save_settings(self, role: str, raw: dict) -> str:
        self._allow(role, owner_only=True)
        number = str(raw.get("from_number") or "").strip()
        cleaned = clean_phone(number) if number else ""
        if number and not cleaned:
            raise SalesRejected("Enter the sending number with its area code, for example 303 555 0142")
        fields = {
            "from_number": cleaned,
            "quiet_start": _clock(raw.get("quiet_start") or "20:00", "Quiet hours start"),
            "quiet_end": _clock(raw.get("quiet_end") or "08:00", "Quiet hours end"),
            "business_name": str(raw.get("business_name") or "").strip()[:80],
            "help_reply": str(raw.get("help_reply") or "").strip()[:160],
        }
        self._setup()
        self._store.save_texting_settings(fields)
        return "Texting settings saved"

    def save_automation(self, role: str, key: str, raw: dict) -> str:
        self._allow(role, owner_only=True)
        body = str(raw.get("body") or "").strip()
        unknown = [name for name in _TOKEN.findall(body) if name not in FIELDS]
        if not body or len(body) > MAX_BODY:
            raise SalesRejected(f"The message must be between 1 and {MAX_BODY} characters")
        if unknown:
            raise SalesRejected(f"Unknown field {{{unknown[0]}}}. You can use {{first_name}}, {{company}} and {{next_step}}")
        try:
            delay = int(raw.get("delay_minutes") or 0)
        except (TypeError, ValueError):
            raise SalesRejected("The delay must be a number of minutes") from None
        if delay < 0 or delay > 20160:
            raise SalesRejected("The delay must be between 0 minutes and 14 days")
        enabled = bool(raw.get("enabled"))
        settings, _ = self._setup()
        if enabled and not settings["from_number"] and self._provider.name != "mock":
            raise SalesRejected("Set the sending number before you turn on automatic texts")
        if not self._store.save_automation(key, enabled, body, delay):
            raise SalesNotFound("That automation was not found")
        return "Automation saved"

    # sending -----------------------------------------------------------------------------------

    def _decision(self, phone: str, now: datetime, settings: dict, tenant: dict):
        state = self._store.consent_state(phone)
        local = now.astimezone(ZoneInfo(tenant["timezone"] or "America/Los_Angeles"))
        gate = ConsentGate(self._quiet(settings))
        return gate.evaluate(consented=state is True, suppressed=state is False, local_now=local)

    def _row(self, contact_id, lead_id, phone: str, body: str, status: str, **extra) -> dict:
        return {
            "contact_id": contact_id, "lead_id": lead_id, "phone": phone, "direction": "out", "body": body, "status": status, "block_reason": "",
            "provider": "", "provider_id": "", "error": "", "automation_key": None, "send_after": self._now(), "sent_at": None, "created_by": None, **extra,
        }  # fmt: skip

    def _queue(self, contact_id, lead_id, phone: str, body: str, key: str | None, user_id: str | None) -> dict:
        """Record one outbound text: blocked, held for quiet hours, or ready to send. Returns {status, reason, id}."""
        now = self._now()
        settings, tenant = self._setup()
        verdict = self._decision(phone, now, settings, tenant)
        if not verdict.allowed and not verdict.deferred:
            row = self._row(contact_id, lead_id, phone, body, "blocked", block_reason=verdict.reason, automation_key=key, created_by=user_id)
            return {"status": "blocked", "reason": verdict.reason, "id": self._store.insert_sms(row)}
        when = next_open(now, tenant["timezone"], self._quiet(settings)) if verdict.deferred else now
        row = self._row(contact_id, lead_id, phone, body, "queued", send_after=when, automation_key=key, created_by=user_id)
        sms_id = self._store.insert_sms(row)
        return {"status": "queued", "reason": "quiet_hours" if verdict.deferred else "", "id": sms_id, "send_after": when}

    def send(self, role: str, user_id: str, contact_id: str, body: str) -> dict:
        self._allow(role)
        text = str(body or "").strip()
        if not text or len(text) > 1000:
            raise SalesRejected("Write a message of up to 1000 characters")
        contact = self._store.contact(contact_id) or self._missing()
        phone = clean_phone(contact["phone"])
        if not phone:
            raise SalesRejected("This person has no phone number on file")
        lead = self._store.lead_for_contact(contact_id)
        if self._pilot is not None:
            self._pilot.require_sms()
        result = self._queue(contact_id, lead["id"] if lead else None, phone, text, None, user_id)
        if result["status"] == "blocked":
            why = "They told us to stop texting." if result["reason"] == "suppressed" else "No texting consent is recorded for this person."
            raise SalesRejected(f"{why} Nothing was sent.")
        sent = self.run_due()
        message = "Text sent" if sent["sent"] else f"Held until quiet hours end ({result['send_after'].strftime('%H:%M')} UTC)"
        return {"message": message, "thread": self.thread(role, contact_id)}

    @staticmethod
    def _missing():
        raise SalesNotFound("That person was not found")

    # automations and delivery ------------------------------------------------------------------

    def run_due(self) -> dict:
        """Queue any automatic texts that are due, then send everything whose time has come."""
        queued = self._automate()
        sent = failed = 0
        for row in self._store.due(self._now()):
            outcome = self._deliver(row)
            sent += outcome == "sent"
            failed += outcome == "failed"
        return {"queued": queued, "sent": sent, "failed": failed}

    def run_now(self, role: str) -> dict:
        self._allow(role)
        result = self.run_due()
        return {"message": f"{result['queued']} queued, {result['sent']} sent, {result['failed']} failed", **result}

    def _automate(self) -> int:
        settings, tenant = self._setup()
        by_key = {item["key"]: item for item in self._store.automations() if item["enabled"]}
        now = self._now()
        count = 0
        company = settings["business_name"] or tenant["name"]
        if "new_lead" in by_key:
            rule = by_key["new_lead"]
            count += self._queue_all(self._store.first_message_candidates(rule["delay_minutes"], now), rule, company)
        if "booked" in by_key:
            rule = by_key["booked"]
            count += self._queue_all(self._store.booked_candidates(rule["delay_minutes"], now), rule, company)
        if "follow_up" in by_key:
            rule = by_key["follow_up"]
            count += self._queue_all(self._store.follow_up_candidates(rule["delay_minutes"], now), rule, company)
        return count

    def _queue_all(self, rows: list[dict], rule: dict, company: str) -> int:
        count = 0
        zone = self._store.tenant()["timezone"]
        for row in rows:
            phone = clean_phone(row["phone"])
            if not phone:
                continue
            step = visit_sentence(self._store.next_visit(str(row["contact_id"]), self._now()), zone)
            result = self._queue(row["contact_id"], row["lead_id"], phone, render(rule["body"], row["full_name"], company, step), rule["key"], None)
            count += result["status"] == "queued"
        return count

    def _deliver(self, row: dict) -> str:
        settings, _ = self._setup()
        if self._pilot is not None:
            try:
                self._pilot.claim_sms()
            except PilotCapExceeded as exc:
                self._store.update_sms(row["id"], {"status": "failed", "error": str(exc)[:300], "provider": self._provider.name})
                return "failed"
        try:
            sent = self._provider.send(row["phone"], row["body"], settings["from_number"])
        except SmsSendError as exc:
            self._store.update_sms(row["id"], {"status": "failed", "error": str(exc)[:300], "provider": self._provider.name})
            return "failed"
        self._store.update_sms(
            row["id"], {"status": "sent", "provider": self._provider.name, "provider_id": sent["provider_id"], "sent_at": self._now(), "error": ""}
        )
        return "sent"

    # reading the thread --------------------------------------------------------------------------

    def threads(self, role: str) -> dict:
        self._allow(role)
        self._setup()
        items = [
            {"key": row["key"], "contact_id": str(row["contact_id"]) if row["contact_id"] else None, "name": row["contact_name"] or f"+{row['phone']}",
             "last": row["body"][:120], "direction": row["direction"], "status": row["status"], "at": row["created_at"], "unread": row["unread"]}
            for row in self._store.threads()
        ]  # fmt: skip
        return {"items": items}

    def thread(self, role: str, contact_id: str) -> dict:
        self._allow(role)
        contact = self._store.contact(contact_id) or self._missing()
        phone = clean_phone(contact["phone"])
        self._store.mark_read(phone)
        state = self._store.consent_state(phone) if phone else None
        return {
            "contact": {"id": str(contact["id"]), "name": contact["full_name"], "phone": phone},
            "consent": {"state": _CONSENT_WORD[state], "history": self._store.consent_history(phone) if phone else []},
            "messages": [{**row, "id": str(row["id"])} for row in self._store.thread(phone)],
        }

    # incoming -------------------------------------------------------------------------------------

    def receive(self, sender: str, body: str, provider_id: str) -> str | None:
        """Record one incoming text and obey STOP, START and HELP. Returns text to send back, or None."""
        phone = clean_phone(sender) or "".join(ch for ch in sender if ch.isdigit())
        text = (body or "").strip()
        contact = self._store.contact_for_phone(phone)
        lead = self._store.lead_for_contact(str(contact["id"])) if contact else None
        row = self._row(contact["id"] if contact else None, lead["id"] if lead else None, phone, text[:1000], "received", provider_id=provider_id)
        self._store.insert_sms({**row, "direction": "in", "provider": self._provider.name, "sent_at": None})
        word = re.sub(r"[^a-z]", "", text.lower())
        if word in STOP_WORDS:
            self._store.record_consent(phone, False, "inbound text", f"Replied {text.upper()[:20]}")
            return None
        if word in START_WORDS:
            self._store.record_consent(phone, True, "inbound text", f"Replied {text.upper()[:20]}")
            return None
        if word in HELP_WORDS:
            return self._setup()[0]["help_reply"] or None
        self._notify("New text", "Open the app to read it.", "/settings/texting")
        return None

    def delivery_update(self, provider_id: str, status: str, error: str = "") -> bool:
        found = self._store.sms_by_provider(provider_id)
        mapped = _STATUS.get(status.lower())
        if not found or not mapped:
            return False
        if found["status"] == "delivered" and mapped == "sent":
            return True
        self._store.update_sms(found["id"], {"status": mapped, "error": error[:300] if mapped == "failed" else ""})
        return True
