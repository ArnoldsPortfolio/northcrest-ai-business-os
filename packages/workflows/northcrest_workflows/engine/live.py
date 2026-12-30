"""Builds the engine for one signed-in company on Postgres. Each live workflow adds its adapters here as they are written."""

from northcrest_adapters.action_log import PostgresActionLog
from northcrest_db.consent_records import ConsentRepository
from psycopg import Connection

from northcrest_workflows.book_and_triage import pg_adapters as booking_pg
from northcrest_workflows.book_and_triage.workflow import WORKFLOW as BOOKING
from northcrest_workflows.book_and_triage.workflow import BookAndTriage
from northcrest_workflows.dispatch_and_schedule import pg_adapters as dispatch_pg
from northcrest_workflows.dispatch_and_schedule.workflow import WORKFLOW as DISPATCH
from northcrest_workflows.dispatch_and_schedule.workflow import DispatchAndSchedule
from northcrest_workflows.engine.pg_store import PostgresEngineStore, PostgresEngineTasks
from northcrest_workflows.engine.runner import Engine
from northcrest_workflows.job_execution import pg_adapters as job_pg
from northcrest_workflows.job_execution.workflow import WORKFLOW as JOBS
from northcrest_workflows.job_execution.workflow import JobExecution
from northcrest_workflows.lead_response import pg_adapters as lead_pg
from northcrest_workflows.lead_response.adapters import ProviderTexts, RepoConsent
from northcrest_workflows.lead_response.workflow import WORKFLOW as LEAD_RESPONSE
from northcrest_workflows.lead_response.workflow import LeadResponse

LIVE = (LEAD_RESPONSE.key, BOOKING.key, DISPATCH.key, JOBS.key)


class Live:
    """The engine plus the workflow objects a route may need (the reminder sweeper lives on booking)."""

    def __init__(self, conn: Connection, provider, notify, from_number: str = "", now=None) -> None:
        clock = lead_pg.PgClock(conn, now)
        consent = RepoConsent(ConsentRepository(conn))
        texts, pager, events = ProviderTexts(provider, from_number), lead_pg.PagerNotice(notify), lead_pg.PgEvents(conn)
        self.lead = LeadResponse(
            lead_pg.PgLeads(conn),
            consent,
            lead_pg.RecordingTexts(texts, conn),
            pager,
            lead_pg.PgService(conn),
            clock,
            lead_pg.NoTranscriber(),
            events,
        )
        self.booking = BookAndTriage(
            booking_pg.PgCalendar(conn, clock),
            booking_pg.PgTechs(conn),
            booking_pg.PgPrices(conn),
            consent,
            texts,
            pager,
            clock,
            events,
            booking_pg.PgPayers(conn),
            booking_pg.PgReminders(conn),
        )
        board = dispatch_pg.PgBoard(conn)
        self.dispatch = DispatchAndSchedule(board, dispatch_pg.PgRoster(conn, board, clock), booking_pg.PgPrices(conn), consent, texts, pager, clock, events)
        self.desk = job_pg.PgDesk(conn, clock)
        self.jobs = JobExecution(self.desk, consent, texts, pager, clock, events)
        flows = {JOBS.key: self.jobs, LEAD_RESPONSE.key: self.lead, BOOKING.key: self.booking, DISPATCH.key: self.dispatch}
        self.engine = Engine(
            PostgresEngineStore(conn),
            {**self.lead.handlers(), **self.booking.handlers(), **self.dispatch.handlers(), **self.jobs.handlers()},
            PostgresEngineTasks(conn),
            PostgresActionLog(conn).record,
            None,
            now,
            lambda run: flows[run["workflow_key"]].context(run),
        )
        self.engine.register(LEAD_RESPONSE)
        self.engine.register(BOOKING)
        self.engine.register(DISPATCH)
        self.engine.register(JOBS)

    def sweep(self) -> dict:
        """What the worker will run on a timer: resume waiting runs, send due reminders, and start a run for each late job with no check-in."""
        return {
            "resumed": self.engine.resume_all(),
            "reminders_sent": self.booking.send_due_reminders(),
            "late_runs_started": self.dispatch.detect_lateness(self.engine),
        }


def build_engine(conn: Connection, provider, notify, from_number: str = "", now=None) -> Engine:
    return Live(conn, provider, notify, from_number, now).engine
