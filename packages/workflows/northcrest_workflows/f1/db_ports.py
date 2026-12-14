"""F1 ports backed by the tenant's own rows. The session tenant is already bound."""

import json
from uuid import uuid4

from northcrest_observability import redact_prompt
from psycopg import Connection

from northcrest_workflows.f1.normalize import normalize_lead
from northcrest_workflows.f1.score import preliminary_score, scored_lead


class DbLeadSource:
    def normalize(self, raw: dict) -> dict:
        return normalize_lead(raw)


class DbTenancy:
    """Blank credentials mean the staff session already resolved the tenant. A supplied key must match this tenant's channel row or number."""

    def __init__(self, conn: Connection) -> None:
        self._conn = conn

    def found(self, raw: dict) -> bool:
        form_key = str(raw.get("form_key") or "")
        number = str(raw.get("dialed_number") or "")
        secret = str(raw.get("webhook_secret") or "")
        if not form_key and not number and not secret:
            return True
        if form_key and not self._form(form_key, secret):
            return False
        if number and not self._number(number):
            return False
        if secret and not form_key and not self._secret(secret):
            return False
        return True

    def _form(self, form_key: str, secret: str) -> bool:
        row = self._conn.execute(
            """
            SELECT secret FROM channel_keys
            WHERE key_id = %(key)s AND deleted_at IS NULL
            """,
            {"key": form_key},
        ).fetchone()
        if row is None:
            return False
        if secret and secret != row["secret"]:
            return False
        return True

    def _secret(self, secret: str) -> bool:
        row = self._conn.execute(
            "SELECT id FROM channel_keys WHERE secret = %(secret)s AND deleted_at IS NULL",
            {"secret": secret},
        ).fetchone()
        return row is not None

    def _number(self, number: str) -> bool:
        digits = "".join(ch for ch in number if ch.isdigit())
        row = self._conn.execute(
            """
            SELECT id FROM phone_numbers
            WHERE deleted_at IS NULL
              AND regexp_replace(e164, '\\D', '', 'g') = %(digits)s
            """,
            {"digits": digits},
        ).fetchone()
        return row is not None


class DbCrm:
    def __init__(self, conn: Connection) -> None:
        self._conn = conn

    def find_open(self, raw: dict) -> dict | None:
        contact = raw.get("contact") or {}
        row = self._conn.execute(
            """
            SELECT l.id, l.contact_id, l.score, l.tier, l.status
            FROM leads l
            LEFT JOIN contacts c ON c.id = l.contact_id AND c.deleted_at IS NULL
            WHERE l.deleted_at IS NULL AND l.status = 'open'
              AND (
                (%(phone)s <> '' AND c.phone = %(phone)s)
                OR (%(email)s <> '' AND lower(c.email) = lower(%(email)s))
                OR (%(external_id)s <> '' AND l.external_id = %(external_id)s)
              )
            ORDER BY l.created_at DESC
            LIMIT 1
            """,
            {
                "phone": str(contact.get("phone") or ""),
                "email": str(contact.get("email") or ""),
                "external_id": str(raw.get("external_id") or ""),
            },
        ).fetchone()
        if row is None:
            return None
        return dict(row)

    def merge(self, raw: dict) -> dict:
        note = redact_prompt(str(raw.get("message") or "Merged inbound lead"))[:500]
        self._conn.execute(
            """
            INSERT INTO events (tenant_id, name, payload)
            VALUES (app_tenant(), 'lead.merged', %(payload)s::jsonb)
            """,
            {"payload": json.dumps({"lead_id": str(raw.get("lead_id") or ""), "note": note})},
        )
        row = self._conn.execute(
            "SELECT status FROM leads WHERE id = %(id)s AND deleted_at IS NULL",
            {"id": raw.get("lead_id")},
        ).fetchone()
        if row is None:
            return {"status": "open"}
        return dict(row)

    def create(self, raw: dict) -> dict:
        external = str(raw.get("external_id") or "") or f"f1-{uuid4()}"
        existing = self._by_external(external)
        if existing is not None:
            return _from_row(existing)
        contact_id = self._insert_contact(raw, external)
        lead_id = self._insert_lead(raw, contact_id, external)
        scored = preliminary_score(raw)
        owner = self._owner()
        self._save(lead_id, scored.score, scored.tier, list(scored.reasons), owner)
        return scored_lead(lead_id, contact_id, scored, owner, external)

    def _by_external(self, external: str) -> dict | None:
        row = self._conn.execute(
            """
            SELECT id, contact_id, score, tier, assigned_user_id
            FROM leads
            WHERE external_id = %(external)s AND deleted_at IS NULL
            """,
            {"external": external},
        ).fetchone()
        if row is None:
            return None
        return dict(row)

    def _insert_contact(self, raw: dict, external: str) -> str:
        contact = raw.get("contact") or {}
        row = self._conn.execute(
            """
            INSERT INTO contacts (tenant_id, full_name, phone, email, external_id)
            VALUES (app_tenant(), %(name)s, %(phone)s, %(email)s, %(external)s)
            RETURNING id
            """,
            {
                "name": raw.get("name") or "",
                "phone": contact.get("phone") or "",
                "email": contact.get("email") or "",
                "external": external,
            },
        ).fetchone()
        return str(row["id"])

    def _insert_lead(self, raw: dict, contact_id: str, external: str) -> str:
        row = self._conn.execute(
            """
            INSERT INTO leads (
              tenant_id, contact_id, source, campaign, status, problem, postal_code, external_id, urgency
            )
            VALUES (
              app_tenant(), %(contact_id)s, %(source)s, %(campaign)s, 'open', %(problem)s,
              %(postal)s, %(external)s, 'routine'
            )
            RETURNING id
            """,
            {
                "contact_id": contact_id,
                "source": raw.get("source") or "web_form",
                "campaign": raw.get("campaign") or "",
                "problem": _problem(raw),
                "postal": raw.get("postal_code") or "",
                "external": external,
            },
        ).fetchone()
        return str(row["id"])

    def _owner(self) -> str | None:
        row = self._conn.execute(
            """
            SELECT id FROM users
            WHERE role = 'owner' AND deleted_at IS NULL
            ORDER BY created_at
            LIMIT 1
            """
        ).fetchone()
        if row is None:
            return None
        return str(row["id"])

    def _save(self, lead_id: str, score: int, tier: str, reasons: list[str], owner: str | None) -> None:
        self._conn.execute(
            """
            UPDATE leads
            SET score = %(score)s, tier = %(tier)s, score_reasons = %(reasons)s, assigned_user_id = %(owner)s
            WHERE id = %(id)s AND deleted_at IS NULL
            """,
            {"id": lead_id, "score": score, "tier": tier, "reasons": reasons, "owner": owner},
        )


