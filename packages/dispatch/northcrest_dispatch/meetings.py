"""A team meeting is a titled block of time on the company calendar."""

from northcrest_dispatch.errors import DispatchRejected
from northcrest_dispatch.fields import clean_instant, clean_text, clean_title


class MeetingDraft:
    def parse(self, raw: dict) -> dict:
        starts = clean_instant(raw.get("starts_at"), "Start")
        ends = clean_instant(raw.get("ends_at"), "End")
        if ends <= starts:
            raise DispatchRejected("The meeting must end after it starts")
        return {
            "title": clean_title(raw.get("title")),
            "notes": clean_text(raw.get("notes"), 4000, "Notes"),
            "location": clean_text(raw.get("location"), 160, "Location"),
            "starts_at": starts,
            "ends_at": ends,
            "category": clean_text(raw.get("category"), 40, "Category") if raw.get("category") is not None else None,
            "calendar": raw.get("calendar") if raw.get("calendar") in ("team", "personal") else None,
        }
