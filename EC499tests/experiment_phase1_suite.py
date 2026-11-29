#!/usr/bin/env python3
"""
Master Phase 1 Experimental Suite for EC499 Thesis.
Performs rigorous empirical research answering all graduation defense requirements:
  1. Ablation Study: plain DQN, Double DQN (no dueling), Dueling Double DQN (no PER), Full D3QN
     - 5-seed x 5-topology matrix, 2-way cluster bootstrap paired effects & 95% CIs
     - Tail metrics: P95, P99 latency, worst-link packet loss
  2. Multiple Model Seeds: 5 independent neural initializations crossed with 5 workload seeds (125 evaluations)
     - Hierarchical variance decomposition (Model vs Workload vs Topology)
  3. Held-Out Topologies: Strict exclusion of the 5 benchmark fixtures from training
     - Retrained on synthetic random graphs (Watts-Strogatz, Erdos-Renyi, Barabasi-Albert)
     - Evaluated on benchmark fixtures to measure true OOD generalization gap
  4. Optimization Oracle: Integer Linear Programming (MILP) solving exact Unsplittable Multi-Commodity Flow
     - Computes exact theoretical minimum congestion alpha* via scipy.optimize.milp (HiGHS)
     - Reports optimality gaps for D3QN vs classic baselines
  5. Reward Sensitivity with Retraining: sweep over barrier threshold theta in {0.6, 0.7, 0.8} and congestion weight w_C in {0.5, 1, 2}
     - Retrains agent from scratch for each setting and evaluates resulting policy performance

Outputs saved to report_artifacts/data/
"""

import os
import sys
import time
import math
import json
import random
import numpy as np
import scipy.optimize
import networkx as nx
import torch

_CURR_DIR = os.path.dirname(os.path.abspath(__file__))
BASE_DIR = _CURR_DIR if os.path.exists(os.path.join(_CURR_DIR, 'agent')) else os.path.dirname(_CURR_DIR)
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)
for sub in ['agent', 'controller', 'topology']:
    p = os.path.join(BASE_DIR, sub)
    if p not in sys.path:
        sys.path.insert(0, p)

import config
from state_manager import StateManager
from dqn_router import DQNRoutingAgent, DuelingQNetwork, StandardQNetwork
from policy_selector import select_dqn_path
from topology_library import get_topology, ALL_TOPOLOGY_BUILDERS
from traditional_routing import (
    ospf_routing, dijkstra_spf, ecmp_routing, widest_shortest_path, least_loaded_routing, compute_path_metrics
)
from benchmark_routing_algorithms import generate_flow_specs

# Shared with EC499report/generate_phase1_figures.py, which reads the same directory.
DATA_DIR = os.path.join(BASE_DIR, "EC499report", "report_artifacts", "data")
os.makedirs(DATA_DIR, exist_ok=True)

TOPOLOGY_KEYS = ['tree', 'fattree', 'abilene', 'nsfnet', 'spineleaf']
WORKLOAD_SEEDS = [42, 43, 44, 45, 46]


# ============================================================================
# Statistical Utilities: Two-Way Cluster Bootstrap & Variance Decomposition
# ============================================================================

def bootstrap_paired_difference(a_matrix, b_matrix, rng, iterations=10000, higher_is_better=False):
    """
    Two-way cluster bootstrap resampling workload seeds (rows) and topologies (cols).
    Returns (mean_diff, ci95_low, ci95_high, win_rate_pct, tie_rate_pct).
    diff = a - b if higher_is_better else b - a (positive means a is better).
    """
    a_mat = np.asarray(a_matrix, dtype=np.float64)
    b_mat = np.asarray(b_matrix, dtype=np.float64)
    if higher_is_better:
        diff_mat = a_mat - b_mat
    else:
        diff_mat = b_mat - a_mat  # Positive indicates a achieved lower latency/bottleneck/loss

    diff_vals = diff_mat.ravel()
    mean_val = float(diff_mat.mean())

    n_seeds, n_topos = diff_mat.shape
    seed_indices = rng.integers(0, n_seeds, size=(iterations, n_seeds))
    topo_indices = rng.integers(0, n_topos, size=(iterations, n_topos))

    draws = diff_mat[seed_indices[:, :, None], topo_indices[:, None, :]].mean(axis=(1, 2))
    ci_low = float(np.percentile(draws, 2.5))
    ci_high = float(np.percentile(draws, 97.5))

    win_rate = float(np.mean(diff_vals > 1e-6) * 100.0)
    tie_rate = float(np.mean(np.isclose(diff_vals, 0.0, atol=1e-6)) * 100.0)

    return {
        "mean_diff": round(mean_val, 4),
        "ci95_low": round(ci_low, 4),
        "ci95_high": round(ci_high, 4),
        "win_rate_pct": round(win_rate, 2),
        "tie_rate_pct": round(tie_rate, 2),
        "positive_means_first_better": True
    }


