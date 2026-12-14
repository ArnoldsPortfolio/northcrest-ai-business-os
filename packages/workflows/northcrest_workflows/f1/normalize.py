"""Normalize an inbound lead. Rules live here so every adapter does the same thing."""

from northcrest_workflows.errors import LeadInvalid

_SOURCES = {
    "ad": "ad",
    "ads": "ad",
    "web": "web_form",
    "web_form": "web_form",
    "webform": "web_form",
    "form": "web_form",
    "call": "call",
    "phone": "call",
    "referral": "referral",
    "walk_in": "walk_in",
    "walk-in": "walk_in",
    "walkin": "walk_in",
}


def normalize_lead(raw: dict) -> dict:
    name = " ".join(str(raw.get("name") or "").split())
    contact = raw.get("contact") or {}
    phone = _digits(str(contact.get("phone") or ""))
    email = str(contact.get("email") or "").strip().lower()
    _require(name, phone, email)
    source = _source(str(raw.get("source") or ""))
    return {
        "source": source,
        "name": name[:160],
        "contact": {"phone": phone, "email": email},
        "message": str(raw.get("message") or "").strip()[:4000],
        "service_requested": str(raw.get("service_requested") or "").strip()[:160],
        "campaign": str(raw.get("campaign") or "").strip()[:120],
        "referral_code": str(raw.get("referral_code") or "").strip()[:80],
        "external_id": str(raw.get("external_id") or "").strip()[:120],
        "postal_code": str(raw.get("postal_code") or "").strip()[:16],
        "form_key": str(raw.get("form_key") or "").strip(),
        "dialed_number": str(raw.get("dialed_number") or "").strip(),
        "webhook_secret": str(raw.get("webhook_secret") or "").strip(),
        "live_call": raw.get("live_call"),
    }


def _require(name: str, phone: str, email: str) -> None:
    if not name:
        raise LeadInvalid("A lead needs a name")
    if not phone and not email:
        raise LeadInvalid("A lead needs a phone or an email")


def _source(value: str) -> str:
    token = value.strip().lower().replace(" ", "_")
    if token in _SOURCES:
        return _SOURCES[token]
    if token:
        return token[:40]
    return "web_form"


def _digits(value: str) -> str:
    return "".join(ch for ch in value if ch.isdigit())
