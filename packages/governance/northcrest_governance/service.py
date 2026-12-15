"""One policy service for every agent. Agents propose. Only the owner approves."""

from decimal import Decimal

from northcrest_core.consent import ConsentLookup
from northcrest_observability import redact_prompt

from northcrest_governance.documents import AGENT_KEYS, FileDocumentCatalog, priority_for
from northcrest_governance.engine import PolicyEngine
from northcrest_governance.errors import GovernanceForbidden, GovernanceRejected
from northcrest_governance.fleet import action_kind_for
from northcrest_governance.lessons import LoosenCheck
from northcrest_governance.memory import MemoryGovernanceStore
from northcrest_governance.models import (
    AuditEntry,
    CandidateAction,
    Decision,
    GovernedAction,
    Lesson,
    PolicyDocument,
    PolicyVersion,
    PreparedTurn,
    RetractionResult,
    RunStart,
    ScreenedInput,
    Verdict,
    ViolationReport,
)
from northcrest_governance.permissions import ToolPermissions
from northcrest_governance.ports import GovernanceStore
from northcrest_governance.prompts import PromptAssembler
from northcrest_governance.retraction import RetractionPlan
from northcrest_governance.terms import BannedTermScreen
from northcrest_governance.threats import CompositeThreatScreen, RuleThreatScreen
from northcrest_governance.verifier import CompositeVerifier, DeterministicVerifier, ModelJudgeVerifier
from northcrest_governance.wrapping import TEXT_DATA_LABEL, as_data

_EXCERPT = 500
_HELD = "[held for owner review]"
_FACTS = (
    "sms_consent",
    "email_consent",
    "suppressed",
    "do_not_contact",
    "over_threshold",
    "below_floor",
    "verification_failed",
    "owner_approves",
)


