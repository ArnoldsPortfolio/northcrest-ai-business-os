"""The contract between the technician app and the server.

Plain request models. Every action carries a client id and time so an offline queue can replay safely.
"""

from pydantic import BaseModel, Field

SIGNATURE_KINDS = ("completion", "change_order", "hazard_ack", "declination")
PHOTO_KINDS = ("before", "after", "data_plate", "hazard", "other")


class AppAction(BaseModel):
    id: str = Field(min_length=1, max_length=80)  # client-generated: replaying the same id never applies twice
    job_id: str
    client_ts: str
    base_version: int = 0  # the version of the field the app last saw; a mismatch is a conflict, never a silent overwrite


class CheckIn(AppAction):
    lat: float | None = None
    lon: float | None = None


class CheckOut(AppAction):
    pass


class PhotoAdd(AppAction):
    kind: str
    ref: str


class ChecklistTick(AppAction):
    item: str
    done: bool = True


class NoteAdd(AppAction):
    text: str = Field(max_length=4000)
    internal: bool = False


class PartUsed(AppAction):
    sku: str
    qty: int = Field(ge=1)
    substitute_for: str = ""  # a substitution needs approval before it is used


class SignatureAdd(AppAction):
    kind: str
    signer: str
    ref: str
    amount: float | None = None  # the exact total a change-order signature authorizes


def validate_action(kind: str, body: dict) -> AppAction:
    """Parses one action. Raises ValueError for an unknown kind or a bad photo or signature kind."""
    models = {
        "check_in": CheckIn,
        "check_out": CheckOut,
        "photo": PhotoAdd,
        "checklist": ChecklistTick,
        "note": NoteAdd,
        "part": PartUsed,
        "signature": SignatureAdd,
    }
    if kind not in models:
        raise ValueError(f"Unknown app action: {kind}")
    action = models[kind](**body)
    if isinstance(action, PhotoAdd) and action.kind not in PHOTO_KINDS:
        raise ValueError(f"Unknown photo kind: {action.kind}")
    if isinstance(action, SignatureAdd) and action.kind not in SIGNATURE_KINDS:
        raise ValueError(f"Unknown signature kind: {action.kind}")
    return action


def closeout_status(job: dict, missing: list[str]) -> dict:
    """What the app shows before the technician taps Complete: can it close, and exactly what is missing."""
    return {
        "job_id": job["id"],
        "can_close": not missing,
        "missing": missing,
        "dispute": bool(job.get("dispute_flag")),
        "hazard_open": bool(job.get("hazard_open")),
    }


def job_packet_view(packet: dict) -> dict:
    """The pre-arrival packet as the app renders it."""
    return {
        "job_id": packet["job_id"],
        "customer": packet["customer"],
        "equipment": packet["equipment"],
        "prior_notes": packet["prior_notes"],
        "likely_parts": packet["likely_parts"],
        "warranty": packet["warranty"],
        "missing_parts": packet["missing_parts"],
        "pickup_suggestion": packet["pickup_suggestion"],
    }
