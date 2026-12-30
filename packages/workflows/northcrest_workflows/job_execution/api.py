"""The request shape and entry point the API layer will call. The route is not mounted yet because the Postgres job desk adapter is not wired."""

from pydantic import BaseModel, Field

from northcrest_workflows.job_execution.workflow import KEY


class JobBody(BaseModel):
    idempotency_key: str = Field(min_length=1, max_length=120)
    kind: str = "execute"
    job_id: str
    details: dict = Field(default_factory=dict)  # reason, amount, signature refs, events for an offline sync, and so on


def start_job_flow(engine, body: JobBody, dry_run: bool = False) -> dict:
    """Starts one job-execution run. The same idempotency key returns the same run."""
    payload = {"kind": body.kind, "job_id": body.job_id, **body.details}
    return engine.start(KEY, body.idempotency_key, payload, dry_run)
