#!/usr/bin/env python3
"""
Closed-loop routing tournament on every topology of the project (added 2026-12-18).

Topologies: the five reference fabrics, the seeded random mesh used in the live runs (20 nodes, seed 1) and the
enterprise business network (topology_library.build_business_topology) at several sizes. Each topology is run under
the standard (seed 42) and the heavy workload with the six baselines, D3QN (base) and the final D3QN (v5).

The runner uses the official tournament code (benchmark_routing_algorithms.run_routing_tournament); for the final
D3QN only the agent's path choice is replaced by the v5 policy, exactly as in evaluate_improved_existing_tests.py.
Before writing, it checks that the base-model results on the five fabrics equal logs/routing_tournament_results.json.

Output: logs/all_topologies_tournament.json
Usage:  python EC499tests/evaluate_all_topologies.py [--scales 1,2,4,8,16,24] [--out PATH]
"""
import argparse
import json
import os
import sys
import time

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for sub in ('', 'controller', 'agent', 'topology', 'EC499tests'):
    p = os.path.join(BASE_DIR, sub)
    if p not in sys.path:
        sys.path.insert(0, p)

import numpy as np

import config
import benchmark_routing_algorithms as bra
import topology_library as tl
from v4_policy import V4Policy

DQN = 'DQN (Ours)'
FINAL = 'D3QN final (v5)'
BASE = 'D3QN base'
METRICS = ('routing_cost', 'latency_ms', 'jitter_ms', 'packet_loss_pct', 'bottleneck_util', 'jains_fairness')
FABRICS = ('tree', 'fattree', 'abilene', 'nsfnet', 'spineleaf')


def topologies(scales):
    out = [(k, *tl.ALL_TOPOLOGY_BUILDERS[k]()) for k in FABRICS]
    out.append(('random', *tl.build_random_topology(num_nodes=20, p_edge=0.28, seed=1)))
    out += [(f'business-{s}', *tl.build_business_topology(s)) for s in scales]
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--scales', default='1,2,4,8,16,24', help='business-network sizes (6 + 14*scale switches)')
    ap.add_argument('--model', default=os.path.join(BASE_DIR, 'models', 'dqn_router_v5.pth'))
    ap.add_argument('--out', default=os.path.join(BASE_DIR, 'logs', 'all_topologies_tournament.json'))
    a = ap.parse_args()
    scales = [int(x) for x in a.scales.split(',') if x]
    protocols = {
        'standard': dict(seed=42),
        'heavy': dict(seed=42, flow_count=config.HEAVY_PROTOCOL_FLOWS, demand_range=config.HEAVY_PROTOCOL_DEMAND_MBPS),
    }
    v5 = V4Policy(a.model)
    original = bra.select_dqn_path

    def final_select(agent, sm, src, dst, candidate_paths=None, demand_mbps=None, mode='pure'):
        d = v5.select(sm, src, dst, candidate_paths=candidate_paths, demand_mbps=demand_mbps)
        return {'status': d['status'], 'path': d['path'], 'action': d.get('action'),
                'q_values': [], 'scores': [], 'mode': 'final'}

    results = {}
    for pname, kw in protocols.items():
        for key, g, meta in topologies(scales):
            t0 = time.time()
            custom = [(key, meta['name'], g, meta)]
            base = bra.run_routing_tournament(generate_plots=False, verbose=False, save_json=False,
                                              custom_topologies=custom, **kw)
            bra.select_dqn_path = final_select
            try:
                fin = bra.run_routing_tournament(algorithms=[DQN], generate_plots=False, verbose=False,
                                                 save_json=False, custom_topologies=custom, **kw)
            finally:
                bra.select_dqn_path = original
            row = {'name': meta['name'], 'switches': g.number_of_nodes(), 'links': g.number_of_edges() // 2,
                   'hosts': len(meta.get('hosts', []))}
            for m in METRICS:
                if m not in base:
                    continue
                vals = {alg: float(v[0]) for alg, v in base[m].items() if alg != DQN}
                vals[BASE] = float(base[m][DQN][0])
                vals[FINAL] = float(fin[m][DQN][0])
                row[m] = vals
            row['seconds'] = round(time.time() - t0, 1)
            results.setdefault(pname, {})[key] = row
            c = row['routing_cost']
            print(f"{pname:8s} {key:12s} sw={row['switches']:4d} best={min(c, key=c.get):20s} "
                  f"final={c[FINAL]:.4f} greedy={c['Greedy (Min Cost)']:.4f} ospf={c['OSPF (RFC 2328)']:.4f}",
                  flush=True)

    ref = json.load(open(os.path.join(BASE_DIR, 'logs', 'routing_tournament_results.json')))['routing_cost'][DQN]
    got = [results['standard'][k]['routing_cost'][BASE] for k in FABRICS]
    check = bool(np.allclose(ref, got, atol=1e-6))
    print(f"[check] base model reproduces logs/routing_tournament_results.json: {check}")
    if not check:
        sys.exit("harness does not reproduce the saved results; not writing")

    out = {
        'note': __doc__.strip().split('\n\n')[0],
        'model': os.path.relpath(a.model, BASE_DIR),
        'protocols': {'standard': {'seed': 42, 'flows': 150, 'demand_mbps': [3.0, 7.0]},
                      'heavy': {'seed': 42, 'flows': config.HEAVY_PROTOCOL_FLOWS,
                                'demand_mbps': list(config.HEAVY_PROTOCOL_DEMAND_MBPS)}},
        'business_scales': scales,
        'harness_check_base_model_reproduces_saved': check,
        'results': results,
    }
    with open(a.out, 'w') as f:
        json.dump(out, f, indent=1)
    print(f"[saved] {a.out}")


if __name__ == '__main__':
    main()
