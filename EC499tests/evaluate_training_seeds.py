#!/usr/bin/env python3
"""
Training-seed robustness and discount-factor ablation (EC499).

Scores every checkpoint in ``models/seeds/`` (named ``g<gamma>_s<seed>.pth``)
on the reporting workload (seed 42) with the closed-loop tournament protocol,
and compares each against the deterministic baselines.  Reports mean and
standard deviation per discount factor, so the headline result is not a
single lucky training seed.

Output: logs/multiseed_summary.json
"""

import argparse
import glob
import json
import os
import re
import sys

_CURR_DIR = os.path.dirname(os.path.abspath(__file__))
BASE_DIR = os.path.dirname(_CURR_DIR)
for _p in (BASE_DIR, os.path.join(BASE_DIR, 'agent'), os.path.join(BASE_DIR, 'controller'),
           os.path.join(BASE_DIR, 'topology'), _CURR_DIR):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import numpy as np

import config
from benchmark_routing_algorithms import run_routing_tournament
from dqn_router import DQNRoutingAgent

METRICS = ['routing_cost', 'bottleneck_util', 'latency_ms', 'jitter_ms', 'packet_loss_pct', 'jains_fairness']
DQN = 'DQN (Ours)'


def _mean(data, metric, algo):
    return float(np.mean(data[metric][algo]))


def main():
    parser = argparse.ArgumentParser(description="Training-seed robustness / gamma ablation")
    parser.add_argument('--seeds-dir', default=os.path.join(config.MODELS_DIR, 'seeds'))
    parser.add_argument('--workload-seed', type=int, default=42)
    parser.add_argument('--output-json', default=os.path.join(config.LOGS_DIR, 'multiseed_summary.json'))
    args = parser.parse_args()

    ckpts = sorted(glob.glob(os.path.join(args.seeds_dir, 'g*_s*.pth')))
    if not ckpts:
        raise SystemExit(f"No checkpoints matching g<gamma>_s<seed>.pth in {args.seeds_dir}")

    # Baselines are deterministic: evaluate them once.
    baselines = run_routing_tournament(
        model_path=ckpts[0], seed=args.workload_seed, generate_plots=False, verbose=False, save_json=False,
        algorithms=['OSPF (RFC 2328)', 'Dijkstra SPF', 'ECMP', 'WSP (Widest Path)', 'LLR (Least Loaded)',
                    'Greedy (Min Cost)'],
    )
    baseline_means = {a: {m: round(_mean(baselines, m, a), 4) for m in METRICS}
                      for a in baselines['routing_cost']}
    best_baseline = min(baseline_means, key=lambda a: baseline_means[a]['routing_cost'])

    runs = []
    for path in ckpts:
        m = re.match(r'g([0-9.]+)_s(\d+)\.pth$', os.path.basename(path))
        gamma, seed = m.group(1), int(m.group(2))
        agent = DQNRoutingAgent(state_size=config.STATE_SIZE, action_size=config.ACTION_SIZE)
        if not agent.load(path):
            raise RuntimeError(f"Incompatible checkpoint {path}")
        data = run_routing_tournament(agent=agent, seed=args.workload_seed, generate_plots=False,
                                      verbose=False, save_json=False, algorithms=[DQN])
        run = {'gamma': gamma, 'train_seed': seed, 'checkpoint': os.path.relpath(path, BASE_DIR)}
        run.update({m_: round(_mean(data, m_, DQN), 4) for m_ in METRICS})
        run['per_topology_routing_cost'] = data['routing_cost'][DQN]
        run['beats_best_baseline_cost'] = run['routing_cost'] < baseline_means[best_baseline]['routing_cost']
        runs.append(run)
        print(f"gamma={gamma:>4} seed={seed}: cost {run['routing_cost']:.3f} "
              f"(best baseline {best_baseline} {baseline_means[best_baseline]['routing_cost']:.3f})")

    summary = {}
    for gamma in sorted({r['gamma'] for r in runs}):
        group = [r for r in runs if r['gamma'] == gamma]
        key = f"gamma={gamma}"
        summary[key] = {'n': len(group),
                        'seeds_beating_best_baseline_cost': sum(r['beats_best_baseline_cost'] for r in group)}
        for m_ in METRICS:
            vals = np.array([r[m_] for r in group])
            summary[key][f'{m_}_mean'] = round(float(vals.mean()), 4)
            summary[key][f'{m_}_std'] = round(float(vals.std(ddof=1)) if len(vals) > 1 else 0.0, 4)

    out = {
        'workload_seed': args.workload_seed,
        'protocol': 'closed-loop tournament on the 5 reference fabrics (see benchmark_routing_algorithms.py)',
        'best_baseline': best_baseline,
        'baselines': baseline_means,
        'summary': summary,
        'runs': runs,
    }
    os.makedirs(os.path.dirname(os.path.abspath(args.output_json)), exist_ok=True)
    with open(args.output_json, 'w') as f:
        json.dump(out, f, indent=2)
    for key, s in summary.items():
        print(f"{key}: cost {s['routing_cost_mean']:.3f} ± {s['routing_cost_std']:.3f} "
              f"(n={s['n']}, {s['seeds_beating_best_baseline_cost']}/{s['n']} beat {best_baseline})")
    print(f"[Saved] {args.output_json}")


if __name__ == '__main__':
    main()
