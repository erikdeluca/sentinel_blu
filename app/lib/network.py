"""Food-web graph for the app: the simulated leaves and their feeding edges, read from the data files."""
from functools import lru_cache
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

FEEDING = {'predation', 'grazing', 'filter_feeding', 'detritivory', 'bacterial_uptake', 'within_group_feeding', 'cannibalism'}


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
