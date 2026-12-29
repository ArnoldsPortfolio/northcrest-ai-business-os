"""Desk agent registry. Adding an agent is a new entry here, not a schema change.

The phone receptionist is not a desk agent. It stays on VoiceService and Settings.
"""

from dataclasses import dataclass

from northcrest_assistant.agent_prompts import SALES_AGENT_LIMITS, SALES_AGENT_PROMPT

PERSONAL_KEY = "personal-assistant"
VOICE_NAME = "Hailey"
_MISSING = "This desk does not store that yet."


@dataclass(frozen=True)
class AgentSpec:
    key: str
    name: str
    kind: str
    department: str | None
    parent_key: str | None
    persona: str
    tool_names: tuple[str, ...]
    voice: str = VOICE_NAME
    base: str | None = None  # an agent whose full instructions this one builds on; persona is added on top
    write_tools: tuple[str, ...] | None = None  # None keeps every save tool the role allows; a tuple narrows it

    def enabled_for(self, enabled: frozenset[str]) -> bool:
        if self.department is None:
            return True
        return self.department in enabled


def _persona(name: str, scope: str) -> str:
    return (
        f"You are the {name} for this home-services company. {scope} "
        "Use only tool results. Do not invent customers, amounts, or campaigns. "
        "Do not send messages, change prices, book work, or edit settings. "
        "If a tool says the desk does not store that yet, say so."
    )


# The Sales Agent on the desk is the Lead Follow-up sub-agent. It runs on the supplied sales intelligence prompt.
_OPERATING_PERSONAS = {"sales-lead-follow-up": f"{SALES_AGENT_PROMPT}\n\n{SALES_AGENT_LIMITS}"}


# The Sales Agent is the Personal Assistant plus a sales focus. It may save leads, contacts, companies, follow-up tasks and quotes. Nothing else.
SALES_WRITES = ("create_lead", "add_contact", "add_company", "create_task", "create_quote")
_INSTANCES = {"sales-lead-follow-up": (PERSONAL_KEY, SALES_WRITES)}


def _specs() -> tuple[AgentSpec, ...]:
    personal = AgentSpec(
        key=PERSONAL_KEY,
        name="Personal Assistant Agent",
        kind="personal",
        department=None,
        parent_key=None,
        persona=_persona("Personal Assistant Agent", "You help the owner across the whole desk."),
        tool_names=(
            "fleet_counts",
            "fleet_metrics",
            "fleet_activity",
            "list_records",
            "recent_events",
            "propose_banned_term",
            "propose_lesson",
            "flag_violation",
        ),
    )
    departments = (
        ("customer-service", "Customer Service", "You handle service conversations and open escalations.", ("list_escalations", "list_appointments")),
        (
            "marketing",
            "Marketing",
            "You draft from the marketing tools. Most of those stores are not connected.",
            ("marketing_content", "marketing_ads", "marketing_social"),
        ),
        ("sales", "Sales", "You read leads and quotes. You do not change a price.", ("list_leads", "list_quotes")),
        ("operations", "Operations", "You read the schedule and open jobs.", ("list_appointments", "list_jobs", "operations_inventory")),
        ("finance", "Finance", "You read invoices and payments. You do not collect money.", ("list_invoices", "list_payments", "finance_expenses")),
    )
    children = {
        "customer-service": (
            ("cs-follow-up", "Follow-up", "You read open appointments that may need a follow-up.", ("list_appointments",)),
            ("cs-reviews", "Reviews", "You read review rows. You do not publish one.", ("list_reviews",)),
        ),
        "marketing": (
            ("mkt-content", "Content", "Content storage is not connected.", ("marketing_content",)),
            ("mkt-ads", "Ads", "Ad account storage is not connected.", ("marketing_ads",)),
            ("mkt-social", "Social Media", "Social account storage is not connected.", ("marketing_social",)),
        ),
        "sales": (
            ("sales-lead-follow-up", "Lead Follow-up", "You read open leads.", ("list_leads",)),
            ("sales-quotes", "Quotes", "You read quotes. You do not approve them.", ("list_quotes",)),
            ("sales-pipeline", "Pipeline", "You read leads and quotes together.", ("list_leads", "list_quotes")),
        ),
        "operations": (
            ("ops-scheduling", "Scheduling", "You read appointments. You do not book.", ("list_appointments",)),
            ("ops-job-tracking", "Job Tracking", "You read jobs.", ("list_jobs",)),
            ("ops-inventory", "Inventory", "Inventory storage is not connected.", ("operations_inventory",)),
        ),
        "finance": (
            ("fin-invoicing", "Invoicing", "You read invoices. You do not send them.", ("list_invoices",)),
            ("fin-collections", "Collections", "You read invoice balances. You do not take payment.", ("list_invoices", "list_payments")),
            ("fin-expenses", "Expenses", "Expense storage is not connected.", ("finance_expenses",)),
        ),
    }
    rows = [personal]
    for key, name, scope, tools in departments:
        rows.append(AgentSpec(key, name, "department", key, None, _persona(name, scope), tools))
        for child_key, child_name, child_scope, child_tools in children[key]:
            persona = _OPERATING_PERSONAS.get(child_key) or _persona(child_name, child_scope)
            base, writes = _INSTANCES.get(child_key, (None, None))
            rows.append(AgentSpec(child_key, child_name, "sub", key, key, persona, child_tools, base=base, write_tools=writes))
    return tuple(rows)


class AgentCatalog:
    def __init__(self, specs: tuple[AgentSpec, ...] | None = None) -> None:
        self._specs = specs or _specs()
        self._by_key = {spec.key: spec for spec in self._specs}

    def get(self, key: str | None) -> AgentSpec:
        found = self._by_key.get(key or PERSONAL_KEY)
        if found is None:
            raise KeyError(key or "")
        return found

    def department_keys(self) -> tuple[str, ...]:
        return tuple(spec.key for spec in self._specs if spec.kind == "department")

    def public(self, enabled: frozenset[str]) -> dict:
        personal = self.get(PERSONAL_KEY)
        departments = []
        for spec in self._specs:
            if spec.kind != "department":
                continue
            children = [self._public(child, enabled) for child in self._specs if child.parent_key == spec.key]
            departments.append({**self._public(spec, enabled), "subagents": children})
        return {"personal": self._public(personal, enabled), "departments": departments}

    def describe(self, spec: AgentSpec, is_enabled: bool) -> dict:
        flag = frozenset([spec.department]) if is_enabled and spec.department else frozenset()
        return self._public(spec, flag)

    def _public(self, spec: AgentSpec, enabled: frozenset[str]) -> dict:
        return {
            "key": spec.key,
            "name": spec.name,
            "kind": spec.kind,
            "department": spec.department,
            "enabled": spec.enabled_for(enabled),
            "voice": spec.voice,
            "tools": [{"name": name, "available": not name.startswith(("marketing_", "operations_", "finance_"))} for name in spec.tool_names],
        }


PLACEHOLDER_TOOLS = frozenset({"marketing_content", "marketing_ads", "marketing_social", "operations_inventory", "finance_expenses"})
PLACEHOLDER_REASON = _MISSING
