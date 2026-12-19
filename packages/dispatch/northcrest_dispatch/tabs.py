"""Which calendar tabs a tenant shows, in which order, and which opens first."""

from northcrest_dispatch.errors import DispatchRejected

JOBS = "jobs"
MEETINGS = "meetings"
GOALS = "goals"
PERSONAL = "personal"
ALL = "all"
KNOWN = (JOBS, MEETINGS, GOALS, PERSONAL, ALL)


def _default_payload() -> dict:
    return {"tabs": [JOBS, MEETINGS, GOALS, PERSONAL, ALL], "default_tab": JOBS}


class TabSelection:
    """The company shares one tab layout. Missing or empty config uses every tab."""

    def from_stored(self, raw: object) -> dict:
        if not isinstance(raw, dict):
            return _default_payload()
        ordered = self._known(raw.get("tabs"))
        if not ordered:
            return _default_payload()
        return {"tabs": ordered, "default_tab": self._default(raw.get("default_tab"), ordered)}

    def parse_save(self, tabs: list, default_tab: str) -> dict:
        self._reject_unknown(tabs)
        ordered = self._known(tabs)
        if not ordered:
            raise DispatchRejected("Choose at least one calendar tab")
        return {"tabs": ordered, "default_tab": self._default(default_tab, ordered)}

    def _reject_unknown(self, tabs: list) -> None:
        for tab in tabs:
            if tab not in KNOWN:
                raise DispatchRejected("Unknown calendar tab")

    def _known(self, tabs: object) -> list[str]:
        if not isinstance(tabs, list):
            return []
        seen: list[str] = []
        for tab in tabs:
            if tab not in KNOWN or tab in seen:
                continue
            seen.append(tab)
        return seen

    def _default(self, default_tab: object, ordered: list[str]) -> str:
        if isinstance(default_tab, str) and default_tab in ordered:
            return default_tab
        return ordered[0]
