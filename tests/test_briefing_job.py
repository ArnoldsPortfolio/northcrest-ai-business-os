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
