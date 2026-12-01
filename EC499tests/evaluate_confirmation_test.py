#!/usr/bin/env python3
"""
One-shot test of a frozen final-D3QN model on an untouched test set (V4_PROTOCOL.md, amendment 3).

Default (amendment 3a, confirmation): models/dqn_router_v4.pth on workload seeds 2051-2055 x the five fabrics and
random meshes 31-40 (workload seed 2051), standard and heavy protocol; output logs/confirmation_test_results.json.
Amendment 3c (retrained model): --model models/dqn_router_v5.pth --first-seed 2061 --first-mesh 41
--out logs/v5_test_results.json.

Policies: the final D3QN, D3QN (base), Greedy (Min Cost), WSP and LLR. Statistics as in evaluate_v4_test.py:
per-instance relative cost difference to Greedy, percentile bootstrap 95 % CI (10,000 resamples, seed 2026);
"beats Greedy" requires the fabric CI to exclude zero. Refuses to run if the output file exists.
"""
import argparse
import json
import os
import sys
import time
from multiprocessing import Pool

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for sub in ('', 'controller', 'agent', 'topology', 'EC499tests'):
    p = os.path.join(BASE_DIR, sub)
    if p not in sys.path:
        sys.path.insert(0, p)

import numpy as np

FABRICS = ['tree', 'fattree', 'abilene', 'nsfnet', 'spineleaf']
PROTOCOLS = {'standard': ((3.0, 7.0), 150), 'heavy': ((15.0, 60.0), 40)}
POLICIES = ['Greedy (Min Cost)', 'D3QN', 'D3QN (base)', 'WSP (Widest Path)', 'LLR (Least Loaded)']
ARGS = {}


def instances(first_seed, first_mesh):
    from evaluate_unseen_topologies import build_unseen_topologies
    out = []
    for proto in PROTOCOLS:
        for seed in range(first_seed, first_seed + 5):
            for key in FABRICS:
                out.append((proto, 'fabric', key, seed))
        for key, _, _, _ in build_unseen_topologies(10, first_seed=first_mesh):
            out.append((proto, 'mesh', key, first_seed))
    return out


def evaluate(job):
    proto, kind, key, wseed = job
    import config
    from benchmark_routing_algorithms import generate_flow_specs
    from dqn_router import DQNRoutingAgent
    from evaluate_foresight_headroom import _fresh_state, _place
    from policy_selector import select_dqn_path
    from topology_library import get_topology
    from traditional_routing import least_loaded_routing, widest_shortest_path
    from v4_policy import V4Policy
    if kind == 'fabric':
        g, meta = get_topology(key)
    else:
        from evaluate_unseen_topologies import build_unseen_topologies
        _, _, g, meta = build_unseen_topologies(1, first_seed=int(key.split('_')[1]))[0]
    demand, count = PROTOCOLS[proto]
    flows = generate_flow_specs(meta.get('edge_nodes', list(g.nodes())), len(g), seed=wseed, count=count, demand_range=demand)
    base = DQNRoutingAgent()
    base.load(config.DEFAULT_MODEL_PATH)
    final = V4Policy(ARGS['model'])

    def choose(name, sm, src, dst, cands, mbps):
        if name == 'Greedy (Min Cost)':
            return sm.greedy_min_cost_path(cands, mbps)
        if name == 'D3QN':
            return final.select(sm, src, dst, candidate_paths=cands, demand_mbps=mbps)['path']
        if name == 'D3QN (base)':
            return select_dqn_path(base, sm, src, dst, candidate_paths=cands, demand_mbps=mbps, mode='pure')['path']
        if name == 'WSP (Widest Path)':
            return widest_shortest_path(sm.graph, src, dst, sm.link_utilization, sm.link_delays, candidate_paths=cands)
        return least_loaded_routing(sm.graph, src, dst, sm.link_utilization, candidate_paths=cands)

    row = {'protocol': proto, 'kind': kind, 'topology': key, 'workload_seed': wseed, 'cost': {}}
    for name in POLICIES:
        sm = _fresh_state(key, g, meta)
        costs = []
        for i, (src, dst, mbps, _) in enumerate(flows):
            cands = sm.get_candidate_paths(src, dst, k=4)
            if cands:
                costs.append(_place(sm, i, choose(name, sm, src, dst, cands, mbps), flows[i]))
        row['cost'][name] = round(float(np.mean(costs)), 5)
    print(json.dumps(row), flush=True)
    return row


