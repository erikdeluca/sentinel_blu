"""Module contract: additive hazard, food terms and dimensional budget terms."""
from dataclasses import dataclass
from typing import Protocol

@dataclass(frozen=True)
class Parameter:
    name: str
    units: str
    low: float
    high: float
    distribution: str
    assumption_id: str
    label: str = 'SYNTHETIC'

@dataclass
class Contributions:
    hazards: object = None
    food_terms: object = None
    budget_terms: object = None

class Module(Protocol):
    name: str
    enabled: bool
    parameters: tuple[Parameter, ...]
    assumption_ids: tuple[str, ...]
    def contribute(self, state, forcing, parameters, dt_hours) -> Contributions: ...

@dataclass(frozen=True)
class DisabledModule:
    name: str
    enabled: bool = False
    parameters: tuple = ()
    assumption_ids: tuple = ()
    reason: str = 'Module specification pending; no invented parameters'
    def contribute(self, state, forcing, parameters, dt_hours):
        return Contributions()
