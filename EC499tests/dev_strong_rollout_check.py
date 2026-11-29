#!/usr/bin/env python3
"""
v4 development check (V4_PROTOCOL.md): can a *strong* realisable planner beat Greedy (Min Cost)?

Recommended by the v4 literature review before building any new RL method: if a sampled-future rollout
with many common-random-number futures, a horizon longer than a flow's lifetime and a significance test
for deviating from Greedy still ties Greedy, no honest RL gain is to be expected under i.i.d. arrivals;
if it wins, it is the target and the teacher for an improved D3QN.

Development data only: workload seeds 3001+ on the five fabrics (never used as test data, never reported
as a test result).  Futures are drawn from the evaluation workload's own distribution (the deployment
traffic model: uniform pairs, the workload's demand range, 15-30 s lifetimes, arrivals every 0.4 s).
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

from benchmark_routing_algorithms import generate_flow_specs
from evaluate_foresight_headroom import (FABRICS, WORKLOADS, _fresh_state, _greedy_tail, _place, _snapshot,
                                         _test_flow_sampler, run_policy)


def strong_rollout(topo_key, g, meta, flows, demand_range, rng_seed, samples, horizon, top_k, t_crit):
    edge_nodes = list(meta.get('edge_nodes', list(g.nodes())))
    draw = _test_flow_sampler(demand_range)
    rng = np.random.default_rng(rng_seed)
    sm = _fresh_state(topo_key, g, meta)
    costs, deviations = [], 0
    for i, (src, dst, mbps, _) in enumerate(flows):
        cands = sm.get_candidate_paths(src, dst, k=4)
        if not cands:
            continue
        ranked = sorted((list(p) for p in cands if len(p) >= 2), key=lambda p: sm.post_placement_cost(p, mbps))
        greedy_path = ranked[0]
        alts = ranked[1:top_k]
        best_path = greedy_path
        if alts:
            futures = [[draw(rng, edge_nodes) for _ in range(horizon)] for _ in range(samples)]
            scores = {}
            for path in [greedy_path] + alts:
                vals = []
                for fut in futures:
                    trial = _snapshot(sm)
                    imagined = list(flows[:i + 1]) + fut
                    vals.append(_place(trial, i, path, flows[i]) + _greedy_tail(trial, imagined, i + 1))
                scores[tuple(path)] = np.asarray(vals)
            base = scores[tuple(greedy_path)]
            best_adv = 0.0
            for path in alts:
                diff = base - scores[tuple(path)]          # > 0: alternative cheaper on the same future
                se = diff.std(ddof=1) / np.sqrt(len(diff)) if len(diff) > 1 else float('inf')
                if diff.mean() > 0 and se > 0 and diff.mean() / se > t_crit and diff.mean() > best_adv:
                    best_adv, best_path = diff.mean(), path
        if best_path != greedy_path:
            deviations += 1
        costs.append(_place(sm, i, best_path, flows[i]))
    return float(np.mean(costs)), deviations


def one_instance(args):
    workload, topo_key, seed, samples, horizon, top_k, t_crit = args
    from topology_library import get_topology
    demand_range, flow_count = WORKLOADS[workload]
    g, meta = get_topology(topo_key)
    flows = generate_flow_specs(meta.get('edge_nodes', list(g.nodes())), len(g), seed=seed, count=flow_count,
                                demand_range=demand_range)
    t0 = time.time()
    greedy, _ = run_policy(topo_key, g, meta, flows, 'greedy')
    strong, dev = strong_rollout(topo_key, g, meta, flows, demand_range, 50_000 + seed * 10 + FABRICS.index(topo_key),
                                 samples, horizon, top_k, t_crit)
    row = {'workload': workload, 'topology': topo_key, 'seed': seed, 'greedy_cost': round(greedy, 5),
           'strong_rollout_cost': round(strong, 5), 'deviations': dev,
           'gain_pct': round(100.0 * (greedy - strong) / greedy, 4), 'seconds': round(time.time() - t0, 1)}
    print(json.dumps(row), flush=True)
    return row


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--seeds', nargs='+', type=int, default=[3001, 3002, 3003])
    ap.add_argument('--samples', type=int, default=32)
    ap.add_argument('--horizon', type=int, default=75)
    ap.add_argument('--top-k', type=int, default=2)
    ap.add_argument('--t-crit', type=float, default=2.0)
    ap.add_argument('--workers', type=int, default=3)
    ap.add_argument('--workloads', nargs='+', default=['heavy', 'standard'])
    ap.add_argument('--out', default=os.path.join(BASE_DIR, 'logs', 'v4_dev', 'strong_rollout_check.json'))
    a = ap.parse_args()
    jobs = [(w, t, s, a.samples, a.horizon, a.top_k, a.t_crit) for w in a.workloads for t in FABRICS for s in a.seeds]
    with Pool(a.workers) as pool:
        rows = pool.map(one_instance, jobs, chunksize=1)
    summary = {}
    for w in a.workloads:
        gains = [r['gain_pct'] for r in rows if r['workload'] == w]
        boot = np.random.default_rng(2026)
        arr = np.asarray(gains)
        means = arr[boot.integers(0, len(arr), size=(10000, len(arr)))].mean(axis=1)
        summary[w] = {'n': len(gains), 'mean_gain_pct': round(float(arr.mean()), 3),
                      'ci95': [round(float(np.percentile(means, 2.5)), 3), round(float(np.percentile(means, 97.5)), 3)],
                      'better': sum(g > 1e-9 for g in gains), 'worse': sum(g < -1e-9 for g in gains)}
    os.makedirs(os.path.dirname(a.out), exist_ok=True)
    with open(a.out, 'w') as f:
        json.dump({'settings': vars(a), 'summary': summary, 'rows': rows}, f, indent=2)
    print(json.dumps(summary, indent=2))


if __name__ == '__main__':
    main()