class DbNotify:
    def __init__(self, conn: Connection) -> None:
        self._conn = conn

    def alert_rejected(self) -> None:
        self._conn.execute(
            """
            INSERT INTO escalation_tasks (tenant_id, reason, priority, status, summary)
            VALUES (app_tenant(), 'unknown_tenant', 1, 'open', 'Lead rejected because the tenant could not be resolved')
            """
        )


class DbConsent:
    def __init__(self, conn: Connection) -> None:
        self._conn = conn

    def sms_on_file(self, phone: str) -> bool:
        row = self._conn.execute(
            """
            SELECT granted FROM consent_records
            WHERE deleted_at IS NULL AND channel = 'sms' AND phone = %(phone)s
            ORDER BY created_at DESC
            LIMIT 1
            """,
            {"phone": phone},
        ).fetchone()
        if row is None:
            return False
        return bool(row["granted"])

    def flag_email_only(self, raw: dict) -> None:
        phone = str((raw.get("contact") or {}).get("phone") or "")
        if phone:
            self._conn.execute(
                """
                INSERT INTO consent_records (tenant_id, phone, channel, granted)
                VALUES (app_tenant(), %(phone)s, 'sms', false)
                """,
                {"phone": phone},
            )
        self._conn.execute(
            """
            INSERT INTO events (tenant_id, name, payload)
            VALUES (app_tenant(), 'lead.email_only', %(payload)s::jsonb)
            """,
            {"payload": json.dumps({"lead_id": str(raw.get("lead_id") or "")})},
        )


class DbPorts:
    def __init__(self, conn: Connection) -> None:
        self.lead_source = DbLeadSource()
        self.tenancy = DbTenancy(conn)
        self.crm = DbCrm(conn)
        self.notify = DbNotify(conn)
        self.consent = DbConsent(conn)


def _problem(raw: dict) -> str:
    service = str(raw.get("service_requested") or "")
    message = str(raw.get("message") or "")
    if service and message:
        return f"{service}: {message}"[:4000]
    return (service or message)[:4000]


def _from_row(row: dict) -> dict:
    return {
        "lead_id": str(row["id"]),
        "contact_id": str(row["contact_id"]),
        "score": row.get("score"),
        "tier": row.get("tier") or "",
        "pipeline_stage": "open",
        "assigned_owner_id": str(row["assigned_user_id"]) if row.get("assigned_user_id") else None,
        "score_basis": "",
        "external_id": "",
    }
