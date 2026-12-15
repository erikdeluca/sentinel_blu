"""Resource-controlled, atomic, resumable (case, sector) task executor."""
import argparse
from concurrent.futures import ProcessPoolExecutor, wait, FIRST_COMPLETED
import sys
import fcntl
import json
import multiprocessing as mp
import os
from pathlib import Path
import time
from typing import Any, Callable, Iterable
import psutil
import numpy as np
from .core import ROOT,CASES,SECTORS,active_leaves,sha256
from .forcing import load_sector,spatial_preflight,ForcingGateError
from .parameters import member_table
from .simulation import simulate,summary,paired_difference,jsonable
from .interventions import OXY
from . import resources

RUN_ROOT=Path(os.environ.get('SENTINEL_TASK22_ROOT',str(Path.home()/'sentinel_runs')))
OUTPUT_BUDGET=5_000_000_000
THREAD_ENV=('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS')

def run_path(run_id: str) -> Path:
    """Resolve a run identifier to a directory directly below RUN_ROOT.

    Only a single safe path component is accepted, so a run can never write outside the run root.
    """
    if not run_id or Path(run_id).name!=run_id or run_id in ('.','..'):
        raise ValueError('run_id must be a single safe path component')
    path=RUN_ROOT/run_id
    if not path.resolve().is_relative_to(RUN_ROOT.resolve()):raise ValueError('run path escapes WSL root')
    return path

def pressure_ok() -> bool:
    """True when free memory and the kernel memory-pressure average allow another task."""
    try:
        line=Path('/proc/pressure/memory').read_text().splitlines()[0]
        pressure=float(dict(s.split('=') for s in line.split()[1:])['avg10'])
    except (OSError,ValueError,KeyError):
        pressure=0
    return psutil.virtual_memory().available>=1_500_000_000 and pressure<10

def atomic_json(path: Path, value: Any) -> None:
    """Write JSON through a temporary sibling, so readers never see a partial file."""
    tmp=path.with_suffix(path.suffix+'.tmp'); tmp.write_text(json.dumps(value,sort_keys=True,allow_nan=False));tmp.replace(path)

def task_seed_key(case: str, sector: str, root_seed: int) -> dict[str, Any]:
    """Record the spawn key that locates a task's member block, for later auditing."""
    runtime=np.random.SeedSequence(root_seed).spawn(2)[1]
    task=runtime.spawn(len(CASES)*len(SECTORS))[CASES.index(case)*len(SECTORS)+SECTORS.index(sector)].spawn(1)[0]
    return dict(root_seed=root_seed,namespace='runtime_tasks/case/sector/member_block',spawn_key=list(task.spawn_key))


def _task(task):
    case,sector,run_dir,n,root_seed,temperature_correction,intervention=task
    p,meta=member_table(n,root_seed)
    forcing=load_sector(sector,case)
    device=OXY(**intervention) if intervention and intervention['sector']==sector else None
    result=simulate(case,sector,forcing,p,active_leaves(sector),temperature_correction=temperature_correction,device=device)
    path=Path(run_dir)/f'{case}_{sector}.npz'
    tmp=path.with_suffix('.tmp')
    with tmp.open('wb') as stream:
        np.savez_compressed(stream,member_id=p['member_id'],**result['metrics'])
    tmp.replace(path)
    summary_path=path.with_suffix('.summary.json');atomic_json(summary_path,summary(result))
    from .reporting import rank_correlations
    rank_correlations(p,result['metrics'],case,result['leaves']).to_parquet(path.with_suffix('.sensitivity.parquet'),index=False)
    if 'selected_daily' in result:
        np.savez_compressed(path.with_suffix('.selected.npz'),member_ids=result['selected_member_ids'],**result['selected_daily'])
    if device:
        control=simulate(case,sector,forcing,p,active_leaves(sector),temperature_correction=temperature_correction,device=device,device_control=True)
        np.savez_compressed(path.with_suffix('.control.npz'),member_id=p['member_id'],**control['metrics'])
        paired=paired_difference(result,control)
        np.savez_compressed(path.with_suffix('.paired.npz'),member_id=p['member_id'],**paired)
        atomic_json(path.with_suffix('.paired.summary.json'),jsonable({k:np.quantile(v,[.05,.25,.5,.75,.95],axis=0) for k,v in paired.items()}))
    # Completion marker last; incomplete outputs are replaced on resume.
    artifacts={f.name:sha256(f) for f in path.parent.glob(path.stem+'.*') if not f.name.endswith(('.tmp','.done.json'))}
    atomic_json(path.with_suffix('.done.json'),dict(case=case,sector=sector,n_members=n,
        artifacts=artifacts,task_seed_key=task_seed_key(case,sector,root_seed)))
    return case,sector

