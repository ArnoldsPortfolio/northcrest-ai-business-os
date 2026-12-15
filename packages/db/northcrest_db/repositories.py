"""Repositories. Tenant id comes from the database session, not from the caller."""

import json
from decimal import Decimal
from typing import Any

from psycopg import Connection


class ContactRepository:
    def __init__(self, conn: Connection) -> None:
        self._conn = conn

    def insert(self, full_name: str, phone: str, email: str, external_id: str) -> dict[str, Any]:
        row = self._conn.execute(
            """
            INSERT INTO contacts (tenant_id, full_name, phone, email, external_id)
            VALUES (app_tenant(), %(full_name)s, %(phone)s, %(email)s, %(external_id)s)
            RETURNING id, full_name, phone, email
            """,
            {"full_name": full_name, "phone": phone, "email": email, "external_id": external_id},
        ).fetchone()
        return dict(row or {})

    def search(self, query: str) -> list[dict[str, Any]]:
        rows = self._conn.execute(
            """
            SELECT id, full_name, phone, email
            FROM contacts
            WHERE deleted_at IS NULL
              AND search_vector @@ plainto_tsquery('english', %(query)s)
            ORDER BY created_at DESC
            LIMIT 20
            """,
            {"query": query},
        ).fetchall()
        return [dict(row) for row in rows]

    def soft_delete(self, contact_id: str) -> int:
        result = self._conn.execute(
            "UPDATE contacts SET deleted_at = now() WHERE id = %(id)s AND deleted_at IS NULL",
            {"id": contact_id},
        )
        return int(result.rowcount)


class LeadRepository:
    def __init__(self, conn: Connection) -> None:
        self._conn = conn

    def insert(
        self,
        contact_id: str,
        source: str,
        campaign: str,
        problem: str,
        postal_code: str,
        external_id: str,
        budget_amount: Decimal,
    ) -> dict[str, Any]:
        row = self._conn.execute(
            """
            INSERT INTO leads (
              tenant_id, contact_id, source, campaign, status, problem, postal_code,
              external_id, budget_amount, urgency
            )
            VALUES (
              app_tenant(), %(contact_id)s, %(source)s, %(campaign)s, 'open', %(problem)s,
              %(postal_code)s, %(external_id)s, %(budget_amount)s, 'routine'
            )
            RETURNING id, status, budget_amount
            """,
            {
                "contact_id": contact_id,
                "source": source,
                "campaign": campaign,
                "problem": problem,
                "postal_code": postal_code,
                "external_id": external_id,
                "budget_amount": budget_amount,
            },
        ).fetchone()
        return dict(row or {})

    def save_score(self, lead_id: str, score: int, tier: str, reasons: list[str]) -> None:
        self._conn.execute(
            """
            UPDATE leads
            SET score = %(score)s, tier = %(tier)s, score_reasons = %(reasons)s, status = 'qualified'
            WHERE id = %(id)s AND deleted_at IS NULL
            """,
            {"id": lead_id, "score": score, "tier": tier, "reasons": reasons},
        )


class MessageRepository:
    def __init__(self, conn: Connection) -> None:
        self._conn = conn

    def insert(self, body: str, direction: str, channel: str, blocked: bool, block_reason: str) -> str:
        row = self._conn.execute(
            """
            INSERT INTO messages (tenant_id, direction, channel, body, blocked, block_reason)
            VALUES (app_tenant(), %(direction)s, %(channel)s, %(body)s, %(blocked)s, %(block_reason)s)
            RETURNING id
            """,
            {
                "direction": direction,
                "channel": channel,
                "body": body,
                "blocked": blocked,
                "block_reason": block_reason,
            },
        ).fetchone()
        return str(row["id"]) if row else ""


class GraphEventRepository:
    """Persist one supervisor hop so the desk can show it."""

    def __init__(self, conn: Connection) -> None:
        self._conn = conn

    def record(self, event: dict) -> None:
        self._conn.execute(
            """
            INSERT INTO agent_activity (tenant_id, sector, actor_kind, actor_name, summary, status)
            VALUES (app_tenant(), %(sector)s, 'agent', %(agent)s, %(summary)s, 'ok')
            """,
            event,
        )
        self._conn.execute(
            """
            INSERT INTO metric_samples (tenant_id, agent_key, latency_ms, cost_amount, tokens, success)
            VALUES (app_tenant(), %(agent)s, 0, 0, 0, true)
            """,
            event,
        )
        updated = self._conn.execute(
            """
            UPDATE agent_metrics
            SET tasks_run = tasks_run + 1, last_activity = now(), handoffs = handoffs + 1
            WHERE agent_key = %(agent)s AND deleted_at IS NULL
            """,
            event,
        )
        if updated.rowcount:
            return
        self._conn.execute(
            """
            INSERT INTO agent_metrics (
              tenant_id, agent_key, display_name, sector, status, tasks_run, success_rate,
              error_rate, latency_ms, cost_amount, tokens, handoffs, escalations, last_activity
            )
            VALUES (app_tenant(), %(agent)s, %(agent)s, %(sector)s, 'healthy', 1, 100, 0, 0, 0, 0, 1, 0, now())
            """,
            event,
        )


class EventRepository:
    def __init__(self, conn: Connection) -> None:
        self._conn = conn

    def insert(self, name: str, payload: dict) -> None:
        self._conn.execute(
            """
            INSERT INTO events (tenant_id, name, payload)
            VALUES (app_tenant(), %(name)s, %(payload)s::jsonb)
            """,
            {"name": name, "payload": json.dumps(payload)},
        )


