"""Public pay-page HTML. No Stripe call lives here."""

import html

from northcrest_invoicing.rules import money


def invoice_pay_html(company: str, invoice: dict, note: str, status: int = 200) -> tuple[str, int]:
    """Company, invoice title, and amount owed, plus a short note about paying."""
    name = html.escape(company or "Invoice")
    title = html.escape(str(invoice.get("title") or invoice.get("number") or "Invoice"))
    number = html.escape(str(invoice.get("number") or ""))
    amount = money(invoice.get("balance_amount") if invoice.get("balance_amount") is not None else invoice.get("total_amount"))
    heading = f"{name}: {title}" if not number else f"{name}: invoice {number}"
    body = (
        "<!doctype html><meta name=viewport content='width=device-width,initial-scale=1'><title>Pay invoice</title>"
        "<body style='font-family:system-ui;max-width:28rem;margin:4rem auto;padding:0 1rem;color:#0f172a'>"
        f"<h1 style='font-size:1.25rem'>{heading}</h1>"
        f"<p style='color:#475569'>{html.escape(title)}</p>"
        f"<p style='font-size:1.5rem;margin:1rem 0'>${amount:,.2f}</p>"
        f"<p style='color:#475569'>{html.escape(note)}</p>"
    )
    return body, status
