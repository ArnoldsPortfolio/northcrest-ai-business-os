"""Load the home-services pack. Tenants may override fields in config JSON."""

from dataclasses import dataclass
from pathlib import Path

import yaml


@dataclass(frozen=True)
class HomeServicesPack:
    raw: dict

    @property
    def tier_a_min(self) -> int:
        return int(self.raw["score_tiers"]["a"])

    @property
    def tier_b_min(self) -> int:
        return int(self.raw["score_tiers"]["b"])

    @property
    def quiet_start(self) -> str:
        return str(self.raw["quiet_hours"]["start"])

    @property
    def quiet_end(self) -> str:
        return str(self.raw["quiet_hours"]["end"])

    @property
    def recording_enabled(self) -> bool:
        return bool(self.raw["recording_enabled"])

    @property
    def disclosure(self) -> str:
        return str(self.raw["disclosure"])


def load_home_services() -> HomeServicesPack:
    path = Path(__file__).with_name("home_services.yaml")
    loaded = yaml.safe_load(path.read_text())
    return HomeServicesPack(raw=loaded)
