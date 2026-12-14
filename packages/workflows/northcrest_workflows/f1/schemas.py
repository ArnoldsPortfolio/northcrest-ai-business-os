"""F1 payloads. The diagram does not draw field lists; these are the defaults the desk runs."""

from typing import Self

from pydantic import BaseModel, Field, model_validator

# F4 owns qualification. n4 still records a deterministic score so the desk has a number.
SCORE_BASIS = "placeholder: preliminary score until F4 qualification; not a model call"


class ContactIn(BaseModel):
    phone: str = ""
    email: str = ""


class F1Input(BaseModel):
    source: str = Field(min_length=1, max_length=40)
    name: str = Field(min_length=1, max_length=160)
    contact: ContactIn
    message: str = Field(default="", max_length=4000)
    service_requested: str = Field(default="", max_length=160)
    campaign: str = Field(default="", max_length=120)
    referral_code: str = Field(default="", max_length=80)
    external_id: str = Field(default="", max_length=120)
    form_key: str = Field(default="", max_length=120)
    dialed_number: str = Field(default="", max_length=32)
    webhook_secret: str = Field(default="", max_length=200)
    live_call: bool | None = None
    postal_code: str = Field(default="", max_length=16)


class RoutingDecision(BaseModel):
    target: str = ""
    reason: str = ""
    source_node: str = ""
    channel: str = ""


class F1Output(BaseModel):
    lead_id: str | None = None
    contact_id: str | None = None
    routing_decision: RoutingDecision
    score: int | None = None
    tier: str = ""
    pipeline_stage: str = ""
    assigned_owner_id: str | None = None
    terminal_status: str
    score_basis: str = ""
    trace: list[str] = Field(default_factory=list)


class F1Config(BaseModel):
    """Business values a tenant can change. The rest of F1 is the diagram."""

    tier_a_min: int = Field(default=70, ge=0, le=100)
    tier_b_min: int = Field(default=40, ge=0, le=100)
    timeout_seconds: float = Field(default=30, ge=0, le=120)
    max_retries: int = Field(default=3, ge=0, le=5)
    backoff_seconds: float = Field(default=0.2, ge=0, le=8)
    treat_call_source_as_live: bool = True

    @model_validator(mode="after")
    def tiers(self) -> Self:
        if self.tier_a_min < self.tier_b_min:
            raise ValueError("tier A must be at least tier B")
        return self