def boot(values, seed=2026, it=10000):
    v = np.asarray(values, dtype=np.float64)
    m = v[np.random.default_rng(seed).integers(0, len(v), size=(it, len(v)))].mean(axis=1)
    return round(float(v.mean()), 3), round(float(np.percentile(m, 2.5)), 3), round(float(np.percentile(m, 97.5)), 3)


def summarise(rows):
    summ = {}
    for proto in PROTOCOLS:
        for kind in ('fabric', 'mesh'):
            sub = [r for r in rows if r['protocol'] == proto and r['kind'] == kind]
            block = {'n': len(sub), 'mean_cost': {p: round(float(np.mean([r['cost'][p] for r in sub])), 4) for p in POLICIES}}
            for p in POLICIES[1:]:
                gains = [100.0 * (r['cost']['Greedy (Min Cost)'] - r['cost'][p]) / r['cost']['Greedy (Min Cost)'] for r in sub]
                mean, lo, hi = boot(gains)
                block[f'gain_vs_greedy_pct::{p}'] = {'mean': mean, 'ci95': [lo, hi], 'better': sum(x > 1e-9 for x in gains),
                                                     'worse': sum(x < -1e-9 for x in gains)}
            summ[f'{proto}/{kind}'] = block
    verdict = {}
    for proto in PROTOCOLS:
        fab = summ[f'{proto}/fabric']['gain_vs_greedy_pct::D3QN']
        verdict[proto] = ('beats Greedy' if fab['ci95'][0] > 0 else 'worse than Greedy' if fab['ci95'][1] < 0
                          else 'tie with Greedy')
    return summ, verdict


def init(args):
    ARGS.update(args)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--model', default=os.path.join(BASE_DIR, 'models', 'dqn_router_v4.pth'))
    ap.add_argument('--first-seed', type=int, default=2051)
    ap.add_argument('--first-mesh', type=int, default=31)
    ap.add_argument('--out', default=os.path.join(BASE_DIR, 'logs', 'confirmation_test_results.json'))
    ap.add_argument('--workers', type=int, default=4)
    a = ap.parse_args()
    if os.path.exists(a.out):
        sys.exit(f"{a.out} exists: this test set has already been evaluated (V4_PROTOCOL.md allows one evaluation).")
    t0 = time.time()
    with Pool(a.workers, initializer=init, initargs=({'model': a.model},)) as pool:
        rows = pool.map(evaluate, instances(a.first_seed, a.first_mesh), chunksize=1)
    summ, verdict = summarise(rows)
    import torch
    ck = torch.load(a.model, weights_only=False)
    out = {'protocol': 'EC499tests/V4_PROTOCOL.md, amendment 3',
           'test_set': {'fabric_workload_seeds': list(range(a.first_seed, a.first_seed + 5)),
                        'mesh_seeds': list(range(a.first_mesh, a.first_mesh + 10)), 'mesh_workload_seed': a.first_seed},
           'model': {'path': os.path.relpath(a.model, BASE_DIR), 'seed': ck.get('seed'), 'tau': ck.get('tau')},
           'decision_rule_verdict_fabrics': verdict, 'summary': summ, 'rows': rows, 'runtime_s': round(time.time() - t0, 1)}
    with open(a.out, 'w') as f:
        json.dump(out, f, indent=2)
    print(json.dumps({'verdict': verdict, 'summary': summ}, indent=2))


if __name__ == '__main__':
    main()
