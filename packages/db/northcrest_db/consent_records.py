"""Read consent_records for the session tenant. A missing row is not a grant."""

from northcrest_core.consent import CHANNELS, address_key
from psycopg import Connection

_EMAIL = """
SELECT id FROM consent_records
WHERE deleted_at IS NULL
  AND granted IS TRUE
  AND channel = 'email'
  AND lower(btrim(phone)) = %(key)s
LIMIT 1
"""

_PHONE = """
SELECT id FROM consent_records
WHERE deleted_at IS NULL
  AND granted IS TRUE
  AND channel = %(channel)s
  AND regexp_replace(coalesce(phone, ''), '\\D', '', 'g') = %(key)s
LIMIT 1
"""


class ConsentRepository:
    """One question: does this channel have a live grant for this address?"""

    def __init__(self, conn: Connection) -> None:
        self._conn = conn

    def granted(self, channel: str, address: str) -> bool:
        if channel not in CHANNELS:
            return False
        key = address_key(channel, address)
        if not key:
            return False
        if channel == "email":
            row = self._conn.execute(_EMAIL, {"key": key}).fetchone()
        else:
            row = self._conn.execute(_PHONE, {"key": key, "channel": channel}).fetchone()
        return row is not None
