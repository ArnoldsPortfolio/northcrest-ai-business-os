"""Phone receptionist immediate-danger handling, with a fake store. No database."""

from datetime import datetime, time, timezone

from northcrest_sales.immediate_danger import GAS_SAFETY_LINE, GENERAL_SAFETY_LINE
from northcrest_sales.receptionist_speech import say_markup
from northcrest_sales.voice import VoiceService

CALLER = "+13035550123"
TRANSFER = "+13035550199"
NOON = datetime(2026, 12, 14, 20, 0, tzinfo=timezone.utc)
NIGHT = datetime(2026, 12, 15, 8, 0, tzinfo=timezone.utc)


class _Store:
    def __init__(self, *, transfer: str = "", after_hours: bool = False, emergency_words: str = "no heat, flood") -> None:
        self._transfer = transfer
        self._after_hours = after_hours
        self._words = emergency_words
        self.calls: dict[str, dict] = {}
        self.fail_update = False

    def settings(self) -> dict:
        return {
            "enabled": True,
            "greeting": "",
            "after_hours_message": "",
            "open_days": "1,2,3,4,5,6,7",
            "open_start": time(0, 0) if not self._after_hours else time(0, 0),
            "open_end": time(23, 59) if not self._after_hours else time(0, 1),
            "transfer_number": self._transfer,
            "emergency_words": self._words,
        }

    def tenant(self) -> dict:
        return {"name": "Oak Street Heating", "timezone": "America/Denver"}

    def texting_number(self) -> str:
        return "3035550177"

    def open_call(self, sid: str, caller: str, to: str, after_hours: bool) -> dict:
        self.calls[sid] = {
            "from_number": caller,
            "to_number": to,
            "after_hours": after_hours or self._after_hours,
            "step": 0,
            "misses": 0,
            "answers": [],
            "outcome": "started",
            "urgent": False,
            "lead_id": None,
        }
        return self.calls[sid]

    def call(self, sid: str) -> dict | None:
        found = self.calls.get(sid)
        return dict(found) if found else None

    def update_call(self, sid: str, **fields) -> None:
        if self.fail_update:
            raise RuntimeError("database unavailable")
        self.calls[sid].update(fields)

    def advance_duration(self, sid: str, seconds: int, *, abandon_if_started: bool) -> tuple[int, int]:
        row = self.calls[sid]
        previous = int(row.get("duration_seconds") or 0)
        current = max(previous, max(0, int(seconds or 0)))
        row["duration_seconds"] = current
        if abandon_if_started and row.get("outcome") == "started":
            row["outcome"] = "abandoned"
        return previous, current


class _Intake:
    def __init__(self) -> None:
        self.leads: dict[str, dict] = {}
        self.fail = False

    def ingest(self, source_id, kind, raw, source_name, campaign="", external_id="") -> dict:
        if self.fail:
            raise RuntimeError("database unavailable")
        if external_id in self.leads:
            return {"outcome": "duplicate", "lead_id": self.leads[external_id]["id"], "reason": "Already received"}
        lead_id = f"lead-{len(self.leads) + 1}"
        self.leads[external_id] = {"id": lead_id, "name": raw.get("name") or "", "phone": raw.get("phone"), "problem": raw.get("problem")}
        return {"outcome": "created", "lead_id": lead_id, "reason": "", "phone": raw.get("phone")}

    def remember_caller_name(self, external_id: str, name: str) -> None:
        if external_id in self.leads and name:
            self.leads[external_id]["name"] = name


class _Notify:
    def __init__(self) -> None:
        self.events: list[tuple[str, str, str]] = []
        self.fail = False

    def __call__(self, title: str, body: str, href: str) -> None:
        if self.fail:
            raise RuntimeError("notify unavailable")
        self.events.append((title, body, href))


def _service(store: _Store, intake: _Intake | None = None, notify: _Notify | None = None, speak=None, now=None) -> VoiceService:
    return VoiceService(store, intake or _Intake(), notify or _Notify(), now=now or (lambda: NOON), speak=speak)


