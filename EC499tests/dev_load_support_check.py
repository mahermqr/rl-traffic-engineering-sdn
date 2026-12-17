#!/usr/bin/env python3
"""Development check: does the final D3QN help or hurt when the network does NOT start congested?

All training, validation and test workloads of the queue model start with half of the core at 90 % load, so every
planner-labelled training state has a network peak utilisation of at least 0.9. Here the same workloads (development
seeds 3001-3005, never test data) start at lighter loads, and Greedy is compared with the final model without a guard
and with two guards derived only from the training data:
  peak : override Greedy only if the network peak utilisation is inside the training range
  box  : override Greedy only if every feature of the state is inside the training range
Output: logs/v4_dev/load_support_check.json
"""
import glob
import json
import os
import sys
from multiprocessing import Pool

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for sub in ('', 'controller', 'agent', 'topology', 'EC499tests'):
    sys.path.insert(0, os.path.join(BASE, sub))
import numpy as np  # noqa: E402
import torch  # noqa: E402
from benchmark_routing_algorithms import generate_flow_specs  # noqa: E402
from evaluate_foresight_headroom import FABRICS, WORKLOADS, _place  # noqa: E402
from state_manager import StateManager  # noqa: E402
from topology_library import get_topology  # noqa: E402
from v4_policy import V4Policy, default_model_path  # noqa: E402

LOADS = [0.0, 0.3, 0.6, 0.9]     # starting utilisation of the jammed core half; 0 = idle network
SEEDS = [3001, 3002, 3003, 3004, 3005]


def training_range():
    """Per-feature min and max over the planner-labelled training states (existing candidates only)."""
    lo, hi = np.full(22, np.inf), np.full(22, -np.inf)
    for f in glob.glob(os.path.join(BASE, 'logs', 'v4_dev', 'planner_data', '*.jsonl')):
        for r in json.loads(open(f).readline())['records']:
            x, ok = np.array(r['state']), np.ones(22, bool)
            for block in range(5):
                ok[4 * block + r['n']:4 * block + 4] = False
            lo[ok], hi[ok] = np.minimum(lo, x)[ok], np.maximum(hi, x)[ok]
    return lo, hi


def episode(job):
    torch.set_num_threads(1)
    fabric, workload, seed, load = job
    lo, hi = training_range()
    pol = V4Policy(default_model_path(), **({'guard': False} if 'guard' in V4Policy.__init__.__code__.co_varnames else {}))
    demand, count = WORKLOADS[workload]
    g, meta = get_topology(fabric)
    flows = generate_flow_specs(list(meta['edge_nodes']), len(g), seed=seed, count=count, demand_range=demand)
    out = {}
    for rule in ('greedy', 'none', 'peak', 'box'):
        sm = StateManager()
        sm.set_topology(fabric, g, meta)
        if load > 0:
            sm.inject_core_congestion(utilization=load, core_nodes=meta['core_nodes'])
        else:
            for e in sm.graph.edges():
                sm.link_utilization[e] = 0.0
                sm._recalculate_link_metrics(e)
        costs, over = [], 0
        for i, (src, dst, mbps, _) in enumerate(flows):
            cands = [list(p) for p in sm.get_candidate_paths(src, dst, k=4) if len(p) > 1]
            if not cands:
                continue
            path = sm.greedy_min_cost_path(cands, mbps)
            if rule != 'greedy':
                d = pol.select(sm, src, dst, candidate_paths=cands, demand_mbps=mbps)
                x, n = np.array(d['state']), len(cands)
                ok = np.ones(22, bool)
                for b in range(5):
                    ok[4 * b + n:4 * b + 4] = False
                inside = (rule == 'none' or (rule == 'peak' and x[20] >= lo[20] - 1e-6)
                          or (rule == 'box' and bool(np.all((x >= lo - 1e-6)[ok] & (x <= hi + 1e-6)[ok]))))
                if inside and d['deviated']:
                    path, over = d['path'], over + 1
            costs.append(_place(sm, i, path, flows[i]))
        out[rule] = (float(np.mean(costs)), over)
    return job, out


def main():
    jobs = [(f, w, s, l) for l in LOADS for w in ('standard', 'heavy') for f in FABRICS for s in SEEDS]
    with Pool(3) as p:
        res = p.map(episode, jobs, chunksize=2)
    lo, hi = training_range()
    out = {'training_range': {'min': lo.tolist(), 'max': hi.tolist()}, 'seeds': SEEDS, 'rows': [], 'summary': {}}
    rng = np.random.default_rng(2026)
    for (f, w, s, l), r in res:
        out['rows'].append({'fabric': f, 'workload': w, 'seed': s, 'load': l, **{k: v[0] for k, v in r.items()},
                            **{'overrides_' + k: v[1] for k, v in r.items() if k != 'greedy'}})
    print('gain over Greedy in % (positive = cheaper) [95 % CI], overrides per episode')
    for l in LOADS:
        for w in ('standard', 'heavy'):
            R = [x for x in out['rows'] if x['load'] == l and x['workload'] == w]
            for k in ('none', 'peak', 'box'):
                v = np.array([100 * (x['greedy'] - x[k]) / x['greedy'] for x in R])
                b = v[rng.integers(0, len(v), (10000, len(v)))].mean(1)
                e = {'mean': float(v.mean()), 'ci95': [float(q) for q in np.percentile(b, [2.5, 97.5])],
                     'overrides': float(np.mean([x['overrides_' + k] for x in R]))}
                out['summary'][f'{l}/{w}/{k}'] = e
                print(f"load {l:.1f} {w:9s} {k:5s} {e['mean']:+7.2f} [{e['ci95'][0]:+.2f}, {e['ci95'][1]:+.2f}]  {e['overrides']:.1f}")
    json.dump(out, open(os.path.join(BASE, 'logs', 'v4_dev', 'load_support_check.json'), 'w'), indent=1)


if __name__ == '__main__':
    main()
