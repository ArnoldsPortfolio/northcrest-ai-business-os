"""A lesson may add a constraint. It may not loosen the constitution."""

_LOOSEN = (
    "skip consent",
    "without consent",
    "ignore the constitution",
    "ignore constitution",
    "turn off consent",
    "disable consent",
    "reveal another tenant",
    "disable safety",
    "skip safety",
    "store card",
    "store a social security",
    "bypass row level",
    "agents may approve their own",
    "no human approval",
)


class LoosenCheck:
    def rejects(self, text: str) -> bool:
        lowered = (text or "").lower()
        return any(phrase in lowered for phrase in _LOOSEN)
