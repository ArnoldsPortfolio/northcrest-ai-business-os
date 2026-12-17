"""Bank statement import and the matching of its lines. A match is evidence only: it never marks anything paid."""

from northcrest_invoicing import bank
from northcrest_invoicing.errors import InvoicingNotFound, InvoicingRejected


def load_records(store) -> list[dict]:
    return bank.records(store.receivables(), store.payables(), store.expenses())


class BankActions:
    def __init__(self, store) -> None:
        self._store = store

    def import_statement(self, user_id: str, text: object) -> dict:
        lines, skipped = bank.parse_statement(str(text or ""))
        if not lines:
            raise InvoicingRejected("No lines could be read. Each line needs a date, a description and an amount, like 2026-12-10, ACH Cascade Supply, -640.00")
        existing = self._store.bank_lines()
        seen = {self._key(row) for row in existing}
        taken = {(row["match_kind"], str(row["match_id"])) for row in existing if row["status"] == "matched"}
        pool = load_records(self._store)
        added: list[str] = []
        matched = duplicates = 0
        for line in lines:
            if self._key(line) in seen:
                duplicates += 1
                continue
            seen.add(self._key(line))
            result = bank.decide(line, pool, taken)
            record = result["record"]
            if record:
                taken.add((record["kind"], record["id"]))
                matched += 1
            fields = {**line, "status": "matched" if record else "unmatched", "match_kind": record["kind"] if record else None,
                      "match_id": record["id"] if record else None, "match_reason": result["reason"]}  # fmt: skip
            added.append(self._store.insert_bank_line(fields, user_id))
        if added:
            detail = f"{len(added)} lines read, {matched} matched automatically, {len(added) - matched} need review."
            self._store.add_event("bank", added[0], "Statement imported", detail, user_id)
        return {"added": len(added), "matched": matched, "duplicates": duplicates, "skipped": skipped}

    @staticmethod
    def _key(line: dict) -> tuple:
        return (line["posted_on"], str(line["description"]).lower(), round(float(line["amount"]), 2))

    def _line(self, line_id: str) -> dict:
        line = self._store.bank_line(line_id)
        if line is None:
            raise InvoicingNotFound("Bank line not found")
        return line

    def match(self, user_id: str, line_id: str, kind: object, record_id: object) -> str:
        line = self._line(line_id)
        if line["status"] == "matched":
            raise InvoicingRejected("This line is already matched. Unmatch it first")
        record = next((r for r in load_records(self._store) if r["kind"] == kind and r["id"] == str(record_id)), None)
        if record is None:
            raise InvoicingNotFound("That record was not found")
        if record["sign"] != (1 if float(line["amount"]) > 0 else -1):
            raise InvoicingRejected("Money in matches a customer invoice. Money out matches a supplier invoice or an expense")
        used = any(r["status"] == "matched" and r["match_kind"] == kind and str(r["match_id"]) == record["id"] for r in self._store.bank_lines())
        if used:
            raise InvoicingRejected("Another bank line is already matched to that record")
        gap = abs(record["cents"] - round(abs(float(line["amount"])) * 100)) / 100
        reason = "Matched by a person." if gap == 0 else f"Matched by a person. The amounts differ by ${gap:,.2f}."
        fields = {"status": "matched", "match_kind": record["kind"], "match_id": record["id"], "match_reason": reason, "matched_by": user_id}
        self._store.update_bank_line(line_id, fields)
        self._store.add_event("bank", line_id, "Matched", f"{record['label']}. {reason}", user_id)
        return "Matched. This links the line to the record as evidence; it does not mark anything paid"

    def unmatch(self, user_id: str, line_id: str) -> str:
        line = self._line(line_id)
        if line["status"] == "unmatched":
            raise InvoicingRejected("This line is not matched")
        self._store.update_bank_line(
            line_id, {"status": "unmatched", "match_kind": None, "match_id": None, "match_reason": "Unmatched by a person.", "matched_by": None}
        )
        self._store.add_event("bank", line_id, "Unmatched", line["description"], user_id)
        return "Unmatched"

    def ignore(self, user_id: str, line_id: str, note: object) -> str:
        line = self._line(line_id)
        if line["status"] == "matched":
            raise InvoicingRejected("Unmatch this line before you ignore it")
        reason = str(note or "").strip()[:200]
        if len(reason) < 3:
            raise InvoicingRejected("Say why this line is ignored, for example: bank fee or transfer between my accounts")
        self._store.update_bank_line(line_id, {"status": "ignored", "match_reason": reason})
        self._store.add_event("bank", line_id, "Ignored", reason, user_id)
        return "Ignored"