def execute_tasks(tasks: Iterable[tuple], workers: int, output_dir: Path, worker: Callable[[tuple], tuple] = _task) -> list[tuple]:
    """Bound in-flight work and honor memory pressure for any task kernel."""
    completed=[]
    with ProcessPoolExecutor(max_workers=workers,mp_context=mp.get_context('forkserver'),max_tasks_per_child=4) as pool:
        pending={};todo=iter(tasks);exhausted=False
        while pending or not exhausted:
            while len(pending)<workers and not exhausted and pressure_ok():
                try:task=next(todo)
                except StopIteration:exhausted=True;break
                if sum(f.stat().st_size for f in output_dir.rglob('*') if f.is_file())>OUTPUT_BUDGET:
                    raise RuntimeError('output budget exceeded')
                pending[pool.submit(worker,task)]=task
            if not pending and not exhausted:
                time.sleep(1);continue
            if pending:
                done,_=wait(pending,timeout=1,return_when=FIRST_COMPLETED)
                for f in done:
                    completed.append(f.result());del pending[f]
    return completed


def current_input_hashes() -> dict[str, str]:
    """SHA-256 of every evidence, configuration and code file a run depends on."""
    paths=[ROOT/f for f in ('config/activation_manifest.json','config/simulation_parameters.json','config/food_selection.json',
        'data/sim/diet_ledger.json','docs/sim_spec_food.md','data/diet_coverage.json','data/edges.json','data/nodes.json','data/sim_pathways.json','data/network_v2_references.json',
        'data/spatial/sector_labels.npz','data/spatial/forcing_support.json','docs/sim_spec_hypoxia.md',
        'data/raw/openmeteo/era5_hourly_central_gulf.json')]
    paths+=[ROOT/'scripts'/name for name in ('run_ensemble.py','run_ensemble.sh','build_diet_ledger.py','task22_gates.py','task22_prewarm.py')]
    # #3 moved the dashboards into this app/: input hashes recorded by older gates predate these files.
    paths+=list((ROOT/'app').rglob('*.py'))
    paths+=list((ROOT/'sentinel').rglob('*.py'))+list((ROOT/'data/raw/copernicus').glob('*.nc'))
    return {str(f.relative_to(ROOT)):sha256(f) for f in paths}


