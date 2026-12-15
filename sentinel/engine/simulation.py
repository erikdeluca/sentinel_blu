"""Vectorised member kernel; daily synchronous biology, hourly oxygen ledger."""
import numpy as np
from .modules.hypoxia import demand,ventilation,oxygen_step,hazard,organic_multiplier,MOLAR_VOLUME
from .core import food_step, evidence_diet_ledger
from .diet import sector_diets
from .modules.hypoxia import sector_survival

def day_diets(diets: dict, sector: str, day: int) -> dict:
    """Diet shares for the calendar month that contains this simulated day."""
    month=8 if day<31 else 9 if day<61 else 10 if day<92 else 11
    return sector_diets(diets,sector,month)

def diagnostics_append(daily: dict, P: np.ndarray, terms: dict) -> None:
    """Append the food-pressure snapshot and its per-link contributions to the daily diagnostics."""
    daily['P_c'].append(P.copy())
    for c,preys in terms.items():
        for prey,values in preys.items():daily.setdefault('food_loss:'+c+':'+prey,[]).append(values.copy())


THRESHOLDS = np.array([2.,1.,.5])
QUANTILES = np.array([.05,.25,.5,.75,.95])

def simulate_numpy(case: str, sector: str, forcing, parameters: dict, leaves: list, dt: float = 1.,
                   temperature_correction: bool = True, ledger: dict | None = None, device=None,
                   device_control: bool = False) -> dict:
    """Pure-NumPy reference loop; the only path that supports module contributions or a device.

    Daily synchronous biology, hourly oxygen ledger with the exact exchange integrals.
    """
    if case not in ('B0','H-obs','H-OM') or dt not in (1.,.5,.25):
        raise ValueError('unknown case or unsupported timestep')
    forcing.validate()
    p=parameters; n=len(p['member_id']); l=len(leaves)
    diets=evidence_diet_ledger() if ledger is None else ledger
    a_sh=forcing.provenance.get('a_sh',0.)
    O=forcing.sat_bottom[0]*p['initial_fraction']
    spin_drift=np.zeros(n)
    if case=='B0':
        if forcing.spinup is None: raise ValueError('B0 requires full 365-day forcing and two-cycle spinup')
        f=forcing.spinup; f.validate(365)
        O=f.sat_bottom[0]*p['initial_fraction']
        endpoints=[]
        for cycle in range(2):
            for hour in range(8760):
                k=ventilation(f.Tb[hour],f.Sb[hour],f.Ts[hour],f.Ss[hour],f.wind[hour],p)
                qs,qw=demand(f.Tb[hour],f.h_eff,p)
                for _ in range(round(1/dt)): O,_=oxygen_step(O,f.above[hour],qs,qw,k,dt)
            endpoints.append(O.copy())
        spin_drift=endpoints[1]-endpoints[0]
    background=O.copy()
    D=np.ones((n,l));F=D.copy(); H=np.zeros_like(D);occ_sum=np.zeros_like(D);occ_min=np.ones_like(D)
    daily={name:[] for name in ('D','F','r','O2_b','threshold_hours','occupancy','P_c')}
    event_hours=np.zeros((n,3)); event_days=event_hours.copy()
    minimum=O.copy(); minimum_hour=np.zeros(n)
    budget={k:np.zeros(n) for k in ('vent','sod_potential','wc_potential','sod_real','wc_real','sod_unmet','wc_unmet','residual')}
    if device:
        budget.update({k:np.zeros(n) for k in ('lateral','device')})
    capacity_sum=np.zeros(n);load_sum=np.zeros(n)
    parameter_clamps=np.zeros((n,l,2))
    thermal_clamp=np.zeros(n); normoxic_hours=np.zeros(n)
    for day in range(122):
        day_hours=np.zeros((n,3)); day_occ=np.zeros_like(D)
        for h in range(24):
            hour=day*24+h
            k=ventilation(forcing.Tb[hour],forcing.Sb[hour],forcing.Ts[hour],forcing.Ss[hour],forcing.wind[hour],p)*forcing.provenance.get('ventilation_multiplier',1.)
            for sub in range(round(1/dt)):
                time=hour+sub*dt
                om=organic_multiplier(case,time,p)*forcing.provenance.get('om_multiplier',1.)
                qs,qw=demand(forcing.Tb[hour],forcing.h_eff,p,om)
                # Left-endpoint exposure quadrature; tests enforce timestep convergence.
                hh,occ=hazard(O,forcing.sat_bottom[hour],forcing.Tb[hour],leaves,p,temperature_correction,a_sh)
                from .modules.hypoxia import LEAF_BLOCK
                delta=np.clip(forcing.Tb[hour],17.6,21.4)-19.5 if temperature_correction else 0.
                for i,leaf in enumerate(leaves):
                    if leaf in LEAF_BLOCK:
                        block=LEAF_BLOCK[leaf];raw_m=p['m_'+block]+.07*delta;raw_tau=p['tau_'+block]-3.95*delta
                        parameter_clamps[:,i,0]+=((raw_m<.05)|(raw_m>4))*dt
                        parameter_clamps[:,i,1]+=((raw_tau<1)|(raw_tau>500))*dt
                from .modules import contributions
                extra=contributions({'O2_b':O,'leaves':leaves},
                    {'Tb':forcing.Tb[hour],'sat_bottom':forcing.sat_bottom[hour],'h_eff':forcing.h_eff},p,dt,include_hypoxia=False)
                hh+=extra.hazards
                F*=extra.food_terms
                # New budget mechanisms must declare their own process keys; do not silently drop them.
                if extra.budget_terms:raise ValueError('new budget terms require a validated dimensional update adapter')
                H+=hh*dt; D*=np.exp(-hh*dt); occ_sum+=occ*dt; day_occ+=occ*dt; occ_min=np.minimum(occ_min,occ)
                below=O[:,None]<THRESHOLDS
                day_hours+=below*dt
                normoxic_hours+=((O*1.429>=4)|(O>=forcing.sat_bottom[hour]))*dt
                thermal_clamp+=float(forcing.Tb[hour]<17.6 or forcing.Tb[hour]>21.4)*dt
                if device:
                    from .interventions import target_step
                    O,b=target_step(O,background,forcing.above[hour],qs,qw,k,device,forcing.h_eff,time,dt,device_control)
                    background,_=oxygen_step(background,forcing.above[hour],qs,qw,k,dt)
                    capacity_sum+=b['capacity_mol_h']*dt
                    load_sum+=b['demand_plus_leakage_mol_h']*dt
                else:
                    O,b=oxygen_step(O,forcing.above[hour],qs,qw,k,dt)
                for key in budget: budget[key]+=b[key]
                hit=O<minimum; minimum_hour[hit]=time+dt;minimum=np.minimum(minimum,O)
        reported_D=sector_survival(D,leaves,a_sh)
        F,P,terms=food_step(reported_D,F,leaves,day_diets(diets,sector,day),p,True)
        diagnostics_append(daily,P,terms)
        for name,value in [('D',reported_D),('F',F),('r',reported_D*F),('O2_b',O),('threshold_hours',day_hours),('occupancy',day_occ/24)]:
            daily[name].append(np.quantile(value,QUANTILES,axis=0))
        event_hours+=day_hours;event_days+=day_hours>0
    from .diet import prepare_food
    food_links,*_=prepare_food(diets,sector,leaves,p)
    losses=np.column_stack([terms.get(c,{}).get(prey,np.zeros(n)) for c,prey in food_links]) if food_links else np.empty((n,0))
    D=sector_survival(D,leaves,a_sh)
    if np.max(np.abs(budget['residual']))>1e-6:
        raise ArithmeticError('cumulative oxygen balance residual exceeds 1e-6 mL/L')
    return dict(case=case,sector=sector,leaves=leaves,member_id=p['member_id'],daily={k:(np.moveaxis(np.quantile(np.asarray(v),QUANTILES,axis=1),0,1) if k=='P_c' or k.startswith('food_loss:') else np.asarray(v)) for k,v in daily.items()},
        intervention=device.metadata() if device else None,
        target_area_fraction=device.area_ha*10000/forcing.area if device else None,
        food_links=food_links,metrics=dict(P_c=P,food_loss=losses,capacity_mol=capacity_sum,demand_plus_leakage_mol=load_sum,min_O=minimum,min_O_hour=minimum_hour,hours_below=event_hours,days_below=event_days,
          complete_day_equivalents=event_hours/24,D=D,F=F,r=D*F,direct_loss=1-D,total_loss=1-D*F,
          direct_loss_gt50=(1-D)>.5,total_loss_gt50=(1-D*F)>.5,parameter_clamp_hours=parameter_clamps,mean_bottom_occupancy=occ_sum/2928,
          min_bottom_occupancy=occ_min,integrated_hazard=H,thermal_clamp_hours=thermal_clamp,
          normoxia_gate_hours=normoxic_hours,spinup_drift=spin_drift,
          **budget,**{key+'_mmol':val*(device.area_ha*10000*forcing.h_eff if device else forcing.volume)/MOLAR_VOLUME for key,val in budget.items()}),
        a_sh=a_sh,provenance=forcing.provenance,food_ledger=diets,temperature_correction=temperature_correction,
        time_convention='daily right boundary; event minimum includes initial O, first tied time retained',
        B0_diagnostic_pass=bool(np.all(np.median(1-D,axis=0)<.05)) if case=='B0' else None)

