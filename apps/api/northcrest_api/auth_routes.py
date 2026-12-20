"""Forgot-password and reset-password. The reply never says whether the email is on file."""

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel

from northcrest_api.password_reset import finish_reset, request_reset
from northcrest_api.rate_limit import enforce, normalize_email

router = APIRouter(prefix="/v1/auth", tags=["auth"])


class ForgotBody(BaseModel):
    email: str


class ResetBody(BaseModel):
    token: str
    password: str


@router.post("/forgot-password")
def forgot_password(body: ForgotBody, request: Request) -> dict:
    from northcrest_api.main import settings

    email = normalize_email(body.email)
    enforce(request, "forgot", email or "missing")
    return request_reset(body.email, settings().database_url)


@router.post("/reset-password")
def reset_password(body: ResetBody, request: Request) -> dict:
    from northcrest_api.main import settings

    enforce(request, "reset", "token")
    try:
        return finish_reset(body.token, body.password, settings().database_url)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except LookupError as exc:
        raise HTTPException(status_code=400, detail=_reset_detail(str(exc))) from None


def _reset_detail(outcome: str) -> str:
    if outcome == "expired":
        return "This reset link has expired. Ask for a new one."
    if outcome == "used":
        return "This reset link has already been used. Ask for a new one."
    return "This reset link is not valid. Ask for a new one."