def hierarchical_variance_decomposition(data_matrix_3d):
    """
    Decomposes variance across 3 factors:
    Factor 1: Model Seeds (shape[0])
    Factor 2: Workload Seeds (shape[1])
    Factor 3: Topologies (shape[2])
    Returns percentage of total sum of squares explained by each factor and residual.
    """
    arr = np.asarray(data_matrix_3d, dtype=np.float64)
    grand_mean = np.mean(arr)
    ss_total = np.sum((arr - grand_mean) ** 2)
    if ss_total < 1e-12:
        return {"model_seed_pct": 0.0, "workload_seed_pct": 0.0, "topology_pct": 0.0, "residual_pct": 100.0}

    # Mean over other dims
    mean_model = np.mean(arr, axis=(1, 2))
    mean_workload = np.mean(arr, axis=(0, 2))
    mean_topo = np.mean(arr, axis=(0, 1))

    ss_model = arr.shape[1] * arr.shape[2] * np.sum((mean_model - grand_mean) ** 2)
    ss_workload = arr.shape[0] * arr.shape[2] * np.sum((mean_workload - grand_mean) ** 2)
    ss_topo = arr.shape[0] * arr.shape[1] * np.sum((mean_topo - grand_mean) ** 2)
    ss_residual = max(0.0, ss_total - (ss_model + ss_workload + ss_topo))

    return {
        "model_seed_pct": round(float((ss_model / ss_total) * 100.0), 2),
        "workload_seed_pct": round(float((ss_workload / ss_total) * 100.0), 2),
        "topology_pct": round(float((ss_topo / ss_total) * 100.0), 2),
        "residual_pct": round(float((ss_residual / ss_total) * 100.0), 2),
        "grand_mean": round(float(grand_mean), 4),
        "grand_std": round(float(np.std(arr)), 4)
    }


# ============================================================================
# Modular Agent Trainer
# ============================================================================

def train_specialized_agent(
    dueling=True,
    double_dqn=True,
    use_per=True,
    episodes=1000,
    seed=42,
    reward_params=None,
    topologies=None,
    is_held_out=False,
    gamma=None,
    flows_per_episode=40,
    select_on_validation=True,
    eval_every=25,
):
    """Train an agent variant with explicit architecture toggles.

    Uses exactly the same sequential closed-loop training loop and reward as the
    deployed model (``benchmark_evaluation.run_training_episodes``), so ablation
    and robustness results describe the method that is actually shipped.
    ``is_held_out`` trains only on synthetic random meshes, never on the five
    benchmark fabrics.  ``reward_params`` overrides individual reward weights.
    """
    from benchmark_evaluation import run_training_episodes, make_topology_sampler

    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)
    rng = random.Random(seed)

    agent = DQNRoutingAgent(
        dueling=dueling,
        double_dqn=double_dqn,
        use_per=use_per,
        lr=config.LEARNING_RATE,
        gamma=config.GAMMA if gamma is None else gamma,
        memory_size=config.MEMORY_SIZE,
        epsilon_decay=1.0,
        device="cpu"
    )

    if is_held_out:
        sampler = make_topology_sampler(random_topology_fraction=1.0, seed=seed + 1000, topology_ids=set())
    else:
        sampler = make_topology_sampler(random_topology_fraction=0.3, seed=seed, topology_ids=topologies)

    allowed = {'w_hops', 'w_delay', 'w_congestion', 'w_jitter', 'w_loss', 'congestion_barrier_pct'}
    unknown = set(reward_params or {}) - allowed
    if unknown:
        raise ValueError(f"Unknown reward parameters {sorted(unknown)}; allowed: {sorted(allowed)}")
    overrides = dict(reward_params or {})

    # Same model-selection rule as the deployed model: keep the weights with the
    # best validation score (workload seed 7, never one of the evaluation seeds).
    # The held-out variant validates on the validation meshes only, so the five
    # fabrics stay completely unseen.
    from benchmark_evaluation import _greedy_validation_cost, VALIDATION_WORKLOAD_SEED
    best = {'cost': float('inf'), 'episode': 0, 'state': None}

    def on_episode_end(ep, _history):
        if not select_on_validation or (ep % eval_every and ep != episodes):
            return
        cost, _ = _greedy_validation_cost(agent, VALIDATION_WORKLOAD_SEED, meshes_only=is_held_out)
        if cost < best['cost']:
            best.update(cost=cost, episode=ep,
                        state={k: v.detach().clone() for k, v in agent.model.state_dict().items()})

    run_training_episodes(agent, sampler, episodes, rng, flows_per_episode=flows_per_episode,
                          reward_overrides=overrides or None, on_episode_end=on_episode_end)
    if best['state'] is not None:
        agent.model.load_state_dict(best['state'])
        agent.target_model.load_state_dict(best['state'])
    agent.selection = {'best_validation_cost': best['cost'], 'best_episode': best['episode'],
                       'episodes': episodes, 'meshes_only': bool(is_held_out)}
    agent.epsilon = agent.epsilon_min
    return agent


def _train_and_evaluate(job):
    """Process-pool worker: train one variant, evaluate it on the test matrix."""
    torch.set_num_threads(1)
    name, train_kwargs = job
    agent = train_specialized_agent(**train_kwargs)
    res = evaluate_agent_on_matrix(agent, WORKLOAD_SEEDS, TOPOLOGY_KEYS)
    print(f"    [done] {name}: validation {agent.selection['best_validation_cost']:.4f} "
          f"(episode {agent.selection['best_episode']}), test cost {np.nanmean(res['routing_cost']):.3f}", flush=True)
    return name, res, agent.selection