def _open(store: _Store, sid: str = "CAdanger1") -> None:
    store.open_call(sid, CALLER, "+13035550177", store._after_hours)


def _first_spoken(xml: str) -> str:
    say = xml[xml.index("<Say") :]
    return say[say.index(">") + 1 : say.index("</Say>")]


def test_gas_without_a_transfer_number_hears_the_safety_line_first() -> None:
    store, intake, notify = _Store(), _Intake(), _Notify()
    _open(store)
    reply = _service(store, intake, notify).turn("CAdanger1", "I smell gas in my kitchen")
    assert _first_spoken(reply) == GAS_SAFETY_LINE
    assert "911" in reply and "your name" in reply and "<Dial" not in reply
    assert store.calls["CAdanger1"]["urgent"] is True
    lead = next(iter(intake.leads.values()))
    assert lead["problem"].startswith("URGENT:") and "smell gas" in lead["problem"]
    assert notify.events and notify.events[0][0] == "Urgent call"


def test_each_danger_type_plays_a_safety_line_before_anything_else() -> None:
    phrases = {
        "it smells like gas": GAS_SAFETY_LINE,
        "my carbon monoxide detector is going off": GENERAL_SAFETY_LINE,
        "the kitchen is on fire": GENERAL_SAFETY_LINE,
        "I see smoke in the hallway": GENERAL_SAFETY_LINE,
        "sparks coming from the outlet": None,
        "water near the outlet": None,
    }
    for index, (phrase, line) in enumerate(phrases.items()):
        store = _Store()
        sid = f"CAdanger{index}"
        _open(store, sid)
        reply = _service(store).turn(sid, phrase)
        spoken = _first_spoken(reply)
        assert "911" in spoken
        if line:
            assert spoken == line
        assert "your name" in reply


def test_danger_at_the_name_step_is_not_missed() -> None:
    store, intake = _Store(), _Intake()
    _open(store)
    service = _service(store, intake)
    service.turn("CAdanger1", "the furnace is making a noise")
    reply = service.turn("CAdanger1", "I smell gas")
    assert _first_spoken(reply) == GAS_SAFETY_LINE
    assert "call you back" in reply and "<Hangup/>" in reply
    lead = next(iter(intake.leads.values()))
    assert lead["problem"].startswith("URGENT:") and "smell gas" in lead["problem"]
    assert lead["name"] != "I smell gas"


def test_transfer_still_happens_after_the_safety_line() -> None:
    store = _Store(transfer=TRANSFER)
    _open(store)
    reply = _service(store).turn("CAdanger1", "I smell gas")
    assert reply.index("911") < reply.index("<Dial")
    assert TRANSFER in reply and "Connecting you now" in reply
    assert store.calls["CAdanger1"]["outcome"] == "transferred"


def test_after_hours_danger_still_transfers_when_a_number_is_set() -> None:
    store = _Store(transfer=TRANSFER, after_hours=True)
    service = _service(store, now=lambda: NIGHT)
    service.answer("CAdanger1", CALLER, "+13035550177")
    reply = service.turn("CAdanger1", "the CO alarm is going off")
    assert "911" in reply and "<Dial" in reply and TRANSFER in reply


def test_after_hours_without_a_transfer_number_still_gives_the_safety_line() -> None:
    store = _Store(after_hours=True)
    service = _service(store, now=lambda: NIGHT)
    hello = service.answer("CAdanger1", CALLER, "+13035550177")
    assert "closed right now" in hello
    reply = service.turn("CAdanger1", "I see smoke")
    assert _first_spoken(reply) == GENERAL_SAFETY_LINE
    assert "your name" in reply and "<Dial" not in reply


