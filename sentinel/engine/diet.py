"""Task 22 deterministic evidence-only diet resolution. No share rescaling."""
import hashlib
import json
from functools import lru_cache, cmp_to_key
from .core import ROOT, SECTORS, read, sha256

MONTHS=(8,9,10,11)
ASSUMPTIONS=['A-DINH1','A-ALLOC1','A-CLOSE1','A-DSEAS1','A-DTRANS1','A-CONT1','A-CONT2','A-DIET1']
PARENTS={'G_BIV','G_CRU','G_POLY','G_ECH','E_MESOZ','C_MICZ'}
EXCLUDED={'G_POLY_PRED','E_CHAET','E_ICHT'}


def build_ledger(activation: dict | None = None) -> dict:
    """Rebuild the Task 22 diet ledger from the evidence files.

    Kept as the audited, deterministic generator of ``data/sim/diet_ledger.json``: no share is
    ever rescaled, and every rejected record is listed. Runs read the committed file instead
    (``load_ledger``), so this is a provenance tool, not a run-time step.
    """
    from .forcing import geometry
    import numpy as np
    nodes={n['id']:n for n in read('data/nodes.json')['nodes']}
    evidence=read('data/diet_coverage.json')['diets']
    refs=read('data/network_v2_references.json'); profiles=refs['aggregate_profiles']
    references={r['id']:r for r in refs['references']}
    acts={r['leaf']:r for r in (activation or read('config/activation_manifest.json'))['leaves']}
    edges={(e['source'],e['target']) for e in read('data/edges.json')['edges'] if e['status']=='established'}
    label,_,_,depth,*_=geometry()
    medians={s:float(np.median(depth[label==int(s[1:])])) for s in SECTORS}
    def integrated(c,s):
        a=acts.get(c,{})
        return a.get('enabled',False) and a.get('integration_available',False) and s in a.get('sectors',[])
    def compartments(c):
        n=nodes[c]
        return set(n.get('depth_compartments') or nodes.get(n.get('parent'),{}).get('depth_compartments') or [])
    def profile(parent,s,m):
        choices=[p for p in profiles if p['parent']==parent and p['available'] and p['month'] in (None,m)]
        def key(p):
            return (0 if s in p['domain_id'].split(':') else 1,
                    -sum(references[r]['coverage'].get('n_dates',0) for r in p['reference_ids']),p['id'])
        return min(choices,key=key) if choices else None
    def resolve(c,d,s,m):
        monthly=isinstance(next(iter(d['mapped_resources'].values())),dict)
        observed='Jul' if m==8 else 'Oct'
        scale=100 if 'percent' in d['basis'] else 1
        def value(v):return float((v.get(observed,0) if isinstance(v,dict) else v) or 0)/scale
        rows=[];shares={};held=0.;u=0.
        def row(category,w,reason,targets=None,p=None):
            nonlocal held,u
            targets=targets or {}
            rows.append(dict(category=category,original_share=w,reason=reason,targets=targets,
                profile_id=p['id'] if p else None,statistic_mismatch=p.get('statistic_mismatch') if p else None))
            for k,v in sorted(targets.items()):shares[k]=shares.get(k,0)+v
            if reason=='held_pool':held+=w
            elif not targets:u+=w
        for prey,v in sorted(d['mapped_resources'].items()):
            w=value(v)
            if (prey,d['consumer']) not in edges:
                row(prey,w,'edge_not_established');continue
            if prey==d['consumer'] and nodes[prey]['sim_role']=='aggregate':
                row(prey,w,'aggregate_self_link');continue
            if prey=='B_DET':row(prey,w,'held_pool');continue
            if nodes[prey]['sim_role']=='aggregate':
                p=profile(prey,s,m) if prey in PARENTS else None
                if p is None:row(prey,w,'aggregate_unavailable');continue
                if abs(sum(p['weights'].values())-1)>1e-12:raise ValueError('profile does not close')
                for child,omega in sorted(p['weights'].items()):
                    cw=w*omega
                    reason='dynamic' if integrated(child,s) else 'prey_not_integrated'
                    if reason=='dynamic' and not compartments(c)&compartments(child):reason='no_contact'
                    row(prey+'→'+child,cw,reason,{child:cw} if reason=='dynamic' else None,p)
            else:
                reason='dynamic' if integrated(prey,s) else 'prey_not_integrated'
                if reason=='dynamic' and not compartments(c)&compartments(prey):reason='no_contact'
                row(prey,w,reason,{prey:w} if reason=='dynamic' else None)
        for key in ('unmapped','unmapped_by_month','unresolved_by_month'):
            for category,v in sorted(d.get(key,{}).items()):
                if isinstance(v,dict) and 'values' in v:v=v['values']
                row(category,value(v),key)
        row('import',value(d.get('import',0)),'import')
        residual=value(d.get('residual',0))
        # Negative residual describes excess printed shares; never negative unresolved food.
        row('rounding_residual',max(0,residual),'rounding_residual')
        # One top-level row per original category; child audit rows preserve all failures/zeros.
        original_rows=[]
        for original in sorted({r['category'].split('→')[0] for r in rows}):
            parts=[r for r in rows if r['category'].split('→')[0]==original]
            if any('→' in r['category'] for r in parts):
                targets={}
                for r in parts:
                    for target,w in r['targets'].items():targets[target]=targets.get(target,0)+w
                original_rows.append(dict(category=original,original_share=sum(r['original_share'] for r in parts),
                    reason='aggregate_split',targets=targets,profile_id=parts[0]['profile_id'],
                    statistic_mismatch=parts[0]['statistic_mismatch'],children=parts))
            else:original_rows.extend(parts)
        rows=original_rows
        T=sum(shares.values())+held+u
        tolerance=d['rounding_policy']['absolute_tolerance']/scale
        valid=abs(T-1)<=tolerance+1e-12
        return dict(rows=rows,shares=shares,held=held,unresolved=u,T=T,rounding_residual=residual,
            closure_valid=valid,closure_excess=T-1,coverage=sum(shares.values())+held,
            consumer_integrated=integrated(c,s),annual_record=not monthly,
            observed_month=observed if monthly else None,
            diet_support_extrapolated=d['source'] in ('libralato2006','borme2022') and medians[s]>18,
            source_period={'libralato2006':'EcoBase 452: model_year=2000, model_period=3 years (endpoint not encoded)','borme2022':'May, June, July, October 2006','barausse2009':'1990s','coll2007':'mid-late 1990s'}[d['source']])
    result={}
    for c in sorted(acts):
        n=nodes[c];parent=n.get('parent')
        direct=[(k,d) for k,d in evidence.items() if d['consumer']==c and d['record_type']=='diet' and k!='mavric2025:Mnemiopsis']
        inherited=not direct and parent in PARENTS and c not in EXCLUDED
        candidates=direct or ([(k,d) for k,d in evidence.items() if d['consumer']==parent and d['record_type']=='diet'] if inherited else [])
        evaluated=[];rejected=[]
        for k,d in candidates:
            resolutions={s:{str(m):resolve(c,d,s,m) for m in MONTHS} for s in SECTORS}
            rows=[r for months in resolutions.values() for r in months.values()]
            coverage=min(r['coverage'] for r in rows)
            reason='retained N alternative; C basis is primary' if k=='borme2022:sardine:N' else 'closure outside declared tolerance' if not all(r['closure_valid'] for r in rows) else None
            entry=dict(id=k,coverage=coverage,resolutions=resolutions,tier=1 if d['source'] in ('libralato2006','borme2022') else 2,
                observed=d['source']=='borme2022')
            if reason:rejected.append(dict(id=k,coverage=coverage,reason=reason))
            else:evaluated.append(entry)
        def compare(a,b):
            if abs(a['coverage']-b['coverage'])>1e-9:return -1 if a['coverage']>b['coverage'] else 1
            ka=(a['tier'],not a['observed'],a['id']);kb=(b['tier'],not b['observed'],b['id'])
            return (ka>kb)-(ka<kb)
        evaluated.sort(key=cmp_to_key(compare));chosen=evaluated[0] if evaluated else None
        for e in evaluated[1:]:rejected.append(dict(id=e['id'],coverage=e['coverage'],reason='lower minimum coverage' if abs(e['coverage']-chosen['coverage'])>1e-9 else 'locality, observed-basis or lexical tie break'))
        for k,d in evidence.items():
            if d['consumer']==c and (d['record_type']!='diet' or k=='mavric2025:Mnemiopsis'):
                rejected.append(dict(id=k,coverage=None,reason='preference is not diet shares' if d['record_type']!='diet' else 'scenario index excluded'))
        if not direct and parent in PARENTS and c in EXCLUDED:
            for k,d in sorted(evidence.items()):
                if d['consumer']==parent and d['record_type']=='diet':
                    coverage=min(resolve(c,d,s,m)['coverage'] for s in SECTORS for m in MONTHS)
                    rejected.append(dict(id=k,coverage=coverage,reason='A-DINH1 incompatible carnivorous guild'))
        inert=bool(chosen) and not any(w>0 for ms in chosen['resolutions'].values() for r in ms.values() for w in r['shares'].values())
        result[c]=dict(selected_record=evidence[chosen['id']] if chosen else None,selected=chosen['id'] if chosen else None,inherited=bool(inherited and chosen),inert=inert,
            enabled=bool(chosen) and not inert and acts[c]['enabled'] and acts[c]['integration_available'],
            coverage=chosen['coverage'] if chosen else None,resolutions=chosen['resolutions'] if chosen else {},
            rejected=sorted(rejected,key=lambda x:x['id']),reason='no compatible positive native reference or activation' if chosen and not (acts[c]['enabled'] and acts[c]['integration_available']) else 'constant P=1' if inert else None if chosen else 'no eligible direct diet or compatible inheritance',
            assumption_ids=ASSUMPTIONS)
    paths=['data/nodes.json','data/edges.json','data/diet_coverage.json','data/network_v2_references.json','data/sim_pathways.json',
           'data/spatial/sector_labels.npz','docs/sim_spec_food.md','sentinel/engine/diet.py']
    out=dict(version='task22/1',label='INFERRED diet/contact operators; LITERATURE diet inputs; SYNTHETIC response',
        months=list(MONTHS),sector_depth_medians=medians,consumers=result,assumption_ids=ASSUMPTIONS,
        inputs={p:sha256(ROOT/p) for p in paths},activation_contract={c:{k:acts[c][k] for k in ('enabled','integration_available','sectors')} for c in sorted(acts)})
    out['content_sha256']=hashlib.sha256(json.dumps(out,sort_keys=True,separators=(',',':')).encode()).hexdigest()
    return out

