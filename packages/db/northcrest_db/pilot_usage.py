"""Read token totals and claim outbound email or SMS against the company usage caps."""

from northcrest_core.pilot import (
    DAILY_TOKEN_MESSAGE,
    MONTHLY_EMAIL_MESSAGE,
    MONTHLY_SMS_MESSAGE,
    MONTHLY_TOKEN_MESSAGE,
    MONTHLY_VOICE_MESSAGE,
    PilotCapExceeded,
    PilotLimits,
)
from psycopg import Connection

from northcrest_db.entitlement_store import TenantEntitlementStore


class PilotUsage:
    def __init__(self, conn: Connection, limits: PilotLimits | None = None) -> None:
        self._conn = conn
        self._limits = limits

    def require_tokens(self) -> None:
        limits = self._resolved()
        daily = limits.daily_tokens()
        monthly = limits.monthly_tokens()
        if daily and self._tokens_since("day") >= daily:
            raise PilotCapExceeded(DAILY_TOKEN_MESSAGE)
        if monthly and self._tokens_since("month") >= monthly:
            raise PilotCapExceeded(MONTHLY_TOKEN_MESSAGE)

    def require_email(self) -> None:
        self._require_outbound("email", self._resolved().monthly_email(), MONTHLY_EMAIL_MESSAGE)

    def require_sms(self) -> None:
        self._require_outbound("sms", self._resolved().monthly_sms(), MONTHLY_SMS_MESSAGE)

    def require_voice(self) -> None:
        self._require_outbound("voice", self._resolved().monthly_voice(), MONTHLY_VOICE_MESSAGE)

    def record_voice_minutes(self, minutes: int) -> None:
        """Add minutes a call already used. The total may pass the cap; the next call is refused."""
        whole = max(0, int(minutes or 0))
        if whole == 0:
            return
        self._conn.execute(
            """
            INSERT INTO pilot_outbound_usage (tenant_id, channel, period_start, sent_count)
            VALUES (app_tenant(), 'voice', date_trunc('month', now())::date, %s)
            ON CONFLICT (tenant_id, channel, period_start)
            DO UPDATE SET sent_count = pilot_outbound_usage.sent_count + %s
            """,
            (whole, whole),
        )

    def claim_email(self) -> None:
        self._claim("email", self._resolved().monthly_email(), MONTHLY_EMAIL_MESSAGE)

    def claim_sms(self) -> None:
        self._claim("sms", self._resolved().monthly_sms(), MONTHLY_SMS_MESSAGE)

    def _resolved(self) -> PilotLimits:
        if self._limits is not None:
            return self._limits
        entitlements = TenantEntitlementStore(self._conn).current()
        return PilotLimits(entitlements.quota_overrides, entitlements.plan_tier)

    def _tokens_since(self, period: str) -> int:
        row = self._conn.execute(
            """
            SELECT coalesce(sum(prompt_tokens + completion_tokens), 0) AS tokens
            FROM model_usage
            WHERE created_at >= date_trunc(%s, now())
            """,
            (period,),
        ).fetchone()
        return int(row["tokens"] if isinstance(row, dict) else row[0])

    def _require_outbound(self, channel: str, limit: int, message: str) -> None:
        if not limit:
            return
        if self._sent(channel) >= limit:
            raise PilotCapExceeded(message)

    def _claim(self, channel: str, limit: int, message: str) -> None:
        if not limit:
            return
        row = self._conn.execute(
            """
            INSERT INTO pilot_outbound_usage (tenant_id, channel, period_start, sent_count)
            VALUES (app_tenant(), %s, date_trunc('month', now())::date, 1)
            ON CONFLICT (tenant_id, channel, period_start)
            DO UPDATE SET sent_count = pilot_outbound_usage.sent_count + 1
            WHERE pilot_outbound_usage.sent_count < %s
            RETURNING sent_count
            """,
            (channel, limit),
        ).fetchone()
        if row is None:
            raise PilotCapExceeded(message)

    def _sent(self, channel: str) -> int:
        row = self._conn.execute(
            """
            SELECT sent_count FROM pilot_outbound_usage
            WHERE channel = %s AND period_start = date_trunc('month', now())::date
            """,
            (channel,),
        ).fetchone()
        if row is None:
            return 0
        return int(row["sent_count"] if isinstance(row, dict) else row[0])


class PilotMailer:
    """Counts one tenant email, then hands it to the real mailer."""

    def __init__(self, mailer, usage: PilotUsage) -> None:
        self._mailer = mailer
        self._usage = usage

    def send(self, to: str, subject: str, body: str) -> None:
        self._usage.claim_email()
        self._mailer.send(to, subject, body)


def capped_mailer(mailer, conn: Connection):
    if mailer is None:
        return None
    return PilotMailer(mailer, PilotUsage(conn))
