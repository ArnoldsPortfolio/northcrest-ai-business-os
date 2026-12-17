"""Read a CSV (comma, tab, semicolon or pipe) or any sheet of an xlsx file. No macros."""

import csv
import io

from openpyxl import load_workbook

from northcrest_imports.errors import ImportRejected
from northcrest_imports.fields import BYTE_CAP, ROW_CAP, normalize_header

_DELIMITERS = ",\t;|"


class FileParser:
    """Turn bytes into header-keyed rows. Rejects a file that is too big."""

    def parse(self, filename: str, raw: bytes, sheet: int = 0) -> tuple[list[str], list[dict[str, str]]]:
        self._check(filename, raw)
        if filename.lower().endswith(".csv"):
            headers, rows = _csv(raw)
        else:
            headers, rows = _xlsx(raw, sheet)
        return _with_full_name(headers, rows)

    def sheets(self, filename: str, raw: bytes) -> list[dict]:
        """Every sheet of the file with its column names and row count."""
        self._check(filename, raw)
        if filename.lower().endswith(".csv"):
            headers, rows = self.parse(filename, raw)
            return [{"index": 0, "name": "File", "headers": headers, "row_count": len(rows)}]
        book = load_workbook(io.BytesIO(raw), read_only=True, data_only=True)
        found = []
        try:
            for index, name in enumerate(book.sheetnames):
                headers, rows = self.parse(filename, raw, index)
                found.append({"index": index, "name": name, "headers": headers, "row_count": len(rows)})
        finally:
            book.close()
        return found

    def _check(self, filename: str, raw: bytes) -> None:
        if len(raw) > BYTE_CAP:
            raise ImportRejected(f"That file is larger than {BYTE_CAP // 1_000_000} MB. Split it and try again.")
        if not filename.lower().endswith((".csv", ".xlsx")):
            raise ImportRejected("Use a .csv or .xlsx file. In Excel or Google Sheets choose Save as or Download, then CSV or Excel.")


def _csv(raw: bytes) -> tuple[list[str], list[dict[str, str]]]:
    text = raw.decode("utf-8-sig", errors="replace")
    first = text.splitlines()[0] if text.strip() else ""
    delimiter = max(_DELIMITERS, key=first.count) if first else ","
    reader = csv.DictReader(io.StringIO(text), delimiter=delimiter)
    headers = [str(name).strip() for name in (reader.fieldnames or []) if name and str(name).strip()]
    rows = [_cells(row) for row in reader]
    rows = [row for row in rows if any(row.values())]
    _cap(rows)
    return headers, rows


def _xlsx(raw: bytes, sheet: int) -> tuple[list[str], list[dict[str, str]]]:
    book = load_workbook(io.BytesIO(raw), read_only=True, data_only=True)
    try:
        if sheet < 0 or sheet >= len(book.worksheets):
            raise ImportRejected("That sheet was not found in the file.")
        grid = list(book.worksheets[sheet].iter_rows(values_only=True))
    finally:
        book.close()
    if not grid:
        return [], []
    columns = [(index, str(cell).strip()) for index, cell in enumerate(grid[0]) if cell not in (None, "") and str(cell).strip()]
    rows = []
    for line in grid[1:]:
        if line is None or all(cell in (None, "") for cell in line):
            continue
        rows.append({name: _text(line[index] if index < len(line) else "") for index, name in columns})
    _cap(rows)
    return [name for _, name in columns], rows


def _text(value) -> str:
    if value is None:
        return ""
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value).strip()


def _with_full_name(headers: list[str], rows: list[dict[str, str]]) -> tuple[list[str], list[dict[str, str]]]:
    """Many CRMs split the name in two. Join first and last into one column so the person is not lost."""
    keys = {normalize_header(name): name for name in headers}
    if any(key in keys for key in ("name", "full_name", "customer_name", "client_name", "contact_name")):
        return headers, rows
    first = keys.get("first_name") or keys.get("first")
    last = keys.get("last_name") or keys.get("last") or keys.get("surname")
    if not first or not last:
        return headers, rows
    for row in rows:
        row["Full name"] = f"{row.get(first, '')} {row.get(last, '')}".strip()
    return [*headers, "Full name"], rows


def _cells(row: dict) -> dict[str, str]:
    return {str(key).strip(): ("" if value is None else str(value).strip()) for key, value in row.items() if key and str(key).strip()}


def _cap(rows: list) -> None:
    if len(rows) > ROW_CAP:
        raise ImportRejected(f"That file has more than {ROW_CAP:,} rows. Split it and try again.")
