"""Postgres governance store. The tenant comes from app.tenant_id on the connection."""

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
from psycopg import Connection


class PostgresGovernanceStore:
    def __init__(self, conn: Connection) -> None:
        self._conn = conn

    def current_version(self) -> PolicyVersion | None:
        row = self._conn.execute(
            """
            SELECT id, version, reason
            FROM policy_versions
            WHERE deleted_at IS NULL
            ORDER BY version DESC
            LIMIT 1
            """
        ).fetchone()
        if row is None:
            return None
        return PolicyVersion(int(row["version"]), str(row["reason"]), str(row["id"]))

    def save_version(self, documents: tuple[PolicyDocument, ...], reason: str) -> PolicyVersion:
        current = self.current_version()
        number = 1 if current is None else current.version + 1
        row = self._conn.execute(
            """
            INSERT INTO policy_versions (tenant_id, version, reason)
            VALUES (app_tenant(), %(version)s, %(reason)s)
            RETURNING id, version, reason
            """,
            {"version": number, "reason": reason},
        ).fetchone()
        version_id = str(row["id"])
        for doc in documents:
            self._conn.execute(
                """
                INSERT INTO policy_documents (tenant_id, version_id, kind, agent_key, title, body, priority)
                VALUES (app_tenant(), %(version_id)s, %(kind)s, %(agent_key)s, %(title)s, %(body)s, %(priority)s)
                """,
                {
                    "version_id": version_id,
                    "kind": doc.kind,
                    "agent_key": doc.agent_key,
                    "title": doc.title,
                    "body": doc.body,
                    "priority": doc.priority,
                },
            )
        return PolicyVersion(int(row["version"]), str(row["reason"]), version_id)

    def documents_for(self, version: int) -> tuple[PolicyDocument, ...]:
        rows = self._conn.execute(
            """
            SELECT d.kind, d.agent_key, d.title, d.body, d.priority
            FROM policy_documents d
            JOIN policy_versions v ON v.id = d.version_id
            WHERE v.version = %(version)s AND d.deleted_at IS NULL AND v.deleted_at IS NULL
            ORDER BY d.priority, d.title
            """,
            {"version": version},
        ).fetchall()
        return tuple(
            PolicyDocument(str(row["kind"]), str(row["title"]), str(row["body"]), int(row["priority"]), str(row["agent_key"] or ""))
            for row in rows
        )

    def start_run(self, agent_key: str, policy_version: int, status: str, block_reason: str) -> str:
        row = self._conn.execute(
            """
            INSERT INTO agent_runs (tenant_id, agent_key, policy_version, status, block_reason)
            VALUES (app_tenant(), %(agent_key)s, %(policy_version)s, %(status)s, %(block_reason)s)
            RETURNING id
            """,
            {"agent_key": agent_key, "policy_version": policy_version, "status": status, "block_reason": block_reason},
        ).fetchone()
        return str(row["id"])

    def save_decision(self, run_id: str, agent_key: str, decision: Decision) -> None:
        self._conn.execute(
            """
            INSERT INTO policy_decisions (tenant_id, run_id, agent_key, action_kind, outcome, reason, citation)
            VALUES (app_tenant(), %(run_id)s, %(agent_key)s, %(action_kind)s, %(outcome)s, %(reason)s, %(citation)s)
            """,
            {
                "run_id": _uuid(run_id),
                "agent_key": agent_key,
                "action_kind": decision.action_kind,
                "outcome": decision.outcome,
                "reason": decision.reason,
                "citation": decision.citation,
            },
        )

    def save_verdict(self, run_id: str, agent_key: str, action_kind: str, verdict: Verdict) -> None:
        self._conn.execute(
            """
            INSERT INTO verifier_verdicts (tenant_id, run_id, agent_key, action_kind, verdict, reasons, attempt)
            VALUES (app_tenant(), %(run_id)s, %(agent_key)s, %(action_kind)s, %(verdict)s, %(reasons)s, %(attempt)s)
            """,
            {
                "run_id": _uuid(run_id),
                "agent_key": agent_key,
                "action_kind": action_kind,
                "verdict": verdict.verdict,
                "reasons": "; ".join(verdict.reasons),
                "attempt": verdict.attempt,
            },
        )

    def audit(self, entry: AuditEntry) -> None:
        self._conn.execute(
            """
            INSERT INTO audit_log (tenant_id, actor, action, subject_id)
            VALUES (app_tenant(), %(actor)s, %(action)s, %(subject_id)s)
            """,
            {"actor": entry.actor, "action": entry.action, "subject_id": entry.subject_id or None},
        )

    def active_terms(self) -> tuple[str, ...]:
        rows = self._conn.execute(
            "SELECT term FROM banned_terms WHERE status = 'active' AND deleted_at IS NULL ORDER BY term"
        ).fetchall()
        return tuple(str(row["term"]) for row in rows)

    def list_terms(self) -> tuple[BannedTerm, ...]:
        rows = self._conn.execute(
            """
            SELECT id, term, status, proposed_by
            FROM banned_terms
            WHERE deleted_at IS NULL
            ORDER BY created_at
            """
        ).fetchall()
        return tuple(_term(row) for row in rows)

    def insert_term(self, term: str, status: str, proposed_by: str) -> BannedTerm:
        existing = self._conn.execute(
            """
            SELECT id, term, status, proposed_by
            FROM banned_terms
            WHERE lower(term) = lower(%(term)s) AND status IN ('pending', 'active') AND deleted_at IS NULL
            LIMIT 1
            """,
            {"term": term.strip()},
        ).fetchone()
        if existing is not None:
            return _term(existing)
        row = self._conn.execute(
            """
            INSERT INTO banned_terms (tenant_id, term, status, proposed_by)
            VALUES (app_tenant(), %(term)s, %(status)s, %(proposed_by)s)
            RETURNING id, term, status, proposed_by
            """,
            {"term": term.strip(), "status": status, "proposed_by": proposed_by},
        ).fetchone()
        return _term(row)

    def set_term_status(self, term_id: str, status: str, decided_by: str) -> BannedTerm | None:
        row = self._conn.execute(
            """
            UPDATE banned_terms
            SET status = %(status)s, decided_by = %(decided_by)s, updated_at = now()
            WHERE id = %(id)s AND deleted_at IS NULL
            RETURNING id, term, status, proposed_by
            """,
            {"id": term_id, "status": status, "decided_by": decided_by},
        ).fetchone()
        if row is None:
            return None
        return _term(row)

    def controls(self) -> TenantControl:
        self._conn.execute(
            """
            INSERT INTO tenant_controls (tenant_id, monthly_cost_cap)
            VALUES (app_tenant(), %(cap)s)
            ON CONFLICT (tenant_id) DO NOTHING
            """,
            {"cap": DEFAULT_MONTHLY_COST_CAP},
        )
        row = self._conn.execute(
            """
            SELECT killed, kill_reason, monthly_cost_cap, input_rate_per_million, output_rate_per_million
            FROM tenant_controls
            WHERE deleted_at IS NULL
            """
        ).fetchone()
        return TenantControl(
            bool(row["killed"]),
            str(row["kill_reason"] or ""),
            Decimal(row["monthly_cost_cap"]),
            Decimal(row["input_rate_per_million"] or DEFAULT_TOKEN_RATE),
            Decimal(row["output_rate_per_million"] or DEFAULT_TOKEN_RATE),
        )

    def set_tenant_kill(self, killed: bool, reason: str) -> None:
        self.controls()
        self._conn.execute(
            """
            UPDATE tenant_controls
            SET killed = %(killed)s, kill_reason = %(reason)s, updated_at = now()
            WHERE deleted_at IS NULL
            """,
            {"killed": killed, "reason": reason},
        )

    def agent_killed(self, agent_key: str) -> bool:
        row = self._conn.execute(
            """
            SELECT killed FROM agent_controls
            WHERE agent_key = %(agent_key)s AND deleted_at IS NULL
            """,
            {"agent_key": agent_key},
        ).fetchone()
        return bool(row and row["killed"])

    def set_agent_kill(self, agent_key: str, killed: bool, reason: str) -> None:
        self._conn.execute(
            """
            INSERT INTO agent_controls (tenant_id, agent_key, killed, kill_reason)
            VALUES (app_tenant(), %(agent_key)s, %(killed)s, %(reason)s)
            ON CONFLICT (tenant_id, agent_key) DO UPDATE
            SET killed = EXCLUDED.killed, kill_reason = EXCLUDED.kill_reason, updated_at = now()
            """,
            {"agent_key": agent_key, "killed": killed, "reason": reason},
        )

    def list_agent_controls(self) -> tuple[AgentControl, ...]:
        rows = self._conn.execute(
            "SELECT agent_key, killed, kill_reason FROM agent_controls WHERE deleted_at IS NULL ORDER BY agent_key"
        ).fetchall()
        return tuple(AgentControl(str(row["agent_key"]), bool(row["killed"]), str(row["kill_reason"] or "")) for row in rows)

    def set_cost_cap(self, amount: Decimal) -> None:
        self.controls()
        self._conn.execute(
            "UPDATE tenant_controls SET monthly_cost_cap = %(amount)s, updated_at = now() WHERE deleted_at IS NULL",
            {"amount": amount},
        )

    def set_rates(self, input_rate: Decimal, output_rate: Decimal) -> None:
        self.controls()
        self._conn.execute(
            """
            UPDATE tenant_controls
            SET input_rate_per_million = %(input_rate)s, output_rate_per_million = %(output_rate)s, updated_at = now()
            WHERE deleted_at IS NULL
            """,
            {"input_rate": input_rate, "output_rate": output_rate},
        )

    def month_spend(self) -> Decimal:
        row = self._conn.execute(
            """
            SELECT COALESCE(SUM(cost_amount), 0) AS spend
            FROM usage_charges
            WHERE deleted_at IS NULL AND created_at >= date_trunc('month', now())
            """
        ).fetchone()
        return Decimal(row["spend"])

    def add_charge(self, agent_key: str, run_id: str, amount: Decimal) -> None:
        self._conn.execute(
            """
            INSERT INTO usage_charges (tenant_id, agent_key, run_id, cost_amount)
            VALUES (app_tenant(), %(agent_key)s, %(run_id)s, %(amount)s)
            """,
            {"agent_key": agent_key, "run_id": _uuid(run_id), "amount": amount},
        )

    def insert_action(self, action: GovernedAction) -> GovernedAction:
        row = self._conn.execute(
            """
            INSERT INTO governed_actions (tenant_id, agent_key, action_kind, subject_id, status, policy_version)
            VALUES (app_tenant(), %(agent_key)s, %(action_kind)s, %(subject_id)s, %(status)s, %(policy_version)s)
            RETURNING id, agent_key, action_kind, subject_id, status, policy_version
            """,
            {
                "agent_key": action.agent_key,
                "action_kind": action.action_kind,
                "subject_id": action.subject_id,
                "status": action.status,
                "policy_version": action.policy_version,
            },
        ).fetchone()
        return _action(row)

    def get_action(self, action_id: str) -> GovernedAction | None:
        row = self._conn.execute(
            """
            SELECT id, agent_key, action_kind, subject_id, status, policy_version
            FROM governed_actions
            WHERE id = %(id)s AND deleted_at IS NULL
            """,
            {"id": action_id},
        ).fetchone()
        if row is None:
            return None
        return _action(row)

    def set_action_status(self, action_id: str, status: str, compensating_kind: str) -> None:
        self._conn.execute(
            """
            UPDATE governed_actions
            SET status = %(status)s, compensating_kind = %(kind)s, updated_at = now()
            WHERE id = %(id)s AND deleted_at IS NULL
            """,
            {"id": action_id, "status": status, "kind": compensating_kind},
        )

    def apply_compensation(self, action: GovernedAction, kind: str) -> bool:
        if not action.subject_id:
            return False
        if kind == "cancel_booking":
            return self._cancel_booking(action.subject_id)
        if kind == "cancel_queued_message":
            return self._cancel_outbox(action.subject_id)
        if kind == "void_draft_quote":
            return self._void_quote(action.subject_id)
        return False

    def insert_alert(self, kind: str, summary: str, subject_id: str) -> OwnerAlert:
        row = self._conn.execute(
            """
            INSERT INTO owner_alerts (tenant_id, kind, summary, subject_id)
            VALUES (app_tenant(), %(kind)s, %(summary)s, %(subject_id)s)
            RETURNING id, kind, summary, subject_id, status
            """,
            {"kind": kind, "summary": summary, "subject_id": subject_id},
        ).fetchone()
        return _alert(row)

    def list_alerts(self) -> tuple[OwnerAlert, ...]:
        rows = self._conn.execute(
            """
            SELECT id, kind, summary, subject_id, status
            FROM owner_alerts
            WHERE deleted_at IS NULL
            ORDER BY created_at DESC
            LIMIT 50
            """
        ).fetchall()
        return tuple(_alert(row) for row in rows)

    def insert_violation(self, reporter: str, subject_agent: str, summary: str, action_id: str) -> ViolationReport:
        row = self._conn.execute(
            """
            INSERT INTO violations (tenant_id, reporter_agent, subject_agent, summary, action_id)
            VALUES (app_tenant(), %(reporter)s, %(subject_agent)s, %(summary)s, %(action_id)s)
            RETURNING id, reporter_agent, subject_agent, summary, status, action_id
            """,
            {"reporter": reporter, "subject_agent": subject_agent, "summary": summary, "action_id": action_id},
        ).fetchone()
        return _violation(row)

    def list_violations(self) -> tuple[ViolationReport, ...]:
        rows = self._conn.execute(
            """
            SELECT id, reporter_agent, subject_agent, summary, status, action_id
            FROM violations
            WHERE deleted_at IS NULL
            ORDER BY created_at DESC
            LIMIT 50
            """
        ).fetchall()
        return tuple(_violation(row) for row in rows)

    def insert_lesson(self, source: str, summary: str, proposed_rule: str, proposed_by: str) -> Lesson:
        existing = self._conn.execute(
            """
            SELECT id, source, summary, proposed_rule, status, proposed_by, policy_version
            FROM lessons
            WHERE proposed_rule = %(rule)s AND status = 'pending' AND deleted_at IS NULL
            LIMIT 1
            """,
            {"rule": proposed_rule},
        ).fetchone()
        if existing is not None:
            return _lesson(existing)
        row = self._conn.execute(
            """
            INSERT INTO lessons (tenant_id, source, summary, proposed_rule, status, proposed_by)
            VALUES (app_tenant(), %(source)s, %(summary)s, %(rule)s, 'pending', %(proposed_by)s)
            RETURNING id, source, summary, proposed_rule, status, proposed_by, policy_version
            """,
            {"source": source, "summary": summary, "rule": proposed_rule, "proposed_by": proposed_by},
        ).fetchone()
        return _lesson(row)

    def list_lessons(self) -> tuple[Lesson, ...]:
        rows = self._conn.execute(
            """
            SELECT id, source, summary, proposed_rule, status, proposed_by, policy_version
            FROM lessons
            WHERE deleted_at IS NULL
            ORDER BY created_at DESC
            LIMIT 50
            """
        ).fetchall()
        return tuple(_lesson(row) for row in rows)

    def get_lesson(self, lesson_id: str) -> Lesson | None:
        row = self._conn.execute(
            """
            SELECT id, source, summary, proposed_rule, status, proposed_by, policy_version
            FROM lessons
            WHERE id = %(id)s AND deleted_at IS NULL
            """,
            {"id": lesson_id},
        ).fetchone()
        if row is None:
            return None
        return _lesson(row)

    def set_lesson_status(self, lesson_id: str, status: str, decided_by: str, policy_version: int) -> Lesson | None:
        row = self._conn.execute(
            """
            UPDATE lessons
            SET status = %(status)s, decided_by = %(decided_by)s, policy_version = %(policy_version)s, updated_at = now()
            WHERE id = %(id)s AND deleted_at IS NULL
            RETURNING id, source, summary, proposed_rule, status, proposed_by, policy_version
            """,
            {"id": lesson_id, "status": status, "decided_by": decided_by, "policy_version": policy_version},
        ).fetchone()
        if row is None:
            return None
        return _lesson(row)

    def insert_eval_case(self, lesson_id: str, title: str, input_text: str, expected: str) -> str:
        row = self._conn.execute(
            """
            INSERT INTO eval_cases (tenant_id, lesson_id, title, input_text, expected)
            VALUES (app_tenant(), %(lesson_id)s, %(title)s, %(input_text)s, %(expected)s)
            RETURNING id
            """,
            {"lesson_id": lesson_id, "title": title, "input_text": input_text, "expected": expected},
        ).fetchone()
        return str(row["id"])

    def list_eval_cases(self) -> tuple[dict, ...]:
        rows = self._conn.execute(
            """
            SELECT id, lesson_id, title, input_text, expected
            FROM eval_cases
            WHERE deleted_at IS NULL
            ORDER BY created_at DESC
            LIMIT 50
            """
        ).fetchall()
        return tuple(
            {
                "id": str(row["id"]),
                "lesson_id": str(row["lesson_id"]),
                "title": str(row["title"]),
                "input_text": str(row["input_text"]),
                "expected": str(row["expected"]),
            }
            for row in rows
        )

    def insert_quarantine(self, source: str, threat_class: str, excerpt: str) -> QuarantineItem:
        row = self._conn.execute(
            """
            INSERT INTO quarantine_items (tenant_id, source, threat_class, excerpt)
            VALUES (app_tenant(), %(source)s, %(threat_class)s, %(excerpt)s)
            RETURNING id, source, threat_class, excerpt, status
            """,
            {"source": source, "threat_class": threat_class, "excerpt": excerpt},
        ).fetchone()
        return _quarantine(row)

    def list_quarantine(self) -> tuple[QuarantineItem, ...]:
        rows = self._conn.execute(
            """
            SELECT id, source, threat_class, excerpt, status
            FROM quarantine_items
            WHERE deleted_at IS NULL
            ORDER BY created_at DESC
            LIMIT 50
            """
        ).fetchall()
        return tuple(_quarantine(row) for row in rows)

    def set_quarantine_status(self, item_id: str, status: str) -> QuarantineItem | None:
        row = self._conn.execute(
            """
            UPDATE quarantine_items
            SET status = %(status)s, updated_at = now()
            WHERE id = %(id)s AND deleted_at IS NULL
            RETURNING id, source, threat_class, excerpt, status
            """,
            {"id": item_id, "status": status},
        ).fetchone()
        if row is None:
            return None
        return _quarantine(row)

    def list_verdicts(self, limit: int) -> tuple[StoredVerdict, ...]:
        rows = self._conn.execute(
            """
            SELECT id, run_id, agent_key, action_kind, verdict, reasons, attempt
            FROM verifier_verdicts
            WHERE deleted_at IS NULL
            ORDER BY created_at DESC
            LIMIT %(limit)s
            """,
            {"limit": limit},
        ).fetchall()
        return tuple(_stored_verdict(row) for row in rows)

    def _cancel_booking(self, subject_id: str) -> bool:
        result = self._conn.execute(
            """
            UPDATE appointments
            SET status = 'cancelled', updated_at = now()
            WHERE id = %(id)s AND status IN ('held', 'booked') AND deleted_at IS NULL
            """,
            {"id": subject_id},
        )
        return result.rowcount == 1

    def _cancel_outbox(self, subject_id: str) -> bool:
        result = self._conn.execute(
            """
            UPDATE outbox
            SET status = 'cancelled', updated_at = now()
            WHERE id = %(id)s AND status = 'pending' AND deleted_at IS NULL
            """,
            {"id": subject_id},
        )
        return result.rowcount == 1

    def _void_quote(self, subject_id: str) -> bool:
        result = self._conn.execute(
            """
            UPDATE quotes
            SET status = 'voided', updated_at = now()
            WHERE id = %(id)s
              AND status IN ('draft', 'waiting', 'proposed', 'needs_review')
              AND deleted_at IS NULL
            """,
            {"id": subject_id},
        )
        return result.rowcount == 1


