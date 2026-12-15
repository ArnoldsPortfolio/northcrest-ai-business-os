"""In-memory ports for tests and the local journey when a transaction is not open."""

from dataclasses import dataclass, field
from datetime import datetime, time, timezone
from threading import Lock

from northcrest_contracts.commands import CreateLead, HoldSlot, SendMessage
from northcrest_core.consent import ConsentGate, QuietHours


@dataclass
class MemoryWorld:
    tenant_id: str
    zips: set[str]
    keywords: tuple[str, ...] = ("gas leak", "sparking", "fire", "sewage", "flooding")
    tier_a: int = 70
    tier_b: int = 40
    sms_consent: dict[str, bool] = field(default_factory=dict)
    email_consent: dict[str, bool] = field(default_factory=dict)
    voice_consent: dict[str, bool] = field(default_factory=dict)
    stopped: set[str] = field(default_factory=set)
    leads: list[dict] = field(default_factory=list)
    messages: list[dict] = field(default_factory=list)
    holds: list[dict] = field(default_factory=list)
    tasks: list[dict] = field(default_factory=list)
    known_keys: set[str] = field(default_factory=set)
    known_numbers: set[str] = field(default_factory=set)
    technicians: tuple[str, ...] = ("tech-riley",)
    quiet_start: time = time(21, 0)
    quiet_end: time = time(8, 0)
    now: datetime = field(default_factory=lambda: datetime(2026, 12, 12, 15, 0, tzinfo=timezone.utc))
    lock: Lock = field(default_factory=Lock)


class MemoryTenancy:
    def __init__(self, world: MemoryWorld) -> None:
        self._world = world

    def resolve(self, form_key: str, dialed_number: str) -> str | None:
        if form_key and form_key in self._world.known_keys:
            return self._world.tenant_id
        if dialed_number and dialed_number in self._world.known_numbers:
            return self._world.tenant_id
        if not form_key and not dialed_number:
            return self._world.tenant_id
        return None

    def service_zips(self) -> set[str]:
        return set(self._world.zips)

    def emergency_keywords(self) -> tuple[str, ...]:
        return self._world.keywords

    def tier_lines(self) -> tuple[int, int]:
        return self._world.tier_a, self._world.tier_b


class MemoryCrm:
    def __init__(self, world: MemoryWorld) -> None:
        self._world = world

    def find_open_lead(self, phone: str, external_id: str) -> dict | None:
        for lead in self._world.leads:
            if lead["tenant_id"] != self._world.tenant_id:
                continue
            if external_id and lead["external_id"] == external_id and lead["status"] == "open":
                return lead
            if phone and lead["phone"] == phone and lead["status"] == "open":
                return lead
        return None

    def create_lead(self, command: CreateLead) -> dict:
        existing = self.find_open_lead(command.phone, command.external_id)
        if existing is not None:
            return existing
        row = {
            "id": f"lead-{len(self._world.leads) + 1}",
            "tenant_id": self._world.tenant_id,
            "name": command.name,
            "phone": command.phone,
            "email": command.email,
            "external_id": command.external_id,
            "source": command.source,
            "campaign": command.campaign,
            "problem": command.problem,
            "postal_code": command.postal_code,
            "status": "open",
            "score": None,
            "tier": None,
        }
        self._world.leads.append(row)
        return row

    def save_score(self, lead_id: str, score: int, tier: str, reasons: list[str]) -> None:
        for lead in self._world.leads:
            if lead["id"] == lead_id and lead["tenant_id"] == self._world.tenant_id:
                lead["score"] = score
                lead["tier"] = tier
                lead["reasons"] = reasons


class MemoryConsent:
    def __init__(self, world: MemoryWorld) -> None:
        self._world = world
        self._gate = ConsentGate(QuietHours(world.quiet_start, world.quiet_end))

    def allows(self, channel: str, address: str) -> dict:
        suppressed = address in self._world.stopped
        decision = self._gate.evaluate(
            consented=self._consented(channel, address),
            suppressed=suppressed,
            local_now=self._world.now,
        )
        return {
            "allowed": decision.allowed,
            "deferred": decision.deferred,
            "reason": decision.reason,
        }

    def stop(self, address: str) -> None:
        self._world.stopped.add(address)
        self._world.sms_consent[address] = False
        self._world.email_consent[address] = False
        self._world.voice_consent[address] = False

    def _consented(self, channel: str, address: str) -> bool:
        book = _channel_books(self._world).get(channel)
        if book is None:
            return False
        return book.get(address) is True


