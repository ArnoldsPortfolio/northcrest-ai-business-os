"""Email response analytics. Every number has a written definition, and every number can list the conversations behind it."""

from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from northcrest_db.mail_store import _SELECT, LISTS, MailRejected, MailStore

MAX_DAYS = 366

DEFINITIONS = {
    "first_response": (
        "For conversations whose first message arrived in the range: the time from that message to our first reply. "
        "Conversations with no reply yet are left out here and counted under Unanswered."
    ),
    "unanswered": "Conversations whose first message arrived in the range, that have not been resolved, and still wait for a reply from us right now.",
    "overdue": "Open or waiting conversations whose follow-up date has passed. This is a count as of now, not for the range.",
    "open_by_owner": "Open or waiting conversations grouped by owner, as of now. Snoozed and resolved conversations are not counted.",
    "volume": "New conversations by the day their first message arrived, in the company's time zone.",
}

# The first message in, and our first reply after it, for each conversation.
_FIRSTS = """
SELECT t.id, f.first_in, r.first_out, t.owner_id
FROM mail_threads t
CROSS JOIN LATERAL (SELECT min(m.sent_at) AS first_in FROM mail_messages m WHERE m.thread_id = t.id AND m.direction = 'in') f
LEFT JOIN LATERAL (
  SELECT min(m.sent_at) AS first_out FROM mail_messages m WHERE m.thread_id = t.id AND m.direction = 'out' AND m.sent_at > f.first_in
) r ON true
WHERE f.first_in >= %(start)s AND f.first_in < %(end)s
"""


