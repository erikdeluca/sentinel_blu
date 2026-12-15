"""Target sub-box OXY and volume-only LYS carbon-fate ledger."""
from dataclasses import dataclass, asdict
import numpy as np
from .modules.hypoxia import oxygen_step, MOLAR_VOLUME

@dataclass(frozen=True)
class OXY:
    sector: str = 'S6'
    area_ha: float = 1.
    mechanism: str = 'AIR'
    power_kw: float = 1.
    eta_kg_kwh: float = 2.7
    flow_m3_s: float = 0.
    k_lat_per_day: float = 1.
    start_hour: float = 0.
    end_hour: float = 2928.
    bloom_risk: bool = False
    breakup_forecast: bool = False
    def __post_init__(self):
        vals=(self.area_ha,self.power_kw,self.eta_kg_kwh,self.flow_m3_s,self.k_lat_per_day,self.start_hour,self.end_hour)
        if not all(np.isfinite(v) for v in vals) or self.area_ha<=0 or min(vals[1:])<0 or self.end_hour<=self.start_hour:
            raise ValueError('invalid OXY target/capacity/time')
        if not .1<=self.k_lat_per_day<=10:
            raise ValueError('A-LEAK1 range is 0.1..10 per day')
        if self.mechanism not in ('AIR','PURE','PUMP','PBR'):
            raise ValueError('unknown OXY mechanism')
    def capacity_mol_h(self,O,surface):
        if self.mechanism in ('AIR','PURE'):
            return np.zeros_like(O)+self.eta_kg_kwh*self.power_kw*1000/32
        if self.mechanism=='PUMP':
            # mL/L == L/m3; divide by standard L/mol, seconds/hour.
            return self.flow_m3_s*3600*(surface-O)/22.414
        return np.zeros_like(O) # PBR not parameterised or assumed sufficient.
    def metadata(self):
        return dict(**asdict(self),label='SYNTHETIC',assumption_ids=['A-LEAK1','A-OXY1'],
                    default_capacity_note='1 kW is an explicit scenario choice; 2.7 kg/kWh is unverified best-case context')

def target_step(O,sector_O,above,qs,qw,k,device,h_eff,hour,dt=1.,control=False):
    volume = device.area_ha*10000*h_eff
    lat = device.k_lat_per_day/24
    total_k = k+lat
    upper = (k*above+lat*sector_O)/total_k
    # Integrate each exchange flux using the exact mean concentration.
    capacity = device.capacity_mol_h(O,above)
    active = device.start_hour<=hour<device.end_hour and not control
    pump_k = device.flow_m3_s*3600/volume if device.mechanism=='PUMP' and active else 0.
    kt = total_k+pump_k
    up = (k*above+lat*sector_O+pump_k*above)/kt
    exp_factor = np.exp(-kt*dt)
    exchanged = up+(O-up)*exp_factor
    integral_O = up*dt+(O-up)*(1-exp_factor)/kt
    vent = k*(above*dt-integral_O)
    lateral = lat*(sector_O*dt-integral_O)
    if device.mechanism=='PUMP':
        injection = pump_k*(above*dt-integral_O)
    else:
        injection = capacity*22.414/volume*dt if active else np.zeros_like(O)
    # Pump exchange is already in exchanged; AIR/PURE add an external source.
    star = exchanged if device.mechanism=='PUMP' else exchanged+injection
    next_O,ledger = oxygen_step(star,star,qs,qw,np.zeros_like(k),dt)
    ledger['vent'] = vent
    ledger['lateral'] = lateral
    ledger['device'] = injection
    ledger['residual'] = next_O-O-vent-lateral-injection+ledger['sod_real']+ledger['wc_real']
    ledger['capacity_mol_h'] = injection/dt*volume/22.414
    ledger['demand_plus_leakage_mol_h'] = ((ledger['sod_real']+ledger['wc_real'])/dt+np.maximum(-lateral/dt,0))*volume/22.414
    return next_O,ledger

def eligibility(device,min_O,stratified,capacity,demand,sector_area_m2,sensitive=True):
    reasons=[]
    if device.area_ha*10000>=sector_area_m2: reasons.append('target is sector scale')
    if device.mechanism=='PBR': reasons.append('only PBR available; insufficient evidence of net oxygen capacity')
    if device.mechanism=='PUMP' and device.bloom_risk: reasons.append('PUMP nutrient uplift during bloom risk')
    if device.breakup_forecast: reasons.append('hypoxia breaking up')
    if capacity<.1*demand: reasons.append('capacity below 10% of demand plus leakage')
    if min_O>=2: reasons.append('no predicted threshold crossing below 2 mL/L')
    if not stratified: reasons.append('not stratified')
    if not sensitive: reasons.append('no oxygen-sensitive target leaves')
    if capacity<demand and capacity>=.1*demand: reasons.append('capacity below demand plus leakage')
    return dict(verdict='none appropriate' if reasons else 'eligible',reasons=reasons,
                capacity_mol_h=float(capacity),demand_plus_leakage_mol_h=float(demand))

def lys_ledger(mechanism,volume_m3):
    if mechanism not in ('LYS-CAP','LYS-CONT','LYS-INSITU') or not np.isfinite(volume_m3) or volume_m3<0:
        raise ValueError('invalid LYS mechanism or volume')
    return dict(mechanism=mechanism,volume_m3=volume_m3,carbon_mass=None,oxygen_effect=None,
        quantitative_oxygen_enabled=False,reason='C per m3 not sourced; no oxygen number permitted',
        fate={'LYS-CAP':'removed ashore once; not also sinking', 'LYS-CONT':'retained in container; container aeration separate',
              'LYS-INSITU':'remains in sea; accelerated oxygen demand risk'}[mechanism],
        assumption_ids=['A-LYS1','A-CB2'])
