"""Turn database values into plain JSON-safe values. Adapters do not import the API."""

from datetime import date, datetime
from decimal import Decimal
from uuid import UUID


def plain_row(row) -> dict:
    return {key: plain_value(value) for key, value in dict(row).items()}


def plain_value(value):
    if isinstance(value, UUID):
        return str(value)
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, datetime | date):
        return value.isoformat()
    return value
