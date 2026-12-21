"""Chat writer for the company's automation schedule."""

from northcrest_core.automation import AutomationSettings
from psycopg import Connection

from northcrest_db.automation_store import AutomationStore


class PostgresAutomationWriter:
    def __init__(self, conn: Connection) -> None:
        self._store = AutomationStore(conn)

    def load(self) -> AutomationSettings:
        return self._store.load()

    def save(self, settings: AutomationSettings) -> AutomationSettings:
        return self._store.save(settings)