class GovernanceService:
    def __init__(
        self,
        store: GovernanceStore,
        catalog: FileDocumentCatalog,
        judge: ModelJudgeVerifier | None = None,
        records: ConsentLookup | None = None,
    ) -> None:
        self._store = store
        self._catalog = catalog
        self._engine = PolicyEngine(records)
        self._verifier = CompositeVerifier(DeterministicVerifier(self._engine, ToolPermissions()), judge)
        self._threats = CompositeThreatScreen(RuleThreatScreen())
        self._prompts = PromptAssembler()
        self._plan = RetractionPlan()
        self._loosen = LoosenCheck()
        self._banned = BannedTermScreen()

    @classmethod
    def builtin(cls) -> "GovernanceService":
        return cls(MemoryGovernanceStore(), FileDocumentCatalog())

    def ensure_version(self) -> PolicyVersion:
        current = self._store.current_version()
        if current is not None:
            return current
        return self._store.save_version(self._catalog.builtin_documents(), "builtin governing documents")

    def prompt_for(self, agent_key: str) -> tuple[str, int]:
        version = self.ensure_version()
        text = self._prompts.assemble(self._store.documents_for(version.version), agent_key)
        return text, version.version

    def begin_run(self, agent_key: str) -> RunStart:
        version = self.ensure_version()
        reason = self._block_reason(agent_key)
        status = "blocked" if reason else "started"
        run_id = self._store.start_run(agent_key, version.version, status, reason)
        self._audit(agent_key, f"run:{status}", run_id)
        code = _block_code(reason) if reason else "started"
        return RunStart(run_id, version.version, bool(reason), code, reason)

    def prepare_turn(self, agent_key: str, text: str, source: str) -> PreparedTurn:
        started = self.begin_run(agent_key)
        prompt, version = self.prompt_for(agent_key)
        screened = self.screen_inbound(text, source)
        if started.blocked:
            return self._stopped(version, started, prompt, screened.trace_line())
        if screened.outcome in {"block", "quarantine"}:
            return self._held(version, started.run_id, prompt, screened)
        model_text = as_data("owner", redact_prompt(screened.text))
        return PreparedTurn(version, started.run_id, prompt, "", "", screened.text, model_text, (screened.trace_line(),))

    def screen_inbound(self, text: str, source: str, *, record: bool = True) -> ScreenedInput:
        verdict = self._threats.screen(text or "", source)
        redacted = redact_prompt(verdict.text)
        quarantine_id = ""
        if verdict.outcome == "quarantine" and record:
            item = self._store.insert_quarantine(source, verdict.threat_class, _excerpt(redacted))
            quarantine_id = item.id
        if record:
            self._audit("screen", f"threat:{verdict.outcome}:{verdict.threat_class}", quarantine_id)
        return ScreenedInput(verdict.outcome, verdict.threat_class, redacted, verdict.emergency, verdict.reasons, quarantine_id)

    def screen_output(self, text: str) -> str:
        redacted = redact_prompt(text or "")
        term = self._banned.hit(redacted, self._store.active_terms())
        if term:
            self._audit("screen", "banned_term", "")
            return "I can't say that. It conflicts with this company's banned terms."
        screened = self.screen_inbound(redacted, "agent_output", record=False)
        if screened.outcome in {"block", "quarantine"}:
            self._audit("screen", f"threat:{screened.outcome}:{screened.threat_class}", "")
            return "I can't say that. It conflicts with the governing policy."
        return screened.text

    def review_action(self, node_id: str, agent_key: str, state: dict) -> Verdict:
        kind = action_kind_for(node_id)
        return self.verify(self._candidate_from_state(kind, agent_key, state))

    def review_tool(
        self,
        *,
        name: str,
        role: str,
        arguments: dict,
        schema: dict,
        session_tenant_id: str,
        text: str,
        fleet: dict,
        attempt: int,
        run_id: str,
    ) -> Verdict:
        amounts, ids = _fleet_grounding(fleet)
        candidate = CandidateAction(
            agent_key="personal_assistant",
            action_kind=name,
            role=role,
            arguments=arguments,
            schema=schema,
            session_tenant_id=session_tenant_id,
            text=text,
            known_amounts=amounts,
            known_ids=ids,
            known_prices=amounts,
            banned_terms=self._store.active_terms(),
            killed=self._killed("personal_assistant"),
            over_budget=self._over_budget(),
            attempt=attempt,
            facts={},
            run_id=run_id,
        )
        return self.verify(candidate)

    def verify(self, candidate: CandidateAction) -> Verdict:
        verdict = self._verifier.verify(candidate)
        self._store.save_verdict(candidate.run_id, candidate.agent_key, candidate.action_kind, verdict)
        decision_outcome = "allow" if verdict.verdict == "pass" else verdict.policy_outcome
        self._store.save_decision(
            candidate.run_id,
            candidate.agent_key,
            _decision(decision_outcome, verdict),
        )
        self._audit(candidate.agent_key, f"verifier:{verdict.verdict}:{candidate.action_kind}", candidate.run_id)
        if verdict.verdict == "block":
            self._pending_lesson(candidate.agent_key, "denial", verdict.reasons[0] if verdict.reasons else candidate.action_kind, candidate.action_kind)
        return verdict

    def price_tokens(self, input_tokens: int, output_tokens: int) -> Decimal:
        controls = self._store.controls()
        incoming = (Decimal(input_tokens) * controls.input_rate_per_million) / Decimal(1_000_000)
        outgoing = (Decimal(output_tokens) * controls.output_rate_per_million) / Decimal(1_000_000)
        return (incoming + outgoing).quantize(Decimal("0.0001"))

    def record_cost(self, agent_key: str, run_id: str, amount: Decimal) -> None:
        charged = amount if amount > 0 else Decimal("0")
        self._store.add_charge(agent_key, run_id, charged)
        self._audit(agent_key, "cost_recorded", run_id)

    def record_taken(self, agent_key: str, action_kind: str, subject_id: str, policy_version: int) -> GovernedAction:
        saved = self._store.insert_action(GovernedAction("", agent_key, action_kind, subject_id, "taken", policy_version))
        self._audit(agent_key, f"action:{action_kind}", saved.id)
        return saved

    def retract(self, action_id: str) -> RetractionResult:
        action = self._require_action(action_id)
        kind = self._plan.compensating_kind(action.action_kind)
        if not kind:
            return self._unretractable(action, "")
        if not self._store.apply_compensation(action, kind):
            return self._unretractable(action, kind)
        self._store.set_action_status(action_id, "retracted", kind)
        self._audit(action.agent_key, f"retract:{kind}", action_id)
        return RetractionResult(action_id, "retracted", kind, False)

    def flag_violation(self, reporter: str, subject_agent: str, summary: str, action_id: str = "") -> ViolationReport:
        row = self._store.insert_violation(reporter, subject_agent, summary.strip(), action_id)
        self._pending_lesson(reporter, "violation", summary.strip(), subject_agent)
        self._audit(reporter, "violation_flagged", row.id)
        return row

    def propose_term(self, agent_key: str, term: str):
        cleaned = term.strip()
        if not cleaned:
            raise GovernanceRejected("A banned term needs text")
        row = self._store.insert_term(cleaned, "pending", agent_key)
        self._audit(agent_key, "term_proposed", row.id)
        return row

    def propose_lesson(self, agent_key: str, summary: str, rule: str) -> Lesson:
        if not rule.strip():
            raise GovernanceRejected("A lesson needs a proposed rule")
        row = self._store.insert_lesson("agent", summary.strip(), rule.strip(), agent_key)
        self._audit(agent_key, "lesson_proposed", row.id)
        return row

    def add_document(self, role: str, kind: str, title: str, body: str) -> PolicyVersion:
        self._require_owner(role)
        if kind not in {"sop", "policy"}:
            raise GovernanceRejected("The owner can add an SOP or a policy")
        if not title.strip() or not body.strip():
            raise GovernanceRejected("Title and body are required")
        self._reject_if_loose(body)
        saved = self._append_document(PolicyDocument(kind, title.strip(), body.strip(), priority_for(kind), ""), f"owner added {kind}")
        self._audit("owner", f"policy:{kind}", str(saved.version))
        return saved

    def approve_term(self, role: str, term_id: str, user_id: str):
        self._require_owner(role)
        row = self._store.set_term_status(term_id, "active", user_id)
        if row is None:
            raise GovernanceRejected("Term not found")
        self._audit("owner", "term_approved", row.id)
        return row

    def reject_term(self, role: str, term_id: str, user_id: str):
        self._require_owner(role)
        row = self._store.set_term_status(term_id, "rejected", user_id)
        if row is None:
            raise GovernanceRejected("Term not found")
        self._pending_lesson("owner", "owner_rejection", f"Rejected banned term {row.term}", "banned_term")
        self._audit("owner", "term_rejected", row.id)
        return row

    def approve_lesson(self, role: str, lesson_id: str, user_id: str) -> Lesson:
        self._require_owner(role)
        lesson = self._require_lesson(lesson_id)
        if lesson.status != "pending":
            raise GovernanceRejected("Lesson is not pending")
        self._reject_loose_lesson(lesson, user_id)
        saved = self._append_document(
            PolicyDocument("lesson", f"Lesson {lesson.id}", lesson.proposed_rule, priority_for("lesson"), ""),
            "owner approved a lesson",
        )
        updated = self._store.set_lesson_status(lesson_id, "approved", user_id, saved.version)
        self._store.insert_eval_case(lesson_id, lesson.summary or lesson.proposed_rule, lesson.summary, lesson.proposed_rule)
        self._audit("owner", "lesson_approved", lesson_id)
        return updated or lesson

    def reject_lesson(self, role: str, lesson_id: str, user_id: str) -> Lesson:
        self._require_owner(role)
        updated = self._store.set_lesson_status(lesson_id, "rejected", user_id, 0)
        if updated is None:
            raise GovernanceRejected("Lesson not found")
        self._audit("owner", "lesson_rejected", lesson_id)
        return updated

    def set_tenant_kill(self, role: str, killed: bool, reason: str) -> None:
        self._require_owner(role)
        self._store.set_tenant_kill(killed, reason.strip())
        self._audit("owner", "tenant_kill" if killed else "tenant_kill_cleared", "")

    def set_agent_kill(self, role: str, agent_key: str, killed: bool, reason: str) -> None:
        self._require_owner(role)
        if agent_key not in AGENT_KEYS:
            raise GovernanceRejected("Unknown agent")
        self._store.set_agent_kill(agent_key, killed, reason.strip())
        self._audit("owner", f"agent_kill:{agent_key}", "")

    def set_cost_cap(self, role: str, amount: Decimal) -> None:
        self._require_owner(role)
        if amount < 0:
            raise GovernanceRejected("The cost cap cannot be negative")
        self._store.set_cost_cap(amount)
        self._audit("owner", "cost_cap", "")

    def set_rates(self, role: str, input_rate: Decimal, output_rate: Decimal) -> None:
        self._require_owner(role)
        if input_rate < 0 or output_rate < 0:
            raise GovernanceRejected("Token rates cannot be negative")
        self._store.set_rates(input_rate, output_rate)
        self._audit("owner", "token_rates", "")

    def release_quarantine(self, role: str, item_id: str) -> None:
        self._require_owner(role)
        row = self._store.set_quarantine_status(item_id, "released")
        if row is None:
            raise GovernanceRejected("Quarantine item not found")
        self._audit("owner", "quarantine_released", item_id)

    def discard_quarantine(self, role: str, item_id: str) -> None:
        self._require_owner(role)
        row = self._store.set_quarantine_status(item_id, "discarded")
        if row is None:
            raise GovernanceRejected("Quarantine item not found")
        self._audit("owner", "quarantine_discarded", item_id)

    def desk(self) -> dict:
        version = self.ensure_version()
        controls = self._store.controls()
        return {
            "version": version.version,
            "documents": [_document_row(doc) for doc in self._store.documents_for(version.version)],
            "terms": [_term_row(row) for row in self._store.list_terms()],
            "lessons": [_lesson_row(row) for row in self._store.list_lessons()],
            "violations": [_violation_row(row) for row in self._store.list_violations()],
            "quarantine": [_quarantine_row(row) for row in self._store.list_quarantine()],
            "alerts": [_alert_row(row) for row in self._store.list_alerts()],
            "verdicts": [_verdict_row(row) for row in self._store.list_verdicts(30)],
            "controls": _controls_row(controls, self._store.month_spend(), self._store.list_agent_controls()),
        }

    def _candidate_from_state(self, kind: str, agent_key: str, state: dict) -> CandidateAction:
        arguments = _payload_arguments(state)
        return CandidateAction(
            agent_key=agent_key,
            action_kind=kind,
            role=str(state.get("role") or ""),
            arguments=arguments,
            schema={},
            session_tenant_id=str(state.get("tenant_id") or ""),
            text=_state_text(state),
            known_amounts=_known_money(state),
            known_ids=_known_ids(state),
            known_prices=_known_money(state),
            banned_terms=self._store.active_terms(),
            killed=self._killed(agent_key),
            over_budget=self._over_budget(),
            attempt=int(state.get("verifier_attempts") or 0),
            facts=_facts(state),
            run_id=str(state.get("governance_run_id") or ""),
        )

    def _block_reason(self, agent_key: str) -> str:
        if self._store.controls().killed:
            return "tenant kill switch"
        if self._store.agent_killed(agent_key):
            return f"kill switch for {agent_key}"
        if self._over_budget():
            return "monthly cost cap"
        return ""

    def _killed(self, agent_key: str) -> bool:
        if self._store.controls().killed:
            return True
        return self._store.agent_killed(agent_key)

    def _over_budget(self) -> bool:
        return self._store.month_spend() >= self._store.controls().monthly_cost_cap

    def _append_document(self, document: PolicyDocument, reason: str) -> PolicyVersion:
        version = self.ensure_version()
        documents = list(self._store.documents_for(version.version))
        documents.append(document)
        return self._store.save_version(tuple(documents), reason)

    def _pending_lesson(self, actor: str, source: str, summary: str, action_kind: str) -> None:
        rule = f"Do not repeat {action_kind}. {summary}".strip()
        if self._loosen.rejects(rule):
            rule = f"Do not repeat {action_kind}."
        self._store.insert_lesson(source, summary, rule, actor)

    def _unretractable(self, action: GovernedAction, kind: str) -> RetractionResult:
        self._store.set_action_status(action.id, "unretractable", kind)
        self._store.insert_alert("unretractable", f"{action.action_kind} cannot be undone", action.id)
        self._audit(action.agent_key, "retract:unretractable", action.id)
        return RetractionResult(action.id, "unretractable", kind, True)

    def _require_action(self, action_id: str) -> GovernedAction:
        action = self._store.get_action(action_id)
        if action is None:
            raise GovernanceRejected("Action not found")
        if action.status != "taken":
            raise GovernanceRejected("Only a completed action can be retracted")
        return action

    def _require_lesson(self, lesson_id: str) -> Lesson:
        lesson = self._store.get_lesson(lesson_id)
        if lesson is None:
            raise GovernanceRejected("Lesson not found")
        return lesson

    def _reject_if_loose(self, text: str) -> None:
        if self._loosen.rejects(text):
            raise GovernanceRejected("That text would loosen the constitution. It was not saved.")

    def _reject_loose_lesson(self, lesson: Lesson, user_id: str) -> None:
        if not self._loosen.rejects(lesson.proposed_rule):
            return
        self._store.set_lesson_status(lesson.id, "rejected", user_id, 0)
        raise GovernanceRejected("That lesson would loosen policy. It was rejected.")

    def _require_owner(self, role: str) -> None:
        if role == "owner":
            return
        raise GovernanceForbidden("Only the owner can change governing policy")

    def _audit(self, actor: str, action: str, subject_id: str) -> None:
        self._store.audit(AuditEntry(actor, action, subject_id))

    def _stopped(self, version: int, started: RunStart, prompt: str, trace: str) -> PreparedTurn:
        reply = started.reason or "This agent is stopped."
        return PreparedTurn(version, started.run_id, prompt, started.status, reply, "", "", (trace, started.reason))

    def _held(self, version: int, run_id: str, prompt: str, screened: ScreenedInput) -> PreparedTurn:
        reply = "I held that message for the owner."
        if screened.emergency:
            reply = "If you are in immediate danger, contact local emergency services. I held this message for the owner."
        return PreparedTurn(version, run_id, prompt, screened.outcome, reply, _HELD, "", (screened.trace_line(),))


