"""In-memory F1 ports. Tests and the default graph use these. No network."""

from uuid import uuid4

from northcrest_workflows.f1.normalize import normalize_lead
from northcrest_workflows.f1.score import preliminary_score, scored_lead


class MemoryLeadSource:
    def normalize(self, raw: dict) -> dict:
        return normalize_lead(raw)


class MemoryTenancy:
    def __init__(self, missing_keys: frozenset[str] = frozenset({"unknown"})) -> None:
        self._missing = missing_keys

    def found(self, raw: dict) -> bool:
        if str(raw.get("form_key") or "") in self._missing:
            return False
        return True


class MemoryCrm:
    def __init__(self) -> None:
        self.leads: list[dict] = []
        self.notes: list[dict] = []

    def find_open(self, raw: dict) -> dict | None:
        contact = raw.get("contact") or {}
        phone = str(contact.get("phone") or "")
        email = str(contact.get("email") or "")
        external = str(raw.get("external_id") or "")
        for lead in self.leads:
            if lead["status"] != "open":
                continue
            if phone and lead["phone"] == phone:
                return lead
            if email and lead["email"] == email:
                return lead
            if external and lead["external_id"] == external:
                return lead
        return None

    def merge(self, raw: dict) -> dict:
        self.notes.append({"lead_id": raw.get("lead_id"), "message": raw.get("message") or ""})
        for lead in self.leads:
            if str(lead["id"]) == str(raw.get("lead_id")):
                return lead
        return {"status": "open"}

    def create(self, raw: dict) -> dict:
        contact = raw.get("contact") or {}
        external = str(raw.get("external_id") or "") or f"f1-{uuid4()}"
        existing = self._by_external(external)
        if existing is not None:
            return _existing(existing)
        scored = preliminary_score(raw)
        lead = {
            "id": str(uuid4()),
            "contact_id": str(uuid4()),
            "status": "open",
            "phone": str(contact.get("phone") or ""),
            "email": str(contact.get("email") or ""),
            "external_id": external,
            "score": scored.score,
            "tier": scored.tier,
            "assigned_owner_id": "owner-1",
        }
        self.leads.append(lead)
        return scored_lead(lead["id"], lead["contact_id"], scored, "owner-1", external)

    def _by_external(self, external: str) -> dict | None:
        for lead in self.leads:
            if lead["external_id"] == external:
                return lead
        return None


class MemoryNotify:
    def __init__(self) -> None:
        self.alerts: list[str] = []

    def alert_rejected(self) -> None:
        self.alerts.append("unknown_tenant")


class MemoryConsent:
    def __init__(self, sms: dict[str, bool] | None = None) -> None:
        self.sms = dict(sms or {})
        self.email_only: list[str] = []

    def sms_on_file(self, phone: str) -> bool:
        return bool(self.sms.get(phone))

    def flag_email_only(self, raw: dict) -> None:
        phone = str((raw.get("contact") or {}).get("phone") or "")
        self.email_only.append(phone)
        if phone:
            self.sms[phone] = False


class MemoryPorts:
    def __init__(self, sms: dict[str, bool] | None = None) -> None:
        self.lead_source = MemoryLeadSource()
        self.tenancy = MemoryTenancy()
        self.crm = MemoryCrm()
        self.notify = MemoryNotify()
        self.consent = MemoryConsent(sms)


def _existing(lead: dict) -> dict:
    return scored_lead(
        lead["id"],
        lead["contact_id"],
        _Kept(int(lead["score"]), str(lead["tier"])),
        lead["assigned_owner_id"],
        lead["external_id"],
    )


class _Kept:
    def __init__(self, score: int, tier: str) -> None:
        self.score = score
        self.tier = tier
