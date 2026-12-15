"""Immutable evidence inputs, activation and conservative diet selection."""
from pathlib import Path
import hashlib
import json
from typing import Any
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
SECTORS = tuple(f'S{i}' for i in range(1, 8))
CASES = ('B0', 'H-obs', 'H-OM')

def read(path: str) -> Any:
    """Load one JSON evidence/configuration file relative to the repository root."""
    return json.loads((ROOT / path).read_text())

def sha256(path) -> str:
    """SHA-256 of a file, read in chunks so large inputs stay cheap."""
    digest=hashlib.sha256()
    with Path(path).open('rb') as stream:
        for chunk in iter(lambda:stream.read(1024*1024),b''):digest.update(chunk)
    return digest.hexdigest()

def activation_manifest() -> dict:
    """Rebuild the leaf activation manifest from ``data/nodes.json``.

    Kept as the audited generator of ``config/activation_manifest.json``; runs read the
    committed file through :func:`active_leaves`, never this function.
    """
    from .modules.hypoxia import LEAF_BLOCK
    rows = []
    for node in read('data/nodes.json')['nodes']:
        if node['sim_role'] != 'leaf':
            continue
        status = node['activation']['status']
        enabled = status in ('R', 'P') or node['id'] == 'C_HDINO'
        synthetic = status == 'P'
        sectors = list(SECTORS)
        if node['id'] == 'D_SEAG':
            sectors = ['S5', 'S7']
        if node['id'] == 'D_MACRO':
            sectors = ['S1', 'S2', 'S3', 'S4', 'S5', 'S7']
        rows.append(dict(leaf=node['id'], enabled=enabled,
            role='constraint' if node['id']=='C_NOCT' else 'state' if enabled else 'withheld',
            reference_ids=node['activation']['usable_reference_ids'] if not synthetic else [],
            integration_available=enabled and (synthetic or bool(node['activation']['usable_reference_ids'])),
            unavailable_reason='Zero/missing compatible positive native reference; no epsilon or synthetic R baseline authorised' if enabled and not synthetic and not node['activation']['usable_reference_ids'] else None,
            baseline=1 if synthetic else None,
            basis='dimensionless flat reference index; no absolute magnitude' if synthetic else node['state_basis'],
            seasonality='flat SYNTHETIC' if synthetic else 'native reference support',
            label='SYNTHETIC' if synthetic else 'OBSERVED; cross-sector extrapolation SYNTHETIC',
            sectors=sectors, assumption_ids=['A-REF1'] if synthetic else ['A-EXP1'],
            reason='A-NOC2: C_HDINO owns active R-N state' if node['id']=='C_NOCT' else
                   'A-TX3: withheld' if not enabled else 'Task 19 activation; native support retained',
            hypoxia_excluded=node['id']=='G_MYT',
            direct_response_enabled=node['id'] in LEAF_BLOCK,
            direct_scope_reason=None if node['id'] in LEAF_BLOCK else 'No direct oxygen response enabled under hypoxia 0.2; G_MYT contact/reference excluded'))
    return dict(version='task19/0.1', currency='A', leaves=rows,
                assumptions={'A-REF1':'Flat positive index reference=1; not density, biomass or carbon',
                             'A-EXP1':'Native C1/Miramare references borrowed as relative baselines across sectors; no local observations invented',
                             'A-NOC2':'C_HDINO active; C_NOCT constraint only'},
                inputs={p:sha256(ROOT/p) for p in ('data/nodes.json','data/network_v2_references.json','docs/pending_references.md')})

def active_leaves(sector: str) -> list[str]:
    """Enabled, integrated leaf IDs present in ``sector``, in manifest order."""
    return [r['leaf'] for r in read('config/activation_manifest.json')['leaves']
            if r['enabled'] and r['integration_available'] and sector in r['sectors']]

def select_diets() -> dict:
    """Return the frozen, committed Task 22 diet selection (regenerate with ``diet.build_ledger``)."""
    from .diet import load_ledger
    return load_ledger()


def evidence_diet_ledger() -> dict:
    """Compatibility name for the frozen Task 22 ledger."""
    return select_diets()


def food_indices(D: np.ndarray, F: np.ndarray, leaves: list, ledger: dict) -> tuple[np.ndarray, dict]:
    """Food-pressure index per consumer: shares lost to each present prey, never rescaled."""
    snapshot=D*F;index={name:i for i,name in enumerate(leaves)}
    P=np.ones_like(D);contributions={}
    for consumer,diet in sorted(ledger.items()):
        if consumer not in index or not diet['enabled'] or not diet.get('consumer_integrated',True):continue
        loss=np.zeros(len(D));terms={}
        for prey,w in sorted(diet.get('shares',{}).items()):
            if prey not in index:
                # Explicit fixture/subset run: absent shares are held at 1, never rescaled.
                continue
            term=w*(1-snapshot[:,index[prey]])/diet.get('T',1.)
            terms[prey]=term;loss+=term
        P[:,index[consumer]]=1-loss
        contributions[consumer]=terms
    return P,contributions


def food_step(D: np.ndarray, F: np.ndarray, leaves: list, ledger: dict, parameters: dict,
              return_diagnostics: bool = False):
    """One daily lagged food step; optionally also return the indices and per-link terms."""
    P,terms=food_indices(D,F,leaves,ledger);out=F.copy();index={n:i for i,n in enumerate(leaves)}
    for consumer,diet in sorted(ledger.items()):
        if consumer not in index or not diet['enabled'] or not diet.get('consumer_integrated',True):continue
        cls='fish' if consumer.startswith('H_') else 'benthic' if consumer.startswith('G_') else 'zoo'
        i=index[consumer];target=1-parameters['s_'+cls]*(1-P[:,i])
        out[:,i]=np.minimum(F[:,i],target+(F[:,i]-target)*np.exp(-1/parameters['tau_food_'+cls]))
    return (out,P,terms) if return_diagnostics else out
