"""The sales board. Access, stage rules, and numbers stay in their own classes."""

from datetime import datetime, timezone

from northcrest_sales.access import SalesAccess
from northcrest_sales.errors import SalesForbidden, SalesNotFound, SalesRejected
from northcrest_sales.kpis import SalesKpis
from northcrest_sales.stage import LeadStage


class SalesDesk:
    """Read the board and record one change. Does not send or price."""

    def __init__(self, store, now=None) -> None:
        self._store = store
        self._access = SalesAccess()
        self._stage = LeadStage()
        self._kpis = SalesKpis()
        self._now = now or (lambda: datetime.now(timezone.utc))

    def board(self, role: str) -> dict:
        self._allow(role)
        leads = self._store.leads()
        return {
            "leads": [_public(row) for row in leads],
            "staff": self._store.staff(),
            "kpis": self._kpis.summarize(leads, self._store.loose_quotes(), self._store.invoices(), self._now()),
        }

    def companies(self, role: str) -> dict:
        self._allow(role)
        return {"companies": self._store.companies()}

    def customers(self, role: str) -> dict:
        self._allow(role)
        rows = self._store.customers()
        return {"customers": rows, "totals": {"count": len(rows), "outstanding": sum(float(r["outstanding"]) for r in rows)}}

    def move(self, role: str, lead_id: str, stage: str, lost_reason: str) -> dict:
        self._allow(role)
        row = self._require_lead(lead_id)
        try:
            fields = self._stage.apply(row, stage, lost_reason, self._now())
        except ValueError as exc:
            raise SalesRejected(_stage_message(str(exc))) from exc
        self._store.save_stage(lead_id, fields)
        return {"id": lead_id, "stage": fields["stage"]}

    def assign(self, role: str, lead_id: str, user_id: str) -> dict:
        self._allow(role)
        self._require_lead(lead_id)
        if self._store.staff_member(user_id) is None:
            raise SalesRejected("Pick an owner or a dispatcher at this company")
        self._store.save_owner(lead_id, user_id)
        return {"id": lead_id, "owner_id": user_id}

    def link_quote(self, role: str, quote_id: str, lead_id: str) -> dict:
        self._allow(role)
        self._require_lead(lead_id)
        if not self._store.link_quote(quote_id, lead_id):
            raise SalesNotFound("That quote is not on this board")
        return {"quote_id": quote_id, "lead_id": lead_id}

    def _allow(self, role: str) -> None:
        refusal = self._access.refusal(role)
        if refusal:
            raise SalesForbidden(refusal)

    def _require_lead(self, lead_id: str) -> dict:
        row = self._store.lead(lead_id)
        if row is None:
            raise SalesNotFound("That lead is not on this board")
        return row


def _public(row: dict) -> dict:
    return {
        "id": str(row["id"]),
        "name": row.get("full_name") or "Unnamed lead",
        "phone": row.get("phone") or "",
        "email": row.get("email") or "",
        "source": row.get("source") or "",
        "campaign": row.get("campaign") or "",
        "stage": row.get("stage") or "new",
        "lost_reason": row.get("lost_reason") or "",
        "owner_id": str(row["assigned_user_id"]) if row.get("assigned_user_id") else "",
        "owner_name": row.get("owner_name") or "",
        "created_at": row.get("created_at"),
        "contacted_at": row.get("contacted_at"),
        "closed_at": row.get("closed_at"),
        "quote_total": row.get("quote_total"),
        "quote_from": row.get("quote_from") or "none",
        "invoice_total": row.get("invoice_total"),
        "balance_amount": row.get("balance_amount"),
    }


def _stage_message(reason: str) -> str:
    if reason == "lost reason required":
        return "Add a short reason this lead was lost"
    return "Pick New, Talked to, Quote sent, Won, or Lost"