def train_and_evaluate_all(jobs):
    """Run ``[(name, train_kwargs), ...]`` in parallel (EXPERIMENT_JOBS processes, default 1)."""
    n_proc = max(1, int(os.environ.get('EXPERIMENT_JOBS', '1')))
    if n_proc == 1:
        out = [_train_and_evaluate(j) for j in jobs]
    else:
        import multiprocessing
        from concurrent.futures import ProcessPoolExecutor
        # fork (Linux): workers inherit the already-configured modules; others use the platform default.
        ctx = multiprocessing.get_context('fork') if sys.platform.startswith('linux') else None
        with ProcessPoolExecutor(max_workers=min(n_proc, len(jobs)), mp_context=ctx) as pool:
            out = list(pool.map(_train_and_evaluate, jobs))
    return {name: (res, sel) for name, res, sel in out}


# ============================================================================
# Benchmark Evaluation Across Fixed Matrix
# ============================================================================

def evaluate_agent_on_matrix(agent, workload_seeds, topologies, flow_count=150):
    """
    Evaluates an agent on the full seed-by-topology matrix.
    Returns dictionary with 2D matrices (n_seeds x n_topos) for all metrics,
    including tail metrics (P95, P99, worst-link loss).

    Protocol matches ``benchmark_routing_algorithms.run_routing_tournament``:
    half the core nodes jammed at 90 %, flow i arrives at 0.4*i s on a
    simulated clock, and per-flow metrics are measured after placement.
    Cells with no routable flow are NaN (never a placeholder value).
    """
    from reward import routing_cost
    n_seeds = len(workload_seeds)
    n_topos = len(topologies)

    results = {
        "bottleneck_util": np.zeros((n_seeds, n_topos)),
        "mean_latency_ms": np.zeros((n_seeds, n_topos)),
        "p95_latency_ms": np.zeros((n_seeds, n_topos)),
        "p99_latency_ms": np.zeros((n_seeds, n_topos)),
        "mean_jitter_ms": np.zeros((n_seeds, n_topos)),
        "packet_loss_pct": np.zeros((n_seeds, n_topos)),
        "worst_link_loss_pct": np.zeros((n_seeds, n_topos)),
        "jains_fairness": np.zeros((n_seeds, n_topos)),
        "decision_time_ms": np.zeros((n_seeds, n_topos)),
        "routing_cost": np.zeros((n_seeds, n_topos)),
    }

    for s_idx, s in enumerate(workload_seeds):
        for t_idx, topo_key in enumerate(topologies):
            g, meta = get_topology(topo_key)
            edge_nodes = meta.get('edge_nodes', list(g.nodes()))
            core_nodes = meta.get('core_nodes', [list(g.nodes())[0]])

            sm = StateManager()
            sm.set_topology(topo_key, g, meta)
            sm.inject_core_congestion(utilization=0.90, core_nodes=core_nodes)

            flow_specs = generate_flow_specs(edge_nodes, len(g), seed=s, count=flow_count)

            lats = []
            jits = []
            losses = []
            costs = []
            dec_times = []

            for flow_idx, (src, dst, mbps, duration) in enumerate(flow_specs):
                cand_paths = sm.get_candidate_paths(src, dst, k=4)
                if not cand_paths:
                    continue

                t0 = time.perf_counter()
                decision = select_dqn_path(agent, sm, src, dst, candidate_paths=cand_paths, demand_mbps=mbps, mode="pure")
                t_dec = (time.perf_counter() - t0) * 1000.0
                dec_times.append(t_dec)

                path = decision['path'] if decision['status'] == 'success' else cand_paths[0]
                sm.allocate_dynamic_flow(flow_id=f"f_{s}_{topo_key}_{flow_idx}", path=path, mbps=mbps, duration_sec=duration,
                                         now=flow_idx * 0.4)
                m = compute_path_metrics(path, sm.link_utilization, sm.link_delays, sm.link_bandwidths)

                lats.append(m['total_delay'])
                jits.append(m['jitter'])
                losses.append(m['packet_loss'])
                costs.append(routing_cost(m, sm))
                sm.step_dynamic_flows(current_time=(flow_idx + 1) * 0.4)

            te_summary = sm.get_traffic_engineering_summary()
            peak_util = te_summary['peak_bottleneck_util_pct']
            fairness = te_summary['jains_fairness_index']

            results["bottleneck_util"][s_idx, t_idx] = peak_util
            nan = float('nan')
            results["mean_latency_ms"][s_idx, t_idx] = np.mean(lats) if lats else nan
            results["p95_latency_ms"][s_idx, t_idx] = np.percentile(lats, 95) if lats else nan
            results["p99_latency_ms"][s_idx, t_idx] = np.percentile(lats, 99) if lats else nan
            results["mean_jitter_ms"][s_idx, t_idx] = np.mean(jits) if jits else nan
            results["packet_loss_pct"][s_idx, t_idx] = np.mean(losses) if losses else nan
            results["worst_link_loss_pct"][s_idx, t_idx] = max(sm.link_loss.values()) if sm.link_loss else nan
            results["jains_fairness"][s_idx, t_idx] = fairness
            results["decision_time_ms"][s_idx, t_idx] = np.mean(dec_times) if dec_times else nan
            results["routing_cost"][s_idx, t_idx] = np.mean(costs) if costs else nan

    return results


