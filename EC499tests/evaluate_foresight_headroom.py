#!/usr/bin/env python3
"""
How much could foresight gain over the Greedy (Min Cost) rule?  (EC499, v3 analysis)

Question
--------
The deployed D3QN (gamma = 0) matches Greedy but does not beat it, and the gamma = 0.9 runs are worse.
Is that because the agent failed to learn to plan ahead, or because there is little to gain from
planning ahead in this problem?  This script measures the second quantity directly.

Method (fixed before the first run; nothing in it is tuned or selected)
----------------------------------------------------------------------
* Instances: the closed-loop benchmark protocol of ``benchmark_routing_algorithms.py`` (150 flows,
  flow i arrives at 0.4*i s and holds bandwidth for 15-30 s, core links pre-loaded to 90 %),
  on the five reference fabrics x workload seeds 42-46 (the 25 instances of
  ``evaluate_multiseed.py``), for the standard protocol (150 flows of 3-7 Mbps) and the heavy
  protocol of ``run_benchmarks.py`` (HEAVY_PROTOCOL_FLOWS = 40 flows of 15-60 Mbps).
* Objective: mean per-flow routing cost (``controller/reward.py``), measured after each flow is
  placed - exactly the number the tournament reports.
* Policies, all choosing among the same <= 4 candidate paths of ``StateManager.get_candidate_paths``:
    - Greedy (Min Cost): lowest post-placement cost for the current flow (no foresight);
    - D3QN (deployed checkpoint, pure policy mode);
    - Clairvoyant rollout of Greedy: for each flow, try every candidate, finish the episode with
      Greedy using the *actual* future flows, and keep the candidate with the lowest total cost.
      For a deterministic problem a rollout is never worse than its base policy (Bertsekas), so
      its gain over Greedy is a lower bound on what perfect foresight could add with these
      candidates.  It uses information no real controller has; it is an analysis tool, not a policy.
    - Sampled-future rollout of Greedy (a realisable planner): the same procedure, but the future is
      M = 4 imagined continuations of H = 40 flows drawn from the *training* traffic model (the
      knowledge the RL agent had: uniform pairs, demand log-uniform 1.5-20 Mbps or, with p = 0.25,
      20-80 Mbps, duration 5-40 s, arrivals every 0.4 s); all candidates are scored on the same
      imagined futures.  H is the shortest test flow lifetime (15 s / 0.4 s = 37.5 flows, rounded up)
      and M is the smallest number that keeps the run under an hour; both were fixed before the first
      run and were not changed afterwards.
    - Sampled-future rollout with the *test* traffic model (same H and M; flows drawn from the workload
      generator's own distribution: uniform pairs, the workload's demand range, duration 15-30 s).
      Added after a two-instance smoke test showed the training-model planner losing badly on NSFNET,
      to separate "knowing the traffic distribution" from "knowing the actual future"; disclosed as such.
* Reported: per-instance relative gain of the rollout over Greedy and of Greedy over D3QN, with
  percentile-bootstrap 95 % confidence intervals over instances (10,000 resamples, seed 2026).

Output: logs/foresight_headroom_results.json (copied to EC499report/report_artifacts/data/).
"""
import argparse
import copy
import json
import os
import shutil
import sys
import threading
import time

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for sub in ('', 'controller', 'agent', 'topology', 'EC499tests'):
    path = os.path.join(BASE_DIR, sub)
    if path not in sys.path:
        sys.path.insert(0, path)

import numpy as np

import config
from benchmark_routing_algorithms import generate_flow_specs
from dqn_router import DQNRoutingAgent
from policy_selector import select_dqn_path
from reward import routing_cost
from state_manager import StateManager
from topology_library import get_topology
from traditional_routing import compute_path_metrics

FABRICS = ['tree', 'fattree', 'abilene', 'nsfnet', 'spineleaf']
WORKLOADS = {'standard': ((3.0, 7.0), 150),
             'heavy': (tuple(getattr(config, 'HEAVY_PROTOCOL_DEMAND_MBPS', (15.0, 60.0))),
                       int(getattr(config, 'HEAVY_PROTOCOL_FLOWS', 40)))}
PLANNER_HORIZON = 40   # flows; fixed before the first run (see docstring)
PLANNER_SAMPLES = 4    # imagined futures per decision; fixed before the first run
_LOCK_TYPES = (type(threading.RLock()), type(threading.Lock()))