class DeskRepository:
    """Read models for the staff desk. One query per method."""

    def __init__(self, conn: Connection) -> None:
        self._conn = conn

    def counts(self) -> dict[str, int]:
        row = self._conn.execute(
            """
            SELECT
              (SELECT count(*) FROM leads WHERE deleted_at IS NULL) AS leads,
              (SELECT count(*) FROM jobs WHERE deleted_at IS NULL AND status NOT IN ('paid', 'lost')) AS open_jobs,
              (SELECT count(*) FROM quotes WHERE deleted_at IS NULL AND status = 'needs_review') AS quotes_waiting,
              (SELECT count(*) FROM escalation_tasks WHERE deleted_at IS NULL AND status = 'open') AS open_escalations
            """
        ).fetchone()
        return {key: int(row[key]) for key in row} if row else {}

    def leads(self) -> list[dict]:
        return self._rows(
            """
            SELECT l.id, l.status, l.tier, l.score, l.problem, l.source, l.created_at, c.full_name
            FROM leads l
            LEFT JOIN contacts c ON c.id = l.contact_id AND c.deleted_at IS NULL
            WHERE l.deleted_at IS NULL
            ORDER BY l.created_at DESC
            LIMIT 50
            """
        )

    def jobs(self) -> list[dict]:
        return self.list_company()

    def list_company(self) -> list[dict]:
        return self._rows(
            """
            SELECT id, title, status, priority, created_at
            FROM jobs
            WHERE deleted_at IS NULL
            ORDER BY created_at DESC
            LIMIT 50
            """
        )

    def list_assigned(self, user_id: str) -> list[dict]:
        return self._rows(
            """
            SELECT j.id, j.title, j.status, j.priority, j.created_at
            FROM jobs j
            JOIN technicians t ON t.id = j.technician_id AND t.deleted_at IS NULL
            WHERE j.deleted_at IS NULL AND t.user_id = %(user_id)s
            ORDER BY j.created_at DESC
            LIMIT 50
            """,
            {"user_id": user_id},
        )

    def get(self, job_id: str) -> dict | None:
        row = self._conn.execute(
            """
            SELECT j.id, j.title, j.status, t.user_id AS technician_user_id
            FROM jobs j
            LEFT JOIN technicians t ON t.id = j.technician_id AND t.deleted_at IS NULL
            WHERE j.id = %(id)s AND j.deleted_at IS NULL
            """,
            {"id": job_id},
        ).fetchone()
        return dict(row) if row else None

    def set_status(self, job_id: str, status: str) -> None:
        self._conn.execute(
            "UPDATE jobs SET status = %(status)s WHERE id = %(id)s AND deleted_at IS NULL",
            {"status": status, "id": job_id},
        )

    def quotes(self) -> list[dict]:
        return self._rows(
            """
            SELECT id, title, status, total_amount, margin_bps, needs_review, created_at
            FROM quotes
            WHERE deleted_at IS NULL
            ORDER BY created_at DESC
            LIMIT 50
            """
        )

    def invoices(self) -> list[dict]:
        return self._rows(
            """
            SELECT id, status, total_amount, balance_amount, due_on, created_at
            FROM invoices
            WHERE deleted_at IS NULL
            ORDER BY created_at DESC
            LIMIT 50
            """
        )

    def appointments(self) -> list[dict]:
        return self._rows(
            """
            SELECT a.id, a.title, a.starts_at, a.ends_at, a.status, t.full_name AS technician
            FROM appointments a
            JOIN technicians t ON t.id = a.technician_id AND t.deleted_at IS NULL
            WHERE a.deleted_at IS NULL
            ORDER BY a.starts_at
            LIMIT 50
            """
        )

    def reviews(self) -> list[dict]:
        return self._rows(
            """
            SELECT id, private_rating, status, public_url, created_at
            FROM reviews
            WHERE deleted_at IS NULL
            ORDER BY created_at DESC
            LIMIT 50
            """
        )

    def escalations(self) -> list[dict]:
        return self._rows(
            """
            SELECT id, reason, priority, status, summary, due_at, created_at
            FROM escalation_tasks
            WHERE deleted_at IS NULL
            ORDER BY priority, created_at DESC
            LIMIT 50
            """
        )

    def metrics(self) -> list[dict]:
        return self._rows(
            """
            SELECT agent_key, display_name, sector, status, tasks_run, success_rate, error_rate,
                   latency_ms, cost_amount, tokens, handoffs, escalations, last_activity
            FROM agent_metrics
            WHERE deleted_at IS NULL
            ORDER BY sector, display_name
            """
        )

    def activity(self) -> list[dict]:
        return self._rows(
            """
            SELECT id, sector, actor_kind, actor_name, summary, status, created_at
            FROM agent_activity
            WHERE deleted_at IS NULL
            ORDER BY created_at DESC
            LIMIT 80
            """
        )

    def settings(self) -> dict:
        row = self._conn.execute(
            "SELECT name, timezone, config, go_live FROM tenants WHERE id = app_tenant() AND deleted_at IS NULL"
        ).fetchone()
        return dict(row) if row else {}

    def search(self, query: str) -> dict[str, list[dict]]:
        contacts = ContactRepository(self._conn).search(query)
        leads = self._rows(
            """
            SELECT id, problem, source, status
            FROM leads
            WHERE deleted_at IS NULL
              AND search_vector @@ plainto_tsquery('english', %(query)s)
            ORDER BY created_at DESC
            LIMIT 20
            """,
            {"query": query},
        )
        return {"contacts": contacts, "leads": leads}

    def _rows(self, sql: str, params: dict | None = None) -> list[dict]:
        return [dict(row) for row in self._conn.execute(sql, params or {}).fetchall()]
