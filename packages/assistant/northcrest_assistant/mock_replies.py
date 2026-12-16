"""Deterministic reply text. Amounts come from the fleet snapshot, never from the model."""

from decimal import Decimal

_START = "Start now:"


def _started_task(text: str) -> str:
    cleaned = (text or "").strip()
    if not cleaned.startswith(_START):
        return ""
    return cleaned[len(_START) :].strip()


class MockReplyWriter:
    def write(self, user_text: str, fleet: dict, unavailable: bool = False) -> str:
        started = _started_task(user_text)
        if started:
            return self._started(started, fleet)
        if fleet.get("agent_name"):
            return self._scoped(user_text, fleet)
        counts = fleet.get("counts") or {}
        lines = []
        if unavailable:
            lines.append("The model could not be reached, so this summary is taken from your fleet.")
        lines.append(self._counts(counts))
        lines.extend(self._money(fleet))
        lines.append("I can only read this tenant's fleet. I do not message customers or change prices.")
        asked = (user_text or "").strip()
        if asked:
            lines.append(f"You asked: {asked[:160]}")
        return " ".join(lines)

    def _started(self, task: str, fleet: dict) -> str:
        lines = [f"Started: {task[:160]}."]
        if fleet.get("agent_name"):
            for key, rows in fleet.items():
                if key in {"agent_name", "placeholders"} or not isinstance(rows, list) or not rows:
                    continue
                lines.append(f"{key}: {len(rows)} on file.")
        else:
            lines.append(self._counts(fleet.get("counts") or {}))
            lines.extend(self._money(fleet))
        lines.append("I only read the desk. Nothing was sent or changed. Tell me when you want a draft sent.")
        return " ".join(lines)

    def _scoped(self, user_text: str, fleet: dict) -> str:
        lines = [f"This is {fleet['agent_name']}."]
        for name in fleet.get("placeholders") or []:
            lines.append(f"{name} is not stored on this desk yet.")
        for key, rows in fleet.items():
            if key in {"agent_name", "placeholders"} or not isinstance(rows, list) or not rows:
                continue
            lines.append(f"{key}: {len(rows)} on file.")
        asked = (user_text or "").strip()
        if asked:
            lines.append(f"You asked: {asked[:160]}")
        return " ".join(lines)

    def _counts(self, counts: dict) -> str:
        leads = int(counts.get("leads") or 0)
        quotes = int(counts.get("quotes_waiting") or 0)
        jobs = int(counts.get("open_jobs") or 0)
        escalations = int(counts.get("open_escalations") or 0)
        return f"Open leads: {leads}. Quotes waiting for review: {quotes}. Open jobs: {jobs}. Open escalations: {escalations}."

    def _money(self, fleet: dict) -> list[str]:
        lines = []
        quote = self._largest(fleet.get("quotes") or [], "total_amount", self._quote_waiting)
        if quote is not None:
            lines.append(f"The largest quote waiting is {quote['title']} at {self._money_text(quote['total_amount'])}.")
        invoice = self._largest(fleet.get("invoices") or [], "balance_amount", self._unpaid)
        if invoice is not None:
            lines.append(f"An unpaid invoice has a balance of {self._money_text(invoice['balance_amount'])}.")
        return lines

    def _quote_waiting(self, row: dict) -> bool:
        return bool(row.get("needs_review")) or row.get("status") == "needs_review"

    def _unpaid(self, row: dict) -> bool:
        if row.get("status") == "paid":
            return False
        return self._decimal(row.get("balance_amount")) > 0

    def _largest(self, rows: list, key: str, keep) -> dict | None:
        chosen = [row for row in rows if keep(row)]
        if not chosen:
            return None
        return max(chosen, key=lambda row: self._decimal(row.get(key)))

    def _decimal(self, value) -> Decimal:
        if value in (None, ""):
            return Decimal("0")
        return Decimal(str(value))

    def _money_text(self, value) -> str:
        return f"{self._decimal(value).quantize(Decimal('0.01'))}"
