"""Hypoxia draft 0.2 operators. Oxygen: mL/L, time: h, mass: rounded 1.429 mg/mL."""
import numpy as np
from scipy.special import expit
from .base import Parameter

MOLAR_VOLUME = 0.022414
MASS_FACTOR = 1.429
BLOCKS = {
 'POLY':(.4,1.2,10,132), 'BCRU':(.4,2.45,20,55.5),
 'BIV':(.3,1.42,14,413), 'ECH':(.15,1.22,5,201),
 'MIXED_B':(.15,2.45,5,413), 'FISH':(1.54,2.51,1,60),
 'PEL_CRU':(1,2.45,1,55), 'MIXED_E':(.3,2.45,1,413)}
LEAF_BLOCK = {**{f'G_POLY_{s}':'POLY' for s in ('SUS','SDEP','SSDEP','PRED','OTHER')},
 **{f'G_CRU_{s}':'BCRU' for s in ('PRED','DEP','OTHER')},
 **{f'G_BIV_{s}':'BIV' for s in ('SUS','OTHER')},
 **{f'G_ECH_{s}':'ECH' for s in ('SUS','OTHER')}, 'G_OTHER':'MIXED_B',
 'H_DEM':'FISH','H_PRED':'FISH','E_COP':'PEL_CRU','E_CLAD':'PEL_CRU',
 **{f'E_{s}':'MIXED_E' for s in ('CHAET','APP','THAL','MOLL','DECL','ICHT','MEROB','MESOZ_OTHER')}}

# Complete independent random coordinates; fixed/derived quantities stored by parameters.py.
PARAMETERS = tuple(Parameter(*row) for row in [
 ('SOD0','mmol m-2 d-1',5,40,'uniform','A-SOD0'),
 ('Q10_sod','1',2,3,'uniform','A-SOD1'),('alpha_wc','1',.5,1.5,'uniform','A-RWC1'),
 ('Q10_wc','1',1.5,3,'uniform','A-RWC1'),
 ('k_min','h-1',.0001,.005,'loguniform','A-VENT1'),('k_max','h-1',.01,.2,'loguniform','A-VENT1'),
 ('U_half','m s-1',2,8,'uniform','A-VENT1'),('p','1',1,3,'uniform','A-VENT1'),
 ('rho_half','kg m-3',.1,2,'uniform','A-VENT1'),('q','1',1,3,'uniform','A-VENT1'),
 ('initial_fraction','1',.85,1,'uniform','A-O2I1'),('M','1',1.5,3,'uniform','A-OM2'),
 ('tau_OM','d',30,90,'uniform','A-OM3'),('pulse_coordinate','1',0,1,'uniform','A-OM4'),
 ('w_h','mg L-1',.1,.4,'uniform','A-HYPW1'),('occ_fish','1',.2,.8,'uniform','A-AVOID1'),
 ('occ_E','1',.02,.3,'uniform','A-AVOID1'),('C_avoid','mg L-1',2,3,'uniform','A-AVOID1'),
 ('w_avoid','mg L-1',.1,.5,'uniform','A-AVOID1'),('s_fish','1',0,1,'uniform','A-FOOD1'),
 ('s_benthic','1',0,1,'uniform','A-FOOD1'),('tau_food_fish','d',30,180,'uniform','A-TAU1'),
 ('tau_food_benthic','d',14,60,'uniform','A-TAU1')]) + tuple(
 Parameter(name+'_'+b,unit,low,high,dist,'A-HYP1' if b in ('POLY','BCRU','BIV','ECH') else
           {'MIXED_B':'A-HYPMIX1','FISH':'A-HYPF1','PEL_CRU':'A-HYPE1','MIXED_E':'A-HYPMIX2'}[b])
 for b,(a,z,t,u) in BLOCKS.items() for name,unit,low,high,dist in
 [('m','mg L-1',a,z,'uniform'),('tau','h',t,u,'loguniform')])

ZOO_PARAMETERS=(Parameter('s_zoo','1',0,1,'uniform','A-FOOD1'),Parameter('tau_food_zoo','d',7,30,'uniform','A-TAU1'))

def sector_survival(D: np.ndarray, leaves: list, a_sh: float) -> np.ndarray:
    """Apply the shallow-area support to non-oxygen-sensitive leaves (G_/D_ guilds)."""
    out=D.copy()
    for i,leaf in enumerate(leaves):
        if leaf.startswith(('G_','D_')):out[:,i]=a_sh+(1-a_sh)*D[:,i]
    return out

