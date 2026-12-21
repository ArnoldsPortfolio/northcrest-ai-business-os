"""The agent registry is the only list of desk agents. Departments start off."""

import pytest
from northcrest_assistant.agent_catalog import PERSONAL_KEY, AgentCatalog
from northcrest_assistant.errors import AssistantForbidden, AssistantRejected
from northcrest_assistant.service import AssistantService
from tests.assistant_fakes import MemorySuggestions, MemoryThreads


class _Departments:
    def __init__(self) -> None:
        self.keys: frozenset[str] = frozenset()

    def enabled(self) -> frozenset[str]:
        return self.keys

    def replace(self, keys: tuple[str, ...]) -> frozenset[str]:
        self.keys = frozenset(keys)
        return self.keys


def _service(departments: _Departments | None = None) -> AssistantService:
    return AssistantService(
        graph=None,  # type: ignore[arg-type]
        threads=MemoryThreads(),
        suggestions=MemorySuggestions(),
        mode="mock",
        model_name="gpt-6-luna",
        voice_mode="push_to_talk",
        departments=departments or _Departments(),
    )


def test_catalog_lists_every_department_and_sub_agent() -> None:
    catalog = AgentCatalog()
    keys = {spec.key for spec in catalog._specs}
    assert PERSONAL_KEY in keys
    for key in (
        "customer-service",
        "cs-follow-up",
        "cs-reviews",
        "marketing",
        "mkt-content",
        "mkt-ads",
        "mkt-social",
        "sales",
        "sales-lead-follow-up",
        "sales-quotes",
        "sales-pipeline",
        "operations",
        "ops-scheduling",
        "ops-job-tracking",
        "ops-inventory",
        "finance",
        "fin-invoicing",
        "fin-collections",
        "fin-expenses",
    ):
        assert key in keys
    assert "cs-voice-receptionist" not in keys
    published = [child["key"] for department in catalog.public(frozenset())["departments"] for child in department["subagents"]]
    assert "cs-voice-receptionist" not in published
    sales = catalog.get("sales-quotes")
    assert sales.department == "sales"
    assert sales.parent_key == "sales"
    assert sales.voice == "Hailey"


def test_departments_start_off_and_personal_stays_on() -> None:
    service = _service()
    body = service.agents("owner")
    assert body["personal"]["enabled"] is True
    assert all(department["enabled"] is False for department in body["departments"])
    with pytest.raises(AssistantForbidden):
        service.open_thread("owner", "user-1", "text", "sales")
    opened = service.open_thread("owner", "user-1", "text", None)
    assert opened["agent_key"] == PERSONAL_KEY


def test_saving_departments_rejects_unknown_keys() -> None:
    departments = _Departments()
    service = _service(departments)
    saved = service.save_departments("dispatcher", ["sales", "finance"])
    enabled = {row["key"] for row in saved["departments"] if row["enabled"]}
    assert enabled == {"sales", "finance"}
    with pytest.raises(AssistantRejected):
        service.save_departments("owner", ["not-a-department"])
    profile = service.profile("owner", "user-1", "sales-quotes")
    assert profile["status"] == "idle"
    assert profile["health"]["error_rate"] is None
    assert profile["health"]["latency_ms"] is None
    assert profile["tasks"]["recent"] == []
    assert profile["tasks"]["current"] == []


def test_technician_can_read_the_catalog() -> None:
    service = _service()
    assert service.agents("technician")


def test_unknown_role_cannot_read_the_catalog() -> None:
    service = _service()
    with pytest.raises(AssistantForbidden):
        service.agents("customer")
