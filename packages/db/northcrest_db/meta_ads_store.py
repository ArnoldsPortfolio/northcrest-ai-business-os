"""Daily Meta ad results for the session tenant, and the spend rows they feed."""

from datetime import date
from decimal import Decimal

from psycopg import Connection


class MetaAdsStore:
    def __init__(self, conn: Connection) -> None:
        self._conn = conn

    def save(self, rows: list[dict], channel: str) -> int:
        """Store daily results. Running it again for the same days updates them, so nothing is counted twice.

        Spend also goes into `marketing_spend` (origin `meta`) so the cost per lead and return figures on Sales use it.
        """
        for row in rows:
            self._conn.execute(
                """
                INSERT INTO ad_metrics (tenant_id, platform, campaign_id, campaign_name, day, spend, impressions, clicks, leads)
                VALUES (app_tenant(), 'meta', %(id)s, %(name)s, %(day)s, %(spend)s, %(impressions)s, %(clicks)s, %(leads)s)
                ON CONFLICT (tenant_id, platform, campaign_id, day) DO UPDATE SET
                  campaign_name = EXCLUDED.campaign_name, spend = EXCLUDED.spend, impressions = EXCLUDED.impressions,
                  clicks = EXCLUDED.clicks, leads = EXCLUDED.leads, updated_at = now()
                """,
                {
                    "id": row["campaign_id"],
                    "name": row["campaign_name"],
                    "day": row["day"],
                    "spend": row["spend"],
                    "impressions": row["impressions"],
                    "clicks": row["clicks"],
                    "leads": row["leads"],
                },
            )
            if row["spend"] > 0:
                self._conn.execute(
                    """
                    INSERT INTO marketing_spend (tenant_id, channel, campaign, spent_on, amount, note, origin, external_id)
                    VALUES (app_tenant(), %(channel)s, %(campaign)s, %(day)s, %(amount)s, 'From Meta ads', 'meta', %(external)s)
                    ON CONFLICT (tenant_id, external_id) WHERE external_id IS NOT NULL AND deleted_at IS NULL DO UPDATE SET
                      channel = EXCLUDED.channel, campaign = EXCLUDED.campaign, amount = EXCLUDED.amount, updated_at = now()
                    """,
                    {
                        "channel": channel.strip().lower(),
                        "campaign": row["campaign_name"].strip().lower(),
                        "day": row["day"],
                        "amount": row["spend"],
                        "external": f"meta:{row['campaign_id']}:{row['day'].isoformat()}",
                    },
                )
        return len(rows)

    def campaigns(self, start: date, end: date) -> list[dict]:
        """One line per campaign for the dates given, biggest spend first."""
        rows = self._conn.execute(
            """
            SELECT campaign_id,
                   (array_agg(campaign_name ORDER BY day DESC))[1] AS name,
                   SUM(spend) AS spend, SUM(impressions)::bigint AS impressions, SUM(clicks)::bigint AS clicks, SUM(leads)::int AS leads
            FROM ad_metrics
            WHERE platform = 'meta' AND day >= %(start)s AND day <= %(end)s
            GROUP BY campaign_id
            ORDER BY SUM(spend) DESC, campaign_id
            """,
            {"start": start, "end": end},
        ).fetchall()
        return [_line(dict(row)) for row in rows]

    def daily(self, start: date, end: date) -> list[dict]:
        """One line per day that has results, all campaigns together, oldest first."""
        rows = self._conn.execute(
            """
            SELECT day, SUM(spend) AS spend, SUM(impressions)::bigint AS impressions, SUM(clicks)::bigint AS clicks, SUM(leads)::int AS leads
            FROM ad_metrics
            WHERE platform = 'meta' AND day >= %(start)s AND day <= %(end)s
            GROUP BY day ORDER BY day
            """,
            {"start": start, "end": end},
        ).fetchall()
        return [dict(row) for row in rows]

    def clear(self) -> None:
        """Remove Meta's rows when the owner disconnects and asks for them gone. Manual spend is never touched."""
        self._conn.execute("DELETE FROM ad_metrics WHERE platform = 'meta'")
        self._conn.execute("UPDATE marketing_spend SET deleted_at = now() WHERE origin = 'meta' AND deleted_at IS NULL")


def _line(row: dict) -> dict:
    spend = Decimal(row["spend"])
    impressions, clicks, leads = int(row["impressions"]), int(row["clicks"]), int(row["leads"])
    return {
        "campaign_id": row["campaign_id"],
        "name": row["name"] or row["campaign_id"],
        "spend": f"{spend:.2f}",
        "impressions": impressions,
        "clicks": clicks,
        "leads": leads,
        "ctr": f"{clicks / impressions * 100:.2f}" if impressions else None,
        "cost_per_lead": f"{spend / leads:.2f}" if leads else None,
    }
