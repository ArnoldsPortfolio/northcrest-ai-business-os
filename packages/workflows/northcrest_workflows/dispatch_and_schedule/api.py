"""The request shape and entry point the API layer will call. The route is not mounted yet because the Postgres board and roster adapters are not wired."""

from pydantic import BaseModel, Field

from northcrest_workflows.dispatch_and_schedule.workflow import KEY


class DispatchBody(BaseModel):
    idempotency_key: str = Field(min_length=1, max_length=120)
    kind: str = "dispatch"
    job_id: str = ""
    tech_id: str = ""
    day: str = ""
    minutes_over: int = 0
    customer_reached: bool = False
    fee_requested: bool = False


def start_dispatch(engine, body: DispatchBody, dry_run: bool = False) -> dict:
    """Starts one dispatch run. The same idempotency key returns the same run."""
    payload = body.model_dump(exclude={"idempotency_key"})
    return engine.start(KEY, body.idempotency_key, payload, dry_run)
