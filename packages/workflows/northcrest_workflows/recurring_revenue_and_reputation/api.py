"""The request shape and entry point the API layer will call.

The route is not mounted yet because the Postgres plan, campaign and review adapters are not wired.
"""

from pydantic import BaseModel, Field

from northcrest_workflows.recurring_revenue_and_reputation.workflow import KEY


class RecurringBody(BaseModel):
    idempotency_key: str = Field(min_length=1, max_length=120)
    kind: str
    customer_id: str = ""
    job_id: str = ""
    plan_id: str = ""
    details: dict = Field(default_factory=dict)  # purpose, season, discount_pct, review_id, stars, text, goodwill, new_price, monthly, and so on


def start_recurring_flow(engine, body: RecurringBody, dry_run: bool = False) -> dict:
    """Starts one run. The same idempotency key returns the same run, so a repeated webhook cannot send a second text."""
    payload = {"kind": body.kind, "customer_id": body.customer_id, "job_id": body.job_id, "plan_id": body.plan_id, **body.details}
    return engine.start(KEY, body.idempotency_key, payload, dry_run)
