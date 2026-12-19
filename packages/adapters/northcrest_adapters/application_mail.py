"""The emails around sign-up: an alert to the platform admin when someone applies, and the sign-in details for a new company's owner.

Each function only writes the letter. Sending is best effort: a mail problem never stops an application or a company from being saved.
"""

import logging

from northcrest_adapters.email_smtp import SmtpMailer

log = logging.getLogger(__name__)


def application_alert(row: dict, review_url: str) -> tuple[str, str]:
    """Tell the platform admin a new application came in."""
    lines = [
        f"{row['contact_name']} ({row['email']}) applied for {row['company_name']}.",
        "",
        f"Industry: {row.get('industry') or '-'}",
        f"Team size: {row.get('team_size') or '-'}",
        f"Phone: {row.get('phone') or '-'}",
        f"Uses today: {row.get('current_tools') or '-'}",
        "",
        "What they want:",
        row.get("wants") or "-",
    ]
    if review_url:
        lines += ["", f"Review it here: {review_url}"]
    return f"New application: {row['company_name']}", "\n".join(lines)


def owner_login(company_name: str, owner_name: str, email: str, password: str, sign_in_url: str) -> tuple[str, str]:
    """The sign-in details for the first owner of a new company."""
    where = f"Sign in here: {sign_in_url}" if sign_in_url else "Ask us for the sign-in address."
    body = (
        f"Hi {owner_name},\n\n"
        f"Your {company_name} workspace is ready.\n\n"
        f"{where}\n"
        f"Email: {email}\n"
        f"Temporary password: {password}\n\n"
        "The first time you sign in, the assistant walks you through setup."
    )
    return f"Your {company_name} workspace is ready", body


def send_best_effort(mailer: SmtpMailer | None, to: str, subject: str, body: str) -> bool:
    """True only when the message was handed to the mail server."""
    if mailer is None or not to.strip():
        return False
    try:
        mailer.send(to.strip(), subject, body)
    except Exception:
        log.exception("application email failed")
        return False
    return True
