"""The request shape and entry point the API layer will call.

The route is not mounted yet because the Postgres estimate desk and price-book adapters are not wired.
"""

from pydantic import BaseModel, Field

from northcrest_workflows.estimate_and_pricing.workflow import KEY


class EstimateBody(BaseModel):
    idempotency_key: str = Field(min_length=1, max_length=120)
    kind: str = "build"
    job_id: str = ""
    customer_id: str = ""
    estimate_id: str = ""
    details: dict = Field(default_factory=dict)  # task, discount_pct, custom_lines, validity_days, financing_offered, coverage, text, changes, and so on


def start_estimate_flow(engine, body: EstimateBody, dry_run: bool = False) -> dict:
    """Starts one estimate run. The same idempotency key returns the same run."""
    payload = {"kind": body.kind, "job_id": body.job_id, "customer_id": body.customer_id, "estimate_id": body.estimate_id, **body.details}
    return engine.start(KEY, body.idempotency_key, payload, dry_run)


def estimate_card(estimate: dict) -> dict:
    """The estimate as the customer page renders it. Cost and margin are never included: they are staff-only and stay out of this shape."""
    from northcrest_workflows.estimate_and_pricing.rules import STATUS_LABEL

    return {
        "id": estimate["id"],
        "version": estimate["version"],
        "status": estimate["status"],
        "status_label": STATUS_LABEL.get(estimate["status"], estimate["status"]),
        "valid_until": estimate.get("valid_until", ""),
        "selected_tier": estimate.get("selected_tier", ""),
        "options": [{"tier": o["tier"], "lines": o["lines"], "tax": o["tax"], "discount": o["discount"], "total": o["total"]} for o in estimate["options"]],
        "deposit": estimate.get("deposit"),
        "link": estimate.get("link", ""),
    }
