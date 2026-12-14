"""F1 effects. Decision nodes record a flag. Branch functions only read it."""

from collections.abc import Callable
from typing import Protocol

from northcrest_workflows.deadline import check_deadline


class LeadSourcePort(Protocol):
    def normalize(self, raw: dict) -> dict: ...


class TenancyPort(Protocol):
    def found(self, raw: dict) -> bool: ...


class CrmPort(Protocol):
    def find_open(self, raw: dict) -> dict | None: ...

    def merge(self, raw: dict) -> dict: ...

    def create(self, raw: dict) -> dict: ...


class NotifyPort(Protocol):
    def alert_rejected(self) -> None: ...


class ConsentPort(Protocol):
    def sms_on_file(self, phone: str) -> bool: ...

    def flag_email_only(self, raw: dict) -> None: ...


class F1Ports(Protocol):
    lead_source: LeadSourcePort
    tenancy: TenancyPort
    crm: CrmPort
    notify: NotifyPort
    consent: ConsentPort


def bind_actions(ports: F1Ports) -> dict[str, Callable[[dict], dict]]:
    return {
        "n1": lambda data: _normalize(ports, data),
        "n2": lambda data: _resolve(ports, data),
        "d2": lambda data: _duplicate(ports, data),
        "d3": lambda data: _live_call(data),
        "d4": lambda data: _sms(ports, data),
        "x1": lambda data: _reject(ports),
        "n3": lambda data: _merge(ports, data),
        "n4": lambda data: _create(ports, data),
        "n5": lambda data: _email_only(ports, data),
    }


def _normalize(ports: F1Ports, data: dict) -> dict:
    check_deadline()
    return ports.lead_source.normalize(data)


def _resolve(ports: F1Ports, data: dict) -> dict:
    check_deadline()
    return {"tenant_found": ports.tenancy.found(data)}


def _duplicate(ports: F1Ports, data: dict) -> dict:
    check_deadline()
    found = ports.crm.find_open(data)
    if found is None:
        return {"duplicate_open_lead": False}
    return {
        "duplicate_open_lead": True,
        "lead_id": str(found["id"]),
        "contact_id": _text(found.get("contact_id")),
        "score": found.get("score"),
        "tier": found.get("tier") or "",
        "pipeline_stage": found.get("status") or "open",
    }


def _live_call(data: dict) -> dict:
    """The diagram does not say where the answer comes from. An explicit flag wins; otherwise a call source counts as live."""
    check_deadline()
    explicit = data.get("live_call")
    if explicit is not None:
        return {"live_call": bool(explicit)}
    config = data.get("config") or {}
    treat_call = bool(config.get("treat_call_source_as_live", True))
    return {"live_call": treat_call and data.get("source") == "call"}


def _sms(ports: F1Ports, data: dict) -> dict:
    check_deadline()
    phone = str((data.get("contact") or {}).get("phone") or "")
    if not phone:
        return {"sms_consent": False}
    return {"sms_consent": ports.consent.sms_on_file(phone)}


def _reject(ports: F1Ports) -> dict:
    check_deadline()
    ports.notify.alert_rejected()
    return {"terminal_status": "rejected", "lead_id": None, "score": None, "pipeline_stage": ""}


def _merge(ports: F1Ports, data: dict) -> dict:
    check_deadline()
    row = ports.crm.merge(data)
    return {"pipeline_stage": row.get("status") or data.get("pipeline_stage") or "open", "score_basis": ""}


def _create(ports: F1Ports, data: dict) -> dict:
    check_deadline()
    return ports.crm.create(data)


def _email_only(ports: F1Ports, data: dict) -> dict:
    check_deadline()
    ports.consent.flag_email_only(data)
    return {}


def _text(value: object) -> str:
    if value is None:
        return ""
    return str(value)
