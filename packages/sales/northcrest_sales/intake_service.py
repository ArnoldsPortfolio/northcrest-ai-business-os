"""Lead intake from outside the CRM: signed webhook sources and Meta lead ads.

An ingest key is shown once and only its hash is stored. A lead is never texted unless the source gave wording the person agreed to.
"""

import hashlib
import secrets

from northcrest_sales.errors import SalesForbidden, SalesNotFound, SalesRejected
from northcrest_sales.intake import normalize

KINDS = ("webhook", "meta")


def hash_key(key: str) -> str:
    return hashlib.sha256(key.encode()).hexdigest()


def _new_key() -> tuple[str, str, str]:
    key = "nci_" + secrets.token_urlsafe(32)
    return key, hash_key(key), key[-4:]


class IntakeService:
    def __init__(self, store, notify=None) -> None:
        self._store = store
        self._notify = notify or (lambda title, body, href: None)

    @staticmethod
    def _owner(role: str) -> None:
        if role != "owner":
            raise SalesForbidden("Only an owner can change lead sources")

    @staticmethod
    def _office(role: str) -> None:
        if role not in {"owner", "dispatcher"}:
            raise SalesForbidden("Lead sources are for the owner and the dispatcher")

    # sources --------------------------------------------------------------------------------------

    def overview(self, role: str, meta_ready: bool) -> dict:
        self._office(role)
        return {
            "sources": [{**row, "id": str(row["id"])} for row in self._store.sources()],
            "events": [{**row, "id": str(row["id"]), "lead_id": str(row["lead_id"]) if row["lead_id"] else None} for row in self._store.recent_events(40)],
            "meta_ready": meta_ready,
        }

    def create(self, role: str, raw: dict) -> dict:
        self._owner(role)
        kind = str(raw.get("kind") or "webhook")
        label = str(raw.get("label") or "").strip()[:80]
        if kind not in KINDS:
            raise SalesRejected("Choose a signed webhook or Meta lead ads")
        if len(label) < 2:
            raise SalesRejected("Give the source a name, for example Facebook spring promo")
        if kind == "meta":
            page = "".join(ch for ch in str(raw.get("page_id") or "") if ch.isalnum())[:40]
            if not page:
                raise SalesRejected("Enter the Facebook Page ID that runs the lead ads")
            return {"message": "Meta source added", "id": self._store.insert_source("meta", label, None, "", page)}
        key, hashed, hint = _new_key()
        source_id = self._store.insert_source("webhook", label, hashed, hint, None)
        return {"message": "Source added. Copy the key now: it is shown only once", "id": source_id, "key": key}

    def rotate(self, role: str, source_id: str) -> dict:
        self._owner(role)
        source = self._store.source(source_id)
        if source is None or source["kind"] != "webhook":
            raise SalesNotFound("That source was not found")
        key, hashed, hint = _new_key()
        self._store.set_source_key(source_id, hashed, hint)
        return {"message": "New key made. The old key no longer works. Copy the new one now", "id": source_id, "key": key}

    def set_active(self, role: str, source_id: str, active: bool) -> str:
        self._owner(role)
        if self._store.source(source_id) is None:
            raise SalesNotFound("That source was not found")
        self._store.set_source_active(source_id, active)
        return "Source turned on" if active else "Source turned off"

    # ingest ----------------------------------------------------------------------------------------

    def ingest(self, source_id: str, kind: str, raw: dict, source_name: str, campaign: str = "", external_id: str = "") -> dict:
        """Save one lead. Returns {outcome, lead_id, reason}. Never raises for a bad lead: it is logged as rejected."""
        parsed = normalize(raw, source_name, campaign, external_id)
        lead = parsed["lead"]
        if parsed["problems"]:
            reason = parsed["problems"][0]
            self._store.insert_event(source_id, kind, "rejected", reason, None, _summary(lead))
            return {"outcome": "rejected", "lead_id": None, "reason": reason}
        lead["external_id"] = lead["external_id"] or _fingerprint(kind, lead)
        existing = self._store.lead_by_external(lead["external_id"])
        if existing:
            self._store.insert_event(source_id, kind, "duplicate", "This lead was already received.", str(existing["id"]), _summary(lead))
            return {"outcome": "duplicate", "lead_id": str(existing["id"]), "reason": "Already received"}
        contact_id = self._store.contact_by(lead["phone"], lead["email"]) or self._store.insert_contact(lead["name"], lead["phone"], lead["email"])
        lead_id = self._store.insert_lead(contact_id, lead)
        note = self._consent(lead)
        self._store.insert_event(source_id, kind, "created", note, lead_id, _summary(lead))
        self._store.touch_source(source_id)
        self._notify("New lead", f"From {lead['source'] or 'a lead source'}", "/sales")
        return {"outcome": "created", "lead_id": lead_id, "reason": note, "phone": lead["phone"]}

    def remember_caller_name(self, external_id: str, name: str) -> None:
        """Fill a phone-placeholder contact name after a call that saved the lead before the name was heard."""
        cleaned = " ".join(str(name or "").split())[:160]
        if not cleaned or not external_id:
            return
        existing = self._store.lead_by_external(external_id)
        if existing is None:
            return
        contact = self._store.contact(str(existing["contact_id"]))
        if contact is None or not _placeholder_name(str(contact.get("full_name") or ""), str(contact.get("phone") or "")):
            return
        self._store.update_contact_name(str(contact["id"]), cleaned)

    def _consent(self, lead: dict) -> str:
        if lead["consent_claimed_without_wording"]:
            return "The source said the person agreed to texts but gave no wording, so no texting consent was recorded."
        if not lead["sms_consent"]:
            return "No texting consent was given."
        if self._store.consent_state(lead["phone"]) is False:
            return "This number replied STOP earlier, so it stays opted out until they reply START."
        self._store.record_consent(lead["phone"], True, lead["source"], lead["consent_text"])
        return "Texting consent recorded with the form wording."


def _fingerprint(kind: str, lead: dict) -> str:
    basis = "|".join([lead["phone"], lead["email"], lead["problem"], lead["source"]])
    return f"{kind}:{hashlib.sha256(basis.encode()).hexdigest()[:20]}"


def _summary(lead: dict) -> dict:
    return {"name": lead["name"], "source": lead["source"], "campaign": lead["campaign"], "has_phone": bool(lead["phone"]), "has_email": bool(lead["email"])}


def _placeholder_name(full_name: str, phone: str) -> bool:
    name = full_name.strip()
    if not name:
        return True
    name_digits = "".join(ch for ch in name if ch.isdigit())
    phone_digits = "".join(ch for ch in phone if ch.isdigit())
    return bool(phone_digits) and name_digits == phone_digits
