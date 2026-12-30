"""House rule: no automatic phone or agent text says "please". Checks every workflow's template file and every scenario's sent texts."""

import json
from pathlib import Path

from northcrest_workflows.book_and_triage import rules as booking_rules
from northcrest_workflows.book_and_triage import templates as booking
from northcrest_workflows.dispatch_and_schedule import templates as dispatch
from northcrest_workflows.engine.scenario import Scenario
from northcrest_workflows.estimate_and_pricing import templates as estimate
from northcrest_workflows.invoice_to_cash import templates as invoice
from northcrest_workflows.lead_response import templates as lead
from northcrest_workflows.recurring_revenue_and_reputation import templates as recurring


def _strings(module) -> list[str]:
    return [v for k, v in vars(module).items() if isinstance(v, str) and not k.startswith("_") and k.isupper()]


def test_no_template_says_please() -> None:
    modules = (lead, booking, dispatch, estimate, invoice, recurring)
    texts = [text for module in modules for text in _strings(module)] + [*booking_rules.PREP.values()]
    assert texts and not [t for t in texts if "please" in t.lower()]


def test_no_scenario_sends_a_text_that_says_please() -> None:
    for path in sorted((Path(__file__).parent / "scenarios").glob("*/*.json")):
        spec = json.loads(path.read_text())
        if "library" not in spec:
            continue
        drafts = {e["payload"].get("draft_message", "") for e in spec["events"] if e["do"] == "start"}  # a human-approved draft is not a template
        sent = [t["body"] for t in Scenario(spec).play().world.texts if t["body"] not in drafts]
        assert not [b for b in sent if "please" in b.lower()], path.stem
