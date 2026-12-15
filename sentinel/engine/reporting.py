"""Member-wise paired differences and descriptive Spearman sensitivity."""
from pathlib import Path
import numpy as np
import pandas as pd
from scipy.stats import spearmanr
from .modules.hypoxia import PARAMETERS, ZOO_PARAMETERS


def rank_correlations(parameters: dict, metrics: dict, case: str, leaves: list) -> pd.DataFrame:
    """Descriptive member-wise Spearman rank correlations of each input with each metric endpoint.

    Rows are tagged with the reason a correlation is undefined, so a missing value is never a silent zero.
    """
    rows=[];sampled={p.name:p for p in PARAMETERS+ZOO_PARAMETERS}
    for key in list(sampled)+['R0']:
        x=parameters[key]
        inactive=case!='H-OM' and key in ('M','tau_OM','pulse_coordinate')
        # Food sensitivities are not ranked when all food responses are unavailable.
        food_inactive=key in ('s_fish','s_benthic','tau_food_fish','tau_food_benthic') and np.all(metrics['F']==1)
        for metric in ('min_O','hours_below','D','F','r'):
            y=np.asarray(metrics[metric],float)
            if y.ndim==1:y=y[:,None]
            for i in range(y.shape[1]):
                values=y[:,i];constant=len(np.unique(values))<2
                reason=('inactive in case' if inactive else 'food unavailable' if food_inactive else
                        'constant metric' if constant else 'constant input' if len(np.unique(x))<2 else None)
                rho=None if reason else float(spearmanr(x,values).statistic)
                rows.append(dict(parameter=key,metric=metric,endpoint=(leaves[i] if metric in ('D','F','r') else
                    ['2','1','0.5'][i] if metric=='hours_below' else 'sector'),n=len(x),rho=rho,
                    undefined_reason=reason,input_ties=len(x)-len(np.unique(x)),metric_ties=len(x)-len(np.unique(values)),
                    dependent_block='SOD0/alpha_wc/R0' if key in ('SOD0','alpha_wc','R0') else
                        key.split('_',1)[1] if key.startswith(('m_','tau_')) else None,
                    interpretation='descriptive rank correlation; not causal variance fraction'))
    return pd.DataFrame(rows)


def summarize_completed(run_directory: Path) -> None:
    """Retain member paired contrasts before quantiles; write only inside WSL run."""
    from .core import SECTORS
    from .runner import atomic_json
    from .simulation import jsonable
    import json
    path=run_directory;out=path/'paired';out.mkdir(exist_ok=True)
    for a,b in (('H-OM','H-obs'),('H-obs','B0')):
        for sector in SECTORS:
            pa=path/f'{a}_{sector}.npz';pb=path/f'{b}_{sector}.npz'
            if not pa.exists() or not pb.exists():continue
            with np.load(pa) as x,np.load(pb) as y:
                if not np.array_equal(x['member_id'],y['member_id']):raise ValueError('paired member IDs differ')
                delta={key:x[key].astype(float)-y[key].astype(float) for key in x.files if key!='member_id'}
                np.savez_compressed(out/f'{a}_minus_{b}_{sector}.npz',member_id=x['member_id'],**delta)
                atomic_json(out/f'{a}_minus_{b}_{sector}.summary.json',jsonable({key:np.quantile(v,[.05,.25,.5,.75,.95],axis=0) for key,v in delta.items()}))
                with np.load(path/'parameters.npz') as table:
                    p={key:table[key] for key in table.files}
                info=json.loads((path/f'{a}_{sector}.summary.json').read_text())
                rank_correlations(p,delta,a,info['leaves']).to_parquet(out/f'{a}_minus_{b}_{sector}.sensitivity.parquet',index=False)
