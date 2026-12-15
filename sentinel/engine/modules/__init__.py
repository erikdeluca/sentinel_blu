"""Module registry and the composition rule for hazards, food terms and budget terms."""
from .base import Contributions, DisabledModule
from .hypoxia import Hypoxia
REGISTRY = {m.name:m for m in (Hypoxia(),DisabledModule('heat'),DisabledModule('nutrients'),DisabledModule('events'))}


def contributions(state: dict, forcing: dict, parameters: dict, dt_hours: float, include_hypoxia: bool = True) -> Contributions:
    """Compose registered modules with explicit dimensions and budget ownership.

    Hazard arrays are hourly rates. Food arrays are step multipliers. Budget
    keys identify one owning process, so duplicate accounting is rejected.
    """
    import numpy as np
    shape=(len(parameters['member_id']),len(state['leaves']))
    hazard=np.zeros(shape);food=np.ones(shape);budget={}
    for module in REGISTRY.values():
        if not module.enabled or not include_hypoxia and module.name=='hypoxia':continue
        c=module.contribute(state,forcing,parameters,dt_hours)
        if c.hazards is not None:
            h=np.asarray(c.hazards)
            if h.shape!=shape or not np.isfinite(h).all() or np.any(h<0):raise ValueError('invalid module hazard rate')
            hazard+=h
        if c.food_terms is not None:
            f=np.asarray(c.food_terms)
            if f.shape!=shape or not np.isfinite(f).all() or np.any((f<0)|(f>1)):
                raise ValueError('food terms must be step multipliers in [0,1] under no-recovery scope')
            food*=f
        if c.budget_terms:
            for key,value in c.budget_terms.items():
                if key in budget:raise ValueError(f'duplicate owning budget term {key}')
                budget[key]=value
    return Contributions(hazard,food,budget)
