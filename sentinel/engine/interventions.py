"""Target sub-box OXY (synthetic in-situ oxygenation) oxygen step."""
from dataclasses import dataclass, asdict
import numpy as np
from .modules.hypoxia import oxygen_step

@dataclass(frozen=True)
class OXY:
    """Validated synthetic oxygenation target: one sector, one mechanism, one time window."""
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
        """Reject non-finite, out-of-range or inconsistent targets."""
        vals=(self.area_ha,self.power_kw,self.eta_kg_kwh,self.flow_m3_s,self.k_lat_per_day,self.start_hour,self.end_hour)
        if not all(np.isfinite(v) for v in vals) or self.area_ha<=0 or min(vals[1:])<0 or self.end_hour<=self.start_hour:
            raise ValueError('invalid OXY target/capacity/time')
        if not .1<=self.k_lat_per_day<=10:
            raise ValueError('A-LEAK1 range is 0.1..10 per day')
        if self.mechanism not in ('AIR','PURE','PUMP','PBR'):
            raise ValueError('unknown OXY mechanism')
    def capacity_mol_h(self,O,surface) -> np.ndarray:
        """Nominal oxygen supply in mol/h for the configured mechanism (mL/L inputs)."""
        if self.mechanism in ('AIR','PURE'):
            return np.zeros_like(O)+self.eta_kg_kwh*self.power_kw*1000/32
        if self.mechanism=='PUMP':
            # mL/L == L/m3; divide by standard L/mol, seconds/hour.
            return self.flow_m3_s*3600*(surface-O)/22.414
        return np.zeros_like(O) # PBR not parameterised or assumed sufficient.
    def metadata(self) -> dict:
        """Provenance record for the manifest and summaries."""
        return dict(**asdict(self),label='SYNTHETIC',assumption_ids=['A-LEAK1','A-OXY1'],
                    default_capacity_note='1 kW is an explicit scenario choice; 2.7 kg/kWh is unverified best-case context')

def target_step(O: np.ndarray, sector_O: np.ndarray, above: np.ndarray, qs, qw, k, device: OXY,
                h_eff: float, hour: float, dt: float = 1., control: bool = False) -> tuple[np.ndarray, dict]:
    """One sub-hourly step of the target box, with a per-flux oxygen ledger.

    Returns the next target concentration and the ledger whose entries are aggregated by
    ``simulate_numpy``; ``control`` suppresses every device flux to give the paired baseline.
    """
    volume = device.area_ha*10000*h_eff
    lat = device.k_lat_per_day/24
    total_k = k+lat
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