@lru_cache(maxsize=1)
def load_ledger() -> dict:
    """The frozen, committed per-consumer ledger (cached: the file must not change during a run)."""
    return read('data/sim/diet_ledger.json')['consumers']


def sector_diets(ledger: dict, sector: str, month: int) -> dict:
    """Consumer diets with the sector/month resolution merged in."""
    return {c:{**d,**d['resolutions'][sector][str(month)]} if 'resolutions' in d and d['selected'] else d for c,d in ledger.items()}


def prepare_food(ledger: dict, sector: str, leaves: list, parameters: dict) -> tuple:
    """Fixed sparse links in lexical order, with monthly weights and class priors."""
    import numpy as np
    index={c:i for i,c in enumerate(leaves)}
    monthly=[sector_diets(ledger,sector,m) for m in MONTHS]
    links=sorted({(c,p) for diets in monthly for c,d in diets.items() if c in index and d['enabled']
                  and d.get('consumer_integrated',True) for p in d.get('shares',{}) if p in index})
    weights=np.array([[diets[c]['shares'].get(p,0)/diets[c].get('T',1) for c,p in links] for diets in monthly])
    ci=np.array([index[c] for c,p in links],dtype=np.int64);pi=np.array([index[p] for c,p in links],dtype=np.int64)
    sensitivity=np.zeros((len(parameters['member_id']),len(leaves)));tau=np.ones_like(sensitivity)
    for c in sorted({c for c,p in links}):
        cls='fish' if c.startswith('H_') else 'benthic' if c.startswith('G_') else 'zoo'
        sensitivity[:,index[c]]=parameters['s_'+cls];tau[:,index[c]]=parameters['tau_food_'+cls]
    return links,ci,pi,weights,sensitivity,tau
