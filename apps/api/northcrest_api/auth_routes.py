"""Forgot-password, reset-password, and self-signup. Reset never says whether the email is on file."""

from fastapi import APIRouter, HTTPException, Request, Response
from northcrest_tenancy.binding import bind_staff
from pydantic import BaseModel

from northcrest_api.auth import issue_token, set_session_cookie
from northcrest_api.password_reset import finish_reset, request_reset
from northcrest_api.rate_limit import enforce, normalize_email
from northcrest_api.signup import CompanySignup, EmailTaken, SignupFields, SignupRejected

router = APIRouter(prefix="/v1/auth", tags=["auth"])


class ForgotBody(BaseModel):
    email: str


class ResetBody(BaseModel):
    token: str
    password: str


class SignupBody(BaseModel):
    email: str = ""
    password: str = ""
    full_name: str = ""
    company_name: str = ""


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


@router.post("/signup")
def signup(body: SignupBody, request: Request, response: Response) -> dict:
    from northcrest_api.main import settings

    email = normalize_email(body.email)
    enforce(request, "signup", email or "missing")
    try:
        fields = SignupFields.parse(body.email, body.password, body.full_name, body.company_name)
        made = CompanySignup(settings().database_url).open(fields)
    except SignupRejected as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except EmailTaken:
        raise HTTPException(status_code=409, detail="That email already has an account. Sign in or use another email.") from None
    trusted = bind_staff(
        tenant_id=made["tenant_id"],
        user_id=made["user_id"],
        role=made["role"],
        full_name=made["full_name"],
    )
    token = issue_token(trusted, settings().session_secret, session_version=int(made["session_version"]))
    set_session_cookie(response, request, token)
    return {
        "full_name": trusted.full_name,
        "role": trusted.role,
        "email": fields.email,
        "company_name": fields.company_name,
    }


def _reset_detail(outcome: str) -> str:
    if outcome == "expired":
        return "This reset link has expired. Ask for a new one."
    if outcome == "used":
        return "This reset link has already been used. Ask for a new one."
    return "This reset link is not valid. Ask for a new one."