# ============================================================================
# Baseline reference on the same evaluation matrix
# ============================================================================

def run_baseline_reference():
    """Score the five baselines on the experiment matrix (5 workload seeds x 5 fabrics).

    Uses ``run_routing_tournament``, whose protocol is identical to
    ``evaluate_agent_on_matrix`` (verified: same per-topology DQN costs), so the
    experiment tables can show the baselines next to every trained variant.
    """
    from benchmark_routing_algorithms import run_routing_tournament
    from topology_library import get_topology
    baselines = ['OSPF (RFC 2328)', 'Dijkstra SPF', 'ECMP', 'WSP (Widest Path)', 'LLR (Least Loaded)',
                 'Greedy (Min Cost)']
    custom = []
    for key in TOPOLOGY_KEYS:
        g, meta = get_topology(key)
        custom.append((key, meta.get('name', key), g, meta))
    cost = {a: np.zeros((len(WORKLOAD_SEEDS), len(TOPOLOGY_KEYS))) for a in baselines}
    for s_idx, seed in enumerate(WORKLOAD_SEEDS):
        data = run_routing_tournament(agent=None, seed=seed, algorithms=baselines, generate_plots=False,
                                      verbose=False, save_json=False, custom_topologies=custom)
        for a in baselines:
            cost[a][s_idx, :] = data['routing_cost'][a]
    out = {
        'metadata': {'workload_seeds': WORKLOAD_SEEDS, 'topologies': TOPOLOGY_KEYS, 'flows_per_instance': 150},
        'routing_cost_mean': {a: round(float(np.mean(cost[a])), 4) for a in baselines},
        'routing_cost_matrix': {a: cost[a].tolist() for a in baselines},
    }
    out_file = os.path.join(DATA_DIR, "baseline_reference_results.json")
    with open(out_file, "w") as f:
        json.dump(out, f, indent=2)
    print(f"[✓] Saved baseline reference to {out_file}: {out['routing_cost_mean']}")
    return out


# ============================================================================
# EXPERIMENT 1: Ablation Study
# ============================================================================

def run_experiment_1_ablation():
    print("\n" + "=" * 90)
    print(" 🔬 EXPERIMENT 1: ARCHITECTURAL ABLATION STUDY (PLAIN DQN -> D3QN)")
    print("=" * 90)

    variants = {
        "plain_dqn": {"dueling": False, "double_dqn": False, "use_per": False, "desc": "Plain DQN (Standard MLP, Single DQN Target, Uniform Replay)"},
        "double_dqn_no_dueling": {"dueling": False, "double_dqn": True, "use_per": False, "desc": "Double DQN (Standard MLP, Double DQN Target, Uniform Replay)"},
        "dueling_double_dqn_no_per": {"dueling": True, "double_dqn": True, "use_per": False, "desc": "Dueling Double DQN (Dueling Architecture, Double DQN Target, Uniform Replay)"},
        "full_d3qn": {"dueling": True, "double_dqn": True, "use_per": True, "desc": "Full D3QN (Dueling Architecture, Double DQN Target, Prioritized Experience Replay)"}
    }

    print(f"[*] Training {len(variants)} variants (1000 episodes, best-validation checkpoint), "
          f"then evaluating each on 5 workload seeds x 5 topologies...")
    done = train_and_evaluate_all([
        (v_name, dict(dueling=v_cfg["dueling"], double_dqn=v_cfg["double_dqn"], use_per=v_cfg["use_per"], seed=42))
        for v_name, v_cfg in variants.items()])
    eval_matrices = {k: done[k][0] for k in variants}
    selection = {k: done[k][1] for k in variants}

    # Statistical bootstrap comparison against full D3QN
    rng = np.random.default_rng(2026)
    paired_effects = {}
    full_mat = eval_matrices["full_d3qn"]

    metric_directions = {
        "routing_cost": False,
        "bottleneck_util": False,
        "mean_latency_ms": False,
        "p95_latency_ms": False,
        "p99_latency_ms": False,
        "mean_jitter_ms": False,
        "packet_loss_pct": False,
        "worst_link_loss_pct": False,
        "jains_fairness": True,
        "decision_time_ms": False
    }

    for v_name in ["plain_dqn", "double_dqn_no_dueling", "dueling_double_dqn_no_per"]:
        paired_effects[v_name] = {}
        var_mat = eval_matrices[v_name]
        for m_name, higher_better in metric_directions.items():
            paired_effects[v_name][m_name] = bootstrap_paired_difference(
                full_mat[m_name], var_mat[m_name], rng, iterations=10000, higher_is_better=higher_better
            )

    # Format output for saving
    ablation_results = {
        "metadata": {
            "topologies": TOPOLOGY_KEYS,
            "workload_seeds": WORKLOAD_SEEDS,
            "flows_per_instance": 150,
            "bootstrap_iterations": 10000,
            "confidence_level": 95,
            "reference_variant": "full_d3qn",
            "training": "1000 episodes, sequential closed-loop MDP, best-validation checkpoint (workload seed 7)",
            "selection": selection,
        },
        "variants": {
            k: {
                "description": v["desc"],
                "summary": {
                    m: {
                        "mean": round(float(np.mean(eval_matrices[k][m])), 4),
                        "std": round(float(np.std(eval_matrices[k][m])), 4),
                        "p95": round(float(np.percentile(eval_matrices[k][m], 95)), 4)
                    }
                    for m in metric_directions
                }
            }
            for k, v in variants.items()
        },
        "paired_bootstrap_against_full_d3qn": paired_effects,
        "raw_matrices": {
            k: {m: eval_matrices[k][m].tolist() for m in metric_directions}
            for k in variants
        }
    }

    out_file = os.path.join(DATA_DIR, "ablation_study_results.json")
    with open(out_file, "w") as f:
        json.dump(ablation_results, f, indent=2)
    print(f"\n[✓] Saved Experiment 1 results to {out_file}")
    return ablation_results


