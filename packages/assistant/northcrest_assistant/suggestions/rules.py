"""One rule class per open-work kind the chat turn can see."""

from decimal import Decimal

from northcrest_assistant.schemas import NewSuggestion

_CAP = Decimal("400.000")
_MONEY_BASE = Decimal("500.000")


def money_rank(amount: Decimal) -> Decimal:
    """Fit a dollar amount into numeric(6,3). Any positive amount outranks a non-money step."""
    bonus = amount / Decimal("100")
    if bonus > _CAP:
        bonus = _CAP
    if bonus < 0:
        bonus = Decimal("0")
    return (_MONEY_BASE + bonus).quantize(Decimal("0.001"))


def _decimal(value) -> Decimal:
    if value in (None, ""):
        return Decimal("0")
    return Decimal(str(value))


def _suggestion(**kwargs) -> NewSuggestion:
    return NewSuggestion(trigger_kind="chat.turn", required_role="owner", **kwargs)


class QuotesWaitingRule:
    def candidates(self, fleet: dict, thread_id: str) -> list[NewSuggestion]:
        waiting = [row for row in fleet.get("quotes") or [] if row.get("needs_review") or row.get("status") == "needs_review"]
        if not waiting:
            return []
        quote = max(waiting, key=lambda row: _decimal(row.get("total_amount")))
        amount = _decimal(quote.get("total_amount"))
        title = str(quote.get("title") or "Quote")
        return [
            _suggestion(
                thread_id=thread_id,
                rule_key="quote_needs_review",
                title="Review quote waiting for approval",
                reason=f"{title} is waiting. The total on the quote is {amount.quantize(Decimal('0.01'))}.",
                action_kind="open_quote_review",
                action_ref={"quote_id": str(quote.get("id") or "")},
                gate_kind="human_interrupt",
                priority=1,
                money_impact_amount=amount.quantize(Decimal("0.01")),
                score=money_rank(amount),
                dedupe_key=f"quote_needs_review:{quote.get('id')}",
            )
        ]


class UnpaidInvoiceRule:
    def candidates(self, fleet: dict, thread_id: str) -> list[NewSuggestion]:
        unpaid = [row for row in fleet.get("invoices") or [] if row.get("status") != "paid" and _decimal(row.get("balance_amount")) > 0]
        if not unpaid:
            return []
        invoice = max(unpaid, key=lambda row: _decimal(row.get("balance_amount")))
        amount = _decimal(invoice.get("balance_amount")).quantize(Decimal("0.01"))
        return [
            _suggestion(
                thread_id=thread_id,
                rule_key="invoice_unpaid",
                title="Follow up on an unpaid invoice",
                reason=f"An invoice still has a balance of {amount}.",
                action_kind="follow_up_invoice",
                action_ref={"invoice_id": str(invoice.get("id") or "")},
                gate_kind="human_interrupt",
                priority=2,
                money_impact_amount=amount,
                score=money_rank(amount),
                dedupe_key=f"invoice_unpaid:{invoice.get('id')}",
            )
        ]


class OpenEscalationRule:
    def candidates(self, fleet: dict, thread_id: str) -> list[NewSuggestion]:
        open_rows = [row for row in fleet.get("escalations") or [] if row.get("status") == "open"]
        if not open_rows:
            return []
        task = min(open_rows, key=lambda row: int(row.get("priority") or 9))
        summary = str(task.get("summary") or task.get("reason") or "An escalation is open")
        return [
            _suggestion(
                thread_id=thread_id,
                rule_key="escalation_open",
                title="Handle the open escalation",
                reason=summary,
                action_kind="handle_escalation",
                action_ref={"escalation_id": str(task.get("id") or "")},
                gate_kind="human_interrupt",
                priority=3,
                money_impact_amount=None,
                score=Decimal("200.000"),
                dedupe_key=f"escalation_open:{task.get('id')}",
            )
        ]


class OpenLeadRule:
    def candidates(self, fleet: dict, thread_id: str) -> list[NewSuggestion]:
        leads = [row for row in fleet.get("leads") or [] if row.get("status") == "open"]
        if not leads:
            return []
        lead = leads[0]
        problem = str(lead.get("problem") or "New lead")
        return [
            _suggestion(
                thread_id=thread_id,
                rule_key="lead_open",
                title="Check the newest open lead",
                reason=problem,
                action_kind="call_lead",
                action_ref={"lead_id": str(lead.get("id") or "")},
                gate_kind="human_interrupt",
                priority=4,
                money_impact_amount=None,
                score=Decimal("100.000"),
                dedupe_key=f"lead_open:{lead.get('id')}",
            )
        ]
