"""Platform-admin reads for the observability dashboard. Aggregates only: no phones, emails, or message bodies."""

import psycopg
from northcrest_core.entitlements import DEFAULT_TIER, PLAN_TIERS
from northcrest_core.pilot import PilotLimits
from psycopg.rows import dict_row


class ObservabilityDashboardStore:
    def __init__(self, platform_dsn: str) -> None:
        self._dsn = platform_dsn

    def funnel(self) -> dict:
        with psycopg.connect(self._dsn, row_factory=dict_row) as conn:
            tiers = _tier_counts(conn)
            signups = _recent_signups(conn)
            usage = _usage(conn)
        return {"tenants_by_tier": tiers, "recent_signups": signups, "usage": usage}

    def sms(self) -> dict:
        with psycopg.connect(self._dsn, row_factory=dict_row) as conn:
            texts = conn.execute(
                """
                SELECT
                  count(*) FILTER (WHERE direction = 'in') AS inbound,
                  count(*) FILTER (WHERE direction = 'out') AS outbound,
                  count(*) FILTER (WHERE status = 'delivered') AS delivered,
                  count(*) FILTER (WHERE status = 'blocked') AS blocked,
                  count(*) FILTER (WHERE status = 'failed') AS failed,
                  count(*) FILTER (
                    WHERE direction = 'out' AND status = 'queued' AND send_after > created_at
                  ) AS quiet_hours_deferred
                FROM sms_messages
                WHERE created_at >= now() - interval '7 days'
                """
            ).fetchone()
            reminders = conn.execute(
                """
                SELECT
                  count(*) FILTER (WHERE status = 'sent') AS sent,
                  count(*) FILTER (WHERE status = 'failed') AS failed
                FROM appointment_reminders
                WHERE created_at >= now() - interval '7 days'
                """
            ).fetchone()
            feedback = conn.execute(
                """
                SELECT count(*) AS n, avg(rating) AS rating
                FROM product_feedback
                WHERE deleted_at IS NULL
                """
            ).fetchone()
        rating = feedback["rating"]
        return {
            "inbound": int(texts["inbound"] or 0),
            "outbound": int(texts["outbound"] or 0),
            "delivered": int(texts["delivered"] or 0),
            "blocked": int(texts["blocked"] or 0),
            "failed": int(texts["failed"] or 0),
            "reminders_sent": int(reminders["sent"] or 0),
            "reminders_failed": int(reminders["failed"] or 0),
            "quiet_hours_deferred": int(texts["quiet_hours_deferred"] or 0),
            "feedback_count": int(feedback["n"] or 0),
            "feedback_average": None if rating is None else round(float(rating), 2),
        }


def _tier_counts(conn) -> dict[str, int]:
    rows = conn.execute(
        """
        SELECT coalesce(e.plan_tier, 'pilot') AS plan_tier, count(*) AS n
        FROM tenants t
        LEFT JOIN tenant_entitlements e ON e.tenant_id = t.id
        WHERE t.deleted_at IS NULL
        GROUP BY 1
        """
    ).fetchall()
    counts = {tier: 0 for tier in PLAN_TIERS}
    for row in rows:
        key = row["plan_tier"] if row["plan_tier"] in counts else DEFAULT_TIER
        counts[key] += int(row["n"] or 0)
    return counts


def _recent_signups(conn) -> list[dict]:
    rows = conn.execute(
        """
        SELECT t.name, t.slug, t.created_at, coalesce(e.plan_tier, 'pilot') AS plan_tier
        FROM tenants t
        LEFT JOIN tenant_entitlements e ON e.tenant_id = t.id
        WHERE t.deleted_at IS NULL
        ORDER BY t.created_at DESC
        LIMIT 8
        """
    ).fetchall()
    return [
        {
            "name": row["name"],
            "slug": row["slug"],
            "plan_tier": row["plan_tier"],
            "created_at": row["created_at"].isoformat() if row.get("created_at") else "",
        }
        for row in rows
    ]


def _usage(conn) -> dict:
    companies = conn.execute(
        """
        SELECT t.id, t.name, coalesce(e.plan_tier, 'pilot') AS plan_tier,
               q.daily_token_limit, q.monthly_token_limit, q.monthly_email_limit, q.monthly_sms_limit, q.monthly_voice_minute_limit
        FROM tenants t
        LEFT JOIN tenant_entitlements e ON e.tenant_id = t.id
        LEFT JOIN tenant_quotas q ON q.tenant_id = t.id
        WHERE t.deleted_at IS NULL
        ORDER BY t.name
        """
    ).fetchall()
    tokens_day = _token_map(conn, "day")
    tokens_month = _token_map(conn, "month")
    emails = _outbound_map(conn, "email")
    texts = _outbound_map(conn, "sms")
    voice = _outbound_map(conn, "voice")
    rows = [_company_usage(row, tokens_day, tokens_month, emails, texts, voice) for row in companies]
    return {
        "tokens_today": sum(item["tokens_today"] for item in rows),
        "tokens_month": sum(item["tokens_month"] for item in rows),
        "emails_month": sum(item["emails_month"] for item in rows),
        "sms_month": sum(item["sms_month"] for item in rows),
        "voice_minutes_month": sum(item["voice_minutes_month"] for item in rows),
        "companies": rows,
    }


def _token_map(conn, period: str) -> dict[str, int]:
    rows = conn.execute(
        """
        SELECT tenant_id, coalesce(sum(prompt_tokens + completion_tokens), 0) AS tokens
        FROM model_usage
        WHERE created_at >= date_trunc(%s, now())
        GROUP BY tenant_id
        """,
        (period,),
    ).fetchall()
    return {str(row["tenant_id"]): int(row["tokens"] or 0) for row in rows}


def _outbound_map(conn, channel: str) -> dict[str, int]:
    rows = conn.execute(
        """
        SELECT tenant_id, sent_count
        FROM pilot_outbound_usage
        WHERE channel = %s AND period_start = date_trunc('month', now())::date
        """,
        (channel,),
    ).fetchall()
    return {str(row["tenant_id"]): int(row["sent_count"] or 0) for row in rows}


def _company_usage(row: dict, tokens_day: dict, tokens_month: dict, emails: dict, texts: dict, voice: dict) -> dict:
    tenant_id = str(row["id"])
    overrides = {
        "daily_token_limit": row.get("daily_token_limit"),
        "monthly_token_limit": row.get("monthly_token_limit"),
        "monthly_email_limit": row.get("monthly_email_limit"),
        "monthly_sms_limit": row.get("monthly_sms_limit"),
        "monthly_voice_minute_limit": row.get("monthly_voice_minute_limit"),
    }
    caps = PilotLimits(overrides, str(row.get("plan_tier") or DEFAULT_TIER)).snapshot()
    return {
        "name": row["name"],
        "plan_tier": row.get("plan_tier") or DEFAULT_TIER,
        "tokens_today": tokens_day.get(tenant_id, 0),
        "tokens_month": tokens_month.get(tenant_id, 0),
        "emails_month": emails.get(tenant_id, 0),
        "sms_month": texts.get(tenant_id, 0),
        "voice_minutes_month": voice.get(tenant_id, 0),
        "caps": caps,
    }