def _uuid(value: str) -> str | None:
    if not value:
        return None
    return value


def _term(row) -> BannedTerm:
    return BannedTerm(str(row["id"]), str(row["term"]), str(row["status"]), str(row["proposed_by"]))


def _action(row) -> GovernedAction:
    return GovernedAction(
        str(row["id"]),
        str(row["agent_key"]),
        str(row["action_kind"]),
        str(row["subject_id"] or ""),
        str(row["status"]),
        int(row["policy_version"] or 0),
    )


def _alert(row) -> OwnerAlert:
    return OwnerAlert(str(row["id"]), str(row["kind"]), str(row["summary"]), str(row["subject_id"] or ""), str(row["status"]))


def _violation(row) -> ViolationReport:
    return ViolationReport(
        str(row["id"]),
        str(row["reporter_agent"]),
        str(row["subject_agent"]),
        str(row["summary"]),
        str(row["status"]),
        str(row["action_id"] or ""),
    )


def _lesson(row) -> Lesson:
    return Lesson(
        str(row["id"]),
        str(row["source"]),
        str(row["summary"]),
        str(row["proposed_rule"]),
        str(row["status"]),
        str(row["proposed_by"]),
        int(row["policy_version"] or 0),
    )


def _quarantine(row) -> QuarantineItem:
    return QuarantineItem(str(row["id"]), str(row["source"]), str(row["threat_class"]), str(row["excerpt"]), str(row["status"]))


def _stored_verdict(row) -> StoredVerdict:
    return StoredVerdict(
        str(row["id"]),
        str(row["run_id"] or ""),
        str(row["agent_key"]),
        str(row["action_kind"]),
        str(row["verdict"]),
        str(row["reasons"]),
        int(row["attempt"] or 0),
    )
