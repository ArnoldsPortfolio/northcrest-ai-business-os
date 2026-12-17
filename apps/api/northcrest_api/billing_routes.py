"""Invoice dashboard HTTP. The tenant comes from the session cookie."""

from uuid import UUID

from fastapi import APIRouter, Body, HTTPException, Request
from northcrest_db.invoicing_store import InvoicingStore
from northcrest_db.session import tenant_connection
from northcrest_invoicing.errors import InvoicingForbidden, InvoicingNotFound, InvoicingRejected
from northcrest_invoicing.service import InvoiceDesk
from northcrest_tenancy.binding import reject_body_tenant

from northcrest_api.serialize import jsonable

router = APIRouter(prefix="/v1/billing", tags=["billing"])


@router.get("/dashboard")
def dashboard(request: Request) -> dict:
    return _run(request, None, lambda desk, user: desk.board.dashboard(user.role))


@router.get("/receivables")
def receivables(request: Request) -> dict:
    return _run(request, None, lambda desk, user: desk.board.receivables(user.role))


@router.get("/receivables/{invoice_id}")
def receivable(invoice_id: str, request: Request) -> dict:
    checked = _record_id(invoice_id)
    return _run(request, None, lambda desk, user: desk.board.receivable(user.role, checked))


@router.get("/payables")
def payables(request: Request) -> dict:
    return _run(request, None, lambda desk, user: desk.board.payables(user.role))


@router.get("/payables/{payable_id}")
def payable(payable_id: str, request: Request) -> dict:
    checked = _record_id(payable_id)
    return _run(request, None, lambda desk, user: desk.board.payable(user.role, checked))


@router.get("/cash")
def cash(request: Request, days: int = 30) -> dict:
    return _run(request, None, lambda desk, user: desk.board.cash(user.role, days))


@router.get("/review")
def review(request: Request) -> dict:
    return _run(request, None, lambda desk, user: desk.board.review(user.role))


@router.get("/audit")
def audit(request: Request, limit: int = 100) -> dict:
    return _run(request, None, lambda desk, user: desk.board.audit(user.role, limit))


@router.get("/expenses")
def expenses(request: Request) -> dict:
    return _run(request, None, lambda desk, user: desk.finance.expenses(user.role))


@router.get("/expenses/{expense_id}")
def expense(expense_id: str, request: Request) -> dict:
    checked = _record_id(expense_id)
    return _run(request, None, lambda desk, user: desk.finance.expense(user.role, checked))


@router.post("/expenses")
def create_expense(request: Request, body: dict = Body(...)) -> dict:
    return _run(request, body, lambda desk, user: desk.create_expense(user.role, user.user_id, body))


@router.patch("/expenses/{expense_id}")
def update_expense(expense_id: str, request: Request, body: dict = Body(...)) -> dict:
    checked = _record_id(expense_id)
    return _run(request, body, lambda desk, user: desk.update_expense(user.role, user.user_id, checked, body))


@router.post("/expenses/{expense_id}/approve")
def approve_expense(expense_id: str, request: Request) -> dict:
    checked = _record_id(expense_id)
    return _run(request, None, lambda desk, user: desk.decide_expense(user.role, user.user_id, checked, True))


@router.post("/expenses/{expense_id}/reject")
def reject_expense(expense_id: str, request: Request, body: dict = Body(...)) -> dict:
    checked = _record_id(expense_id)
    return _run(request, body, lambda desk, user: desk.decide_expense(user.role, user.user_id, checked, False, body.get("note")))


@router.get("/budgets")
def budgets(request: Request) -> dict:
    return _run(request, None, lambda desk, user: desk.finance.budgets(user.role))


@router.put("/budgets")
def save_budgets(request: Request, body: dict = Body(...)) -> dict:
    return _run(request, body, lambda desk, user: desk.save_budgets(user.role, user.user_id, body.get("items")))


@router.get("/bank")
def bank(request: Request) -> dict:
    return _run(request, None, lambda desk, user: desk.finance.bank(user.role))


@router.post("/bank/import")
def import_bank(request: Request, body: dict = Body(...)) -> dict:
    return _run(request, body, lambda desk, user: desk.import_bank(user.role, user.user_id, body.get("text")))