def _snapshot(sm):
    """Deep copy of the simulator state (locks are shared, everything else copied)."""
    memo = {id(v): v for v in vars(sm).values() if isinstance(v, _LOCK_TYPES)}
    return copy.deepcopy(sm, memo)


def _fresh_state(topo_key, g, meta):
    sm = StateManager()
    sm.set_topology(topo_key, g, meta)
    sm.inject_core_congestion(utilization=0.90, core_nodes=meta.get('core_nodes', [list(g.nodes())[0]]))
    return sm


def _place(sm, idx, path, flow):
    """Place flow ``idx`` on ``path``; return its post-placement routing cost (benchmark measurement)."""
    _, _, mbps, duration = flow
    sm.allocate_dynamic_flow(flow_id=f"f_{idx}", path=path, mbps=mbps, duration_sec=duration, now=idx * 0.4)
    m = compute_path_metrics(path, sm.link_utilization, sm.link_delays, sm.link_bandwidths)
    cost = routing_cost(m, sm)
    sm.step_dynamic_flows(current_time=(idx + 1) * 0.4)
    return cost


def _greedy_tail(sm, flows, start):
    """Total cost of routing flows[start:] with Greedy from state ``sm`` (modifies ``sm``)."""
    total = 0.0
    for i in range(start, len(flows)):
        src, dst, mbps, _ = flows[i]
        cands = sm.get_candidate_paths(src, dst, k=4)
        if not cands:
            continue
        total += _place(sm, i, sm.greedy_min_cost_path(cands, mbps), flows[i])
    return total


def run_policy(topo_key, g, meta, flows, policy, agent=None):
    sm = _fresh_state(topo_key, g, meta)
    costs = []
    for i, (src, dst, mbps, _) in enumerate(flows):
        cands = sm.get_candidate_paths(src, dst, k=4)
        if not cands:
            continue
        if policy == 'greedy':
            path = sm.greedy_min_cost_path(cands, mbps)
        else:
            dec = select_dqn_path(agent, sm, src, dst, candidate_paths=cands, demand_mbps=mbps, mode='pure')
            if dec['status'] != 'success':
                continue
            path = dec['path']
        costs.append(_place(sm, i, path, flows[i]))
    return float(np.mean(costs)), len(costs)


def run_rollout(topo_key, g, meta, flows):
    """Clairvoyant one-step rollout with Greedy as the base policy."""
    sm = _fresh_state(topo_key, g, meta)
    costs, deviations = [], 0
    for i, (src, dst, mbps, _) in enumerate(flows):
        cands = sm.get_candidate_paths(src, dst, k=4)
        if not cands:
            continue
        greedy_path = sm.greedy_min_cost_path(cands, mbps)
        best_path, best_total = None, float('inf')
        # Greedy's own choice first, so ties keep the base policy (guarantees no loss vs Greedy).
        ordered = [greedy_path] + [list(p) for p in cands if list(p) != greedy_path]
        for path in ordered:
            trial = _snapshot(sm)
            total = _place(trial, i, path, flows[i]) + _greedy_tail(trial, flows, i + 1)
            if total < best_total - 1e-9:
                best_path, best_total = path, total
        if best_path != greedy_path:
            deviations += 1
        costs.append(_place(sm, i, best_path, flows[i]))
    return float(np.mean(costs)), len(costs), deviations


def _training_flow(rng, edge_nodes):
    """One flow from the training traffic model of benchmark_evaluation.py (what the agent saw)."""
    src = edge_nodes[rng.integers(len(edge_nodes))]
    others = [x for x in edge_nodes if x != src]
    dst = others[rng.integers(len(others))]
    lo, hi = (config.TRAINING_HEAVY_DEMAND_MBPS if rng.random() < config.TRAINING_HEAVY_FRACTION
              else config.TRAINING_DEMAND_MBPS)
    return src, dst, float(np.exp(rng.uniform(np.log(lo), np.log(hi)))), float(rng.uniform(5.0, 40.0))


def _test_flow_sampler(demand_range):
    lo, hi = demand_range

    def draw(rng, edge_nodes):
        src = edge_nodes[rng.integers(len(edge_nodes))]
        others = [x for x in edge_nodes if x != src]
        return (src, others[rng.integers(len(others))], float(rng.uniform(lo, hi)), float(rng.uniform(15.0, 30.0)))
    return draw