def oxygen_step(O, above, qs, qw, k, dt: float = 1.) -> tuple[np.ndarray, dict]:
    """One explicit oxygen step with the exact venting integral and a closed budget ledger."""
    if not np.isfinite(dt) or dt<=0 or dt>1 or any(np.any(~np.isfinite(np.asarray(x))) or np.any(np.asarray(x)<0) for x in (O,above,qs,qw,k)):
        raise ValueError('nonnegative oxygen/budget coefficients and 0<dt<=1 required')
    star = above+(O-above)*np.exp(-k*dt)
    vent = star-O
    potential = (qs+qw)*dt
    real = np.minimum(potential,star)
    unmet = potential-real
    sod_share = np.divide(qs, qs+qw, out=np.zeros_like(np.asarray(qs+qw,dtype=float)), where=(qs+qw)>0)
    next_O = star-real
    return next_O, dict(vent=vent, sod_potential=qs*dt,wc_potential=qw*dt,
        sod_real=real*sod_share,wc_real=real*(1-sod_share),sod_unmet=unmet*sod_share,
        wc_unmet=unmet*(1-sod_share),residual=next_O-O-vent+real)

def ventilation(Tb, Sb, Ts, Ss, U, p) -> np.ndarray:
    """A-VENT1 ventilation rate (1/h) from wind and the density contrast across the interface."""
    if np.any((np.asarray(Tb)<5)|(np.asarray(Tb)>30)|(np.asarray(Ts)<5)|(np.asarray(Ts)>30)) or np.any((np.asarray(Sb)<20)|(np.asarray(Sb)>40)|(np.asarray(Ss)<20)|(np.asarray(Ss)>40)):
        raise ValueError('A-RHO1 applicability bounds exceeded')
    rho = np.maximum(0,.78*(Sb-Ss)-.20*(Tb-Ts))
    xw = (U/p['U_half'])**p['p']
    xr = (rho/p['rho_half'])**p['q']
    g = xw/(1+xw)/(1+xr)
    return p['k_min']+(p['k_max']-p['k_min'])*g

def demand(Tb, h_eff, p, om: float = 1) -> tuple[np.ndarray, np.ndarray]:
    """Sediment and water-column oxygen demand (mL/L per hour) at the given bottom temperature."""
    if h_eff<=0:
        raise ValueError('positive effective thickness required')
    T = np.clip(Tb,5,30)
    return (MOLAR_VOLUME/24*p['SOD0']*p['Q10_sod']**((T-20)/10)*om/h_eff,
            MOLAR_VOLUME/24*p['R0']*p['Q10_wc']**((T-20)/10))

def organic_multiplier(case: str, hour, p) -> np.ndarray:
    """H-OM autumn pulse multiplier on sediment demand; one everywhere else."""
    if case!='H-OM':
        return np.ones_like(p['M'])
    elapsed = hour-p['pulse_hour']
    return np.where(elapsed>=0,1+(p['M']-1)*np.exp(-np.maximum(elapsed,0)/(24*p['tau_OM'])),1.)

def hazard(O, saturation, Tb, leaves: list, p, temperature_correction: bool = True,
           a_sh: float = 0.) -> tuple[np.ndarray, np.ndarray]:
    """Per-leaf hourly hazard rate and avoidance occupancy; both member x leaf arrays."""
    shape = (len(np.atleast_1d(O)),len(leaves))
    h = np.zeros(shape); occ = np.zeros(shape)
    C = O*MASS_FACTOR
    delta = np.clip(Tb,17.6,21.4)-19.5 if temperature_correction else 0.
    for i,leaf in enumerate(leaves):
        if leaf not in LEAF_BLOCK:
            continue
        block = LEAF_BLOCK[leaf]
        m = np.clip(p['m_'+block]+.07*delta,.05,4)
        tau = np.clip(p['tau_'+block]-3.95*delta,1,500)
        raw = np.log(2)/tau*expit((m-C)/p['w_h'])
        raw = np.where((C>=4)|(O>=saturation),0,raw)
        occ[:,i] = 1 if leaf.startswith('G_') else p['occ_fish' if leaf.startswith('H_') else 'occ_E']*expit((C-p['C_avoid'])/p['w_avoid'])
        h[:,i] = raw*occ[:,i]*(1-a_sh if leaf.startswith(('H_','E_')) else 1)
    return h,occ

class Hypoxia:
    """Declares the hypoxia parameter block and assumptions.

    The hourly oxygen step is not a module contribution: ``simulate_numpy`` owns it through
    ``hazard``/``demand``/``oxygen_step`` because it carries the dimensional budget ledger.
    """
    name = 'hypoxia'
    enabled = True
    parameters = PARAMETERS+ZOO_PARAMETERS
    assumption_ids = tuple(sorted({p.assumption_id for p in PARAMETERS}|{'A-NUM1','A-UNIT1','A-REC1','A-REC2','A-SAT1','A-HYPG1','A-TEMP1'}))
