"""Rules for self-serve texting numbers: validation, hosted policy slug, and the carrier payload.

No database and no network. EIN digits stay in this module only long enough to seal or to build a payload.
"""

from __future__ import annotations

import re
import secrets

from northcrest_core.sealed import SealError, seal, sealing_ready, unseal

NUMBER_TYPES = frozenset({"local", "toll_free"})
STATUSES = (
    "not_started",
    "draft",
    "number_provisioned",
    "submitted",
    "in_review",
    "approved",
    "rejected",
)
AREA_CODE = re.compile(r"^[0-9]{3}$")
EIN_DIGITS = re.compile(r"^[0-9]{9}$")
SLUG = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
WEBSITE = re.compile(r"^https://[^\s]+$", re.IGNORECASE)
TOLL_FREE_PREFIXES = ("800", "833", "844", "855", "866", "877", "888")

CONSENT_DISCLOSURE = "Reply STOP to opt out, HELP for help. Message and data rates may apply."
PRIVACY_CLAUSE = "Mobile opt-in data will not be shared with third parties or affiliates for marketing or promotional purposes."
LEGAL_PLACEHOLDER = "Placeholder for Arnold or counsel. Carrier-required wording is shown until counsel replaces it."
_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")

_STATUS_WORDS = {
    "not_started": "Not started",
    "draft": "Draft",
    "number_provisioned": "Number provisioned",
    "submitted": "Submitted",
    "in_review": "In review",
    "approved": "Approved",
    "rejected": "Rejected",
}


class OnboardingRejected(Exception):
    """The owner sent a field the carrier or this app cannot use."""


def status_label(status: str) -> str:
    return _STATUS_WORDS.get(status, status)


def live_provisioning_enabled(environ: dict[str, str] | None = None) -> bool:
    import os

    source = environ if environ is not None else os.environ
    return str(source.get("SIGNALWIRE_LIVE_PROVISIONING", "")).strip() == "1"


def webhook_urls(base_url: str) -> dict[str, str]:
    root = base_url.rstrip("/")
    return {
        "sms_url": f"{root}/v1/webhooks/signalwire/sms",
        "voice_url": f"{root}/v1/webhooks/signalwire/voice",
        "status_url": f"{root}/v1/webhooks/signalwire/status",
    }


def hosted_policy_url(base_url: str, slug: str) -> str:
    if not slug:
        return ""
    return f"{base_url.rstrip('/')}/sms-policy/{slug}"


def make_slug(legal_name: str) -> str:
    stem = re.sub(r"[^a-z0-9]+", "-", legal_name.lower()).strip("-")[:40] or "company"
    return f"{stem}-{secrets.token_hex(3)}"


def clean_ein(value: object) -> str:
    digits = "".join(ch for ch in str(value or "") if ch.isdigit())
    if not EIN_DIGITS.fullmatch(digits):
        raise OnboardingRejected("Enter the 9-digit EIN, for example 12-3456789")
    return digits


def ein_last4(ein: str) -> str:
    return ein[-4:]


def seal_ein(ein: str) -> str:
    if not sealing_ready():
        raise OnboardingRejected("CONNECTOR_SECRET is not set, so the EIN cannot be stored safely")
    try:
        return seal(ein)
    except SealError as exc:
        raise OnboardingRejected(str(exc)) from exc


def open_ein(sealed: str) -> str:
    if not sealed:
        raise OnboardingRejected("No EIN is stored for this company")
    try:
        return unseal(sealed)
    except SealError as exc:
        raise OnboardingRejected("The stored EIN could not be read. Enter it again.") from exc


def clean_area_code(value: object, number_type: str) -> str:
    text = "".join(ch for ch in str(value or "") if ch.isdigit())
    if number_type == "toll_free" and not text:
        return ""
    if not AREA_CODE.fullmatch(text):
        raise OnboardingRejected("Enter a 3-digit area code")
    if number_type == "toll_free" and text not in TOLL_FREE_PREFIXES:
        raise OnboardingRejected("Toll-free area codes are 800, 833, 844, 855, 866, 877, or 888")
    return text


def clean_number_type(value: object) -> str:
    kind = str(value or "").strip()
    if kind not in NUMBER_TYPES:
        raise OnboardingRejected("Choose a local number or a toll-free number")
    return kind


def e164(value: object) -> str:
    digits = clean_phone(value)
    if not digits:
        raise OnboardingRejected("Choose a phone number from the list")
    return f"+{digits}"


def matches_type(phone_e164: str, number_type: str, area_code: str) -> None:
    digits = phone_e164.lstrip("+")
    national = digits[1:] if digits.startswith("1") and len(digits) == 11 else digits
    prefix = national[:3]
    if number_type == "local" and prefix in TOLL_FREE_PREFIXES:
        raise OnboardingRejected("That number is toll-free. Choose a local number, or switch to toll-free.")
    if number_type == "toll_free" and prefix not in TOLL_FREE_PREFIXES:
        raise OnboardingRejected("That number is not toll-free. Choose an 8xx number.")
    if area_code and prefix != area_code:
        raise OnboardingRejected("That number is not in the area code you picked")


