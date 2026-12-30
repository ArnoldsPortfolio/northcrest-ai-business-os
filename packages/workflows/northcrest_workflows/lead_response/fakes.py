"""Fake outside world for lead_response scenarios. Nothing real is called or sent."""

from datetime import datetime, time, timedelta

from northcrest_workflows.lead_response.workflow import WORKFLOW, LeadResponse, address_key


class World:
    """One object plays every port. `config` is the scenario's "ports" block."""

    def __init__(self, config: dict, clock) -> None:
        self.cfg, self.clock = config, clock
        self.texts: list[dict] = []
        self.pages: list[dict] = []
        self.flags: list[str] = []
        self.closed: list[str] = []
        self.blocked: list[str] = []
        self.restored: list[str] = []
        self.kpi: list[dict] = []
        self.leads: dict[str, dict] = {}
        for item in config.get("existing_leads", []):
            self.leads[item["lead_id"]] = {
                **item,
                "at": clock() - timedelta(minutes=item.get("minutes_ago", 0)),
                "address_key": address_key(item.get("address", "")),
            }
        self._n = 0

    # Leads
    def recent_for(self, phone: str, key: str, within: int):
        for lead in self.leads.values():
            same = (phone and lead.get("phone") == phone) or (key and lead.get("address_key") == key)
            if same and self.clock() - lead["at"] <= timedelta(minutes=within):
                return {"lead_id": lead["lead_id"], "responded": lead.get("responded", False)}
        return None

    def upsert(self, contact: dict, source: str) -> dict:
        for lead in self.leads.values():
            if (contact["phone"] and lead.get("phone") == contact["phone"]) or (contact["address_key"] and lead.get("address_key") == contact["address_key"]):
                return {"lead_id": lead["lead_id"], "contact_id": lead.get("contact_id", lead["lead_id"]), "created": False}
        self._n += 1
        lead_id = f"lead{self._n}"
        self.leads[lead_id] = {
            "lead_id": lead_id,
            "contact_id": f"c{self._n}",
            "phone": contact["phone"],
            "address_key": contact["address_key"],
            "at": self.clock(),
            "source": source,
        }
        return {"lead_id": lead_id, "contact_id": f"c{self._n}", "created": True}

    def open_job(self, contact_id: str):
        job = self.cfg.get("open_jobs", {}).get(contact_id)
        return {"job_id": job} if job else None

    def has_unpaid_balance(self, contact_id: str) -> bool:
        return contact_id in self.cfg.get("unpaid", [])

    def flag(self, lead_id: str, flag: str) -> None:
        self.flags.append(flag)

    def close(self, lead_id: str, reason: str) -> None:
        self.closed.append(reason)
        self.leads[lead_id]["closed"] = reason

    def restore(self, lead_id: str) -> None:
        self.restored.append(lead_id)
        self.leads[lead_id].pop("closed", None)

    def block(self, phone: str) -> None:
        self.blocked.append(phone)

    # Consent, texts, pager
    def status(self, phone: str) -> str:
        return self.cfg.get("consent", {}).get(phone, self.cfg.get("default_consent", "ok"))

    def send(self, to: str, body: str, key: str) -> dict:
        self.texts.append({"to": to, "body": body})
        for lead in self.leads.values():
            if lead.get("phone") == to:
                lead["responded"] = True
        return {"id": f"sms{len(self.texts)}"}

    def page(self, summary: dict) -> None:
        self.pages.append(summary)

    # Service area
    def covers(self, address: str, postal_code: str) -> bool:
        zones = self.cfg.get("service_zips")
        return zones is None or postal_code in zones

    def supports(self, service: str) -> bool:
        return service in self.cfg.get("supported", [service])

    def partners(self) -> list[str]:
        return list(self.cfg.get("partners", []))

    # Clock
    def now(self) -> datetime:
        return self.clock()

    def is_open(self, now: datetime) -> bool:
        return time(8) <= now.time().replace(tzinfo=None) < time(18)

    def quiet(self, now: datetime) -> bool:
        return not (time(8) <= now.time().replace(tzinfo=None) < time(21))

    def transcribe(self, recording: str) -> str:
        return self.cfg.get("transcripts", {}).get(recording, "")

    def emit(self, name: str, data: dict) -> None:
        self.kpi.append({"name": name, **data})

    def llm(self, text: str):
        for needle, answer in self.cfg.get("llm", {}).items():
            if needle in text.lower():
                return answer
        return None

    def observe(self) -> dict:
        return {
            "texts": self.texts,
            "pages": self.pages,
            "flags": self.flags,
            "closed": self.closed,
            "blocked": self.blocked,
            "kpi": [event["name"] for event in self.kpi],
            "kpi_events": self.kpi,
        }


def build(config: dict, clock):
    """Returns (workflow, handlers, context function, world) for the scenario harness."""
    world = World(config, clock)
    flow = LeadResponse(world, world, world, world, world, world, world, world, world.llm if config.get("llm") else None)
    return WORKFLOW, flow.handlers(), flow.context, world
