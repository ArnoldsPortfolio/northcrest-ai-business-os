"""The request shape and entry point the API layer will call. The route is not mounted yet because the Postgres calendar, technician and price-book adapters
are not wired; the engine, handlers and these shapes are ready for it."""

from pydantic import BaseModel, Field

from northcrest_workflows.book_and_triage.workflow import KEY


class IntakeBody(BaseModel):
    """Structured intake. Everything a dispatcher would ask on the phone, in fixed fields."""

    idempotency_key: str = Field(min_length=1, max_length=120)
    name: str = ""
    phone: str = ""
    address: str = ""
    postal_code: str = ""
    service: str = ""
    equipment: str = ""
    message: str = Field(default="", max_length=2000)
    requester_role: str = "owner"
    payer: dict | None = None
    preferred_tech: str = ""
    gated_community: bool = False
    access_notes: str = ""
    minor_only_on_site: bool = False
    commercial: bool = False
    units: int = 1
    permit_required: bool = False
    fees: dict | None = None
    lead_id: str = ""
    confirmed: bool = False


def start_booking(engine, body: IntakeBody, dry_run: bool = False) -> dict:
    """Starts one booking run. The same idempotency key returns the same run."""
    payload = body.model_dump(exclude={"idempotency_key"}, exclude_none=True)
    return engine.start(KEY, body.idempotency_key, payload, dry_run)
