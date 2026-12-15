"""Food-web helpers for the dashboard: readable names, prey/predator neighbours, network-derived drivers."""
from functools import lru_cache
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

# Readable names for leaf codes whose node label is just the code (INFERRED from the code and its parent group).
NAMES = {
    'C_BAC': 'Heterotrophic bacteria', 'C_CIL': 'Ciliates', 'C_HDINO': 'Heterotrophic dinoflagellates',
    'C_HNF': 'Heterotrophic nanoflagellates', 'C_MICZ_OTHER': 'Other microzooplankton', 'C_NANO': 'Nanophytoplankton (withheld)',
    'C_NOCT': 'Noctiluca (constraint only)', 'C_PICO': 'Picophytoplankton (Synechococcus)', 'D_DIAT': 'Diatoms',
    'D_DINO': 'Dinoflagellates', 'D_MACRO': 'Macroalgae', 'D_SEAG': 'Seagrasses', 'E_APP': 'Appendicularians',
    'E_CHAET': 'Chaetognaths', 'E_CLAD': 'Cladocerans', 'E_COP': 'Copepods', 'E_DECL': 'Decapod larvae',
    'E_ICHT': 'Fish eggs and larvae', 'E_MEROB': 'Other meroplankton', 'E_MESOZ_OTHER': 'Other mesozooplankton',
    'E_MOLL': 'Mollusc larvae', 'E_THAL': 'Salps and doliolids', 'F_AUR': 'Moon jellyfish', 'F_HYD': 'Hydromedusae',
    'F_MNEM': 'Warty comb jelly (Mnemiopsis)', 'F_RHIZ': 'Barrel jellyfish', 'G_BIV_OTHER': 'Other bivalves',
    'G_BIV_SUS': 'Suspension-feeding bivalves', 'G_CRU_DEP': 'Deposit-feeding crustaceans', 'G_CRU_OTHER': 'Other benthic crustaceans',
    'G_CRU_PRED': 'Predatory benthic crustaceans', 'G_ECH_OTHER': 'Other echinoderms', 'G_ECH_SUS': 'Suspension-feeding echinoderms',
    'G_MYT': 'Mediterranean mussel (farmed)', 'G_OTHER': 'Other benthos', 'G_POLY_OTHER': 'Other polychaetes',
    'G_POLY_PRED': 'Predatory polychaetes', 'G_POLY_SDEP': 'Surface deposit-feeding polychaetes',
    'G_POLY_SSDEP': 'Subsurface deposit-feeding polychaetes', 'G_POLY_SUS': 'Suspension-feeding polychaetes',
    'H_ANCH': 'European anchovy', 'H_DEM': 'Demersal fish', 'H_PRED': 'Piscivorous fish', 'H_SARD': 'European sardine',
    'H_SPEL': 'Other small pelagic fish', 'H_TURS': 'Bottlenose dolphin'}

LAYERS = {'C': 'Microbes & microzooplankton', 'D': 'Primary producers', 'E': 'Mesozooplankton', 'F': 'Gelatinous',
          'G': 'Benthos', 'H': 'Fish & mammals'}

FEEDING = {'predation', 'grazing', 'filter_feeding', 'detritivory', 'bacterial_uptake', 'within_group_feeding', 'cannibalism'}

# Network environmental nodes -> dashboard driver series (MODELLED forcing or SIMULATED bottom O2).
DRIVER_OF_NODE = {'A_O2': ['O2_b', 'above', 'sat_bottom'], 'A_TEMP': ['Tb', 'Ts'], 'A_SAL': ['Sb', 'Ss'],
                  'A_STRAT': ['strat', 'wind']}
DRIVER_LABEL = {'O2_b': 'Bottom O2, simulated (mL/L)', 'above': 'O2 of overlying water (mL/L)',
                'sat_bottom': 'Bottom O2 saturation (mL/L)', 'Tb': 'Bottom temperature (C)', 'Ts': 'Surface temperature (C)',
                'Sb': 'Bottom salinity', 'Ss': 'Surface salinity', 'strat': 'Stratification (density difference, kg/m3)',
                'wind': 'Wind speed (m/s)'}


def name(leaf):
    return NAMES.get(leaf, leaf)


@lru_cache(maxsize=1)
def graph():
    nodes = {n['id']: n for n in json.loads((ROOT / 'data/nodes.json').read_text())['nodes']}
    edges = json.loads((ROOT / 'data/edges.json').read_text())['edges']
    leaves = [k for k, n in nodes.items() if n['sim_role'] == 'leaf']

    def expand(node):  # aggregate -> its leaf descendants
        n = nodes.get(node)
        if n is None:
            return []
        if n['sim_role'] == 'leaf':
            return [node]
        return [leaf for c in n.get('children') or [] for leaf in expand(c)]
    prey = {leaf: set() for leaf in leaves}
    predators = {leaf: set() for leaf in leaves}
    stress = {leaf: set() for leaf in leaves}
    feed_edges = []
    for e in edges:
        if e['interaction_type'] in FEEDING:
            for s in expand(e['source']):
                for t in expand(e['target']):
                    if s != t:
                        prey[t].add(s); predators[s].add(t)
                        feed_edges.append((s, t, e['status']))
        elif e['interaction_type'] == 'environmental_stress':
            for t in expand(e['target']):
                stress[t].add(e['source'])
    # Upstream environmental chain (e.g. A_STRAT -> A_O2, A_TEMP -> A_O2).
    upstream = {}
    for e in edges:
        if e['interaction_type'] == 'environmental_stress' and e['target'] in nodes and nodes[e['target']]['sim_role'] != 'leaf':
            upstream.setdefault(e['target'], set()).add(e['source'])
    return dict(nodes=nodes, leaves=leaves, prey=prey, predators=predators, stress=stress, upstream=upstream, feed_edges=feed_edges)


def neighbours(selected):
    g = graph()
    out = set()
    for s in selected:
        out |= g['prey'].get(s, set()) | g['predators'].get(s, set())
    return sorted(out - set(selected))


def path_to(selected, target, max_hops=3):
    """Shortest feeding path (either direction) from any selected species to target, as names."""
    g = graph()
    adj = {k: g['prey'][k] | g['predators'][k] for k in g['leaves']}
    frontier = [[s] for s in selected if s in adj]
    seen = set(selected)
    for _ in range(max_hops):
        nxt = []
        for p in frontier:
            for nb in adj[p[-1]]:
                if nb == target:
                    return p + [nb]
                if nb not in seen:
                    seen.add(nb); nxt.append(p + [nb])
        frontier = nxt
    return None


def drivers_for(selected, o2_responsive):
    """Driver series relevant to the selected species, from network stress edges, then engine responses."""
    g = graph()
    reasons = {}
    for s in selected:
        for env in sorted(g['stress'].get(s, ())):
            for up in [env] + sorted(g['upstream'].get(env, ())):
                for d in DRIVER_OF_NODE.get(up, []):
                    reasons.setdefault(d, f'network: {up} affects {name(s)}' if up == env else f'network: {up} -> {env} -> {name(s)}')
        if s in o2_responsive:
            for d in DRIVER_OF_NODE['A_O2'] + ['Tb', 'strat']:
                reasons.setdefault(d, f'engine: oxygen hazard response of {name(s)}')
    if not reasons:
        for d in ('Ts', 'Ss', 'wind'):
            reasons[d] = 'no direct stressor in the network; surface conditions shown'
    order = ['O2_b', 'above', 'sat_bottom', 'Tb', 'strat', 'wind', 'Ts', 'Sb', 'Ss']
    return [(d, reasons[d]) for d in order if d in reasons]
