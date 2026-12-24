"""What a new owner has set up so far, as plain yes or no steps. Counts only: no names, numbers or secrets leave this route."""

from fastapi import APIRouter, HTTPException, Request
from northcrest_db.entitlement_store import TenantEntitlementStore
from northcrest_db.session import tenant_connection

router = APIRouter(tags=["setup"])

# Steps that need a plan feature are left out when the company does not have it, so nobody is sent to a locked page.
_NEEDS = {"form": "marketing", "invoice": "finance"}

# id, plain label, what it unlocks, where to go, and the count that says it is done
_STEPS = (
    ("customers", "Add your customers", "Bring in your contact list so the app knows who you work with.", "/import", "contacts WHERE deleted_at IS NULL"),
    ("email", "Connect your email", "See customer emails next to their jobs, and reply from here.", "/mail", "mail_accounts"),
    ("form", "Put a form on your website", "Every answer becomes a lead in Sales.", "/marketing", "lead_forms"),
    ("phone", "Turn on the phone receptionist", "Missed calls are answered and saved as leads.", "/settings", "voice_settings WHERE enabled"),
    ("invoice", "Send your first invoice", "Get paid faster with a pay link.", "/invoices", "invoices WHERE deleted_at IS NULL"),
)


def _dsn() -> str:
    from northcrest_api.main import settings

    return settings().database_url


@router.get("/v1/setup/progress")
def setup_progress(request: Request) -> dict:
    from northcrest_api.main import current_user

    user = current_user(request)
    if user.role != "owner":
        raise HTTPException(status_code=403, detail="Only the owner sees setup progress")
    steps = []
    with tenant_connection(_dsn(), user.tenant_id) as conn:
        allowed = TenantEntitlementStore(conn).current()
        for step_id, label, why, href, source in _STEPS:
            if step_id in _NEEDS and not allowed.allows(_NEEDS[step_id]):
                continue
            done = int(conn.execute(f"SELECT count(*) AS n FROM {source}").fetchone()["n"]) > 0
            steps.append({"id": step_id, "label": label, "why": why, "href": href, "done": done})
    next_step = next((step["id"] for step in steps if not step["done"]), "")
    return {"steps": steps, "done": sum(1 for step in steps if step["done"]), "total": len(steps), "next": next_step}
