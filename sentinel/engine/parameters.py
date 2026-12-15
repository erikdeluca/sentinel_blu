"""Case-independent LHS table; dispatch order never consumes parameter RNG."""
from dataclasses import asdict
import numpy as np
from scipy.stats import qmc
from .modules.hypoxia import PARAMETERS, ZOO_PARAMETERS

ROOT_SEED = 20261213
NAMESPACE = ('parameter_table', 'runtime_tasks')

def member_table(n: int = 500, root_seed: int = ROOT_SEED) -> tuple[dict, dict]:
    """Latin-hypercube member table plus its provenance metadata.

    Seeded only by ``root_seed``, so dispatch order never consumes parameter randomness.
    """
    if n<1:
        raise ValueError('positive ensemble size required')
    table_seed,runtime_seed = np.random.SeedSequence(root_seed).spawn(len(NAMESPACE))
    # Stable scalar seed supports installed SciPy versions; full spawn keys retained.
    lhs = qmc.LatinHypercube(d=len(PARAMETERS),seed=int(table_seed.generate_state(1)[0])).random(n)
    p = {'member_id':np.arange(n)}
    for j,spec in enumerate(PARAMETERS):
        u = lhs[:,j]
        p[spec.name] = (spec.low+(spec.high-spec.low)*u if spec.distribution=='uniform' else
                        np.exp(np.log(spec.low)+u*np.log(spec.high/spec.low)))
    # Preserve the original 39-dimensional SciPy LHS byte for byte.
    extension_seed=np.random.SeedSequence(root_seed,spawn_key=(2,))
    extension=qmc.LatinHypercube(d=len(ZOO_PARAMETERS),seed=int(extension_seed.generate_state(1)[0])).random(n)
    for j,spec in enumerate(ZOO_PARAMETERS):p[spec.name]=spec.low+(spec.high-spec.low)*extension[:,j]
    p['R0'] = p['alpha_wc']*p['SOD0']/1.5
    p['pulse_day'] = 1+np.minimum(14,(p['pulse_coordinate']*15).astype(int))
    p['pulse_hour'] = (31+p['pulse_day']-1)*24
    for k,v in dict(T_sod_ref=20,T_wc_ref=20,T_ref=19.5,b_m=.07,b_tau=3.95,tau_floor=1,
                    tau_ceiling=500,recovery_rate=0,recruitment_rate=0,leaf_deviation=0).items():
        p[k] = np.full(n,v,dtype=float)
    metadata = dict(root_seed=root_seed,namespace=list(NAMESPACE),spawn_keys=[list(table_seed.spawn_key),list(runtime_seed.spawn_key)],
                    distribution_version='hypoxia-0.2/scipy-lhs-v1',parameters=[asdict(s) for s in PARAMETERS+ZOO_PARAMETERS],extension_spawn_key=[2],extension_version='task22/appended-independent-lhs-v1',
                    shared_blocks=True,sector_parameter_correlation=1,conditioning='all valid, weights one')
    return p,metadata

def reduced_table(n: int = 100) -> tuple[dict, dict]:
    """Deterministic subset of the full 500; slider calls preserve paired IDs."""
    if not 1<=n<=100:
        raise ValueError('what-if n_members must be 1..100')
    p,meta = member_table()
    return {k:v[:n] for k,v in p.items()},meta
