#!/usr/bin/env python3
"""
v4 step 1 (V4_PROTOCOL.md): generate training data from the strong sampled-future planner.

For every routing decision along a planner-driven episode it records
  * the 22-feature D3QN state of the arriving flow (same features, same candidate order),
  * which candidate Greedy (Min Cost) would take,
  * for every candidate, the planner's estimate of its advantage over Greedy's choice:
    mean over M common-random-number futures of [cost(greedy branch) - cost(candidate branch)],
    each branch = place the flow, then route H imagined flows with Greedy (positive = better than Greedy),
    plus the standard error of that mean.
The improved D3QN (v4) is trained on these targets (approximate policy iteration with Greedy as the
base policy), so it can make the planner's decisions in one forward pass.

Data: TRAINING ONLY - the five reference fabrics (already in the v3 training distribution) and random
meshes with topology seeds >= 200000, workloads with seeds 5001+ (never validation 7, never test).
Futures are drawn from the deployment workload distributions (standard 3-7 Mbps / 150 flows, heavy
15-60 Mbps / 40 flows; uniform pairs, 15-30 s lifetimes, arrivals every 0.4 s).
Output: one JSON line per instance in logs/v4_dev/planner_data/*.jsonl (written as instances finish).
"""
import argparse
import json
import os
import random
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
                                         _test_flow_sampler)

OUT_DIR = os.path.join(BASE_DIR, 'logs', 'v4_dev', 'planner_data')


def _topology(kind, idx):
    from topology_library import build_random_topology, get_topology
    if kind == 'fabric':
        key = FABRICS[idx % len(FABRICS)]
        g, meta = get_topology(key)
        return key, g, meta
    rng = random.Random(200000 + idx)
    g, meta = build_random_topology(num_nodes=rng.randint(10, 20), p_edge=rng.uniform(0.2, 0.35), seed=200000 + idx)
    return 'random', g, meta


def run_instance(job):
    kind, idx, workload, wseed, samples, horizon, t_crit = job
    tag = f"{workload}_{kind}{idx}_w{wseed}"
    out_path = os.path.join(OUT_DIR, tag + '.jsonl')
    if os.path.exists(out_path):
        return tag, 'cached'
    t0 = time.time()
    key, g, meta = _topology(kind, idx)
    demand_range, flow_count = WORKLOADS[workload]
    edge_nodes = list(meta.get('edge_nodes', list(g.nodes())))
    flows = generate_flow_specs(edge_nodes, len(g), seed=wseed, count=flow_count, demand_range=demand_range)
    draw = _test_flow_sampler(demand_range)
    rng = np.random.default_rng(wseed * 1000 + idx)
    sm = _fresh_state(key, g, meta)
    records = []
    for i, (src, dst, mbps, _) in enumerate(flows):
        cands = [list(p) for p in sm.get_candidate_paths(src, dst, k=4)]
        cands = [p for p in cands if len(p) > 1]
        if not cands:
            continue
        state = [round(float(v), 6) for v in sm.get_routing_state(src, dst, demand_mbps=mbps)]
        greedy_path = sm.greedy_min_cost_path(cands, mbps)
        g_idx = cands.index(greedy_path)
        adv, se = [0.0] * len(cands), [0.0] * len(cands)
        if len(cands) > 1:
            futures = [[draw(rng, edge_nodes) for _ in range(horizon)] for _ in range(samples)]
            totals = []
            for path in cands:
                vals = []
                for fut in futures:
                    trial = _snapshot(sm)
                    vals.append(_place(trial, i, path, flows[i]) + _greedy_tail(trial, list(flows[:i + 1]) + fut, i + 1))
                totals.append(np.asarray(vals))
            for a in range(len(cands)):
                if a == g_idx:
                    continue
                diff = totals[g_idx] - totals[a]
                adv[a] = float(diff.mean())
                se[a] = float(diff.std(ddof=1) / np.sqrt(len(diff)))
        # Planner decision (used to drive the episode): best significant advantage, else Greedy.
        choice = g_idx
        best = 0.0
        for a in range(len(cands)):
            if a != g_idx and se[a] > 0 and adv[a] > best and adv[a] / se[a] > t_crit:
                best, choice = adv[a], a
        records.append({'t': i, 'state': state, 'n': len(cands), 'greedy': g_idx, 'adv': [round(x, 5) for x in adv],
                        'se': [round(x, 5) for x in se], 'choice': choice,
                        'post_cost': [round(sm.post_placement_cost(p, mbps), 5) for p in cands]})
        _place(sm, i, cands[choice], flows[i])
    os.makedirs(OUT_DIR, exist_ok=True)
    with open(out_path + '.tmp', 'w') as f:
        f.write(json.dumps({'tag': tag, 'kind': kind, 'idx': idx, 'topology': key, 'workload': workload,
                            'workload_seed': wseed, 'samples': samples, 'horizon': horizon,
                            'seconds': round(time.time() - t0, 1), 'records': records}) + '\n')
    os.replace(out_path + '.tmp', out_path)
    return tag, round(time.time() - t0, 1)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--fabric-seeds', type=int, default=8)
    ap.add_argument('--meshes', type=int, default=40)
    ap.add_argument('--samples', type=int, default=24)
    ap.add_argument('--horizon', type=int, default=75)
    ap.add_argument('--t-crit', type=float, default=2.0)
    ap.add_argument('--workers', type=int, default=3)
    a = ap.parse_args()
    jobs = []
    for workload in ('heavy', 'standard'):
        for s in range(a.fabric_seeds):
            for f in range(len(FABRICS)):
                jobs.append(('fabric', f, workload, 5001 + s, a.samples, a.horizon, a.t_crit))
        for m in range(a.meshes):
            jobs.append(('mesh', m, workload, 5101 + m, a.samples, a.horizon, a.t_crit))
    random.Random(0).shuffle(jobs)
    print(f"{len(jobs)} instances", flush=True)
    with Pool(a.workers) as pool:
        for k, (tag, secs) in enumerate(pool.imap_unordered(run_instance, jobs), 1):
            print(f"[{k}/{len(jobs)}] {tag} {secs}s", flush=True)


if __name__ == '__main__':
    main()