def _run_locked(run_id,n=500,workers=12,cases=CASES,sectors=SECTORS,root_seed=20261213,temperature_correction=True,intervention=None):
    # Upper worker bound is the resource gate's admitted counts (checked below), not a fixed number.
    if workers<1 or workers>resources.MAX_USEFUL_WORKERS or n<1 or n>500 or not set(cases)<=set(CASES) or not set(sectors)<=set(SECTORS):
        raise ValueError('invalid runner configuration')
    path=run_path(run_id);path.mkdir(parents=True,exist_ok=True)
    p,metadata=member_table(n,root_seed)
    manifest=dict(version='task19/v1',cases=list(cases),sectors=list(sectors),n=n,root_seed=root_seed,
                  temperature_correction=temperature_correction,intervention=intervention,parameters=metadata,
                  input_hashes=current_input_hashes())
    manifest['versions']={'python':sys.version,'numpy':np.__version__}
    manifest=json.loads(json.dumps(manifest))
    report=spatial_preflight(sectors)
    manifest['a_sh']={s:r['a_sh'] for s,r in report['sectors'].items()}
    saved=path/'manifest.json'
    if saved.exists() and json.loads(saved.read_text())!=manifest:
        raise ValueError('resume manifest mismatch; choose a fresh run_id')
    atomic_json(saved,manifest)
    if not (path/'parameters.npz').exists():np.savez_compressed(path/'parameters.npz',**p)
    report=spatial_preflight(sectors);atomic_json(path/'preflight.json',report)
    if report['errors']:raise ForcingGateError(report)
    gate_path=Path(os.environ.get('SENTINEL_TASK22_ROOT',str(RUN_ROOT)))/'real_pilot_resource_gate.json'
    if not gate_path.exists():
        raise RuntimeError('real-forcing benchmark resource gate missing; synthetic benchmark cannot authorise production integration')
    gate=json.loads(gate_path.read_text())
    # Gates written before the configurable budget carry no cap: they were benchmarked at the legacy 5 GiB.
    gate_cap=gate.get('memory_max_bytes',resources.LEGACY['memory_max_bytes'])
    admissible=gate.get('admissible_peak_bytes',resources.ADMISSIBLE_FRACTION*gate_cap)
    if gate.get('kind')!='real-forcing full pilot' or gate.get('status')!='passed' or gate.get('peak_memory_bytes',float('inf'))>=admissible:
        raise RuntimeError('real-forcing benchmark resource gate failed')
    if workers not in gate.get('eligible_worker_counts',[gate.get('workers_selected')]):
        raise RuntimeError('requested worker count was not admitted by the real resource benchmark')
    budget=resources.budget()
    if budget['memory_max_bytes']!=gate_cap:
        raise RuntimeError(f"resource gate was benchmarked with a {gate_cap/resources.GIB:g} GiB cap but the current budget is "
                           f"{budget['memory_max_bytes']/resources.GIB:g} GiB (SENTINEL_MEMORY_MAX_GIB); rebenchmark or restore the cap")
    from .benchmark import cgroup_values
    live=resources.cgroup_mismatches(cgroup_values(),dict(budget,memory_max_bytes=gate_cap),keys=('memory.max',))
    if live:
        raise RuntimeError(f'live cgroup memory cap differs from the resource gate ({live}); run inside the capped scope (scripts/run_portable.sh run)')
    if gate.get('input_hashes')!=manifest['input_hashes']:
        raise RuntimeError('resource benchmark input/version mismatch; rebenchmark required')
    tasks=[];completed=[]
    for case in cases:
        for sector in sectors:
            name=path/f'{case}_{sector}'
            done=Path(str(name)+'.done.json')
            if done.exists():
                d=json.loads(done.read_text())
                if d.get('artifacts') and all((path/f).exists() and digest==sha256(path/f) for f,digest in d['artifacts'].items()):
                    completed.append((case,sector));continue
            tasks.append((case,sector,str(path),n,root_seed,temperature_correction,intervention))
    # Longest first: B0 has 730 oxygen-only spin-up days.
    tasks.sort(key=lambda t:(t[0]!='B0',-int(t[1][1:])))
    for name in THREAD_ENV:os.environ[name]='1'
    started=time.perf_counter()
    completed.extend(execute_tasks(tasks,workers,path))
    from .reporting import summarize_completed
    summarize_completed(path)
    atomic_json(path/'completed.json',dict(tasks=completed,wall_seconds=time.perf_counter()-started,workers=workers))
    return completed

def run(run_id: str, n: int = 500, workers: int = 12, cases: tuple = CASES, sectors: tuple = SECTORS,
        root_seed: int = 20261213, temperature_correction: bool = True, intervention: dict | None = None) -> list[tuple[str, str]]:
    """Execute (or resume) one locked run; returns the completed (case, sector) tasks."""
    path=run_path(run_id);path.mkdir(parents=True,exist_ok=True)
    with (path/'.lock').open('a') as lock:
        try:fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError as exc:raise RuntimeError('run already active; duplicate dispatch refused') from exc
        return _run_locked(run_id,n,workers,cases,sectors,root_seed,temperature_correction,intervention)


def main() -> int:
    """Command line entry point: preflight-only mode or a full run; returns the process exit code."""
    parser=argparse.ArgumentParser();parser.add_argument('--run-id',required=True);parser.add_argument('--workers',type=int,default=12)
    parser.add_argument('--members',type=int,default=500);parser.add_argument('--preflight-only',action='store_true')
    parser.add_argument('--temperature-correction-off',action='store_true')
    parser.add_argument('--oxy-example',action='store_true')
    a=parser.parse_args()
    if a.preflight_only:
        p=run_path(a.run_id);p.mkdir(parents=True,exist_ok=True);r=spatial_preflight();atomic_json(p/'preflight.json',r)
        print(json.dumps(r));return 2 if r['errors'] else 0
    try:run(a.run_id,a.members,a.workers,temperature_correction=not a.temperature_correction_off,
            intervention=dict(sector='S6',mechanism='AIR',area_ha=1.) if a.oxy_example else None)
    except ForcingGateError as e:
        print(str(e));return 2
    return 0

if __name__=='__main__':raise SystemExit(main())
