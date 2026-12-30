"""What the workflow needs from the outside, as plain interfaces. Real adapters wrap code the repo already has; tests use fakes."""

from typing import Protocol

from northcrest_workflows.lead_response.templates import fill


class Leads(Protocol):
    def recent_for(self, phone: str, address_key: str, within_minutes: int) -> dict | None: ...
    def upsert(self, contact: dict, source: str) -> dict: ...  # {lead_id, contact_id, created}
    def open_job(self, contact_id: str) -> dict | None: ...  # {job_id, warranty}
    def has_unpaid_balance(self, contact_id: str) -> bool: ...
    def flag(self, lead_id: str, flag: str) -> None: ...
    def close(self, lead_id: str, reason: str) -> None: ...
    def restore(self, lead_id: str) -> None: ...
    def block(self, phone: str) -> None: ...


class Consent(Protocol):
    def status(self, phone: str) -> str: ...  # "ok", "stop" (opted out) or "none" (no consent on file)


class Texts(Protocol):
    def send(self, to: str, body: str, key: str) -> dict: ...


class Pager(Protocol):
    def page(self, summary: dict) -> None: ...


class Service(Protocol):
    def covers(self, address: str, postal_code: str) -> bool: ...
    def supports(self, service: str) -> bool: ...
    def partners(self) -> list[str]: ...  # named referral partners; empty means a generic list


class Clock(Protocol):
    def now(self): ...
    def is_open(self, now) -> bool: ...
    def quiet(self, now) -> bool: ...


class Transcriber(Protocol):
    def transcribe(self, recording: str) -> str: ...


class Events(Protocol):
    def emit(self, name: str, data: dict) -> None: ...


class ConsentedTexts:
    """The only way this workflow sends a text. It checks consent every time, so no handler can skip the check."""

    def __init__(self, consent: Consent, provider: Texts) -> None:
        self._consent, self._provider = consent, provider

    def send(self, to: str, body: str, key: str) -> dict:
        state = self._consent.status(to)
        if state != "ok":
            return {"sent": False, "reason": "opted_out" if state == "stop" else "no_consent"}
        return {**self._provider.send(to, body, key), "sent": True}


__all__ = ["ConsentedTexts", "fill"]