def test_unanswered_transfer_keeps_the_call_urgent() -> None:
    store, intake = _Store(transfer=TRANSFER), _Intake()
    _open(store)
    service = _service(store, intake)
    service.turn("CAdanger1", "I smell gas")
    follow = service.dial_result("CAdanger1", "no-answer")
    assert "nobody could pick up" in follow and store.calls["CAdanger1"]["urgent"] is True
    service.turn("CAdanger1", "please call me back about the furnace")
    done = service.turn("CAdanger1", "Mira Chen")
    assert "call you back" in done
    lead = next(iter(intake.leads.values()))
    assert lead["problem"].startswith("URGENT:")
    assert lead["name"] == "Mira Chen"


def test_hanging_up_after_the_safety_line_still_saves_an_urgent_lead() -> None:
    store, intake, notify = _Store(), _Intake(), _Notify()
    _open(store)
    service = _service(store, intake, notify)
    service.turn("CAdanger1", "I smell gas")
    service.ended("CAdanger1", 12)
    lead = next(iter(intake.leads.values()))
    assert lead["problem"].startswith("URGENT:")
    assert notify.events[0][0] == "Urgent call"
    assert store.calls["CAdanger1"]["lead_id"]


def test_hang_up_rescue_saves_the_lead_when_the_first_save_failed() -> None:
    store, intake, notify = _Store(), _Intake(), _Notify()
    intake.fail = True
    _open(store)
    service = _service(store, intake, notify)
    reply = service.turn("CAdanger1", "I smell gas")
    assert "911" in reply
    intake.fail = False
    store.calls["CAdanger1"]["lead_id"] = None
    store.calls["CAdanger1"]["answers"] = [{"step": 0, "text": "I smell gas"}]
    service.ended("CAdanger1", 8)
    assert intake.leads and next(iter(intake.leads.values()))["problem"].startswith("URGENT:")


def test_speech_failure_still_says_the_safety_line() -> None:
    store = _Store()
    _open(store)

    def boom(text: str) -> str:
        raise RuntimeError(text)

    reply = _service(store, speak=boom).turn("CAdanger1", "I smell gas")
    assert "Polly.Joanna" in reply and GAS_SAFETY_LINE in reply
    assert say_markup(GAS_SAFETY_LINE) in reply


def test_database_or_notify_failure_still_says_the_safety_line() -> None:
    store, intake, notify = _Store(), _Intake(), _Notify()
    store.fail_update = True
    intake.fail = True
    notify.fail = True
    _open(store)
    reply = _service(store, intake, notify).turn("CAdanger1", "I smell gas")
    assert GAS_SAFETY_LINE in reply and "your name" in reply


def test_company_cannot_edit_away_the_built_in_danger_list() -> None:
    store = _Store(emergency_words="flood")
    _open(store)
    reply = _service(store).turn("CAdanger1", "I smell gas")
    assert GAS_SAFETY_LINE in reply


def test_no_heat_stays_urgent_without_a_911_instruction() -> None:
    store = _Store(emergency_words="no heat, flood, burst pipe")
    _open(store)
    reply = _service(store).turn("CAdanger1", "we have no heat")
    assert "911" not in reply and "your name" in reply
    assert store.calls["CAdanger1"]["urgent"] is True


def test_false_alarms_do_not_play_the_safety_line() -> None:
    for phrase in ("the fireplace is not drawing", "I need a smoke detector battery", "gas water heater quote", "can you clean the fire pit"):
        store = _Store(emergency_words="gas leak,smell gas,smoke,fire,flood,sparking")
        _open(store)
        reply = _service(store).turn("CAdanger1", phrase)
        assert "911" not in reply and "your name" in reply
        assert store.calls["CAdanger1"]["urgent"] is False


def test_open_hours_danger_with_transfer_at_the_name_step() -> None:
    store = _Store(transfer=TRANSFER)
    _open(store)
    service = _service(store)
    service.turn("CAdanger1", "the furnace is making a noise")
    reply = service.turn("CAdanger1", "wait, I smell gas")
    assert reply.index("911") < reply.index("<Dial")
