"""Text a mentioned teammate. No model call. Quiet hours and the monthly cap decide first."""

import logging
from datetime import datetime, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from northcrest_core.consent import QuietHours
from northcrest_core.pilot import PilotCapExceeded
from northcrest_core.sms import SmsSendError

from northcrest_team.mentions import TeammateRef

logger = logging.getLogger(__name__)
_LIMIT = 320


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class SmsNotice:
    """One short text. The desk message is quoted, then cut to the carrier limit."""

    def render(self, company: str, author: str, place: str, body: str) -> str:
        snippet = " ".join(body.split())
        if len(snippet) > 140:
            snippet = snippet[:139].rstrip() + "…"
        text = f"{company}: {author} mentioned you on {place}. {snippet}"
        if len(text) <= _LIMIT:
            return text
        return text[: _LIMIT - 1].rstrip() + "…"


class TeamSmsFallback:
    """Send only when fallback is already decided, a from-number exists, and the cap allows it."""

    def __init__(self, provider, pilot, clock=utc_now) -> None:
        self._provider = provider
        self._pilot = pilot
        self._clock = clock
        self._notice = SmsNotice()

    def notify(self, targets: list[TeammateRef], author_name: str, place: str, body: str, texting: dict) -> list[dict]:
        company = texting.get("company") or "Your team"
        return [self._one(person, author_name, place, body, company, texting) for person in targets]

    def _one(self, person: TeammateRef, author_name: str, place: str, body: str, company: str, texting: dict) -> dict:
        if not str(texting.get("from_number") or "").strip():
            return _skipped(person, "no_sending_number")
        if _quiet(texting, self._clock()):
            return _skipped(person, "quiet_hours")
        if not self._claim():
            return _skipped(person, "cap_exceeded")
        return self._send(person, author_name, place, body, company, str(texting["from_number"]))

    def _claim(self) -> bool:
        try:
            self._pilot.claim_sms()
        except PilotCapExceeded:
            return False
        return True

    def _send(self, person: TeammateRef, author_name: str, place: str, body: str, company: str, from_number: str) -> dict:
        text = self._notice.render(company, author_name, place, body)
        try:
            sent = self._provider.send(person.phone, text, from_number)
        except SmsSendError as exc:
            logger.info("team sms fallback skipped user=%s reason=send_failed detail=%s", person.user_id, str(exc)[:160])
            return _skipped(person, "send_failed")
        logger.info("team sms fallback sent user=%s", person.user_id)
        return {"user_id": person.user_id, "phone": person.phone, "status": "sent", "reason": "", "provider_id": str(sent.get("provider_id") or "")}


def _skipped(person: TeammateRef, reason: str) -> dict:
    logger.info("team sms fallback skipped user=%s reason=%s", person.user_id, reason)
    return {"user_id": person.user_id, "phone": person.phone, "status": "skipped", "reason": reason, "provider_id": ""}


def _quiet(texting: dict, now: datetime) -> bool:
    quiet = QuietHours(texting["quiet_start"], texting["quiet_end"])
    return quiet.contains(now.astimezone(_zone(str(texting.get("timezone") or ""))))


def _zone(name: str) -> ZoneInfo:
    try:
        return ZoneInfo(name or "America/Los_Angeles")
    except ZoneInfoNotFoundError:
        return ZoneInfo("America/Los_Angeles")
