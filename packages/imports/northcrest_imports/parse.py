"""Read a CSV or the first sheet of an xlsx file. No macros."""

import csv
import io

from openpyxl import load_workbook

from northcrest_imports.errors import ImportRejected
from northcrest_imports.fields import BYTE_CAP, ROW_CAP


class FileParser:
    """Turn bytes into header-keyed rows. Rejects a file that is too big."""

    def parse(self, filename: str, raw: bytes) -> tuple[list[str], list[dict[str, str]]]:
        if len(raw) > BYTE_CAP:
            raise ImportRejected("That file is larger than 2 MB. Split it and try again.")
        name = filename.lower()
        if name.endswith(".csv"):
            return _csv(raw)
        if name.endswith(".xlsx"):
            return _xlsx(raw)
        raise ImportRejected("Use a .csv or .xlsx file.")


def _csv(raw: bytes) -> tuple[list[str], list[dict[str, str]]]:
    text = raw.decode("utf-8-sig")
    reader = csv.DictReader(io.StringIO(text))
    headers = [str(name) for name in (reader.fieldnames or []) if name]
    rows = [_cells(row) for row in reader]
    _cap(rows)
    return headers, rows


def _xlsx(raw: bytes) -> tuple[list[str], list[dict[str, str]]]:
    book = load_workbook(io.BytesIO(raw), read_only=True, data_only=True)
    sheet = book.worksheets[0]
    grid = list(sheet.iter_rows(values_only=True))
    book.close()
    if not grid:
        return [], []
    headers = [str(cell).strip() for cell in grid[0] if cell not in (None, "")]
    rows = []
    for line in grid[1:]:
        if line is None or all(cell in (None, "") for cell in line):
            continue
        row = {}
        for index, header in enumerate(headers):
            value = line[index] if index < len(line) else ""
            row[header] = "" if value is None else str(value).strip()
        rows.append(row)
    _cap(rows)
    return headers, rows


def _cells(row: dict) -> dict[str, str]:
    return {str(key): ("" if value is None else str(value).strip()) for key, value in row.items() if key}


def _cap(rows: list) -> None:
    if len(rows) > ROW_CAP:
        raise ImportRejected("That file has more than 1,000 rows. Split it and try again.")