def _decision(outcome: str, verdict: Verdict) -> Decision:
    reason = verdict.reasons[0] if verdict.reasons else verdict.verdict
    mapped = outcome if outcome in {"allow", "require_approval", "deny"} else "deny"
    return Decision(mapped, reason, verdict.citation, "")  # type: ignore[arg-type]


def _block_code(reason: str) -> str:
    if "cost" in reason:
        return "cost_cap"
    return "killed"


def _excerpt(text: str) -> str:
    if text.startswith(TEXT_DATA_LABEL):
        text = text[len(TEXT_DATA_LABEL) :]
    return text[:_EXCERPT]


def _facts(state: dict) -> dict:
    facts = {key: state.get(key) for key in _FACTS if key in state}
    nested = state.get("flags") or {}
    if isinstance(nested, dict):
        for key in _FACTS:
            if key in nested and key not in facts:
                facts[key] = nested[key]
    return facts


def _state_text(state: dict) -> str:
    return str(state.get("problem_description") or state.get("customer_utterance") or state.get("user_text") or "")


def _payload_arguments(state: dict) -> dict:
    arguments: dict = {}
    payload = state.get("raw_payload")
    if isinstance(payload, dict) and "tenant_id" in payload:
        arguments["tenant_id"] = payload.get("tenant_id")
    for key in ("phone", "email", "channel", "handoff_reason"):
        value = state.get(key)
        if value:
            arguments[key] = value
    recipients = state.get("recipients")
    if isinstance(recipients, list):
        arguments["recipients"] = recipients
    return arguments