# ============================================================================
# EXPERIMENT 2: Multiple Model Seeds & Hierarchical Variance Decomposition
# ============================================================================

def run_experiment_2_multiple_model_seeds():
    print("\n" + "=" * 90)
    print(" 🎲 EXPERIMENT 2: MULTIPLE MODEL SEEDS (5 MODEL SEEDS x 5 WORKLOAD SEEDS x 5 TOPOLOGIES)")
    print("=" * 90)

    model_seeds = [101, 102, 103, 104, 105]
    all_3d_matrices = {
        "routing_cost": np.zeros((len(model_seeds), len(WORKLOAD_SEEDS), len(TOPOLOGY_KEYS))),
        "bottleneck_util": np.zeros((len(model_seeds), len(WORKLOAD_SEEDS), len(TOPOLOGY_KEYS))),
        "mean_latency_ms": np.zeros((len(model_seeds), len(WORKLOAD_SEEDS), len(TOPOLOGY_KEYS))),
        "p95_latency_ms": np.zeros((len(model_seeds), len(WORKLOAD_SEEDS), len(TOPOLOGY_KEYS))),
        "jains_fairness": np.zeros((len(model_seeds), len(WORKLOAD_SEEDS), len(TOPOLOGY_KEYS))),
        "packet_loss_pct": np.zeros((len(model_seeds), len(WORKLOAD_SEEDS), len(TOPOLOGY_KEYS)))
    }

    model_summaries = {}

    print(f"[*] Training {len(model_seeds)} independent models (1000 episodes, best-validation checkpoint)...")
    done = train_and_evaluate_all([
        (f"seed_{m_seed}", dict(dueling=True, double_dqn=True, use_per=True, seed=m_seed))
        for m_seed in model_seeds])
    for m_idx, m_seed in enumerate(model_seeds):
        eval_res = done[f"seed_{m_seed}"][0]

        for m_name in all_3d_matrices:
            all_3d_matrices[m_name][m_idx, :, :] = eval_res[m_name]

        model_summaries[f"seed_{m_seed}"] = {
            m: {
                "mean": round(float(np.mean(eval_res[m])), 4),
                "std": round(float(np.std(eval_res[m])), 4)
            }
            for m in all_3d_matrices
        }

    # Variance decomposition
    variance_decomp = {
        m: hierarchical_variance_decomposition(all_3d_matrices[m])
        for m in all_3d_matrices
    }

    output = {
        "metadata": {
            "model_seeds": model_seeds,
            "workload_seeds": WORKLOAD_SEEDS,
            "topologies": TOPOLOGY_KEYS,
            "total_evaluations": len(model_seeds) * len(WORKLOAD_SEEDS) * len(TOPOLOGY_KEYS),
            "training": "1000 episodes, sequential closed-loop MDP, best-validation checkpoint (workload seed 7)",
            "selection": {k: v[1] for k, v in done.items()},
        },
        "model_summaries": model_summaries,
        "hierarchical_variance_decomposition": variance_decomp,
        "overall_stability": {
            m: {
                "grand_mean": round(float(np.mean(all_3d_matrices[m])), 4),
                "model_seed_std": round(float(np.std(np.mean(all_3d_matrices[m], axis=(1, 2)))), 4),
                "workload_seed_std": round(float(np.std(np.mean(all_3d_matrices[m], axis=(0, 2)))), 4),
                "topology_std": round(float(np.std(np.mean(all_3d_matrices[m], axis=(0, 1)))), 4)
            }
            for m in all_3d_matrices
        }
    }

    out_file = os.path.join(DATA_DIR, "multiple_model_seeds_results.json")
    with open(out_file, "w") as f:
        json.dump(output, f, indent=2)
    print(f"\n[✓] Saved Experiment 2 results to {out_file}")
    return output


# ============================================================================
# EXPERIMENT 3: Held-Out Topologies (Zero-Shot Out-of-Distribution Generalization)
# ============================================================================

