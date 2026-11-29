#!/usr/bin/env python3
"""
Held-out generalisation test on unseen random topologies (EC499).

Runs the exact closed-loop tournament protocol of
``benchmark_routing_algorithms.run_routing_tournament`` (all six algorithms,
same simulated clock, same after-placement measurement, same composite routing
cost) on random connected meshes that the agent never trained on.

Training draws random meshes from seeds >= 100000
(``benchmark_evaluation.TRAIN_RANDOM_TOPOLOGY_SEED_BASE``); this script uses
seeds 1..N, so every evaluated graph is a new instance.  They do come from the
same random-graph family, so this measures generalisation to unseen
*instances*, not to an unseen *class* of network.

Outputs logs/unseen_topologies_results.json and
logs/plots/unseen_topologies_routing_cost.png
"""

import argparse
import json
import os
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
from topology_library import build_random_topology

DEFAULT_JSON = os.path.join(config.LOGS_DIR, 'unseen_topologies_results.json')


def build_unseen_topologies(count, first_seed=1):
    """Deterministic random meshes of 10-20 nodes (sizes vary with the seed)."""
    topologies = []
    for seed in range(first_seed, first_seed + count):
        n_nodes = 10 + (seed * 7) % 11
        g, meta = build_random_topology(num_nodes=n_nodes, p_edge=0.30, seed=seed)
        topologies.append((f"unseen_{seed}", f"Random mesh seed {seed} (N={n_nodes})", g, meta))
    return topologies


def summarise(data):
    algos = list(data['routing_cost'].keys())
    metrics = ['routing_cost', 'bottleneck_util', 'latency_ms', 'jitter_ms', 'packet_loss_pct', 'jains_fairness']
    means = {m: {a: float(np.mean(data[m][a])) for a in algos} for m in metrics}
    n_topos = len(data['topologies'])
    cost_wins = {a: 0 for a in algos}
    for i in range(n_topos):
        best = min(data['routing_cost'][a][i] for a in algos)
        for a in algos:
            if data['routing_cost'][a][i] == best:
                cost_wins[a] += 1
    dqn = 'DQN (Ours)'
    best_baseline = min((a for a in algos if a != dqn), key=lambda a: means['routing_cost'][a])
    paired = np.array(data['routing_cost'][best_baseline]) - np.array(data['routing_cost'][dqn])
    return {
        'means': {m: {a: round(v, 4) for a, v in vals.items()} for m, vals in means.items()},
        'routing_cost_wins': cost_wins,
        'topology_count': n_topos,
        'best_baseline': best_baseline,
        'dqn_vs_best_baseline_cost_delta_mean': round(float(paired.mean()), 4),
        'dqn_better_on_topologies': int((paired > 0).sum()),
    }


def plot_costs(data, path):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    algos = list(data['routing_cost'].keys())
    n = len(data['topologies'])
    x = np.arange(n)
    width = 0.8 / len(algos)
    fig, ax = plt.subplots(figsize=(max(8, n * 1.1), 4.5))
    for i, a in enumerate(algos):
        ax.bar(x + i * width - 0.4 + width / 2, data['routing_cost'][a], width, label=a,
               color='#7c3aed' if a == 'DQN (Ours)' else None)
    ax.set_xticks(x)
    ax.set_xticklabels([t.split(' (')[0].replace('Random mesh ', '') for t in data['topologies']], rotation=30)
    ax.set_ylabel('Mean composite routing cost (lower is better)')
    ax.set_yscale('log')
    ax.set_title('Unseen random topologies: closed-loop routing cost per algorithm')
    ax.legend(fontsize=8, ncol=3)
    ax.grid(axis='y', alpha=0.3)
    fig.tight_layout()
    os.makedirs(os.path.dirname(path), exist_ok=True)
    fig.savefig(path, dpi=200)
    plt.close(fig)


def run_unseen_topology_evaluation(model_path=None, json_path=None, plots_dir=None,
                                   count=10, first_seed=1, workload_seed=42):
    json_path = json_path or DEFAULT_JSON
    plots_dir = plots_dir or config.PLOTS_DIR
    topologies = build_unseen_topologies(count, first_seed)
    data = run_routing_tournament(
        model_path=model_path, seed=workload_seed, generate_plots=False,
        save_json=False, custom_topologies=topologies,
    )
    data['metadata']['evaluation'] = ('unseen random meshes, topology seeds '
                                      f'{first_seed}..{first_seed + count - 1}; '
                                      'training meshes use seeds >= 100000')
    data['summary'] = summarise(data)
    os.makedirs(os.path.dirname(os.path.abspath(json_path)), exist_ok=True)
    with open(json_path, 'w') as f:
        json.dump(data, f, indent=2)
    plot_costs(data, os.path.join(plots_dir, 'unseen_topologies_routing_cost.png'))

    s = data['summary']
    print("\n=== Unseen-topology summary (mean over %d graphs) ===" % s['topology_count'])
    for a, v in sorted(s['means']['routing_cost'].items(), key=lambda kv: kv[1]):
        print(f"  {a:20s} cost {v:8.3f} | wins {s['routing_cost_wins'][a]}")
    print(f"  D3QN beats best baseline ({s['best_baseline']}) on {s['dqn_better_on_topologies']}/{s['topology_count']} graphs")
    print(f"[Saved] {json_path}")
    return data


def main():
    parser = argparse.ArgumentParser(description=__doc__.split('\n')[1])
    parser.add_argument('--count', type=int, default=10, help='number of unseen random topologies (default 10)')
    parser.add_argument('--first-seed', type=int, default=1)
    parser.add_argument('--workload-seed', type=int, default=42)
    parser.add_argument('--model-path', default=None)
    parser.add_argument('--output-json', default=DEFAULT_JSON)
    parser.add_argument('--plots-dir', default=config.PLOTS_DIR)
    args = parser.parse_args()
    run_unseen_topology_evaluation(args.model_path, args.output_json, args.plots_dir,
                                   args.count, args.first_seed, args.workload_seed)


if __name__ == '__main__':
    main()