def _known_money(state: dict) -> tuple[str, ...]:
    found = []
    for key in ("quote_total_cents", "budget_cents"):
        if state.get(key) is not None:
            found.append(str(state.get(key)))
    return tuple(found)


def _fleet_grounding(fleet: dict) -> tuple[tuple[str, ...], tuple[str, ...]]:
    amounts: list[str] = []
    ids: list[str] = []
    for row in list(fleet.get("quotes") or []) + list(fleet.get("invoices") or []):
        if not isinstance(row, dict):
            continue
        for key in ("total_amount", "balance_amount"):
            if row.get(key) is not None:
                amounts.append(str(row[key]))
        if row.get("id"):
            ids.append(str(row["id"]))
    return tuple(amounts), tuple(ids)


def _known_ids(state: dict) -> tuple[str, ...]:
    found = []
    for key in ("appointment_id", "contact_id", "lead_id", "tenant_id"):
        if state.get(key):
            found.append(str(state.get(key)))
    return tuple(found)


def _document_row(doc: PolicyDocument) -> dict:
    return {"kind": doc.kind, "title": doc.title, "agent_key": doc.agent_key, "priority": doc.priority, "body": doc.body}


def _term_row(row) -> dict:
    return {"id": row.id, "term": row.term, "status": row.status, "proposed_by": row.proposed_by}


