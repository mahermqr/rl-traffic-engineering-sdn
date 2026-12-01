#!/usr/bin/env python3
"""
Additional evaluation (disclosed, 2026-11-29): the improved D3QN (planner-taught, models/dqn_router_v4.pth,
frozen on 2026-11-27 and first tested on its own untouched test set, see V4_PROTOCOL.md) is run ONCE on the
test sets that were already used for the base D3QN, so both models can be compared on the same instances:

  * standard tournament: five fabrics, workload seed 42 (logs/routing_tournament_results.json)
  * heavy tournament: five fabrics, seed 42, heavy protocol (logs/heavy_load_tournament_results.json)
  * unseen meshes: topology seeds 1-10, workload seed 42 (logs/unseen_topologies_results.json)
  * fresh test set: workload seed 2031, fabrics and meshes 11-20, standard and heavy protocol

These test sets were looked at during the base-model study, so they are not untouched for the improved model
either; nothing about the improved model is changed after this run.  The runner uses the official tournament
code: only the D3QN entry's path selection is replaced by the improved policy.  As a check it first re-runs the
base model through the same code and requires its routing costs to equal the saved ones.

Output: logs/improved_existing_tests.json (61-instance model). V4_PROTOCOL.md amendment 4: the retrained model with
--model models/dqn_router_v5.pth --out logs/final_v5_existing_tests.json.
"""
import json
import os
import sys

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for sub in ('', 'controller', 'agent', 'topology', 'EC499tests'):
    p = os.path.join(BASE_DIR, sub)
    if p not in sys.path:
        sys.path.insert(0, p)

import numpy as np

import config
import benchmark_routing_algorithms as bra
from evaluate_unseen_topologies import build_unseen_topologies
from v4_policy import V4Policy, default_model_path

OUT = os.path.join(BASE_DIR, 'logs', 'improved_existing_tests.json')
DQN = 'DQN (Ours)'
METRICS = ('routing_cost', 'latency_ms', 'jitter_ms', 'packet_loss_pct', 'bottleneck_util', 'jains_fairness')
HEAVY = {'flow_count': config.HEAVY_PROTOCOL_FLOWS, 'demand_range': config.HEAVY_PROTOCOL_DEMAND_MBPS}


def _sets():
    return {
        'standard_seed42_fabrics': dict(seed=42),
        'heavy_seed42_fabrics': dict(seed=42, **HEAVY),
        'unseen_meshes_1_10': dict(seed=42, custom_topologies=build_unseen_topologies(10, 1)),
        'fresh_standard_fabrics': dict(seed=2031),
        'fresh_standard_meshes': dict(seed=2031, custom_topologies=build_unseen_topologies(10, 11)),
        'fresh_heavy_fabrics': dict(seed=2031, **HEAVY),
        'fresh_heavy_meshes': dict(seed=2031, custom_topologies=build_unseen_topologies(10, 11), **HEAVY),
    }


def _run(kw):
    d = bra.run_routing_tournament(algorithms=[DQN], generate_plots=False, verbose=False, save_json=False, **kw)
    return {'topologies': d['topologies'], **{m: [float(x) for x in d[m][DQN]] for m in METRICS if m in d}}


def main():
    import argparse
    global OUT
    ap = argparse.ArgumentParser()
    ap.add_argument('--model', default=os.path.join(BASE_DIR, 'models', 'dqn_router_v4.pth'))
    ap.add_argument('--out', default=OUT)
    a = ap.parse_args()
    OUT = a.out
    if os.path.exists(OUT):
        sys.exit(f"{OUT} exists: this additional evaluation is run once.")
    sets = _sets()
    original = bra.select_dqn_path

    # 1. check: base model through the same code reproduces the saved results
    saved = {'standard_seed42_fabrics': 'routing_tournament_results.json',
             'heavy_seed42_fabrics': 'heavy_load_tournament_results.json',
             'unseen_meshes_1_10': 'unseen_topologies_results.json'}
    check = {}
    for key, fname in saved.items():
        ref = json.load(open(os.path.join(BASE_DIR, 'logs', fname)))['routing_cost'][DQN]
        got = _run(sets[key])['routing_cost']
        check[key] = bool(np.allclose(ref, got, atol=1e-6))
        print(f"[check] base model reproduces {fname}: {check[key]}", flush=True)
    if not all(check.values()):
        sys.exit("base model does not reproduce the saved results; not evaluating the improved model")

    # 2. improved model: replace only the D3QN entry's path selection
    v4 = V4Policy(a.model)

    def improved_select(agent, sm, src, dst, candidate_paths=None, demand_mbps=None, mode='pure'):
        d = v4.select(sm, src, dst, candidate_paths=candidate_paths, demand_mbps=demand_mbps)
        return {'status': d['status'], 'path': d['path'], 'action': d.get('action'),
                'q_values': [], 'scores': [], 'mode': 'improved'}
    bra.select_dqn_path = improved_select
    try:
        results = {}
        for key, kw in sets.items():
            results[key] = _run(kw)
            print(f"[improved] {key}: mean routing cost {np.mean(results[key]['routing_cost']):.4f}", flush=True)
    finally:
        bra.select_dqn_path = original
    out = {'note': __doc__.strip().split('\n\n')[0],
           'model': {'path': os.path.relpath(a.model, BASE_DIR), 'tau': v4.tau, 'seed': v4.meta.get('seed')},
           'harness_check_base_model_reproduces_saved': check, 'results': results}
    with open(OUT, 'w') as f:
        json.dump(out, f, indent=2)
    print(f"[saved] {OUT}")


if __name__ == '__main__':
    main()