def run_sampled_rollout(topo_key, g, meta, flows, instance_seed, sampler=None):
    """Realisable planner: rollout of Greedy over futures sampled from a traffic model
    (default: the training traffic model)."""
    sampler = sampler or _training_flow
    edge_nodes = list(meta.get('edge_nodes', list(g.nodes())))
    rng = np.random.default_rng(10_000 + instance_seed)
    sm = _fresh_state(topo_key, g, meta)
    costs, deviations = [], 0
    for i, (src, dst, mbps, _) in enumerate(flows):
        cands = sm.get_candidate_paths(src, dst, k=4)
        if not cands:
            continue
        greedy_path = sm.greedy_min_cost_path(cands, mbps)
        futures = [[sampler(rng, edge_nodes) for _ in range(PLANNER_HORIZON)]
                   for _ in range(PLANNER_SAMPLES)]
        ordered = [greedy_path] + [list(p) for p in cands if list(p) != greedy_path]
        best_path, best_score = None, float('inf')
        for path in ordered:
            score = 0.0
            for fut in futures:
                trial = _snapshot(sm)
                imagined = list(flows[:i + 1]) + fut          # indices > i are imagined flows
                score += _place(trial, i, path, flows[i]) + _greedy_tail(trial, imagined, i + 1)
            if score < best_score - 1e-9:
                best_path, best_score = path, score
        if best_path != greedy_path:
            deviations += 1
        costs.append(_place(sm, i, best_path, flows[i]))
    return float(np.mean(costs)), len(costs), deviations


def bootstrap_ci(values, iterations=10000, seed=2026):
    values = np.asarray(values, dtype=np.float64)
    rng = np.random.default_rng(seed)
    means = values[rng.integers(0, len(values), size=(iterations, len(values)))].mean(axis=1)
    return float(values.mean()), float(np.percentile(means, 2.5)), float(np.percentile(means, 97.5))