def run_experiment_3_held_out_topologies():
    print("\n" + "=" * 90)
    print(" 🌐 EXPERIMENT 3: HELD-OUT TOPOLOGY GENERALIZATION (CURRICULUM EXCLUSION)")
    print("=" * 90)

    print("[*] Training D3QN with the benchmark fabrics excluded from training AND validation "
          "(random meshes only), and a reference model trained with them; then evaluating both on the fabrics...")
    done = train_and_evaluate_all([
        ("held_out", dict(dueling=True, double_dqn=True, use_per=True, seed=777, is_held_out=True)),
        ("in_curriculum", dict(dueling=True, double_dqn=True, use_per=True, seed=777, is_held_out=False))])
    held_out_res, in_curr_res = done["held_out"][0], done["in_curriculum"][0]
    selection = {k: v[1] for k, v in done.items()}

    metrics = ["routing_cost", "bottleneck_util", "mean_latency_ms", "p95_latency_ms", "mean_jitter_ms",
               "packet_loss_pct", "jains_fairness"]
    rng = np.random.default_rng(2026)

    generalization_gaps = {}
    for m in metrics:
        higher_better = (m == "jains_fairness")
        h_vals = held_out_res[m].ravel()
        i_vals = in_curr_res[m].ravel()
        diff = bootstrap_paired_difference(in_curr_res[m], held_out_res[m], rng, iterations=10000, higher_is_better=higher_better)
        generalization_gaps[m] = {
            "in_curriculum_mean": round(float(np.mean(i_vals)), 4),
            "held_out_mean": round(float(np.mean(h_vals)), 4),
            "gap": round(float(np.mean(h_vals) - np.mean(i_vals)), 4),
            "paired_bootstrap": diff
        }

    output = {
        "metadata": {
            "curriculum_training": "Purely synthetic graphs (Watts-Strogatz + Erdos-Renyi, N in [12, 22])",
            "excluded_topologies": TOPOLOGY_KEYS,
            "evaluated_topologies": TOPOLOGY_KEYS,
            "workload_seeds": WORKLOAD_SEEDS,
            "training": "1000 episodes each; held-out model selected on validation meshes only (fabrics never seen)",
            "selection": selection,
        },
        "generalization_comparison": generalization_gaps,
        "held_out_raw": {m: held_out_res[m].tolist() for m in metrics},
        "in_curriculum_raw": {m: in_curr_res[m].tolist() for m in metrics}
    }

    out_file = os.path.join(DATA_DIR, "held_out_topologies_results.json")
    with open(out_file, "w") as f:
        json.dump(output, f, indent=2)
    print(f"\n[✓] Saved Experiment 3 results to {out_file}")
    return output


# ============================================================================
# EXPERIMENT 4: Optimization Oracle (MILP Unsplittable Multi-Commodity Flow)
# ============================================================================

def solve_umcf_milp_oracle(g, flow_specs, candidate_paths_dict):
    """
    Formulates and solves Unsplittable Multi-Commodity Flow (UMCF) integer linear program:
      min alpha
      s.t. sum_{k} d_k * x_k_p * link_indicator(e in p) <= alpha * C_e  for all e in E
           sum_{p in P_k} x_k_p = 1  for all k
           x_k_p in {0, 1}
    Uses scipy.optimize.milp (HiGHS branch-and-cut solver).
    Returns (alpha_star, selected_paths_indices).
    """
    K = len(flow_specs)
    edges = list(g.edges())
    # Directed edge capacities
    edge_caps = {}
    for u, v in edges:
        c = g[u][v].get('capacity', 100.0)
        edge_caps[(u, v)] = c
        edge_caps[(v, u)] = c
    all_directed_edges = list(edge_caps.keys())
    E = len(all_directed_edges)
    edge_to_idx = {e: i for i, e in enumerate(all_directed_edges)}

    # Path variables: each flow k has len(candidate_paths_dict[k]) choices
    path_counts = [len(candidate_paths_dict[k]) for k in range(K)]
    total_path_vars = sum(path_counts)

    # Variables: [alpha, x_0_0, x_0_1, ..., x_K-1_P-1]
    # Total vars = 1 + total_path_vars
    n_vars = 1 + total_path_vars

    # Objective: min 1.0 * alpha + 0 * x
    c = np.zeros(n_vars)
    c[0] = 1.0

    # Integrality: alpha is continuous (0), all x variables are binary (1)
    integrality = np.zeros(n_vars)
    integrality[1:] = 1

    # Variable bounds: 0 <= alpha <= 5.0, 0 <= x <= 1
    lb = np.zeros(n_vars)
    ub = np.ones(n_vars)
    ub[0] = 5.0  # Max capacity multiplier

    # Constraints:
    # 1. Exactly one path per commodity k: sum_{p} x_k_p = 1
    # 2. Capacity constraints for each edge e: sum_{k, p: e in p} d_k * x_k_p - alpha * C_e <= 0
    num_constraints = K + E
    A_rows = []
    rhs_lb = []
    rhs_ub = []

    # Commodity choice constraints
    var_offset = 1
    for k in range(K):
        row = np.zeros(n_vars)
        for p_idx in range(path_counts[k]):
            row[var_offset + p_idx] = 1.0
        A_rows.append(row)
        rhs_lb.append(1.0)
        rhs_ub.append(1.0)
        var_offset += path_counts[k]

    # Edge capacity constraints
    for e_idx, (u, v) in enumerate(all_directed_edges):
        cap = edge_caps[(u, v)]
        row = np.zeros(n_vars)
        row[0] = -cap  # -alpha * C_e

        var_offset = 1
        for k in range(K):
            demand_k = flow_specs[k][2]
            for p_idx, path in enumerate(candidate_paths_dict[k]):
                # Check if directed edge (u,v) is used by path
                path_edges = [(path[j], path[j+1]) for j in range(len(path)-1)]
                if (u, v) in path_edges:
                    row[var_offset + p_idx] += demand_k
            var_offset += path_counts[k]

        A_rows.append(row)
        rhs_lb.append(-np.inf)
        rhs_ub.append(0.0)

    A = np.array(A_rows)
    rhs_lb = np.array(rhs_lb)
    rhs_ub = np.array(rhs_ub)

    constraints = scipy.optimize.LinearConstraint(A, rhs_lb, rhs_ub)
    res = scipy.optimize.milp(c=c, integrality=integrality, bounds=scipy.optimize.Bounds(lb, ub), constraints=constraints)

    if res.success:
        alpha_star = float(res.x[0])
        return alpha_star, True
    return 1.0, False


