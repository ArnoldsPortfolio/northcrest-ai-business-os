"""The request shape and entry point the API layer will call.

The route is not mounted yet because the Postgres cash, stock and credential adapters are not wired.
"""

from pydantic import BaseModel, Field

from northcrest_workflows.cash_inventory_compliance.workflow import KEY


class CashBody(BaseModel):
    idempotency_key: str = Field(min_length=1, max_length=120)
    kind: str
    details: dict = Field(default_factory=dict)  # sku, counts, vendor_id, bill, tech_id, job_type, credential_id, period, and so on


def start_cash_flow(engine, body: CashBody, dry_run: bool = False) -> dict:
    """Starts one run. The same idempotency key returns the same run, so a repeated bill or webhook cannot pay twice."""
    return engine.start(KEY, body.idempotency_key, {"kind": body.kind, **body.details}, dry_run)
