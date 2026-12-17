"""Turn a lead from outside the CRM into one clean record. Pure functions: no database, no network.

Texting consent is never assumed. It is recorded only when the source says the person agreed AND gives the wording they agreed to.
"""

import re

_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
_YES = ("yes", "y", "true", "agree", "i agree", "opt in", "opt-in", "ok", "okay", "i consent", "consent")
_CONSENT_FIELD = re.compile(r"\b(sms|consent|opt[ -]?in|text messages?|texts|texting|text me)\b")
MAX_TEXT = 500


def digits(value: object) -> str:
    return "".join(ch for ch in str(value or "") if ch.isdigit())


def clean_phone(value: object) -> str:
    """Digits only, with the US country code added to a ten digit number. Anything that is not a phone number becomes empty."""
    found = digits(value)
    if len(found) == 10:
        found = "1" + found
    return found if 11 <= len(found) <= 15 else ""


def clean_email(value: object) -> str:
    text = str(value or "").strip().lower()
    return text if _EMAIL.match(text) and len(text) <= 200 else ""


def _text(value: object, limit: int = MAX_TEXT) -> str:
    return " ".join(str(value or "").split())[:limit]


def agreed(value: object) -> bool:
    return str(value or "").strip().lower().strip(".!") in _YES


def normalize(raw: dict, source: str, campaign: str = "", external_id: str = "") -> dict:
    """Return {"lead": {...}, "problems": [...]}. A lead needs a way to reach the person: a phone or an email."""
    first, last = _text(raw.get("first_name"), 80), _text(raw.get("last_name"), 80)
    name = _text(raw.get("name") or raw.get("full_name") or f"{first} {last}", 160)
    phone = clean_phone(raw.get("phone") or raw.get("phone_number"))
    email = clean_email(raw.get("email"))
    problems: list[str] = []
    if not phone and not email:
        problems.append("The lead has no usable phone number or email address")
    if not name:
        name = email.split("@")[0] if email else (f"+{phone}" if phone else "")
    consent_text = _text(raw.get("consent_text"), 600)
    wants = raw.get("sms_consent")
    sms_consent = bool(phone) and (wants is True or agreed(wants)) and bool(consent_text)
    lead = {
        "name": name,
        "phone": phone,
        "email": email,
        "problem": _text(raw.get("problem") or raw.get("message")),
        "postal_code": _text(raw.get("postal_code") or raw.get("zip_code") or raw.get("zip"), 12),
        "source": _text(source, 60) or "webhook",
        "campaign": _text(raw.get("campaign") or campaign, 160),
        "external_id": _text(raw.get("external_id") or external_id, 120),
        "sms_consent": sms_consent,
        "consent_text": consent_text if sms_consent else "",
        "consent_claimed_without_wording": (wants is True or agreed(wants)) and not consent_text,
    }
    return {"lead": lead, "problems": problems}


def meta_fields(lead_json: dict) -> dict:
    """Flatten a Meta lead ({field_data: [{name, values}]}) into the shape `normalize` reads.

    Questions that are not a known field are joined into the problem text so nothing the person typed is lost.
    """
    flat: dict[str, str] = {}
    extra: list[str] = []
    consent_text = ""
    agreed_to = False
    for item in lead_json.get("field_data") or []:
        name = str(item.get("name") or "").strip()
        values = item.get("values") or []
        value = _text(values[0] if values else "")
        key = name.lower()
        if not name or not value:
            continue
        if _CONSENT_FIELD.search(key.replace("_", " ")):
            if agreed(value) or "agree" in value.lower() or "consent" in value.lower():
                agreed_to = True
                consent_text = f"Meta lead form answer to '{name}': {value}"
            continue
        if key in {"full_name", "first_name", "last_name", "email", "phone_number", "phone", "zip_code", "post_code", "postal_code", "city", "state"}:
            flat["postal_code" if key in {"zip_code", "post_code", "postal_code"} else key] = value
        else:
            extra.append(f"{name.replace('_', ' ')}: {value}")
    if extra:
        flat["problem"] = "; ".join(extra)[:MAX_TEXT]
    if agreed_to:
        flat["sms_consent"] = "true"
        flat["consent_text"] = consent_text
    return flat
