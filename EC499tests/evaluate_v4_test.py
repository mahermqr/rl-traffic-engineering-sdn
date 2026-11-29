#!/usr/bin/env python3
"""
v4 final step (V4_PROTOCOL.md): ONE evaluation of the frozen D3QN-v4 on the untouched v4 test set.

Test set (fixed before any v4 training): the five fabrics x workload seeds 2041-2045 (25 instances) and
random meshes 21-30 with workload seed 2041 (10 instances), each under the standard (150 flows, 3-7 Mbps)
and the heavy protocol (40 flows, 15-60 Mbps).  Policies: Greedy (Min Cost), D3QN v3 (deployed), D3QN-v4
(models/dqn_router_v4.pth), WSP and LLR (best classical), and the strong sampled-future planner (reference
only, the v4 teacher).  Statistics: per-instance relative cost difference, percentile bootstrap 95 % CI
(10,000 resamples, seed 2026).  "Beats Greedy" requires the fabric CI to exclude zero (decision rule 4).

Refuses to run twice: delete logs/v4_test_results.json only if the protocol is deliberately reopened
(which must then be disclosed).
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

OUT = os.path.join(BASE_DIR, 'logs', 'v4_test_results.json')
FABRICS = ['tree', 'fattree', 'abilene', 'nsfnet', 'spineleaf']
PROTOCOLS = {'standard': ((3.0, 7.0), 150), 'heavy': ((15.0, 60.0), 40)}
POLICIES = ['Greedy (Min Cost)', 'D3QN v3', 'D3QN-v4', 'WSP (Widest Path)', 'LLR (Least Loaded)', 'Strong planner']


def instances():
    from evaluate_unseen_topologies import build_unseen_topologies
    from topology_library import get_topology
    out = []
    for proto in PROTOCOLS:
        for seed in range(2041, 2046):
            for key in FABRICS:
                out.append((proto, 'fabric', key, seed))
        for key, _, _, _ in build_unseen_topologies(10, first_seed=21):
            out.append((proto, 'mesh', key, 2041))
    return out


def evaluate(job):
    proto, kind, key, wseed = job
    import config
    from benchmark_routing_algorithms import generate_flow_specs
    from dqn_router import DQNRoutingAgent
    from evaluate_foresight_headroom import _fresh_state, _place
    from dev_strong_rollout_check import strong_rollout
    from policy_selector import select_dqn_path
    from topology_library import get_topology
    from traditional_routing import least_loaded_routing, widest_shortest_path
    from v4_policy import V4Policy, default_model_path
    if kind == 'fabric':
        g, meta = get_topology(key)
    else:
        from evaluate_unseen_topologies import build_unseen_topologies
        seed = int(key.split('_')[1])
        _, _, g, meta = build_unseen_topologies(1, first_seed=seed)[0]
    demand, count = PROTOCOLS[proto]
    flows = generate_flow_specs(meta.get('edge_nodes', list(g.nodes())), len(g), seed=wseed, count=count, demand_range=demand)
    v3 = DQNRoutingAgent(); v3.load(config.DEFAULT_MODEL_PATH)
    v4 = V4Policy(default_model_path())

    def choose(name, sm, src, dst, cands, mbps):
        if name == 'Greedy (Min Cost)':
            return sm.greedy_min_cost_path(cands, mbps)
        if name == 'D3QN v3':
            return select_dqn_path(v3, sm, src, dst, candidate_paths=cands, demand_mbps=mbps, mode='pure')['path']
        if name == 'D3QN-v4':
            return v4.select(sm, src, dst, candidate_paths=cands, demand_mbps=mbps)['path']
        if name == 'WSP (Widest Path)':
            return widest_shortest_path(sm.graph, src, dst, sm.link_utilization, sm.link_delays, candidate_paths=cands)
        return least_loaded_routing(sm.graph, src, dst, sm.link_utilization, candidate_paths=cands)

    row = {'protocol': proto, 'kind': kind, 'topology': key, 'workload_seed': wseed, 'cost': {}}
    for name in POLICIES[:-1]:
        sm = _fresh_state(key, g, meta)
        costs = []
        for i, (src, dst, mbps, _) in enumerate(flows):
            cands = sm.get_candidate_paths(src, dst, k=4)
            if not cands:
                continue
            costs.append(_place(sm, i, choose(name, sm, src, dst, cands, mbps), flows[i]))
        row['cost'][name] = round(float(np.mean(costs)), 5)
    planner, _ = strong_rollout(key, g, meta, flows, demand, 50_000 + wseed * 10 + (FABRICS.index(key) if kind == 'fabric' else 7),
                                samples=32, horizon=75, top_k=2, t_crit=2.0)
    row['cost']['Strong planner'] = round(planner, 5)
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
            for p in POLICIES:
                if p == 'Greedy (Min Cost)':
                    continue
                gains = [100.0 * (r['cost']['Greedy (Min Cost)'] - r['cost'][p]) / r['cost']['Greedy (Min Cost)'] for r in sub]
                mean, lo, hi = boot(gains)
                block[f'gain_vs_greedy_pct::{p}'] = {'mean': mean, 'ci95': [lo, hi],
                                                     'better': sum(x > 1e-9 for x in gains), 'worse': sum(x < -1e-9 for x in gains)}
            v4_v3 = [100.0 * (r['cost']['D3QN v3'] - r['cost']['D3QN-v4']) / r['cost']['D3QN v3'] for r in sub]
            m, lo, hi = boot(v4_v3)
            block['v4_gain_vs_v3_pct'] = {'mean': m, 'ci95': [lo, hi]}
            summ[f'{proto}/{kind}'] = block
    verdict = {}
    for proto in PROTOCOLS:
        fab = summ[f'{proto}/fabric']['gain_vs_greedy_pct::D3QN-v4']
        verdict[proto] = ('beats Greedy' if fab['ci95'][0] > 0 else 'worse than Greedy' if fab['ci95'][1] < 0
                          else 'tie with Greedy')
    return summ, verdict


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--workers', type=int, default=3)
    a = ap.parse_args()
    if os.path.exists(OUT):
        sys.exit(f"{OUT} exists: the v4 test set has already been evaluated (V4_PROTOCOL.md allows one evaluation).")
    t0 = time.time()
    jobs = instances()
    with Pool(a.workers) as pool:
        rows = pool.map(evaluate, jobs, chunksize=1)
    summ, verdict = summarise(rows)
    import torch
    sel = torch.load(os.path.join(BASE_DIR, 'models', 'dqn_router_v4.pth'), weights_only=False)
    out = {'protocol': 'EC499tests/V4_PROTOCOL.md', 'test_set': {'fabric_workload_seeds': [2041, 2042, 2043, 2044, 2045],
                                                               'mesh_seeds': list(range(21, 31)), 'mesh_workload_seed': 2041},
           'v4_model': {'seed': sel.get('seed'), 'tau': sel.get('tau')},
           'decision_rule_verdict_fabrics': verdict, 'summary': summ, 'rows': rows,
           'runtime_s': round(time.time() - t0, 1)}
    with open(OUT, 'w') as f:
        json.dump(out, f, indent=2)
    print(json.dumps({'verdict': verdict, 'summary': summ}, indent=2))


if __name__ == '__main__':
    main()
