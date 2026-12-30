"""The request shape and entry point the API layer will call.

The route is not mounted yet because the Postgres invoice desk and payment adapters are not wired.
"""

from pydantic import BaseModel, Field

from northcrest_workflows.invoice_to_cash.workflow import KEY


class InvoiceBody(BaseModel):
    idempotency_key: str = Field(min_length=1, max_length=120)
    kind: str = "draft"
    job_id: str = ""
    customer_id: str = ""
    invoice_id: str = ""
    details: dict = Field(default_factory=dict)  # payment_id, amount, method, percent, changes, installments, charges, vendor_id, deposit, and so on


def start_invoice_flow(engine, body: InvoiceBody, dry_run: bool = False) -> dict:
    """Starts one invoice run. The same idempotency key returns the same run, so a repeated webhook cannot post a payment twice."""
    payload = {"kind": body.kind, "job_id": body.job_id, "customer_id": body.customer_id, "invoice_id": body.invoice_id, **body.details}
    return engine.start(KEY, body.idempotency_key, payload, dry_run)
