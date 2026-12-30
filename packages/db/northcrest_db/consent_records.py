"""Read consent_records for the session tenant. A missing row is not a grant."""

from northcrest_core.consent import CHANNELS, address_key
from psycopg import Connection

_EMAIL = """
SELECT granted FROM consent_records
WHERE deleted_at IS NULL
  AND channel = 'email'
  AND lower(btrim(phone)) = %(key)s
ORDER BY created_at DESC, id
LIMIT 1
"""

_PHONE = """
SELECT granted FROM consent_records
WHERE deleted_at IS NULL
  AND channel = %(channel)s
  AND right(regexp_replace(coalesce(phone, ''), '\\D', '', 'g'), 10) = right(%(key)s, 10)
ORDER BY created_at DESC, id
LIMIT 1
"""


class ConsentRepository:
    """One question: does this channel have a live grant for this address?"""

    def __init__(self, conn: Connection) -> None:
        self._conn = conn

    def latest(self, channel: str, address: str) -> bool | None:
        """The newest decision decides: True is a grant, False is a STOP, None means nobody has ever answered."""
        if channel not in CHANNELS:
            return None
        key = address_key(channel, address)
        if not key:
            return None
        if channel == "email":
            row = self._conn.execute(_EMAIL, {"key": key}).fetchone()
        else:
            row = self._conn.execute(_PHONE, {"key": key, "channel": channel}).fetchone()
        return None if row is None else bool(row["granted"])

    def granted(self, channel: str, address: str) -> bool:
        return self.latest(channel, address) is True