def run_experiment_4_optimisation_oracle():
    print("\n" + "=" * 90)
    print(" 🎯 EXPERIMENT 4: OPTIMISATION ORACLE (MILP UMCF VS D3QN & CLASSIC BASELINES)")
    print("=" * 90)

    test_topos = ['tree', 'spineleaf', 'nsfnet']
    oracle_results = {}

    agent = DQNRoutingAgent()
    ckpt_path = config.DEFAULT_MODEL_PATH
    if not agent.load(ckpt_path):
        raise RuntimeError(f"Could not load a compatible checkpoint from {ckpt_path}; "
                           "the oracle comparison must use the trained model.")

    for tid in test_topos:
        g, meta = get_topology(tid)
        edge_nodes = meta.get('edge_nodes', list(g.nodes()))
        core_nodes = meta.get('core_nodes', [0])
        print(f"\n[*] Solving MILP Oracle for topology: {tid} ({len(g)} nodes, {len(g.edges())} edges)...")

        # Slice of 20 concurrent demands
        flow_specs = generate_flow_specs(edge_nodes, len(g), seed=2026, count=20)
        sm = StateManager()
        sm.set_topology(tid, g, meta)

        cand_dict = {}
        for k, (src, dst, mbps, _) in enumerate(flow_specs):
            cand_dict[k] = sm.get_candidate_paths(src, dst, k=4)

        t0 = time.perf_counter()
        alpha_star, ok = solve_umcf_milp_oracle(g, flow_specs, cand_dict)
        oracle_solve_time = (time.perf_counter() - t0) * 1000.0
        print(f"    [HiGHS MILP] Solved in {oracle_solve_time:.1f}ms: Theoretical Optimal Peak Util = {alpha_star*100:.2f}%")

        # Now evaluate each heuristic & D3QN on the exact same static traffic placement
        algorithms = ['OSPF (RFC 2328)', 'Dijkstra SPF', 'ECMP', 'WSP (Widest Path)', 'LLR (Least Loaded)',
                      'Greedy (Min Cost)', 'D3QN (Ours)']
        algo_peaks = {}

        for algo in algorithms:
            sm_test = StateManager()
            sm_test.set_topology(tid, g, meta)
            for k, (src, dst, mbps, dur) in enumerate(flow_specs):
                cand_paths = cand_dict[k]
                if algo == 'OSPF (RFC 2328)':
                    p = ospf_routing(sm_test.graph, src, dst, link_bandwidths=sm_test.link_bandwidths)
                elif algo == 'Dijkstra SPF':
                    p = dijkstra_spf(sm_test.graph, src, dst)
                elif algo == 'ECMP':
                    p = ecmp_routing(sm_test.graph, src, dst, flow_hash=k)
                elif algo == 'WSP (Widest Path)':
                    p = widest_shortest_path(sm_test.graph, src, dst, sm_test.link_utilization, sm_test.link_delays, candidate_paths=cand_paths)
                elif algo == 'LLR (Least Loaded)':
                    p = least_loaded_routing(sm_test.graph, src, dst, sm_test.link_utilization, candidate_paths=cand_paths)
                elif algo == 'Greedy (Min Cost)':
                    p = sm_test.greedy_min_cost_path(cand_paths, mbps)
                elif algo == 'D3QN (Ours)':
                    dec = select_dqn_path(agent, sm_test, src, dst, candidate_paths=cand_paths, demand_mbps=mbps, mode="pure")
                    p = dec['path'] if dec['status'] == 'success' else cand_paths[0]
                sm_test.allocate_dynamic_flow(flow_id=f"oracle_eval_{k}", path=p, mbps=mbps, duration_sec=100.0)

            peak_pct = sm_test.get_traffic_engineering_summary()['peak_bottleneck_util_pct']
            algo_peaks[algo] = peak_pct

        # Compute gaps
        opt_peak_pct = max(1.0, alpha_star * 100.0)
        algo_gaps = {
            algo: {
                "achieved_peak_util_pct": round(algo_peaks[algo], 2),
                "oracle_optimal_util_pct": round(opt_peak_pct, 2),
                "optimality_gap_pct": round(((algo_peaks[algo] - opt_peak_pct) / opt_peak_pct) * 100.0, 2)
            }
            for algo in algorithms
        }

        oracle_results[tid] = {
            "nodes": len(g),
            "edges": len(g.edges()),
            "flow_count": len(flow_specs),
            "oracle_solve_time_ms": round(oracle_solve_time, 2),
            "theoretical_optimal_peak_pct": round(opt_peak_pct, 2),
            "algorithm_comparisons": algo_gaps
        }

    out_file = os.path.join(DATA_DIR, "optimisation_oracle_results.json")
    with open(out_file, "w") as f:
        json.dump(oracle_results, f, indent=2)
    print(f"\n[✓] Saved Experiment 4 results to {out_file}")
    return oracle_results


