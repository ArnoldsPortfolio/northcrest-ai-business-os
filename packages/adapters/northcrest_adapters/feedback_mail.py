"""The alert letter when someone on a company desk sends product feedback.

Sending is best effort: a mail problem never stops the note from being saved.
"""

from northcrest_adapters.application_mail import send_best_effort

_CATEGORY_LABELS = {
    "general": "General",
    "feature_idea": "Feature Idea",
    "bug_report": "Bug Report",
    "experience": "Experience",
}


def feedback_alert(row: dict, author_name: str, company_name: str, review_url: str) -> tuple[str, str]:
    """Tell the platform address that a signed-in person sent a note."""
    rating = row.get("rating")
    score = f"{rating} / 5" if rating is not None else "No score"
    category = _CATEGORY_LABELS.get(str(row.get("category") or ""), "General")
    lines = [
        f"{author_name or 'A teammate'} at {company_name or 'a company'} sent feedback.",
        "",
        f"Score: {score}",
        f"Category: {category}",
        "",
        str(row.get("message") or ""),
    ]
    if review_url:
        lines += ["", f"Open the desk: {review_url}"]
    company = company_name or "a company"
    return f"Feedback from {company}", "\n".join(lines)


__all__ = ["feedback_alert", "send_best_effort"]
