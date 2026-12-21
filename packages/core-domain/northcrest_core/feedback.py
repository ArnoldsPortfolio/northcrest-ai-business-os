"""Product feedback a signed-in person sends from the desk. Checking only; saving lives in the database layer."""

from dataclasses import dataclass

CATEGORIES = ("general", "feature_idea", "bug_report", "experience")
MIN_MESSAGE = 5
MAX_MESSAGE = 2000
MIN_RATING = 1
MAX_RATING = 5


class FeedbackRejected(ValueError):
    """The form is not complete or not valid. The message is plain enough to show the person."""


@dataclass(frozen=True)
class FeedbackDraft:
    rating: int | None
    category: str
    message: str

    @classmethod
    def from_raw(cls, raw: dict) -> "FeedbackDraft":
        return cls(rating=_rating(raw.get("rating")), category=_category(raw.get("category")), message=_message(raw.get("message")))


def _rating(value: object) -> int | None:
    if value is None or value == "":
        return None
    try:
        rating = int(value)
    except (TypeError, ValueError):
        raise FeedbackRejected("Pick a score from 1 to 5, or leave it blank.") from None
    if rating < MIN_RATING or rating > MAX_RATING:
        raise FeedbackRejected("Pick a score from 1 to 5, or leave it blank.")
    return rating


def _category(value: object) -> str:
    category = str(value or "general").strip().lower() or "general"
    if category not in CATEGORIES:
        raise FeedbackRejected("Pick a category from the list.")
    return category


def _message(value: object) -> str:
    message = str(value or "").strip()
    if len(message) < MIN_MESSAGE:
        raise FeedbackRejected("Write a little more so we know what you mean.")
    if len(message) > MAX_MESSAGE:
        raise FeedbackRejected("That note is too long. Keep it under 2,000 characters.")
    return message
