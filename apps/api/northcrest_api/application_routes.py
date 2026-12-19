"""Sign-up intake. The form is public and only saves a row. Reviewing applications is for the platform admin."""

from uuid import UUID

from fastapi import APIRouter, HTTPException, Request
from northcrest_db import applications_store
from northcrest_sales.applications import STATUSES, ApplicationRejected, clean_application
from pydantic import BaseModel

from northcrest_api.serialize import jsonable

router = APIRouter(tags=["applications"])
_MAX_BODY = 16 * 1024


class ApplicationBody(BaseModel):
    company_name: str = ""
    contact_name: str = ""
    email: str = ""
    phone: str = ""
    industry: str = ""
    team_size: str = ""
    timezone: str = ""
    current_tools: str = ""
    wants: str = ""
    website: str = ""  # hidden field: people leave it empty, bots fill it in


class ReviewBody(BaseModel):
    status: str
    notes: str = ""


@router.post("/v1/apply")
async def apply(request: Request) -> dict:
    from northcrest_api.main import settings

    raw = await request.body()
    if len(raw) > _MAX_BODY:
        raise HTTPException(status_code=413, detail="That is too much text")
    try:
        body = ApplicationBody.model_validate_json(raw or b"{}")
    except ValueError:
        raise HTTPException(status_code=400, detail="The form could not be read") from None
    if body.website.strip():
        return {"received": True}  # a bot: pretend it worked and save nothing
    try:
        fields = clean_application(body.model_dump(exclude={"website"}))
    except ApplicationRejected as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    try:
        applications_store.submit(settings().database_url, fields)
    except applications_store.TooManyApplications:
        raise HTTPException(status_code=429, detail="Lots of people are applying right now. Please try again later.") from None
    return {"received": True}


def _admin(request: Request):
    from northcrest_api.main import current_user, settings

    user = current_user(request)
    if user.role != "platform_admin":
        raise HTTPException(status_code=403, detail="Only the platform admin can see applications")
    return settings().platform_url


@router.get("/v1/platform/applications")
def list_applications(request: Request, status: str = "") -> dict:
    url = _admin(request)
    if status and status not in STATUSES:
        raise HTTPException(status_code=400, detail="Unknown status")
    return jsonable({"applications": applications_store.listing(url, status or None)})


@router.put("/v1/platform/applications/{application_id}")
def review_application(application_id: str, body: ReviewBody, request: Request) -> dict:
    url = _admin(request)
    if body.status not in STATUSES:
        raise HTTPException(status_code=400, detail="Unknown status")
    try:
        UUID(application_id)
    except ValueError:
        raise HTTPException(status_code=404, detail="Not found") from None
    row = applications_store.review(url, application_id, body.status, body.notes)
    if row is None:
        raise HTTPException(status_code=404, detail="Not found")
    return jsonable(row)


@router.post("/v1/platform/applications/{application_id}/create-company", status_code=201)
def create_company(application_id: str, request: Request) -> dict:
    from northcrest_api.main import settings

    url = _admin(request)
    try:
        UUID(application_id)
    except ValueError:
        raise HTTPException(status_code=404, detail="Not found") from None
    try:
        return applications_store.create_company(url, settings().database_url, application_id)
    except applications_store.CompanyNotCreated as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