def jsonable(value):
    """Recursively convert NumPy scalars/arrays to plain Python values for strict JSON."""
    if isinstance(value,np.ndarray): return value.tolist()
    if isinstance(value,np.generic): return value.item()
    if isinstance(value,dict): return {k:jsonable(v) for k,v in value.items()}
    if isinstance(value,(list,tuple)):return [jsonable(v) for v in value]
    return value

def summary(result: dict) -> dict:
    """JSON-ready summary of one run: provenance, activation coverage and metric quantiles."""
    from .modules import REGISTRY
    from .core import read
    activation=read('config/activation_manifest.json')['leaves']
    return jsonable({**{k:v for k,v in result.items() if k not in ('metrics','member_id','selected_daily','hourly_O')},
        'food_ledger':{c:{**d,'resolutions':d.get('resolutions',{}).get(result['sector'],{})} for c,d in result['food_ledger'].items() if d['enabled']},
        'assumption_ids':sorted(set(REGISTRY['hypoxia'].assumption_ids)|{'A-EXP1','A-FS1','A-FS2','A-DL1','A-REF1','A-FOOD1','A-DIET1','A-REC1','A-REC2','A-TBOUND2','A-SHALLOW1','A-DINH1','A-ALLOC1','A-CLOSE1','A-DSEAS1','A-DTRANS1','A-CONT1','A-CONT2'}),
        'activation_coverage':[r for r in activation if result['sector'] in r['sectors']],
        'quantiles':QUANTILES,'thresholds_mL_L':THRESHOLDS,'n_members':len(result['member_id']),
        'food_contribution_contract':'w_j(1-r_snapshot,j)/T decomposes P loss member-wise; marginal quantiles need not add; F is lagged',
        'dimensions':{'daily_biology':['day','quantile','leaf'],'daily_O2_b':['day','quantile'],
                      'daily_threshold_hours':['day','quantile','threshold'],'daily_P_c':['day','quantile','leaf'],
                      'daily_food_loss':['day','quantile','food_link'], 'food_links':['consumer','prey']},
        'event_metrics':{k:np.quantile(v.astype(float),QUANTILES,axis=0) for k,v in result['metrics'].items()}})

