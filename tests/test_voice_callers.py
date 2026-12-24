"""Different kinds of callers go through the live phone script. Each must end with one saved lead and short, plain lines."""

import re

import psycopg
import pytest

from test_voice import MIGRATE, ROOT, _clean, _post, _setup, owner  # noqa: F401 - fixtures are used by name

CALLERS = {
    "calm": ["my air conditioner stopped cooling", "Dana Reyes", "42 Maple Street 80301", "yes that is right"],
    "rambling": [
        "okay so um well it started last week and then yesterday the whole thing just stopped and my kids are home",
        "uh it's Morgan, Morgan Ellis",
        "so that's 1200 Aspen Court, Reno, 89501",
        "yeah yep correct",
    ],
    "short": ["no heat", "Lee Park", "9 Elm 80302", "yes"],
    "digits_spoken": ["water heater is leaking", "Sam Ortiz", "four two Maple Street eight zero three zero one", "yes"],
    "needs_repeat": ["hello", "my sink is clogged", "Pat Lee", "9 Elm Avenue 80302", "correct"],
}


def _lines(response) -> str:
    return re.sub(r"<[^>]+>", " ", response.text)


@pytest.mark.parametrize("caller", sorted(CALLERS))
def test_every_kind_of_caller_ends_with_one_lead_and_plain_short_lines(owner, caller: str) -> None:  # noqa: F811
    _setup(owner)
    heard = [_lines(_post(ROOT, {"CallSid": "CAtest1"}))]
    last = None
    for said in CALLERS[caller]:
        last = _post(ROOT + "/turn", {"CallSid": "CAtest1", "SpeechResult": said})
        heard.append(_lines(last))
    assert last is not None and "<Hangup/>" in last.text, f"{caller}: the call did not finish"
    with psycopg.connect(MIGRATE) as conn:
        rows = conn.execute("SELECT problem FROM leads WHERE external_id = 'call:CAtest1'").fetchall()
    assert len(rows) == 1, f"{caller}: expected one lead, got {len(rows)}"
    assert "did not confirm" not in rows[0][0]
    for line in heard:
        assert "please" not in line.lower()
        assert len(line.split()) <= 60, f"{caller}: line too long for a phone: {line.strip()[:80]}"
