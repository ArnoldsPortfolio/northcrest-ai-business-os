"""In-process store. One instance is one tenant. Tests and model-free agents use it."""

from decimal import Decimal

from northcrest_governance.models import (
    DEFAULT_MONTHLY_COST_CAP,
    DEFAULT_TOKEN_RATE,
    AgentControl,
    AuditEntry,
    BannedTerm,
    Decision,
    GovernedAction,
    Lesson,
    OwnerAlert,
    PolicyDocument,
    PolicyVersion,
    QuarantineItem,
    StoredVerdict,
    TenantControl,
    Verdict,
    ViolationReport,
)


class MemoryGovernanceStore:
    def __init__(self) -> None:
        self._seq = 0
        self._versions: list[PolicyVersion] = []
        self._documents: dict[int, tuple[PolicyDocument, ...]] = {}
        self._runs: list[dict] = []
        self._decisions: list[Decision] = []
        self._verdicts: list[StoredVerdict] = []
        self._audit: list[AuditEntry] = []
        self._terms: list[BannedTerm] = []
        self._controls = TenantControl(False, "", DEFAULT_MONTHLY_COST_CAP, DEFAULT_TOKEN_RATE, DEFAULT_TOKEN_RATE)
        self._agents: dict[str, AgentControl] = {}
        self._charges: list[tuple[str, str, Decimal]] = []
        self._actions: dict[str, GovernedAction] = {}
        self._compensated: list[tuple[str, str]] = []
        self._alerts: list[OwnerAlert] = []
        self._violations: list[ViolationReport] = []
        self._lessons: dict[str, Lesson] = {}
        self._evals: list[dict] = []
        self._quarantine: dict[str, QuarantineItem] = {}

    def current_version(self) -> PolicyVersion | None:
        if not self._versions:
            return None
        return self._versions[-1]

    def save_version(self, documents: tuple[PolicyDocument, ...], reason: str) -> PolicyVersion:
        current = self.current_version()
        number = 1 if current is None else current.version + 1
        version = PolicyVersion(number, reason, self._next("ver"))
        self._versions.append(version)
        self._documents[number] = tuple(documents)
        return version

    def documents_for(self, version: int) -> tuple[PolicyDocument, ...]:
        return self._documents.get(version, ())

    def start_run(self, agent_key: str, policy_version: int, status: str, block_reason: str) -> str:
        run_id = self._next("run")
        self._runs.append(
            {"id": run_id, "agent_key": agent_key, "policy_version": policy_version, "status": status, "block_reason": block_reason}
        )
        return run_id

    def save_decision(self, run_id: str, agent_key: str, decision: Decision) -> None:
        _ = run_id, agent_key
        self._decisions.append(decision)

    def save_verdict(self, run_id: str, agent_key: str, action_kind: str, verdict: Verdict) -> None:
        self._verdicts.append(
            StoredVerdict(self._next("verdict"), run_id, agent_key, action_kind, verdict.verdict, "; ".join(verdict.reasons), verdict.attempt)
        )

    def audit(self, entry: AuditEntry) -> None:
        self._audit.append(entry)

    def active_terms(self) -> tuple[str, ...]:
        return tuple(row.term for row in self._terms if row.status == "active")

    def list_terms(self) -> tuple[BannedTerm, ...]:
        return tuple(self._terms)

    def insert_term(self, term: str, status: str, proposed_by: str) -> BannedTerm:
        existing = self._same_term(term)
        if existing is not None:
            return existing
        row = BannedTerm(self._next("term"), term.strip(), status, proposed_by)
        self._terms.append(row)
        return row

    def set_term_status(self, term_id: str, status: str, decided_by: str) -> BannedTerm | None:
        _ = decided_by
        for index, row in enumerate(self._terms):
            if row.id == term_id:
                updated = BannedTerm(row.id, row.term, status, row.proposed_by)
                self._terms[index] = updated
                return updated
        return None

    def controls(self) -> TenantControl:
        return self._controls

    def set_tenant_kill(self, killed: bool, reason: str) -> None:
        self._controls = TenantControl(
            killed,
            reason,
            self._controls.monthly_cost_cap,
            self._controls.input_rate_per_million,
            self._controls.output_rate_per_million,
        )

    def agent_killed(self, agent_key: str) -> bool:
        row = self._agents.get(agent_key)
        return bool(row and row.killed)

    def set_agent_kill(self, agent_key: str, killed: bool, reason: str) -> None:
        self._agents[agent_key] = AgentControl(agent_key, killed, reason)

    def list_agent_controls(self) -> tuple[AgentControl, ...]:
        return tuple(self._agents.values())

    def set_cost_cap(self, amount: Decimal) -> None:
        self._controls = TenantControl(
            self._controls.killed,
            self._controls.kill_reason,
            amount,
            self._controls.input_rate_per_million,
            self._controls.output_rate_per_million,
        )

    def set_rates(self, input_rate: Decimal, output_rate: Decimal) -> None:
        self._controls = TenantControl(
            self._controls.killed,
            self._controls.kill_reason,
            self._controls.monthly_cost_cap,
            input_rate,
            output_rate,
        )

    def month_spend(self) -> Decimal:
        return sum((amount for _agent, _run, amount in self._charges), Decimal("0"))

    def add_charge(self, agent_key: str, run_id: str, amount: Decimal) -> None:
        self._charges.append((agent_key, run_id, amount))

    def insert_action(self, action: GovernedAction) -> GovernedAction:
        saved = GovernedAction(self._next("act"), action.agent_key, action.action_kind, action.subject_id, action.status, action.policy_version)
        self._actions[saved.id] = saved
        return saved

    def get_action(self, action_id: str) -> GovernedAction | None:
        return self._actions.get(action_id)

    def set_action_status(self, action_id: str, status: str, compensating_kind: str) -> None:
        _ = compensating_kind
        row = self._actions.get(action_id)
        if row is None:
            return
        self._actions[action_id] = GovernedAction(row.id, row.agent_key, row.action_kind, row.subject_id, status, row.policy_version)

    def apply_compensation(self, action: GovernedAction, kind: str) -> bool:
        if not action.subject_id:
            return False
        self._compensated.append((action.subject_id, kind))
        return True

    def insert_alert(self, kind: str, summary: str, subject_id: str) -> OwnerAlert:
        row = OwnerAlert(self._next("alert"), kind, summary, subject_id, "open")
        self._alerts.append(row)
        return row

    def list_alerts(self) -> tuple[OwnerAlert, ...]:
        return tuple(self._alerts)

    def insert_violation(self, reporter: str, subject_agent: str, summary: str, action_id: str) -> ViolationReport:
        row = ViolationReport(self._next("vio"), reporter, subject_agent, summary, "open", action_id)
        self._violations.append(row)
        return row

    def list_violations(self) -> tuple[ViolationReport, ...]:
        return tuple(self._violations)

    def insert_lesson(self, source: str, summary: str, proposed_rule: str, proposed_by: str) -> Lesson:
        existing = self._same_lesson(proposed_rule)
        if existing is not None:
            return existing
        row = Lesson(self._next("lesson"), source, summary, proposed_rule, "pending", proposed_by, 0)
        self._lessons[row.id] = row
        return row

    def list_lessons(self) -> tuple[Lesson, ...]:
        return tuple(self._lessons.values())

    def get_lesson(self, lesson_id: str) -> Lesson | None:
        return self._lessons.get(lesson_id)

    def set_lesson_status(self, lesson_id: str, status: str, decided_by: str, policy_version: int) -> Lesson | None:
        _ = decided_by
        row = self._lessons.get(lesson_id)
        if row is None:
            return None
        updated = Lesson(row.id, row.source, row.summary, row.proposed_rule, status, row.proposed_by, policy_version)
        self._lessons[lesson_id] = updated
        return updated

    def insert_eval_case(self, lesson_id: str, title: str, input_text: str, expected: str) -> str:
        case_id = self._next("eval")
        self._evals.append({"id": case_id, "lesson_id": lesson_id, "title": title, "input_text": input_text, "expected": expected})
        return case_id

    def list_eval_cases(self) -> tuple[dict, ...]:
        return tuple(self._evals)

    def insert_quarantine(self, source: str, threat_class: str, excerpt: str) -> QuarantineItem:
        row = QuarantineItem(self._next("quar"), source, threat_class, excerpt, "held")
        self._quarantine[row.id] = row
        return row

    def list_quarantine(self) -> tuple[QuarantineItem, ...]:
        return tuple(self._quarantine.values())

    def set_quarantine_status(self, item_id: str, status: str) -> QuarantineItem | None:
        row = self._quarantine.get(item_id)
        if row is None:
            return None
        updated = QuarantineItem(row.id, row.source, row.threat_class, row.excerpt, status)
        self._quarantine[item_id] = updated
        return updated

    def list_verdicts(self, limit: int) -> tuple[StoredVerdict, ...]:
        return tuple(self._verdicts[-limit:])

    def audit_entries(self) -> tuple[AuditEntry, ...]:
        return tuple(self._audit)

    def runs(self) -> tuple[dict, ...]:
        return tuple(self._runs)

    def _same_term(self, term: str) -> BannedTerm | None:
        cleaned = term.strip().lower()
        for row in self._terms:
            if row.term.lower() == cleaned and row.status in {"pending", "active"}:
                return row
        return None

    def _same_lesson(self, proposed_rule: str) -> Lesson | None:
        for row in self._lessons.values():
            if row.proposed_rule == proposed_rule and row.status == "pending":
                return row
        return None

    def _next(self, prefix: str) -> str:
        self._seq += 1
        return f"{prefix}-{self._seq}"
