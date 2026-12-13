"""Case-insensitive banned-term match. The list comes from the tenant store."""


class BannedTermScreen:
    def hit(self, text: str, terms: tuple[str, ...]) -> str:
        lowered = (text or "").lower()
        for term in terms:
            cleaned = term.strip().lower()
            if cleaned and cleaned in lowered:
                return term.strip()
        return ""
