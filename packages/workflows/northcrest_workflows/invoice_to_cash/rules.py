"""Invoice math, payment matching and the flags that keep a human in the loop. Pure functions, no I/O."""

from datetime import date, datetime

CHANGE_ORDER_TOLERANCE = 0.005
MATCH_AUTO = 0.9
LATE_FEE_RATE = 0.015
PLAN_RETRY_DAYS = (1, 3, 5)
KNOWN_JURISDICTIONS = ("home",)
OPEN = ("sent", "partial")


def money(value: float) -> float:
    return round(float(value) + 1e-9, 2)


def money_text(value: float) -> str:
    return f"${value:,.2f}"


def build_invoice(job: dict, tax_rate: float, taxable: bool) -> dict:
    """Labor, parts and fees from what was actually done. Tax is on parts only, like the estimate."""
    labor, parts, fees = money(job.get("labor", 0)), money(job.get("parts", 0)), money(job.get("fees", 0))
    tax = money(parts * tax_rate) if taxable else 0.0
    lines = [{"kind": "labor", "amount": labor}, {"kind": "parts", "amount": parts}, {"kind": "fees", "amount": fees}]
    return {"lines": lines, "subtotal": money(labor + parts + fees), "tax": tax, "total": money(labor + parts + fees + tax)}


def expected_total(estimate: dict | None) -> float | None:
    """What the customer signed: the approved estimate plus every approved change order. None when there is no signed estimate."""
    if not estimate:
        return None
    return money(estimate["total"] + sum(c["total"] for c in estimate.get("change_orders", [])))


def differs(total: float, expected: float | None) -> bool:
    return expected is None or abs(total - expected) > CHANGE_ORDER_TOLERANCE


def tax_flags(customer: dict) -> list[str]:
    """Sales-tax cases a bookkeeper must look at before the invoice goes out."""
    flags = []
    if customer.get("jurisdiction", "home") not in KNOWN_JURISDICTIONS:
        flags.append("jurisdiction")
    if customer.get("tax_exempt_claimed") and not customer.get("tax_cert"):
        flags.append("exempt_no_certificate")
    return flags


def apply_payment(invoice: dict, amount: float) -> dict:
    balance = money(invoice["balance"] - amount)
    return {"balance": balance, "paid": money(invoice["paid"] + amount), "status": "paid" if balance <= 0 else "partial"}


def payment_problem(invoice: dict, payment: dict) -> str:
    """Why a payment cannot be posted as is, or an empty string. Checks must match the balance and the payer."""
    amount = payment["amount"]
    if amount > invoice["balance"] + CHANGE_ORDER_TOLERANCE:
        return "more_than_balance"
    if payment.get("method") == "check":
        names = {n.lower() for n in (invoice["customer"]["name"], invoice["bill_to"]["name"])}
        if payment.get("payer_name", "").lower() not in names:
            return "payer_mismatch"
        if abs(amount - invoice["balance"]) > CHANGE_ORDER_TOLERANCE:
            return "check_amount_mismatch"
    return ""


def match_deposit(deposit: dict, invoices: list[dict]) -> list[dict]:
    """Suggestions for an unknown bank deposit, best first. Exact amount plus a name or reference hit is high confidence; amount alone is not."""
    out = []
    memo = (deposit.get("memo", "") + " " + deposit.get("payer", "")).lower()
    for inv in invoices:
        if inv["status"] not in OPEN:
            continue
        amount_hit = abs(inv["balance"] - deposit["amount"]) <= CHANGE_ORDER_TOLERANCE
        name_hit = inv["customer"]["name"].split()[-1].lower() in memo
        ref_hit = inv["id"].lower() in memo or (inv.get("po") and inv["po"].lower() in memo)
        score = 0.5 * amount_hit + 0.4 * name_hit + 0.1 * bool(ref_hit) + (0.4 if ref_hit and amount_hit else 0)
        if score >= 0.4:
            out.append({"invoice_id": inv["id"], "confidence": round(min(score, 0.99), 2)})
    return sorted(out, key=lambda s: (-s["confidence"], s["invoice_id"]))


def auto_match(suggestions: list[dict]) -> dict | None:
    """A suggestion is posted without a human only when it is at or above the threshold and the only one that high."""
    high = [s for s in suggestions if s["confidence"] >= MATCH_AUTO]
    return high[0] if len(high) == 1 else None


def late_fee(balance: float) -> float:
    return money(balance * LATE_FEE_RATE)


def is_holiday(now: datetime, holidays: list[str]) -> bool:
    return now.date().isoformat() in holidays


def parse_date(text: str) -> date:
    return datetime.fromisoformat(text.replace("Z", "+00:00")).date()


def vendor_bank_changed(vendor: dict, payload: dict) -> bool:
    given = payload.get("bank_account")
    return bool(given) and given != vendor["bank_account"]