# ============================================================================
# EXPERIMENT 5: Reward Sensitivity with Retraining
# ============================================================================

def run_experiment_5_reward_sensitivity_retraining():
    """Retrain from scratch under different congestion-barrier settings.

    Sweeps the barrier threshold theta (``congestion_barrier_pct``) and the
    congestion weight ``w_congestion`` of ``controller/reward.py``; every other
    reward weight keeps its default.
    """
    print("\n" + "=" * 90)
    print(" ⚖️ EXPERIMENT 5: REWARD SENSITIVITY WITH RETRAINING (THETA x CONGESTION WEIGHT)")
    print("=" * 90)

    theta_vals = [0.6, 0.7, 0.8]
    w_cong_vals = [0.5, 1.0, 2.0]

    sweep_records = {}
    grid = [(theta, w_cong) for theta in theta_vals for w_cong in w_cong_vals]
    print(f"[*] Retraining {len(grid)} agents from scratch (1000 episodes each). Training uses the swept reward; "
          "checkpoint selection and evaluation use the default routing cost, so all settings are judged "
          "on the same objective.")
    done = train_and_evaluate_all([
        (f"theta_{theta}_wcong_{w_cong}",
         dict(dueling=True, double_dqn=True, use_per=True, seed=42,
              reward_params={"congestion_barrier_pct": theta * 100.0, "w_congestion": w_cong}))
        for theta, w_cong in grid])

    for theta, w_cong in grid:
        key = f"theta_{theta}_wcong_{w_cong}"
        res, sel = done[key]
        sweep_records[key] = {
            "theta_congestion": theta,
            "w_congestion": w_cong,
            "selection": sel,
            "metrics": {
                "routing_cost_mean": round(float(np.nanmean(res["routing_cost"])), 4),
                "bottleneck_util_mean": round(float(np.nanmean(res["bottleneck_util"])), 2),
                "latency_mean_ms": round(float(np.nanmean(res["mean_latency_ms"])), 2),
                "p95_latency_ms": round(float(np.nanmean(res["p95_latency_ms"])), 2),
                "packet_loss_pct": round(float(np.nanmean(res["packet_loss_pct"])), 4),
                "jains_fairness": round(float(np.nanmean(res["jains_fairness"])), 4)
            }
        }

    out_file = os.path.join(DATA_DIR, "reward_sensitivity_retraining_results.json")
    with open(out_file, "w") as f:
        json.dump(sweep_records, f, indent=2)
    print(f"\n[✓] Saved Experiment 5 results to {out_file}")
    return sweep_records


# ============================================================================
# Master Runner
# ============================================================================

def main():
    print("=" * 90)
    print(" 🚀 COMMENCING MASTER PHASE 1 EXPERIMENTAL SUITE FOR EC499 GRADUATION THESIS")
    print("=" * 90)

    t_start = time.time()
    force_rerun = "--force" in sys.argv

    f1 = os.path.join(DATA_DIR, "ablation_study_results.json")
    if os.path.exists(f1) and not force_rerun:
        print(f"[✓] Experiment 1 already completed ({f1}). Reusing results.")
    else:
        run_experiment_1_ablation()

    f2 = os.path.join(DATA_DIR, "multiple_model_seeds_results.json")
    if os.path.exists(f2) and not force_rerun:
        print(f"[✓] Experiment 2 already completed ({f2}). Reusing results.")
    else:
        run_experiment_2_multiple_model_seeds()

    f3 = os.path.join(DATA_DIR, "held_out_topologies_results.json")
    if os.path.exists(f3) and not force_rerun:
        print(f"[✓] Experiment 3 already completed ({f3}). Reusing results.")
    else:
        run_experiment_3_held_out_topologies()

    f4 = os.path.join(DATA_DIR, "optimisation_oracle_results.json")
    if os.path.exists(f4) and not force_rerun:
        print(f"[✓] Experiment 4 already completed ({f4}). Reusing results.")
    else:
        run_experiment_4_optimisation_oracle()

    f5 = os.path.join(DATA_DIR, "reward_sensitivity_retraining_results.json")
    if os.path.exists(f5) and not force_rerun:
        print(f"[✓] Experiment 5 already completed ({f5}). Reusing results.")
    else:
        run_experiment_5_reward_sensitivity_retraining()

    total_time = time.time() - t_start
    print("\n" + "=" * 90)
    print(f" 🏁 ALL PHASE 1 EXPERIMENTS EXECUTED IN {total_time/60.0:.1f} MINUTES!")
    print(f" Data files written to: {DATA_DIR}")
    print("=" * 90)


if __name__ == '__main__':
    main()
