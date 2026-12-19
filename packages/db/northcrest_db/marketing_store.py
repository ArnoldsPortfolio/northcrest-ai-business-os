"""Lead forms, subscribers and campaigns. Every query runs inside one company's session."""

from psycopg import Connection


def _row(row) -> dict:
    return {key: (str(value) if key.endswith("id") or key == "id" else value) for key, value in dict(row).items()}


class FormsStore:
    def __init__(self, conn: Connection) -> None:
        self._conn = conn

    def list(self) -> list[dict]:
        rows = self._conn.execute(
            "SELECT id, name, token, title, intro, ask_phone, ask_message, offer_updates, source, active, submissions, created_at "
            "FROM lead_forms WHERE deleted_at IS NULL ORDER BY created_at DESC"
        ).fetchall()
        return [_row(row) for row in rows]

    def get(self, form_id: str) -> dict | None:
        row = self._conn.execute(
            "SELECT id, name, title, intro, ask_phone, ask_message, offer_updates, source, active FROM lead_forms WHERE id = %(id)s AND deleted_at IS NULL",
            {"id": form_id},
        ).fetchone()
        return _row(row) if row else None

    def create(self, fields: dict, token: str) -> dict:
        row = self._conn.execute(
            """
            INSERT INTO lead_forms (tenant_id, name, token, title, intro, ask_phone, ask_message, offer_updates, source)
            VALUES (app_tenant(), %(name)s, %(token)s, %(title)s, %(intro)s, %(ask_phone)s, %(ask_message)s, %(offer_updates)s, %(source)s)
            RETURNING id, name, token, title, intro, ask_phone, ask_message, offer_updates, source, active, submissions, created_at
            """,
            {**fields, "token": token},
        ).fetchone()
        return _row(row)

    def set_active(self, form_id: str, active: bool) -> bool:
        row = self._conn.execute(
            "UPDATE lead_forms SET active = %(a)s WHERE id = %(id)s AND deleted_at IS NULL RETURNING id", {"a": active, "id": form_id}
        ).fetchone()
        return row is not None

    def submissions_today(self, form_id: str) -> int:
        row = self._conn.execute(
            "SELECT count(*) AS n FROM leads l WHERE l.deleted_at IS NULL AND l.created_at > now() - interval '1 day' AND l.source = "
            "(SELECT source FROM lead_forms WHERE id = %(id)s)",
            {"id": form_id},
        ).fetchone()
        return int(row["n"])

    def count_submission(self, form_id: str) -> None:
        self._conn.execute("UPDATE lead_forms SET submissions = submissions + 1 WHERE id = %(id)s", {"id": form_id})

    def company(self) -> str:
        row = self._conn.execute("SELECT name FROM tenants WHERE id = app_tenant()").fetchone()
        return str(row["name"]) if row else ""


class MarketingStore:
    def __init__(self, conn: Connection) -> None:
        self._conn = conn

    def settings(self) -> dict:
        row = self._conn.execute("SELECT name, config ->> 'mailing_address' AS address FROM tenants WHERE id = app_tenant()").fetchone()
        return {"company": str(row["name"]), "mailing_address": str(row["address"] or "")}

    def set_address(self, address: str) -> None:
        self._conn.execute(
            "UPDATE tenants SET config = jsonb_set(config, ARRAY['mailing_address'], to_jsonb(%(a)s::text)) WHERE id = app_tenant()", {"a": address}
        )

    def counts(self) -> dict:
        row = self._conn.execute(
            "SELECT count(*) FILTER (WHERE status = 'subscribed') AS subscribed, count(*) FILTER (WHERE status = 'unsubscribed') AS unsubscribed "
            "FROM marketing_subscribers"
        ).fetchone()
        return {"subscribed": int(row["subscribed"]), "unsubscribed": int(row["unsubscribed"])}

    def add_subscribers(self, people: list[tuple[str, str]], tokens: list[str], source: str) -> dict:
        """New people are subscribed. Someone who already unsubscribed stays unsubscribed: only they can change that."""
        added = 0
        for (email, name), token in zip(people, tokens, strict=True):
            row = self._conn.execute(
                """
                INSERT INTO marketing_subscribers (tenant_id, email, full_name, token, source)
                VALUES (app_tenant(), %(e)s, %(n)s, %(t)s, %(s)s)
                ON CONFLICT (tenant_id, lower(email)) DO NOTHING RETURNING id
                """,
                {"e": email, "n": name, "t": token, "s": source},
            ).fetchone()
            added += 1 if row else 0
        return {"added": added, "already_on_list": len(people) - added}

    def unsubscribe(self, subscriber_id: str) -> None:
        self._conn.execute("UPDATE marketing_subscribers SET status = 'unsubscribed' WHERE id = %(id)s", {"id": subscriber_id})

    def subscriber_by_email(self, email: str) -> dict | None:
        row = self._conn.execute(
            "SELECT id, email, full_name, token, status FROM marketing_subscribers WHERE lower(email) = %(e)s",
            {"e": email.strip().lower()},
        ).fetchone()
        return _row(row) if row else None

    def campaigns(self) -> list[dict]:
        rows = self._conn.execute(
            "SELECT id, name, subject, body, status, sent_count, failed_count, sent_at, created_at "
            "FROM email_campaigns WHERE deleted_at IS NULL ORDER BY created_at DESC LIMIT 50"
        ).fetchall()
        return [_row(row) for row in rows]

    def campaign(self, campaign_id: str) -> dict | None:
        row = self._conn.execute(
            "SELECT id, name, subject, body, status, sent_count, failed_count FROM email_campaigns WHERE id = %(id)s AND deleted_at IS NULL FOR UPDATE",
            {"id": campaign_id},
        ).fetchone()
        return _row(row) if row else None

    def create_campaign(self, fields: dict) -> dict:
        row = self._conn.execute(
            "INSERT INTO email_campaigns (tenant_id, name, subject, body) VALUES (app_tenant(), %(name)s, %(subject)s, %(body)s) "
            "RETURNING id, name, subject, body, status, sent_count, failed_count, sent_at, created_at",
            fields,
        ).fetchone()
        return _row(row)

    def waiting(self, campaign_id: str, limit: int) -> list[dict]:
        """Subscribed people this campaign has not reached yet."""
        rows = self._conn.execute(
            """
            SELECT s.id, s.email, s.full_name, s.token FROM marketing_subscribers s
            WHERE s.status = 'subscribed'
              AND NOT EXISTS (SELECT 1 FROM campaign_sends c WHERE c.campaign_id = %(c)s AND c.subscriber_id = s.id)
            ORDER BY s.created_at LIMIT %(n)s
            """,
            {"c": campaign_id, "n": limit},
        ).fetchall()
        return [_row(row) for row in rows]

    def record_send(self, campaign_id: str, subscriber_id: str, ok: bool) -> None:
        self._conn.execute(
            "INSERT INTO campaign_sends (campaign_id, subscriber_id, tenant_id, ok) VALUES (%(c)s, %(s)s, app_tenant(), %(ok)s) ON CONFLICT DO NOTHING",
            {"c": campaign_id, "s": subscriber_id, "ok": ok},
        )

    def finish_batch(self, campaign_id: str, sent: int, failed: int, remaining: bool) -> None:
        self._conn.execute(
            """
            UPDATE email_campaigns SET sent_count = sent_count + %(s)s, failed_count = failed_count + %(f)s,
              status = %(st)s, sent_at = CASE WHEN %(st)s = 'sent' THEN now() ELSE sent_at END
            WHERE id = %(id)s
            """,
            {"s": sent, "f": failed, "st": "sending" if remaining else "sent", "id": campaign_id},
        )
