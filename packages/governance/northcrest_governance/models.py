"""Value objects for policy, verdicts, and threats. No I/O."""

from dataclasses import dataclass, field
from decimal import Decimal
from typing import Literal

DecisionOutcome = Literal["allow", "require_approval", "deny"]
VerdictName = Literal["pass", "revise", "block"]
ThreatOutcome = Literal["allow", "sanitize", "quarantine", "block"]

DEFAULT_MONTHLY_COST_CAP = Decimal("100.00")
DEFAULT_TOKEN_RATE = Decimal("0")
MAX_REVISIONS = 2
HARD_INPUT_CAP = 20_000
SOFT_INPUT_CAP = 8_000


@dataclass(frozen=True)
class PolicyDocument:
    kind: str
    title: str
    body: str
    priority: int
    agent_key: str = ""


@dataclass(frozen=True)
class PolicyVersion:
    version: int
    reason: str
    id: str = ""


@dataclass(frozen=True)
class Decision:
    outcome: DecisionOutcome
    reason: str
    citation: str
    action_kind: str


@dataclass(frozen=True)
class CandidateAction:
    agent_key: str
    action_kind: str
    role: str
    arguments: dict
    schema: dict
    session_tenant_id: str
    text: str
    known_amounts: tuple[str, ...] = ()
    known_ids: tuple[str, ...] = ()
    known_prices: tuple[str, ...] = ()
    banned_terms: tuple[str, ...] = ()
    killed: bool = False
    over_budget: bool = False
    attempt: int = 0
    max_revisions: int = MAX_REVISIONS
    facts: dict = field(default_factory=dict)
    run_id: str = ""


@dataclass(frozen=True)
class Verdict:
    verdict: VerdictName
    reasons: tuple[str, ...]
    attempt: int
    policy_outcome: str
    citation: str

    def trace_line(self, action_kind: str) -> str:
        reason = self.reasons[0] if self.reasons else self.policy_outcome
        return f"{self.verdict} {action_kind} attempt {self.attempt}: {reason}"


@dataclass(frozen=True)
class ThreatVerdict:
    outcome: ThreatOutcome
    threat_class: str
    text: str
    reasons: tuple[str, ...]
    emergency: bool

    def trace_line(self) -> str:
        reason = self.reasons[0] if self.reasons else self.outcome
        return f"{self.outcome} {self.threat_class}: {reason}"


@dataclass(frozen=True)
class ScreenedInput:
    outcome: str
    threat_class: str
    text: str
    emergency: bool
    reasons: tuple[str, ...]
    quarantine_id: str = ""

    def trace_line(self) -> str:
        reason = self.reasons[0] if self.reasons else self.outcome
        return f"{self.outcome} {self.threat_class}: {reason}"


@dataclass(frozen=True)
class PreparedTurn:
    policy_version: int
    run_id: str
    prompt: str
    stop: str
    reply: str
    stored_text: str
    model_text: str
    trace: tuple[str, ...]


@dataclass(frozen=True)
class RunStart:
    run_id: str
    policy_version: int
    blocked: bool
    status: str
    reason: str


@dataclass(frozen=True)
class GovernedAction:
    id: str
    agent_key: str
    action_kind: str
    subject_id: str
    status: str
    policy_version: int


@dataclass(frozen=True)
class RetractionResult:
    action_id: str
    status: str
    compensating_kind: str
    alerted: bool


@dataclass(frozen=True)
class BannedTerm:
    id: str
    term: str
    status: str
    proposed_by: str


@dataclass(frozen=True)
class Lesson:
    id: str
    source: str
    summary: str
    proposed_rule: str
    status: str
    proposed_by: str
    policy_version: int = 0


@dataclass(frozen=True)
class ViolationReport:
    id: str
    reporter_agent: str
    subject_agent: str
    summary: str
    status: str
    action_id: str = ""


@dataclass(frozen=True)
class QuarantineItem:
    id: str
    source: str
    threat_class: str
    excerpt: str
    status: str


@dataclass(frozen=True)
class OwnerAlert:
    id: str
    kind: str
    summary: str
    subject_id: str
    status: str


@dataclass(frozen=True)
class StoredVerdict:
    id: str
    run_id: str
    agent_key: str
    action_kind: str
    verdict: str
    reasons: str
    attempt: int


@dataclass(frozen=True)
class AuditEntry:
    actor: str
    action: str
    subject_id: str


@dataclass(frozen=True)
class TenantControl:
    killed: bool
    kill_reason: str
    monthly_cost_cap: Decimal
    input_rate_per_million: Decimal
    output_rate_per_million: Decimal


@dataclass(frozen=True)
class AgentControl:
    agent_key: str
    killed: bool
    reason: str