def _channel_books(world: MemoryWorld) -> dict[str, dict[str, bool]]:
    return {"sms": world.sms_consent, "email": world.email_consent, "voice": world.voice_consent}


class MemorySms:
    def __init__(self, world: MemoryWorld, consent: MemoryConsent) -> None:
        self._world = world
        self._consent = consent

    def send(self, command: SendMessage) -> dict:
        gate = self._consent.allows(command.channel, command.to)
        if not gate["allowed"]:
            self._world.messages.append({**gate, "body": command.body, "to": command.to, "sent": False})
            return {"sent": False, **gate}
        self._world.messages.append({"sent": True, "to": command.to, "body": command.body, "reason": "allowed"})
        return {"sent": True, "reason": "allowed", "deferred": False, "blocked": False}


class MemoryCalendar:
    def __init__(self, world: MemoryWorld) -> None:
        self._world = world

    def offer(self, limit: int) -> list[dict]:
        slots = []
        for index, tech in enumerate(self._world.technicians[:limit]):
            slots.append(
                {
                    "technician_id": tech,
                    "starts_at": f"2026-12-13T{15 + index}:00:00+00:00",
                    "ends_at": f"2026-12-13T{16 + index}:00:00+00:00",
                    "label": f"Slot {index + 1}",
                }
            )
        return slots

    def hold(self, command: HoldSlot) -> dict:
        with self._world.lock:
            for held in self._world.holds:
                same_tech = held["technician_id"] == command.technician_id
                overlaps = held["starts_at"] < command.ends_at and command.starts_at < held["ends_at"]
                if same_tech and overlaps and held["status"] in {"held", "booked"}:
                    return {"ok": False, "conflict": True, "id": ""}
            row = {
                "id": f"appt-{len(self._world.holds) + 1}",
                "technician_id": command.technician_id,
                "starts_at": command.starts_at,
                "ends_at": command.ends_at,
                "status": "held",
                "tenant_id": self._world.tenant_id,
            }
            self._world.holds.append(row)
            return {"ok": True, "conflict": False, "id": row["id"]}


class MemoryNotify:
    def __init__(self, world: MemoryWorld) -> None:
        self._world = world

    def task(self, reason: str, priority: int, summary: str) -> str:
        task_id = f"task-{len(self._world.tasks) + 1}"
        self._world.tasks.append(
            {"id": task_id, "reason": reason, "priority": priority, "summary": summary, "tenant_id": self._world.tenant_id}
        )
        return task_id


class MemoryCatalog:
    def __init__(self) -> None:
        self._items = {
            "AC-DIAG": {"sku": "AC-DIAG", "unit_price_cents": 8900, "unit_cost_cents": 2000, "qty_min": 1, "qty_max": 3},
            "AC-REPL": {"sku": "AC-REPL", "unit_price_cents": 680000, "unit_cost_cents": 400000, "qty_min": 1, "qty_max": 2},
        }

    def get(self, sku: str) -> dict | None:
        return self._items.get(sku)


@dataclass
class MemoryBundle:
    world: MemoryWorld
    tenancy: MemoryTenancy
    crm: MemoryCrm
    consent: MemoryConsent
    sms: MemorySms
    calendar: MemoryCalendar
    notify: MemoryNotify
    catalog: MemoryCatalog


def memory_bundle(world: MemoryWorld) -> MemoryBundle:
    consent = MemoryConsent(world)
    return MemoryBundle(
        world=world,
        tenancy=MemoryTenancy(world),
        crm=MemoryCrm(world),
        consent=consent,
        sms=MemorySms(world, consent),
        calendar=MemoryCalendar(world),
        notify=MemoryNotify(world),
        catalog=MemoryCatalog(),
    )
