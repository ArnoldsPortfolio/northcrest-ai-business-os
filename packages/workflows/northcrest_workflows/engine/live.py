"""Builds the engine for one signed-in company on Postgres. Each live workflow adds its adapters here as they are written."""

from northcrest_adapters.action_log import PostgresActionLog
from northcrest_db.consent_records import ConsentRepository
from psycopg import Connection

from northcrest_workflows.engine.pg_store import PostgresEngineStore, PostgresEngineTasks
from northcrest_workflows.engine.runner import Engine
from northcrest_workflows.lead_response import pg_adapters as lead_pg
from northcrest_workflows.lead_response.adapters import ProviderTexts, RepoConsent
from northcrest_workflows.lead_response.workflow import WORKFLOW as LEAD_RESPONSE
from northcrest_workflows.lead_response.workflow import LeadResponse

LIVE = (LEAD_RESPONSE.key,)


def build_engine(conn: Connection, provider, notify, from_number: str = "", now=None) -> Engine:
    """`provider` sends SMS (SignalWire, or the mock), and `notify` pushes to office phones."""
    clock = lead_pg.PgClock(conn, now)
    texts = lead_pg.RecordingTexts(ProviderTexts(provider, from_number), conn)
    flow = LeadResponse(
        lead_pg.PgLeads(conn),
        RepoConsent(ConsentRepository(conn)),
        texts,
        lead_pg.PagerNotice(notify),
        lead_pg.PgService(conn),
        clock,
        lead_pg.NoTranscriber(),
        lead_pg.PgEvents(conn),
    )
    engine = Engine(PostgresEngineStore(conn), flow.handlers(), PostgresEngineTasks(conn), PostgresActionLog(conn).record, None, now, flow.context)
    engine.register(LEAD_RESPONSE)
    return engine
