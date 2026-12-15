"""Compiled daily kernel, enabled after profiling NumPy hazard loop (Task 19).

No fastmath: stable ordering across worker counts. Cache stays on WSL disk.
"""
import os
from pathlib import Path
os.environ.setdefault('NUMBA_CACHE_DIR',str(Path.home()/'sentinel_runs/numba_cache'))
import math
import numpy as np
from numba import njit

PACKED_NAMES=('SOD0','Q10_sod','R0','Q10_wc','k_min','k_max','U_half','p','rho_half','q',
              'M','tau_OM','pulse_hour','w_h','C_avoid','w_avoid')

@njit(nogil=True,cache=True)
def day_kernel(day,dt,case_om,temperature_correction,O,D,H,occ_sum,occ_min,minimum,minimum_hour,
               budget,clamp_counts,p,midpoints,timescales,occ0,response_index,Tb,Sb,Ts,Ss,sat,above,wind,h_eff,om_override,vent_override,biology=True,a_sh=0.):
    n,l=D.shape
    day_hours=np.zeros((n,3));day_occ=np.zeros((n,l));clamp=np.zeros(n);gated=np.zeros(n)
    hourly_O=np.zeros((24,n))
    thresholds=np.array([2.,1.,.5])
    steps=int(round(1/dt))
    for h in range(24):
        hour=day*24+h
        rho=max(0.,.78*(Sb[hour]-Ss[hour])-.20*(Tb[hour]-Ts[hour]))
        delta=min(21.4,max(17.6,Tb[hour]))-19.5 if temperature_correction else 0.
        for member in range(n):
            v=p[member]
            xw=(wind[hour]/v[6])**v[7];xr=(rho/v[8])**v[9]
            k=(v[4]+(v[5]-v[4])*xw/(1+xw)/(1+xr))*vent_override
            qs0=.022414/24*v[0]*v[1]**((min(30.,max(5.,Tb[hour]))-20)/10)/h_eff
            qw=.022414/24*v[2]*v[3]**((min(30.,max(5.,Tb[hour]))-20)/10)
            for sub in range(steps):
                time=hour+sub*dt
                C=O[member]*1.429
                normoxia=C>=4 or O[member]>=sat[hour]
                if biology:
                    gated[member]+=normoxia*dt
                    clamp[member]+=(Tb[hour]<17.6 or Tb[hour]>21.4)*dt
                    response_hazard=np.full(8,-1.)
                    response_factor=np.ones(8)
                    z=(C-v[14])/v[15]
                    mobile_share=1/(1+math.exp(-max(-700.,min(700.,z))))
                    for leaf in range(l):
                        occ=occ0[member,leaf]
                        if occ<1:occ*=mobile_share
                        block=response_index[leaf]
                        hazard=0.;factor=1.
                        if block>=0:
                            raw_m=midpoints[member,leaf]+.07*delta
                            raw_tau=timescales[member,leaf]-3.95*delta
                            clamp_counts[member,leaf,0]+=(raw_m<.05 or raw_m>4.)*dt
                            clamp_counts[member,leaf,1]+=(raw_tau<1. or raw_tau>500.)*dt
                            if response_hazard[block]<0:
                                if not normoxia:
                                    m=min(4.,max(.05,midpoints[member,leaf]+.07*delta))
                                    tau=min(500.,max(1.,timescales[member,leaf]-3.95*delta))
                                    z=(m-C)/v[13]
                                    hazard=math.log(2)/tau/(1+math.exp(-max(-700.,min(700.,z))))*occ
                                response_hazard[block]=hazard
                                response_factor[block]=math.exp(-hazard*dt)
                            hazard=response_hazard[block]
                            if occ0[member,leaf]<1:hazard*=1-a_sh
                            factor=math.exp(-hazard*dt)
                        D[member,leaf]*=factor
                        H[member,leaf]+=hazard*dt
                        occ_sum[member,leaf]+=occ*dt;day_occ[member,leaf]+=occ*dt
                        occ_min[member,leaf]=min(occ_min[member,leaf],occ)
                    for threshold in range(3):day_hours[member,threshold]+=(O[member]<thresholds[threshold])*dt
                om=1.
                if case_om and time>=v[12]:om=1+(v[10]-1)*math.exp(-(time-v[12])/(24*v[11]))
                qs=qs0*om*om_override
                old=O[member];star=above[hour]+(old-above[hour])*math.exp(-k*dt)
                vent=star-old;potential=(qs+qw)*dt;real=min(potential,star);unmet=potential-real
                share=qs/(qs+qw) if qs+qw>0 else 0.
                O[member]=star-real
                budget[member,0]+=vent;budget[member,1]+=qs*dt;budget[member,2]+=qw*dt
                budget[member,3]+=real*share;budget[member,4]+=real*(1-share)
                budget[member,5]+=unmet*share;budget[member,6]+=unmet*(1-share)
                budget[member,7]+=O[member]-old-vent+real
                if biology and O[member]<minimum[member]:minimum[member]=O[member];minimum_hour[member]=time+dt
        hourly_O[h,:]=O
    return day_hours,day_occ/24,clamp,gated,hourly_O


def pack(parameters,leaves):
    from .modules.hypoxia import LEAF_BLOCK,BLOCKS
    p=parameters;n=len(p['member_id']);l=len(leaves)
    packed=np.column_stack([p[k] for k in PACKED_NAMES])
    m=np.zeros((n,l));tau=np.ones((n,l));occ=np.zeros((n,l))
    for i,leaf in enumerate(leaves):
        if leaf not in LEAF_BLOCK:continue
        block=LEAF_BLOCK[leaf];m[:,i]=p['m_'+block];tau[:,i]=p['tau_'+block]
        occ[:,i]=1 if leaf.startswith('G_') else p['occ_fish' if leaf.startswith('H_') else 'occ_E']
    response_index=np.array([list(BLOCKS).index(LEAF_BLOCK[leaf]) if leaf in LEAF_BLOCK else -1 for leaf in leaves],dtype=np.int64)
    return packed,m,tau,occ,response_index

@njit(nogil=True,cache=True)
def food_kernel(D,F,ci,pi,weights,sensitivity,tau):
    n,l=F.shape
    losses=np.zeros((n,len(ci)));P=np.ones((n,l));out=F.copy()
    for member in range(n):
        for link in range(len(ci)):
            loss=weights[link]*(1-D[member,pi[link]]*F[member,pi[link]])
            losses[member,link]=loss
        # Sum losses, then subtract once: exact baseline and stable leaf ordering.
        summed=np.zeros(l)
        for link in range(len(ci)):summed[ci[link]]+=losses[member,link]
        for leaf in range(l):
            P[member,leaf]=1-summed[leaf]
            target=1-sensitivity[member,leaf]*(1-P[member,leaf])
            out[member,leaf]=min(F[member,leaf],target+(F[member,leaf]-target)*math.exp(-1/tau[member,leaf]))
    return out,P,losses
