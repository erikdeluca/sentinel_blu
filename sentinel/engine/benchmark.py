"""Synthetic workload benchmark, explicitly NOT the hypoxia pilot/resource gate."""
import argparse
import json
from pathlib import Path
import threading
import time
import psutil
import numpy as np
from .core import CASES,SECTORS,active_leaves
from .forcing import SectorForcing,saturation,spatial_preflight
from .parameters import member_table
from .simulation import simulate,summary
from .runner import execute_tasks,run_path,atomic_json,_task,current_input_hashes
from . import resources


def fixture_forcing(days: int = 122) -> SectorForcing:
    """Flat 20 C / 35 PSU forcing: timing and memory only, never a scientific input."""
    n=days*24;temp=np.full(n,20.);sal=np.full(n,35.);sat=np.full(n,float(saturation(20,35)))
    f=SectorForcing(temp,sal,temp.copy(),sal.copy(),sat,sat.copy(),np.full(n,3.),3.,30000.,10000.,
                    dict(fixture=True,label='SYNTHETIC BENCHMARK ONLY; NOT GULF FORCING'))
    return f

def benchmark_task(task: tuple) -> dict:
    """Run one synthetic task and write its outputs; the worker kernel of the synthetic sweep."""
    case,sector,path=task;p,_=member_table(500);f=fixture_forcing()
    if case=='B0':f.spinup=fixture_forcing(365)
    t=time.perf_counter();r=simulate(case,sector,f,p,active_leaves(sector))
    output=Path(path)/f'{case}_{sector}.npz'
    with output.open('wb') as stream:np.savez_compressed(stream,member_id=p['member_id'],**r['metrics'])
    atomic_json(output.with_suffix('.summary.json'),summary(r))
    return dict(case=case,sector=sector,wall_seconds=time.perf_counter()-t)


def cgroup_values() -> dict:
    """Live cgroup v2 memory/CPU file values for this process (None where unavailable)."""
    path=None
    for line in Path('/proc/self/cgroup').read_text().splitlines():
        if line.startswith('0::'):path=Path('/sys/fs/cgroup')/line[3:].lstrip('/')
    values={}
    if path:
        for name in ('memory.max','memory.peak','memory.swap.max','cpu.max'):
            try:values[name]=(path/name).read_text().strip()
            except OSError:values[name]=None
    return values


def main() -> int:
    """Run the workload sweep inside the configured cgroup scope and record peak memory."""
    parser=argparse.ArgumentParser();parser.add_argument('--workers',type=int,required=True);parser.add_argument('--run-id',required=True)
    parser.add_argument('--real-forcing',action='store_true')
    a=parser.parse_args();path=run_path(a.run_id);path.mkdir(parents=True,exist_ok=True)
    if a.real_forcing:
        report=spatial_preflight();atomic_json(path/'preflight.json',report)
        if report['errors']:
            atomic_json(path/'benchmark.json',dict(kind='real-forcing full pilot',status='blocked/forcing_gate',workers=a.workers,errors=report['errors']))
            print('Real-forcing benchmark blocked by mandatory spatial gate');return 2
        atomic_json(path/'manifest.json',dict(input_hashes=current_input_hashes(),a_sh={s:r['a_sh'] for s,r in report['sectors'].items()}))
        parameters,metadata=member_table(500)
        np.savez_compressed(path/'parameters.npz',**parameters)
    cg=cgroup_values();budget=resources.budget()
    mismatches=resources.cgroup_mismatches(cg,budget)
    if mismatches:
        raise RuntimeError(f'required cgroup memory limits absent ({resources.describe(budget)}): {mismatches}')
    peak=[0];stop=threading.Event();parent=psutil.Process()
    def monitor():
        while not stop.is_set():
            total=0
            for process in [parent]+parent.children(recursive=True):
                try:total+=process.memory_info().rss
                except psutil.Error:pass
            peak[0]=max(peak[0],total);stop.wait(.05)
    thread=threading.Thread(target=monitor,daemon=True);thread.start();start=time.perf_counter()
    failure=None;results=[]
    try:
        tasks=[(case,sector,str(path)) for case in CASES for sector in SECTORS]
        if a.real_forcing:
            tasks=[(case,sector,str(path),500,20261213,True,None) for case in CASES for sector in SECTORS]
        results=execute_tasks(tasks,a.workers,path,_task if a.real_forcing else benchmark_task)
    except Exception as exc:
        failure=dict(type=type(exc).__name__,message=str(exc),report=getattr(exc,'report',None))
    finally:stop.set();thread.join()
    elapsed=time.perf_counter()-start;cg=cgroup_values()
    result=dict(kind='real-forcing full pilot' if a.real_forcing else 'synthetic workload only; real-forcing pilot blocked',
        input_hashes=current_input_hashes(),status='passed',workers=a.workers,wall_seconds=elapsed,
        peak_aggregate_rss_bytes=peak[0],cgroup=cg,task_count=len(results) if failure is None else len(list(path.glob('*.done.json'))),members_per_sector=500,failure=failure,
        sector_members_per_second=10500/elapsed,peak_below_80_percent=int(cg['memory.peak'])<budget['admissible_peak_bytes'],
        budget=budget,task_timings=results)
    result['sector_members_per_second']=result['task_count']*500/elapsed
    if failure:result['status']='failed/execution'
    if not result['peak_below_80_percent']:result['status']='failed/resource_gate'
    atomic_json(path/'benchmark.json',result)
    print(json.dumps({k:v for k,v in result.items() if k not in ('input_hashes','task_timings')}))
    return 0