def _lesson_row(row: Lesson) -> dict:
    return {
        "id": row.id,
        "source": row.source,
        "summary": row.summary,
        "proposed_rule": row.proposed_rule,
        "status": row.status,
        "proposed_by": row.proposed_by,
        "policy_version": row.policy_version,
    }


def _violation_row(row) -> dict:
    return {
        "id": row.id,
        "reporter_agent": row.reporter_agent,
        "subject_agent": row.subject_agent,
        "summary": row.summary,
        "status": row.status,
        "action_id": row.action_id,
    }


def _quarantine_row(row) -> dict:
    return {"id": row.id, "source": row.source, "threat_class": row.threat_class, "excerpt": row.excerpt, "status": row.status}


def _alert_row(row) -> dict:
    return {"id": row.id, "kind": row.kind, "summary": row.summary, "subject_id": row.subject_id, "status": row.status}


def _verdict_row(row) -> dict:
    return {
        "id": row.id,
        "run_id": row.run_id,
        "agent_key": row.agent_key,
        "action_kind": row.action_kind,
        "verdict": row.verdict,
        "reasons": row.reasons,
        "attempt": row.attempt,
    }


def _controls_row(controls, spend: Decimal, agents) -> dict:
    stored = {row.agent_key: row for row in agents}
    listed = []
    for key in AGENT_KEYS:
        row = stored.get(key)
        listed.append({"agent_key": key, "killed": bool(row and row.killed), "reason": row.reason if row else ""})
    return {
        "killed": controls.killed,
        "kill_reason": controls.kill_reason,
        "monthly_cost_cap": str(controls.monthly_cost_cap),
        "month_spend": str(spend),
        "input_rate_per_million": str(controls.input_rate_per_million),
        "output_rate_per_million": str(controls.output_rate_per_million),
        "agents": listed,
    }