def paired_difference(a: dict, b: dict) -> dict:
    """Member-wise metric difference a - b; member IDs and leaf order must agree."""
    if not np.array_equal(a['member_id'],b['member_id']) or a['leaves']!=b['leaves']:
        raise ValueError('paired IDs and leaf order must agree')
    return {k:np.asarray(v,dtype=float)-np.asarray(b['metrics'][k],dtype=float)
            for k,v in a['metrics'].items()}


def simulate(case: str, sector: str, forcing, parameters: dict, leaves: list, dt: float = 1.,
             temperature_correction: bool = True, ledger: dict | None = None, device=None,
             device_control: bool = False, retain_hourly: bool = False) -> dict:
    """Run one (case, sector); the compiled kernel unless a device or a module forces the NumPy loop."""
    from .modules import REGISTRY
    if device or any(m.enabled and m.name!='hypoxia' for m in REGISTRY.values()):
        return simulate_numpy(case,sector,forcing,parameters,leaves,dt,temperature_correction,ledger,device,device_control)
    if case not in ('B0','H-obs','H-OM') or dt not in (1.,.5,.25):raise ValueError('unknown case/timestep')
    from .accelerated import day_kernel,pack,food_kernel
    from .diet import prepare_food
    forcing.validate();p=parameters;n=len(p['member_id']);l=len(leaves)
    packed,m,tau,occ0,response_index=pack(p,leaves);diets=evidence_diet_ledger() if ledger is None else ledger
    a_sh=forcing.provenance.get('a_sh',0.)
    food_links,ci,pi,weights,sensitivity,food_tau=prepare_food(diets,sector,leaves,p)
    D=np.ones((n,l));F=D.copy();H=np.zeros_like(D);occ_sum=np.zeros_like(D);occ_min=np.ones_like(D)
    O=forcing.sat_bottom[0]*p['initial_fraction'];minimum=O.copy();minhour=np.zeros(n)
    parameter_clamps=np.zeros((n,l,2))
    budget_array=np.zeros((n,8));spin_drift=np.zeros(n)
    def run_day(day,f,biology=True):
        return day_kernel(day,dt,case=='H-OM',temperature_correction,O,D,H,occ_sum,occ_min,minimum,minhour,
            budget_array,parameter_clamps,packed,m,tau,occ0,response_index,f.Tb,f.Sb,f.Ts,f.Ss,f.sat_bottom,f.above,f.wind,f.h_eff,
            f.provenance.get('om_multiplier',1.),f.provenance.get('ventilation_multiplier',1.),biology,a_sh)
    if case=='B0':
        if forcing.spinup is None:raise ValueError('B0 requires full spinup forcing')
        f=forcing.spinup;f.validate(365);O[:]=f.sat_bottom[0]*p['initial_fraction'];endpoints=[]
        for cycle in range(2):
            for day in range(365):run_day(day,f,False)
            endpoints.append(O.copy())
        spin_drift=endpoints[1]-endpoints[0];minimum[:]=O;budget_array[:]=0
    daily={name:[] for name in ('D','F','r','O2_b','threshold_hours','occupancy','P_c','food_loss')}
    event_hours=np.zeros((n,3));event_days=event_hours.copy();thermal=np.zeros(n);normoxic=np.zeros(n)
    hourly_trace=[]
    for day in range(122):
        hours,occ,clamp,gated,oxygen_trace=run_day(day,forcing)
        if retain_hourly:hourly_trace.append(oxygen_trace)
        reported_D=sector_survival(D,leaves,a_sh)
        month_index=0 if day<31 else 1 if day<61 else 2 if day<92 else 3
        F,P,losses=food_kernel(reported_D,F,ci,pi,weights[month_index],sensitivity,food_tau)
        daily['P_c'].append(P);daily['food_loss'].append(losses)
        for name,value in [('D',reported_D),('F',F),('r',reported_D*F),('O2_b',O),('threshold_hours',hours),('occupancy',occ)]:
            daily[name].append(value.copy())
        event_hours+=hours;event_days+=hours>0;thermal+=clamp;normoxic+=gated
    budget={key:budget_array[:,i] for i,key in enumerate(('vent','sod_potential','wc_potential','sod_real','wc_real','sod_unmet','wc_unmet','residual'))}
    if np.max(abs(budget['residual']))>1e-6:raise ArithmeticError('oxygen balance residual')
    D=sector_survival(D,leaves,a_sh)
    selected=np.unique(np.array([0,n//2,n-1]))
    selected_daily={k:np.asarray(v)[:,selected].astype(np.float32) for k,v in daily.items()}
    return dict(hourly_O=np.concatenate(hourly_trace) if retain_hourly else None,case=case,sector=sector,leaves=leaves,member_id=p['member_id'],selected_daily=selected_daily,selected_member_ids=p['member_id'][selected],daily={k:np.moveaxis(np.quantile(np.asarray(v),QUANTILES,axis=1),0,1) for k,v in daily.items()},
        food_links=food_links,metrics=dict(P_c=P,food_loss=losses,capacity_mol=np.zeros(n),demand_plus_leakage_mol=np.zeros(n),min_O=minimum,min_O_hour=minhour,hours_below=event_hours,
            days_below=event_days,complete_day_equivalents=event_hours/24,D=D,F=F,r=D*F,direct_loss=1-D,total_loss=1-D*F,
            direct_loss_gt50=(1-D)>.5,total_loss_gt50=(1-D*F)>.5,parameter_clamp_hours=parameter_clamps,mean_bottom_occupancy=occ_sum/2928,
            min_bottom_occupancy=occ_min,integrated_hazard=H,thermal_clamp_hours=thermal,normoxia_gate_hours=normoxic,
            spinup_drift=spin_drift,**budget,**{k+'_mmol':v*forcing.volume/MOLAR_VOLUME for k,v in budget.items()}),
        a_sh=a_sh,provenance=forcing.provenance,food_ledger=diets,temperature_correction=temperature_correction,
        time_convention='daily right boundary; event minimum includes initial O, first tied time retained',
        B0_diagnostic_pass=bool(np.all(np.median(1-D,axis=0)<.05)) if case=='B0' else None)
