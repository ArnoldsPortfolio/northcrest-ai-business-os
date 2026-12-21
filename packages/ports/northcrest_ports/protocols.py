"""Narrow protocols the journey actually calls."""

from typing import Protocol

from northcrest_contracts.commands import CreateLead, HoldSlot, SendMessage


class TenancyPort(Protocol):
    def resolve(self, form_key: str, dialed_number: str) -> str | None: ...

    def service_zips(self) -> set[str]: ...

    def emergency_keywords(self) -> tuple[str, ...]: ...

    def tier_lines(self) -> tuple[int, int]: ...


class CrmPort(Protocol):
    def find_open_lead(self, phone: str, external_id: str) -> dict | None: ...

    def create_lead(self, command: CreateLead) -> dict: ...

    def save_score(self, lead_id: str, score: int, tier: str, reasons: list[str]) -> None: ...


class SmsPort(Protocol):
    def send(self, command: SendMessage) -> dict: ...


class NumberProvisioningPort(Protocol):
    live: bool

    def search(self, number_type: str, area_code: str) -> list[dict]: ...

    def purchase(self, phone_number: str, webhooks: dict[str, str]) -> dict: ...


class ComplianceRegistrationPort(Protocol):
    live: bool

    def submit(self, payload: dict) -> dict: ...

    def refresh(self, brand_id: str, campaign_id: str, number_sid: str, number_type: str) -> dict: ...


class ConsentPort(Protocol):
    def allows(self, channel: str, phone: str) -> dict: ...

    def stop(self, phone: str) -> None: ...


class CalendarPort(Protocol):
    def offer(self, limit: int) -> list[dict]: ...

    def hold(self, command: HoldSlot) -> dict: ...


class CatalogPort(Protocol):
    def get(self, sku: str) -> dict | None: ...


class NotifyPort(Protocol):
    def task(self, reason: str, priority: int, summary: str) -> str: ...


class MetricsPort(Protocol):
    def snapshot(self) -> list[dict]: ...


class RuntimePort(Protocol):
    """Where an agent turn runs. v1 is in-process. A sandbox adapter can replace it."""

    def execute(self, agent_key: str) -> dict: ...