def main():
    parser = argparse.ArgumentParser(description=__doc__.split('\n')[1])
    parser.add_argument('--seeds', nargs='+', type=int, default=[42, 43, 44, 45, 46])
    parser.add_argument('--model-path', default=config.DEFAULT_MODEL_PATH)
    parser.add_argument('--output-json', default=os.path.join(BASE_DIR, 'logs', 'foresight_headroom_results.json'))
    args = parser.parse_args()

    agent = DQNRoutingAgent()
    if not agent.load(args.model_path):
        raise RuntimeError(f"Could not load a compatible checkpoint from {args.model_path}")

    rows = []
    t0 = time.time()
    for workload, (demand_range, flow_count) in WORKLOADS.items():
        for topo_key in FABRICS:
            g, meta = get_topology(topo_key)
            edge_nodes = meta.get('edge_nodes', list(g.nodes()))
            for seed in args.seeds:
                flows = generate_flow_specs(edge_nodes, len(g), seed=seed, count=flow_count, demand_range=demand_range)
                greedy, n = run_policy(topo_key, g, meta, flows, 'greedy')
                d3qn, _ = run_policy(topo_key, g, meta, flows, 'd3qn', agent=agent)
                roll, _, dev = run_rollout(topo_key, g, meta, flows)
                plan, _, pdev = run_sampled_rollout(topo_key, g, meta, flows, seed * 100 + FABRICS.index(topo_key))
                tplan, _, _ = run_sampled_rollout(topo_key, g, meta, flows, seed * 100 + FABRICS.index(topo_key),
                                                  sampler=_test_flow_sampler(demand_range))
                rows.append({
                    'workload': workload, 'topology': topo_key, 'seed': seed, 'flows': n,
                    'greedy_cost': round(greedy, 5), 'd3qn_cost': round(d3qn, 5), 'rollout_cost': round(roll, 5),
                    'rollout_deviations': dev, 'planner_cost': round(plan, 5), 'planner_deviations': pdev,
                    'planner_gain_pct': round(100.0 * (greedy - plan) / greedy, 4) if greedy > 0 else 0.0,
                    'test_model_planner_cost': round(tplan, 5),
                    'test_model_planner_gain_pct': round(100.0 * (greedy - tplan) / greedy, 4) if greedy > 0 else 0.0,
                    'rollout_gain_pct': round(100.0 * (greedy - roll) / greedy, 4) if greedy > 0 else 0.0,
                    'd3qn_vs_greedy_pct': round(100.0 * (d3qn - greedy) / greedy, 4) if greedy > 0 else 0.0,
                })
                r = rows[-1]
                print(f"[{workload:<8}] {topo_key:<9} seed {seed}: greedy {greedy:9.3f} | d3qn {d3qn:9.3f} | "
                      f"rollout {roll:9.3f} ({r['rollout_gain_pct']:5.2f}%) | planner {plan:9.3f} "
                      f"({r['planner_gain_pct']:6.2f}%) | test-model planner {tplan:9.3f} "
                      f"({r['test_model_planner_gain_pct']:6.2f}%) "
                      f"[{time.time() - t0:6.0f}s]", flush=True)

    summary = {}
    for workload in WORKLOADS:
        sub = [r for r in rows if r['workload'] == workload]
        gain = bootstrap_ci([r['rollout_gain_pct'] for r in sub])
        gap = bootstrap_ci([r['d3qn_vs_greedy_pct'] for r in sub])
        pgain = bootstrap_ci([r['planner_gain_pct'] for r in sub])
        tgain = bootstrap_ci([r['test_model_planner_gain_pct'] for r in sub])
        summary[workload] = {
            'instances': len(sub),
            'mean_cost': {k: round(float(np.mean([r[k] for r in sub])), 4)
                          for k in ('greedy_cost', 'd3qn_cost', 'rollout_cost', 'planner_cost', 'test_model_planner_cost')},
            'test_model_planner_gain_over_greedy_pct': {
                'mean': round(tgain[0], 3), 'ci95_low': round(tgain[1], 3), 'ci95_high': round(tgain[2], 3),
                'instances_better': sum(1 for r in sub if r['test_model_planner_cost'] < r['greedy_cost'] - 1e-9),
                'instances_worse': sum(1 for r in sub if r['test_model_planner_cost'] > r['greedy_cost'] + 1e-9)},
            'planner_gain_over_greedy_pct': {'mean': round(pgain[0], 3), 'ci95_low': round(pgain[1], 3),
                                             'ci95_high': round(pgain[2], 3),
                                             'instances_better': sum(1 for r in sub if r['planner_cost'] < r['greedy_cost'] - 1e-9),
                                             'instances_worse': sum(1 for r in sub if r['planner_cost'] > r['greedy_cost'] + 1e-9)},
            'rollout_gain_over_greedy_pct': {'mean': round(gain[0], 3), 'ci95_low': round(gain[1], 3),
                                             'ci95_high': round(gain[2], 3),
                                             'max': round(max(r['rollout_gain_pct'] for r in sub), 3)},
            'd3qn_minus_greedy_pct': {'mean': round(gap[0], 3), 'ci95_low': round(gap[1], 3),
                                      'ci95_high': round(gap[2], 3)},
            'instances_d3qn_cheaper_than_greedy': sum(1 for r in sub if r['d3qn_cost'] < r['greedy_cost'] - 1e-9),
            'mean_rollout_deviation_pct': round(float(np.mean([100.0 * r['rollout_deviations'] / r['flows']
                                                               for r in sub])), 2),
        }
    out = {
        'protocol': {
            'question': 'how much a policy with perfect knowledge of future flows could gain over Greedy',
            'fabrics': FABRICS, 'workload_seeds': args.seeds,
            'workloads': {k: {'demand_mbps': list(v[0]), 'flows': v[1]} for k, v in WORKLOADS.items()},
            'planner': {'horizon_flows': PLANNER_HORIZON, 'samples': PLANNER_SAMPLES,
                        'traffic_model': 'training model of benchmark_evaluation.py',
                        'test_model_variant': 'added after a 2-instance smoke test (tree, nsfnet; seed 42); same H, M',
                        'rng_seed': '10000 + 100*workload_seed + fabric index'},
            'objective': 'mean per-flow post-placement routing cost (controller/reward.py), as in the tournament',
            'rollout': 'one-step clairvoyant rollout, base policy Greedy, same <=4 candidates; ties keep Greedy',
            'bootstrap': 'percentile bootstrap over instances, 10,000 resamples, seed 2026',
            'model_path': os.path.relpath(args.model_path, BASE_DIR),
            'fixed_before_running': True,
        },
        'summary': summary,
        'instances': rows,
        'runtime_s': round(time.time() - t0, 1),
    }
    os.makedirs(os.path.dirname(args.output_json), exist_ok=True)
    with open(args.output_json, 'w') as f:
        json.dump(out, f, indent=2)
    data_dir = os.path.join(BASE_DIR, 'EC499report', 'report_artifacts', 'data')
    if os.path.isdir(data_dir):
        shutil.copy2(args.output_json, os.path.join(data_dir, os.path.basename(args.output_json)))
    print(json.dumps(summary, indent=2))
    print(f"[saved] {args.output_json}")


if __name__ == '__main__':
    main()