@router.post("/bank/{line_id}/match")
def match_bank(line_id: str, request: Request, body: dict = Body(...)) -> dict:
    checked = _record_id(line_id)
    return _run(request, body, lambda desk, user: desk.match_bank(user.role, user.user_id, checked, body.get("kind"), body.get("record_id")))


@router.post("/bank/{line_id}/unmatch")
def unmatch_bank(line_id: str, request: Request) -> dict:
    checked = _record_id(line_id)
    return _run(request, None, lambda desk, user: desk.unmatch_bank(user.role, user.user_id, checked))


@router.post("/bank/{line_id}/ignore")
def ignore_bank(line_id: str, request: Request, body: dict = Body(...)) -> dict:
    checked = _record_id(line_id)
    return _run(request, body, lambda desk, user: desk.ignore_bank(user.role, user.user_id, checked, body.get("note")))


@router.get("/compliance")
def compliance(request: Request) -> dict:
    return _run(request, None, lambda desk, user: desk.finance.compliance(user.role))


@router.post("/compliance")
def add_compliance(request: Request, body: dict = Body(...)) -> dict:
    return _run(request, body, lambda desk, user: desk.add_compliance(user.role, user.user_id, body))


@router.post("/compliance/{item_id}/done")
def complete_compliance(item_id: str, request: Request, body: dict = Body(...)) -> dict:
    checked = _record_id(item_id)
    return _run(request, body, lambda desk, user: desk.complete_compliance(user.role, user.user_id, checked, bool(body.get("done", True))))


@router.get("/sources")
def sources(request: Request) -> dict:
    return _run(request, None, lambda desk, user: desk.board.sources(user.role))


@router.post("/receivables")
def create_invoice(request: Request, body: dict = Body(...)) -> dict:
    return _run(request, body, lambda desk, user: desk.create_invoice(user.role, user.user_id, body))


@router.patch("/receivables/{invoice_id}")
def update_invoice(invoice_id: str, request: Request, body: dict = Body(...)) -> dict:
    checked = _record_id(invoice_id)
    return _run(request, body, lambda desk, user: desk.update_invoice(user.role, user.user_id, checked, body))


@router.post("/receivables/{invoice_id}/send")
def send_invoice(invoice_id: str, request: Request, body: dict = Body(default_factory=dict)) -> dict:
    checked = _record_id(invoice_id)
    return _run(request, body, lambda desk, user: desk.send_invoice(user.role, user.user_id, checked, body))


@router.post("/receivables/{invoice_id}/remind")
def remind(invoice_id: str, request: Request) -> dict:
    checked = _record_id(invoice_id)
    return _run(request, None, lambda desk, user: desk.remind(user.role, user.user_id, checked))


@router.post("/receivables/{invoice_id}/payments")
def record_payment(invoice_id: str, request: Request, body: dict = Body(...)) -> dict:
    checked = _record_id(invoice_id)
    return _run(request, body, lambda desk, user: desk.record_payment(user.role, user.user_id, checked, body))


@router.post("/receivables/{invoice_id}/dispute")
def dispute(invoice_id: str, request: Request, body: dict = Body(...)) -> dict:
    checked = _record_id(invoice_id)
    return _run(request, body, lambda desk, user: desk.dispute(user.role, user.user_id, checked, body.get("reason")))


@router.post("/receivables/{invoice_id}/resolve")
def resolve_dispute(invoice_id: str, request: Request, body: dict = Body(...)) -> dict:
    checked = _record_id(invoice_id)
    return _run(request, body, lambda desk, user: desk.resolve_dispute(user.role, user.user_id, checked, body))


@router.post("/receivables/{invoice_id}/reminders")
def set_reminders(invoice_id: str, request: Request, body: dict = Body(...)) -> dict:
    checked = _record_id(invoice_id)
    return _run(request, body, lambda desk, user: desk.set_reminders(user.role, user.user_id, checked, bool(body.get("on"))))


@router.post("/payments/{payment_id}/reconcile")
def reconcile(payment_id: str, request: Request, body: dict = Body(...)) -> dict:
    checked = _record_id(payment_id)
    invoice = _record_id(str(body.get("invoice_id") or ""))
    return _run(request, body, lambda desk, user: desk.reconcile(user.role, user.user_id, checked, invoice))


@router.post("/payables")
def capture(request: Request, body: dict = Body(...)) -> dict:
    return _run(request, body, lambda desk, user: desk.capture(user.role, user.user_id, body))