def clean_profile(raw: dict) -> dict:
    name = " ".join(str(raw.get("legal_business_name") or "").split())
    address = " ".join(str(raw.get("business_address") or "").split())
    website = str(raw.get("website_url") or "").strip()
    contact = " ".join(str(raw.get("contact_name") or "").split())
    email = clean_email(raw.get("contact_email"))
    phone = clean_phone(raw.get("contact_phone"))
    _require(name, "Enter the legal business name")
    _require(address, "Enter the business address")
    if not WEBSITE.match(website):
        raise OnboardingRejected("Enter the website as an https:// address")
    _require(contact, "Enter the authorized contact name")
    if not email:
        raise OnboardingRejected("Enter a valid contact email")
    if not phone:
        raise OnboardingRejected("Enter the contact phone with its area code")
    ein = clean_ein(raw.get("ein"))
    return {
        "legal_business_name": name[:200],
        "business_address": address[:300],
        "website_url": website[:300],
        "contact_name": contact[:120],
        "contact_email": email,
        "contact_phone": f"+{phone}",
        "ein": ein,
        "ein_last4": ein_last4(ein),
    }


def registration_payload(profile: dict, ein: str, number_type: str, phone_e164: str, policy_url: str) -> dict:
    if number_type == "local":
        return _a2p_payload(profile, ein, phone_e164, policy_url)
    return _toll_free_payload(profile, ein, phone_e164, policy_url)


def public_policy(row: dict) -> dict:
    return {
        "legal_business_name": row["legal_business_name"],
        "business_address": row["business_address"],
        "website_url": row["website_url"],
        "contact_name": row["contact_name"],
        "contact_email": row["contact_email"],
        "contact_phone": row["contact_phone"],
        "provisioned_phone_number": row["provisioned_phone_number"],
        "consent_disclosure": CONSENT_DISCLOSURE,
        "privacy_clause": PRIVACY_CLAUSE,
        "legal_placeholder": LEGAL_PLACEHOLDER,
        "consent_checked": False,
    }


def _a2p_payload(profile: dict, ein: str, phone_e164: str, policy_url: str) -> dict:
    dashed = f"{ein[:2]}-{ein[2:]}"
    flow = f"Customers opt in on the hosted SMS page at {policy_url}. The consent box starts unchecked. {CONSENT_DISCLOSURE} {PRIVACY_CLAUSE}"
    return {
        "kind": "a2p_10dlc",
        "phone_number": phone_e164,
        "opt_in_url": policy_url,
        "privacy_url": policy_url,
        "brand": {
            "name": profile["legal_business_name"],
            "company_name": profile["legal_business_name"],
            "ein": dashed,
            "ein_issuing_country": "United States",
            "legal_entity_type": "PRIVATE_PROFIT",
            "company_address": profile["business_address"],
            "company_website": profile["website_url"],
            "contact_email": profile["contact_email"],
            "contact_phone": profile["contact_phone"],
            "company_vertical": "CONSTRUCTION",
        },
        "campaign": {
            "name": f"{profile['legal_business_name']} customer care",
            "sms_use_case": "CUSTOMER_CARE",
            "description": (
                "This campaign sends appointment, quote, and job updates to customers who opted in to receive texts from this home-services business."
            ),
            "sample1": "Hi, this is a reminder that your visit is tomorrow. Reply STOP to opt out.",
            "sample2": "Thanks for reaching out. What day works best for a visit? Reply STOP to opt out.",
            "message_flow": flow,
            "opt_in_message": f"You are opted in to texts from {profile['legal_business_name']}. {CONSENT_DISCLOSURE}",
            "opt_out_message": "You are opted out and will receive no further texts. Reply START to opt back in.",
            "help_message": f"{profile['legal_business_name']} support: {profile['contact_email']}. {CONSENT_DISCLOSURE}",
            "opt_in_keywords": "START,UNSTOP",
            "opt_out_keywords": "STOP,STOPALL,UNSUBSCRIBE,CANCEL,END,QUIT",
            "help_keywords": "HELP,INFO",
            "embedded_link": True,
            "embedded_phone": False,
            "age_gated_content": False,
            "direct_lending": False,
            "lead_generation": False,
            "terms_and_conditions": True,
            "number_pooling_required": False,
        },
    }


def _toll_free_payload(profile: dict, ein: str, phone_e164: str, policy_url: str) -> dict:
    return {
        "kind": "toll_free_verification",
        "phone_number": phone_e164,
        "business_name": profile["legal_business_name"],
        "company_website": profile["website_url"],
        "business_address": profile["business_address"],
        "ein": f"{ein[:2]}-{ein[2:]}",
        "contact_name": profile["contact_name"],
        "contact_email": profile["contact_email"],
        "contact_phone": profile["contact_phone"],
        "use_case": "Customer care texts for appointments, quotes, and job updates.",
        "opt_in_url": policy_url,
        "privacy_url": policy_url,
        "opt_in_description": (f"Customers opt in on {policy_url}. The consent box starts unchecked. {CONSENT_DISCLOSURE} {PRIVACY_CLAUSE}"),
        "sample1": "Hi, this is a reminder that your visit is tomorrow. Reply STOP to opt out.",
        "sample2": "Thanks for reaching out. What day works best for a visit? Reply STOP to opt out.",
        "message_volume": "3 MPS",
    }


def _require(value: str, message: str) -> None:
    if len(value) < 2:
        raise OnboardingRejected(message)


def clean_email(value: object) -> str:
    text = str(value or "").strip().lower()
    return text if _EMAIL.match(text) and len(text) <= 200 else ""


def clean_phone(value: object) -> str:
    digits = "".join(ch for ch in str(value or "") if ch.isdigit())
    if len(digits) == 10:
        digits = "1" + digits
    return digits if 11 <= len(digits) <= 15 else ""