class MailAnalytics:
    def __init__(self, store: MailStore) -> None:
        self._store = store
        row = store._conn.execute("SELECT timezone FROM tenants WHERE id = app_tenant()").fetchone()
        self._tz = ZoneInfo(row["timezone"] if row else "UTC")

    def window(self, since: str | None, until: str | None) -> tuple[date, date, datetime, datetime]:
        """The range as dates in the company's time zone (both ends included), plus the matching instants."""
        today = datetime.now(self._tz).date()
        try:
            last = date.fromisoformat(until) if until else today
            first = date.fromisoformat(since) if since else last - timedelta(days=29)
        except ValueError:
            raise MailRejected("Dates must look like 2026-12-19") from None
        if first > last:
            raise MailRejected("The start date is after the end date")
        if (last - first).days + 1 > MAX_DAYS:
            raise MailRejected("Pick a range of one year or less")
        start = datetime.combine(first, datetime.min.time(), tzinfo=self._tz).astimezone(timezone.utc)
        end = datetime.combine(last + timedelta(days=1), datetime.min.time(), tzinfo=self._tz).astimezone(timezone.utc)
        return first, last, start, end

    def report(self, since: str | None, until: str | None) -> dict:
        first, last, start, end = self.window(since, until)
        rows = self._store._rows(_FIRSTS, {"start": start, "end": end})
        minutes = sorted((row["first_out"] - row["first_in"]).total_seconds() / 60 for row in rows if row["first_out"])
        waiting = self._ids("unanswered", start, end)
        overdue = self._ids("overdue", start, end)
        owners = self._owners()
        by_day = self._by_day(rows, first, last)
        return {
            "range": {"since": first.isoformat(), "until": last.isoformat(), "days": (last - first).days + 1},
            "first_response": {
                "answered": len(minutes),
                "average_minutes": round(sum(minutes) / len(minutes), 1) if minutes else None,
                "median_minutes": round(_median(minutes), 1) if minutes else None,
                "definition": DEFINITIONS["first_response"],
            },
            "unanswered": {"count": len(waiting), "definition": DEFINITIONS["unanswered"]},
            "overdue": {"count": len(overdue), "definition": DEFINITIONS["overdue"]},
            "open_by_owner": {"rows": owners, "total": sum(row["count"] for row in owners), "definition": DEFINITIONS["open_by_owner"]},
            "volume": {"total": len(rows), "by_day": by_day, "definition": DEFINITIONS["volume"]},
        }

    def conversations(self, metric: str, since: str | None, until: str | None, owner: str | None = None, day: str | None = None) -> list[dict]:
        """The conversations behind one number, in the same shape as the inbox list."""
        _, _, start, end = self.window(since, until)
        ids, minutes = self._behind(metric, start, end, owner, day)
        if not ids:
            return []
        found = {row["id"]: row for row in self._store._rows(f"{_SELECT} WHERE t.id = ANY(%(ids)s)", {"ids": ids})}
        result = []
        for key in ids:
            if key in found:
                row = dict(found[key])
                if key in minutes:
                    row["response_minutes"] = round(minutes[key], 1)
                result.append(row)
        return result

    def _behind(self, metric: str, start: datetime, end: datetime, owner: str | None, day: str | None) -> tuple[list, dict]:
        if metric == "first_response":
            rows = self._store._rows(_FIRSTS, {"start": start, "end": end})
            minutes = {row["id"]: (row["first_out"] - row["first_in"]).total_seconds() / 60 for row in rows if row["first_out"]}
            return sorted(minutes, key=lambda key: -minutes[key]), minutes
        if metric == "volume":
            rows = self._store._rows(_FIRSTS, {"start": start, "end": end})
            return [row["id"] for row in rows if day is None or self._day(row["first_in"]) == day], {}
        if metric in ("unanswered", "overdue"):
            return self._ids(metric, start, end), {}
        if metric == "open":
            return self._open_ids(owner), {}
        raise MailRejected("Unknown metric")

    def _day(self, moment: datetime) -> str:
        return moment.astimezone(self._tz).date().isoformat()

    def _ids(self, metric: str, start: datetime, end: datetime) -> list:
        if metric == "overdue":
            return [row["id"] for row in self._store._rows(f"SELECT t.id FROM mail_threads t WHERE {LISTS['overdue']} ORDER BY t.follow_up_at")]
        rows = self._store._rows(
            f"""
            SELECT t.id FROM mail_threads t
            CROSS JOIN LATERAL (SELECT min(m.sent_at) AS first_in FROM mail_messages m WHERE m.thread_id = t.id AND m.direction = 'in') f
            WHERE f.first_in >= %(start)s AND f.first_in < %(end)s AND {LISTS["needs_reply"]} ORDER BY t.last_message_at
            """,
            {"start": start, "end": end},
        )
        return [row["id"] for row in rows]

    def _open_ids(self, owner: str | None) -> list:
        clause = ""
        params: dict = {}
        if owner == "unassigned":
            clause = " AND t.owner_id IS NULL"
        elif owner:
            clause = " AND t.owner_id = %(owner)s"
            params["owner"] = owner
        rows = self._store._rows(f"SELECT t.id FROM mail_threads t WHERE {LISTS['inbox']}{clause} ORDER BY t.last_message_at DESC", params)
        return [row["id"] for row in rows]

    def _owners(self) -> list[dict]:
        rows = self._store._rows(
            f"""
            SELECT t.owner_id, u.full_name, count(*) AS count FROM mail_threads t LEFT JOIN users u ON u.id = t.owner_id
            WHERE {LISTS["inbox"]} GROUP BY t.owner_id, u.full_name ORDER BY count(*) DESC, u.full_name NULLS LAST
            """
        )
        return [{"owner_id": row["owner_id"], "owner_name": row["full_name"] or "Unassigned", "count": int(row["count"])} for row in rows]

    def _by_day(self, rows: list[dict], first: date, last: date) -> list[dict]:
        counts: dict[str, int] = {}
        for row in rows:
            key = self._day(row["first_in"])
            counts[key] = counts.get(key, 0) + 1
        days = [(first + timedelta(days=n)).isoformat() for n in range((last - first).days + 1)]
        return [{"day": key, "count": counts.get(key, 0)} for key in days]


def _median(values: list[float]) -> float:
    middle = len(values) // 2
    return values[middle] if len(values) % 2 else (values[middle - 1] + values[middle]) / 2
