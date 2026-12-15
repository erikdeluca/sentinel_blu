"""Module contract: additive hazard, food terms and dimensional budget terms."""
from dataclasses import dataclass
from typing import Protocol

@dataclass(frozen=True)
class Parameter:
    """One sampled input: name, units, support, distribution and its assumption ID."""
    name: str
    units: str
    low: float
    high: float
    distribution: str
    assumption_id: str
    label: str = 'SYNTHETIC'

@dataclass
class Contributions:
    """What a module adds in one step: hourly hazard rates, food multipliers, budget terms."""
    hazards: object = None
    food_terms: object = None
    budget_terms: object = None

class Module(Protocol):
    """Contract every registered module satisfies (see ``modules.contributions``)."""
    name: str
    enabled: bool
    parameters: tuple[Parameter, ...]
    assumption_ids: tuple[str, ...]
    def contribute(self, state: dict, forcing: dict, parameters: dict, dt_hours: float) -> Contributions: ...

@dataclass(frozen=True)
class DisabledModule:
    """Placeholder for a specified-but-unimplemented module: contributes nothing."""
    name: str
    enabled: bool = False
    parameters: tuple = ()
    assumption_ids: tuple = ()
    reason: str = 'Module specification pending; no invented parameters'
    def contribute(self, state: dict, forcing: dict, parameters: dict, dt_hours: float) -> Contributions:
        return Contributions()
