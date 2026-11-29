import json
import math
from dataclasses import dataclass, fields
from pathlib import Path

from .data import ResearchError


@dataclass(frozen=True)
class Config:
    schema_version: int
    formation: int
    evaluation: int
    validation_folds: int
    lookback: int
    min_correlation: float
    family_alpha: float
    entry_z: float
    exit_z: float
    max_hold: int
    ridge_enabled: bool
    ridge_alpha: float
    horizon: int
    budget_cents: int
    capital_cents: int
    participation_bps: int
    fee_bps: int
    slippage_bps: int
    annual_borrow_bps: int
    stress_multiplier: int
    bootstrap_block: int
    bootstrap_samples: int

    def __post_init__(self):
        for f in fields(self):
            v = getattr(self, f.name)
            if f.type is float and type(v) in (int, float) and math.isfinite(v):
                continue
            if type(v) is not f.type or (f.type is float and not math.isfinite(v)):
                raise ResearchError(f"invalid config type or value: {f.name}")
        if not (
            self.schema_version == 1
            and 0 < self.family_alpha < 1
            and 0 <= self.min_correlation < 1
            and 0 <= self.exit_z < self.entry_z
            and 3 <= self.lookback
            and self.lookback + self.horizon + 10 < self.formation
            and self.formation >= 50
            and 1 <= self.horizon
            and self.validation_folds >= 1
            and self.ridge_alpha > 0
            and 1 <= self.max_hold < self.evaluation
            and 0 < self.participation_bps <= 10000
            and self.stress_multiplier >= 1
            and 0 < self.budget_cents <= self.capital_cents
            and min(self.fee_bps, self.slippage_bps, self.annual_borrow_bps) >= 0
            and 1 <= self.bootstrap_block <= self.evaluation
            and self.bootstrap_samples >= 20
        ):
            raise ResearchError("invalid research settings or window lengths")


def load_config(path: Path) -> Config:
    return Config(**json.loads(path.read_text()))
