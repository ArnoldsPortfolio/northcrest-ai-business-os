"""Map a pilot cap refusal to HTTP 429."""

from fastapi import HTTPException
from northcrest_core.pilot import PilotCapExceeded


def raise_if_capped(exc: PilotCapExceeded) -> None:
    raise HTTPException(status_code=429, detail=str(exc)) from exc
