import os
from datetime import date, datetime, timezone

import psycopg
from northcrest_assistant import briefing_schedule
from northcrest_worker import briefings
from psycopg.rows import dict_row

MIGRATE = os.environ.get("DATABASE_URL_MIGRATE", "postgresql://postgres:postgres@localhost:5432/northcrest")
WORKER = os.environ.get("DATABASE_URL_WORKER", "postgresql://northcrest_worker:northcrest_worker@localhost:5432/northcrest")


def test_a_briefing_is_due_by_local_time() -> None:
    zone = "America/Los_Angeles"
    assert briefing_schedule.due(datetime(2026, 12, 17, 12, 0, tzinfo=timezone.utc), zone) is None  # 4:00 local
    assert briefing_schedule.due(datetime(2026, 12, 17, 15, 0, tzinfo=timezone.utc), zone) == ("morning", date(2026, 12, 17))
    assert briefing_schedule.due(datetime(2026, 12, 18, 2, 0, tzinfo=timezone.utc), zone) == ("evening", date(2026, 12, 17))


def test_an_unknown_zone_falls_back_to_utc() -> None:
    assert briefing_schedule.due(datetime(2026, 12, 17, 9, 0, tzinfo=timezone.utc), "Mars/Base") == ("morning", date(2026, 12, 17))


def _count() -> int:
    with psycopg.connect(MIGRATE, row_factory=dict_row) as conn:
        return conn.execute("SELECT count(*) AS n FROM briefings").fetchone()["n"]


def test_the_worker_writes_one_briefing_per_company_per_day() -> None:
    with psycopg.connect(MIGRATE, autocommit=True) as conn:
        conn.execute("DELETE FROM briefings")
    try:
        now = datetime(2026, 12, 17, 18, 0, tzinfo=timezone.utc)
        first = briefings.run_once(WORKER, now)
        assert first >= 1 and _count() == first
        assert briefings.run_once(WORKER, now) == 0  # a second run changes nothing
        with psycopg.connect(MIGRATE, row_factory=dict_row) as conn:
            row = conn.execute("SELECT kind, body FROM briefings LIMIT 1").fetchone()
        assert row["kind"] in {"morning", "evening"} and row["body"]
    finally:
        with psycopg.connect(MIGRATE, autocommit=True) as conn:
            conn.execute("DELETE FROM briefings")


class _Mailer:
    def __init__(self, fail: bool = False) -> None:
        self.sent: list[tuple[str, str, str]] = []
        self.fail = fail

    def send(self, to: str, subject: str, body: str) -> None:
        if self.fail:
            raise OSError("smtp down")
        self.sent.append((to, subject, body))


def _optin(on: bool) -> None:
    with psycopg.connect(MIGRATE, autocommit=True) as conn:
        conn.execute("DELETE FROM briefing_email_optin")
        if on:
            conn.execute(
                "INSERT INTO briefing_email_optin (tenant_id, user_id) SELECT tenant_id, id FROM users WHERE email = 'jordan.hale@summitpeak.example'"
            )


def _clear() -> None:
    with psycopg.connect(MIGRATE, autocommit=True) as conn:
        conn.execute("DELETE FROM briefings")
        conn.execute("DELETE FROM briefing_email_optin")


def test_only_opted_in_owners_get_the_briefing_and_only_once() -> None:
    _clear()
    try:
        now = datetime(2026, 12, 17, 18, 0, tzinfo=timezone.utc)  # 10:00 in Los Angeles, so a morning briefing is due
        mailer = _Mailer()
        briefings.run_once(WORKER, now, mailer)
        assert mailer.sent == []  # nobody asked for email
        _clear()
        _optin(True)
        briefings.run_once(WORKER, now, mailer)
        assert [row[0] for row in mailer.sent] == ["jordan.hale@summitpeak.example"]
        assert mailer.sent[0][1] in {"Your morning briefing", "Your end-of-day summary"}
        briefings.run_once(WORKER, now, mailer)
        assert len(mailer.sent) == 1  # marked sent, so a second run stays quiet
    finally:
        _clear()


def test_a_failed_send_is_retried_and_not_marked_sent() -> None:
    _clear()
    _optin(True)
    try:
        now = datetime(2026, 12, 17, 18, 0, tzinfo=timezone.utc)  # 10:00 in Los Angeles, so a morning briefing is due
        briefings.run_once(WORKER, now, _Mailer(fail=True))
        with psycopg.connect(MIGRATE, row_factory=dict_row) as conn:
            assert conn.execute("SELECT count(*) AS n FROM briefings WHERE emailed_at IS NULL").fetchone()["n"] >= 1
        good = _Mailer()
        briefings.run_once(WORKER, now, good)
        assert len(good.sent) == 1
    finally:
        _clear()
