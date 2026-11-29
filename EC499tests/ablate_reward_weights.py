#!/usr/bin/env python3
"""
Routing-objective sensitivity analysis (greedy, no retraining).

For six weight profiles of the shared routing cost (``controller/reward.py``),
every candidate path of each arriving flow is scored with that profile and the
cheapest path is placed (a one-step greedy policy). The outcome is then measured
with the *default* cost and raw QoS metrics, which shows how the weight choice
trades utilisation against delay, independently of learning. "Proposed" is
exactly the deployed default weights. The D3QN retraining sweep over the
barrier threshold and congestion weight is experiment 5 of
``experiment_phase1_suite.py``.
"""

import os
import sys
import json
from types import SimpleNamespace
import numpy as np
import matplotlib.pyplot as plt
from pathlib import Path

_curr = Path(__file__).resolve().parent
BASE_DIR = _curr if (_curr / 'agent').exists() else _curr.parent
sys.path.extend([
    str(BASE_DIR / 'agent'),
    str(BASE_DIR / 'controller'),
    str(BASE_DIR / 'topology'),
    str(BASE_DIR)
])
import config
from state_manager import StateManager
from topology_library import get_topology
from traditional_routing import compute_path_metrics, projected_path_metrics
from reward import routing_cost

LOGS_DIR = BASE_DIR / "logs"
PLOTS_DIR = LOGS_DIR / "plots"
OUTPUT_JSON = LOGS_DIR / "pareto_sensitivity_ablation.json"
OUTPUT_PLOT = PLOTS_DIR / "pareto_weight_sensitivity.png"

_DEFAULT = dict(w_hops=config.W_HOPS, w_delay=config.W_DELAY, w_congestion=config.W_CONGESTION,
                w_jitter=config.W_JITTER, w_loss=config.W_LOSS,
                congestion_barrier_pct=100.0 * config.CONGESTION_BARRIER_THRESHOLD)


def _profile(**overrides):
    d = dict(_DEFAULT)
    d.update(overrides)
    return d


# Weight profiles of controller/reward.py (barrier threshold in percent).
CONFIGS = [
    {"id": "proposed_balanced", "name": "Proposed (deployed defaults)", "weights": _profile(),
     "description": "The weights used for training and evaluation."},
    {"id": "loss_averse", "name": "Loss-Averse", "weights": _profile(w_loss=2.0, congestion_barrier_pct=65.0),
     "description": "Four times the loss weight and an earlier barrier (65 %)."},
    {"id": "latency_prioritized", "name": "Latency-Prioritized",
     "weights": _profile(w_delay=0.24, w_jitter=1.0, congestion_barrier_pct=80.0),
     "description": "Four times the delay and jitter weights, barrier at 80 %."},
    {"id": "utilization_only", "name": "Utilization-Biased",
     "weights": _profile(w_hops=0.0, w_delay=0.0, w_jitter=0.0, w_loss=0.0),
     "description": "Congestion term only."},
    {"id": "no_barrier_ablation", "name": "Ablation: No Barrier", "weights": _profile(congestion_barrier_pct=1e9),
     "description": "Default weights with the quadratic barrier removed (u^2 term only)."},
    {"id": "equal_weights", "name": "Equal Unit Weights",
     "weights": _profile(w_hops=1.0, w_delay=1.0, w_congestion=1.0, w_jitter=1.0, w_loss=1.0),
     "description": "Uncalibrated unit weights."},
]


def simulate_regime(cfg, episodes=60):
    """Greedy placement under one weight profile; outcome scored with the default cost."""
    rng = np.random.default_rng(42)
    weights = SimpleNamespace(**cfg["weights"])
    default_weights = SimpleNamespace(**_DEFAULT)
    bottlenecks, latencies, losses, jitters, costs = [], [], [], [], []

    topology_ids = ('tree', 'abilene', 'spineleaf')
    for ep in range(episodes):
        topology_id = topology_ids[ep % len(topology_ids)]
        graph, meta = get_topology(topology_id)
        sm = StateManager()
        sm.set_topology(topology_id, graph, meta)
        for edge in sm.link_utilization:
            sm.link_utilization[edge] = float(rng.uniform(0.20, 0.92))
            sm._recalculate_link_metrics(edge)

        endpoints = meta.get('edge_nodes', list(graph.nodes()))
        src = endpoints[int(rng.integers(0, len(endpoints)))]
        dst_options = [node for node in endpoints if node != src]
        dst = dst_options[int(rng.integers(0, len(dst_options)))]
        demand = float(rng.uniform(5.0, 25.0))
        candidates = sm.get_candidate_paths(src, dst, k=4)
        if not candidates:
            continue

        scored = []
        for path in candidates:
            m = projected_path_metrics(path, sm.link_utilization, sm.base_link_delays, sm.link_bandwidths,
                                       demand, queue_depth=sm.switch_queue_depth)
            scored.append((routing_cost(m, weights), path))
        _, chosen = min(scored, key=lambda item: item[0])
        sm.allocate_dynamic_flow(f"ablation_{ep}", chosen, mbps=demand, duration_sec=1.0)
        observed = compute_path_metrics(
            chosen, sm.link_utilization, sm.base_link_delays, sm.link_bandwidths,
            queue_depth=sm.switch_queue_depth, observed_delays=False,
        )
        bottlenecks.append(observed['bottleneck_util'] * 100.0)
        latencies.append(observed['total_delay'])
        losses.append(observed['packet_loss'])
        jitters.append(observed['jitter'])
        costs.append(routing_cost(observed, default_weights))

    return {
        "mean_bottleneck_pct": round(float(np.mean(bottlenecks)), 2),
        "mean_latency_ms": round(float(np.mean(latencies)), 2),
        "mean_loss_pct": round(float(np.mean(losses)), 3),
        "mean_jitter_ms": round(float(np.mean(jitters)), 2),
        "default_routing_cost": round(float(np.mean(costs)), 3),
        "samples": len(bottlenecks),
        "method": "greedy one-step placement under each weight profile; outcome scored with the default cost",
    }