@router.patch("/payables/{payable_id}")
def update_payable(payable_id: str, request: Request, body: dict = Body(...)) -> dict:
    checked = _record_id(payable_id)
    return _run(request, body, lambda desk, user: desk.update_payable(user.role, user.user_id, checked, body))


@router.post("/payables/{payable_id}/submit")
def submit(payable_id: str, request: Request) -> dict:
    checked = _record_id(payable_id)
    return _run(request, None, lambda desk, user: desk.submit(user.role, user.user_id, checked))


@router.post("/payables/{payable_id}/approve")
def approve(payable_id: str, request: Request) -> dict:
    checked = _record_id(payable_id)
    return _run(request, None, lambda desk, user: desk.approve(user.role, user.user_id, checked))


@router.post("/payables/{payable_id}/schedule")
def schedule(payable_id: str, request: Request, body: dict = Body(...)) -> dict:
    checked = _record_id(payable_id)
    return _run(request, body, lambda desk, user: desk.schedule(user.role, user.user_id, checked, body))


@router.post("/payables/{payable_id}/paid")
def mark_paid(payable_id: str, request: Request, body: dict = Body(default_factory=dict)) -> dict:
    checked = _record_id(payable_id)
    return _run(request, body, lambda desk, user: desk.mark_paid(user.role, user.user_id, checked, body))


@router.post("/payables/{payable_id}/block")
def block(payable_id: str, request: Request, body: dict = Body(...)) -> dict:
    checked = _record_id(payable_id)
    return _run(request, body, lambda desk, user: desk.block(user.role, user.user_id, checked, body.get("reason")))


@router.post("/payables/{payable_id}/unblock")
def unblock(payable_id: str, request: Request, body: dict = Body(...)) -> dict:
    checked = _record_id(payable_id)
    return _run(request, body, lambda desk, user: desk.unblock(user.role, user.user_id, checked, body.get("note")))


@router.post("/payables/{payable_id}/match")
def match(payable_id: str, request: Request, body: dict = Body(...)) -> dict:
    checked = _record_id(payable_id)
    return _run(request, body, lambda desk, user: desk.match(user.role, user.user_id, checked, body.get("spend_record_id")))


@router.post("/payables/{payable_id}/review")
def review_flag(payable_id: str, request: Request, body: dict = Body(...)) -> dict:
    checked = _record_id(payable_id)
    return _run(request, body, lambda desk, user: desk.resolve_flag(user.role, user.user_id, checked, str(body.get("flag") or ""), body.get("note")))


@router.post("/recurring")
def create_recurring(request: Request, body: dict = Body(...)) -> dict:
    return _run(request, body, lambda desk, user: desk.create_recurring(user.role, user.user_id, body))


@router.post("/recurring/{recurring_id}/active")
def set_recurring(recurring_id: str, request: Request, body: dict = Body(...)) -> dict:
    checked = _record_id(recurring_id)
    return _run(request, body, lambda desk, user: desk.set_recurring(user.role, checked, bool(body.get("active"))))


@router.get("/automations")
def automations(request: Request) -> dict:
    return _run(request, None, lambda desk, user: desk.automations(user.role))


@router.put("/automations")
def save_automations(request: Request, body: dict = Body(...)) -> dict:
    return _run(request, body, lambda desk, user: desk.save_automations(user.role, body))


@router.post("/automations/run")
def run_automations(request: Request) -> dict:
    return _run(request, None, lambda desk, user: desk.run_automations(user.role))


def _run(request: Request, body: dict | None, action) -> dict:
    user, database_url = _session(request)
    if body is not None:
        reject_body_tenant(body, user)
    try:
        with tenant_connection(database_url, user.tenant_id) as conn:
            result = action(InvoiceDesk(InvoicingStore(conn)), user)
    except InvoicingNotFound as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except InvoicingForbidden as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except InvoicingRejected as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    payload = jsonable(result)
    if not isinstance(payload, dict):
        raise HTTPException(status_code=500, detail="The invoice desk returned an unexpected response")
    return payload


def _session(request: Request):
    from northcrest_api.main import current_user, settings

    user = current_user(request)
    return user, settings().database_url


def _record_id(value: str) -> str:
    try:
        return str(UUID(value))
    except ValueError:
        raise HTTPException(status_code=404, detail="Not found") from None
