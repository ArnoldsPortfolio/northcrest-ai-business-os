"""Everything one company owns, as CSV files in one ZIP. Row-level security limits every read to the signed-in company."""

import csv
import io
import re
import zipfile
from datetime import date, datetime, time
from decimal import Decimal

from psycopg import Connection

# Fixed list: table names are never taken from a request.
EXPORT_TABLES = (
    "contacts",
    "companies",
    "leads",
    "quotes",
    "jobs",
    "appointments",
    "invoices",
    "payments",
    "reviews",
    "lead_forms",
    "marketing_subscribers",
    "email_campaigns",
    "product_feedback",
    "tenant_sms_onboarding",
)

# Columns that are internal or work like a password: never exported.
_HIDDEN = re.compile(r"(^tenant_id$|^search_vector$|token|secret|embedding|_hash$|^password|ein_sealed)")


def safe_cell(value) -> str:
    """Text for one cell. A leading = + - @ would run as a formula in Excel, so it gets a quote in front."""
    if value is None:
        return ""
    if isinstance(value, (datetime, date, time)):
        return value.isoformat()
    if isinstance(value, Decimal):
        return format(value, "f")
    if isinstance(value, (list, tuple)):
        text = "; ".join(str(item) for item in value)
    else:
        text = str(value)
    if text[:1] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + text
    return text


class PostgresDataExport:
    def __init__(self, conn: Connection) -> None:
        self._conn = conn

    def _columns(self, table: str) -> list[str]:
        rows = self._conn.execute(
            "SELECT column_name FROM information_schema.columns WHERE table_schema = 'public' AND table_name = %s ORDER BY ordinal_position",
            (table,),
        ).fetchall()
        return [
            row["column_name"] if isinstance(row, dict) else row[0]
            for row in rows
            if not _HIDDEN.search(row["column_name"] if isinstance(row, dict) else row[0])
        ]

    def _csv(self, table: str) -> tuple[str, int]:
        columns = self._columns(table)
        if not columns:
            return "", 0
        quoted = ", ".join('"' + name + '"' for name in columns)
        live = ' WHERE "deleted_at" IS NULL' if "deleted_at" in columns else ""
        order = ' ORDER BY "created_at"' if "created_at" in columns else ""
        rows = self._conn.execute(f'SELECT {quoted} FROM "{table}"{live}{order}').fetchall()  # noqa: S608 - fixed table list, quoted names
        out = io.StringIO()
        writer = csv.writer(out)
        writer.writerow(columns)
        for row in rows:
            values = row.values() if isinstance(row, dict) else row
            writer.writerow([safe_cell(value) for value in values])
        return out.getvalue(), len(rows)

    def build_zip(self) -> tuple[bytes, dict[str, int]]:
        """The ZIP bytes and how many rows each file holds."""
        counts: dict[str, int] = {}
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
            for table in EXPORT_TABLES:
                text, count = self._csv(table)
                if not text:
                    continue
                archive.writestr(f"{table}.csv", text)
                counts[table] = count
            archive.writestr("README.txt", "Your Northcrest data. One CSV file per list. Deleted records are left out.\n")
        return buffer.getvalue(), counts
