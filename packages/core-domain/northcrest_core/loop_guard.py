"""Stop a runaway turn before it loops forever."""

from dataclasses import dataclass


@dataclass(frozen=True)
class GuardDecision:
    tripped: bool
    code: str | None


@dataclass(frozen=True)
class GuardBudget:
    max_steps: int = 40
    max_tool_calls: int = 12
    max_mutations: int = 6
    max_clarifications: int = 2
    max_retries: int = 3
    max_hops: int = 8


class LoopGuard:
    def evaluate(self, state: dict, budget: GuardBudget | None = None) -> GuardDecision:
        limits = budget or GuardBudget()
        checks = (
            ("step_budget", int(state.get("step_count") or 0), limits.max_steps),
            ("tool_budget", int(state.get("tool_call_count") or 0), limits.max_tool_calls),
            ("mutation_budget", int(state.get("mutation_count") or 0), limits.max_mutations),
            ("clarification_budget", int(state.get("clarification_count") or 0), limits.max_clarifications),
            ("retry_budget", int(state.get("retry_count") or 0), limits.max_retries),
        )
        for code, value, limit in checks:
            if value >= limit:
                return GuardDecision(True, code)
        return GuardDecision(False, None)