def main():
    print(f"[*] Greedy routing-objective sensitivity across {len(CONFIGS)} weight profiles...")
    results = {}
    for cfg in CONFIGS:
        cid = cfg["id"]
        res = simulate_regime(cfg)
        results[cid] = {
            "config": cfg,
            "metrics": res
        }
        print(f"  [+] {cfg['name']}: Bottleneck={res['mean_bottleneck_pct']}% | Latency={res['mean_latency_ms']}ms | "
              f"Loss={res['mean_loss_pct']}% | default cost={res['default_routing_cost']}")

    with open(OUTPUT_JSON, "w") as f:
        json.dump(results, f, indent=2)
    print(f"[+] Saved ablation records to: {OUTPUT_JSON}")

    # Generate publication-grade Pareto frontier sensitivity chart
    names = [cfg["name"] for cfg in CONFIGS]
    b_loads = [results[cfg["id"]]["metrics"]["mean_bottleneck_pct"] for cfg in CONFIGS]
    latencies = [results[cfg["id"]]["metrics"]["mean_latency_ms"] for cfg in CONFIGS]
    losses = [results[cfg["id"]]["metrics"]["mean_loss_pct"] for cfg in CONFIGS]

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(14, 5.5))
    fig.patch.set_facecolor('#ffffff')

    # Plot 1: Bottleneck Load vs End-to-End Latency Trade-Off
    colors = ['#6d28d9', '#059669', '#0284c7', '#d97706', '#e11d48', '#64748b']
    for i, cfg in enumerate(CONFIGS):
        cid = cfg["id"]
        m = results[cid]["metrics"]
        size = 180 if cid == "proposed_balanced" else 100
        ax1.scatter(m["mean_bottleneck_pct"], m["mean_latency_ms"], color=colors[i], s=size, zorder=5, label=cfg["name"])
        ax1.annotate(cfg["name"].split('(')[0].strip(), (m["mean_bottleneck_pct"] + 0.8, m["mean_latency_ms"] + 0.2), fontsize=8.5, fontweight='bold', color=colors[i])

    ax1.axvline(100.0 * config.CONGESTION_BARRIER_THRESHOLD, color='#e11d48', linestyle='--', alpha=0.6,
                label='Default congestion barrier')
    ax1.set_xlabel("Peak Bottleneck Utilization (%)", fontsize=11, fontweight='bold')
    ax1.set_ylabel("End-to-End Latency (ms)", fontsize=11, fontweight='bold')
    ax1.set_title("Pareto Trade-Off: Bottleneck Relief vs Latency", fontsize=12, fontweight='bold', pad=10)
    ax1.grid(True, linestyle=':', alpha=0.6)
    ax1.set_facecolor('#f8fafc')

    # Plot 2: Bar comparison of Loss and Jitter
    x = np.arange(len(names))
    width = 0.38
    ax2.bar(x - width/2, losses, width, label='Packet Loss Rate (%)', color='#e11d48', alpha=0.85)
    ax2.bar(x + width/2, [results[cfg["id"]]["metrics"]["mean_jitter_ms"] for cfg in CONFIGS], width, label='Jitter (ms)', color='#0284c7', alpha=0.85)
    ax2.set_xticks(x)
    ax2.set_xticklabels([n.split('(')[0].strip() for n in names], rotation=25, ha='right', fontsize=8.5)
    ax2.set_ylabel("Metric Value (% Loss / ms Jitter)", fontsize=11, fontweight='bold')
    ax2.set_title("Reliability Metrics Across Hyperparameter Regimes", fontsize=12, fontweight='bold', pad=10)
    ax2.legend(fontsize=9)
    ax2.grid(True, linestyle=':', alpha=0.6)
    ax2.set_facecolor('#f8fafc')

    plt.tight_layout()
    plt.savefig(OUTPUT_PLOT, dpi=300)
    plt.close()
    print(f"[+] Saved publication plot to: {OUTPUT_PLOT}")

if __name__ == "__main__":
    main()
