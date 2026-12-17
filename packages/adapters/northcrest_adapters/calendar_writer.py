"""Saves a meeting from chat onto the same table the Calendar page reads."""

from northcrest_db.dispatch_store import DispatchCalendarStore
from psycopg import Connection


class PostgresCalendarWriter:
    def __init__(self, conn: Connection) -> None:
        self._store = DispatchCalendarStore(conn)

    def zone(self) -> str:
        return str(self._store.tenant_view()["timezone"])

    def create(self, fields: dict, user_id: str) -> dict:
        return self._store.insert_meeting(fields, user_id)
