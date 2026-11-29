#!/usr/bin/env python3
"""
Deep Q-Network (DQN) Training & Evaluation Suite for Adaptive SDN Traffic Engineering (EC499).
Fulfills EC499 Proposal Objectives 1, 3, 4, 5 and Procedure 4:
 - Trains Double DQN Agent with Prioritized Experience Replay (PER) using 3-Phase Curriculum.
 - Simulates synthetic traffic patterns (Poisson bursts, core jamming, asymmetric loads).
 - Tracks Throughput, Bottleneck Utilization, Latency, Jitter, Packet Loss, and Loss/Reward convergence.
 - Saves trained weights in models/dqn_router.pth.
 - Generates publication-grade convergence figures in logs/plots/dqn_te_training_convergence.png.
"""

import sys
import os
import time
import json
import csv
import random

# Auto-detect and activate virtualenv if running with system python
def _bootstrap_environment():
    try:
        import numpy  # noqa: F401
        import torch  # noqa: F401
        import matplotlib  # noqa: F401
        return
    except ImportError:
        pass
    candidates = [
        os.path.expanduser('~/ec499_env/bin/python3'),
        os.path.expanduser('~/ec499_env/bin/python'),
        os.path.join(os.path.dirname(os.path.abspath(__file__)), '.venv', 'bin', 'python3'),
        os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), '.venv', 'bin', 'python3'),
        os.path.join(os.path.dirname(os.path.abspath(__file__)), 'venv', 'bin', 'python3'),
        os.path.expanduser('~/.venv/bin/python3'),
    ]
    for cand in candidates:
        cand_prefix = os.path.dirname(os.path.dirname(os.path.abspath(cand)))
        if os.path.exists(cand) and os.access(cand, os.X_OK) and cand_prefix != sys.prefix:
            try:
                os.execv(cand, [cand] + sys.argv)
            except Exception:
                pass

    lib_candidates = [
        os.path.expanduser('~/ec499_env/lib'),
        os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), '.venv', 'lib'),
        os.path.join(os.path.dirname(os.path.abspath(__file__)), '.venv', 'lib'),
        os.path.expanduser('~/.venv/lib'),
    ]
    for lib_dir in lib_candidates:
        if os.path.isdir(lib_dir):
            for entry in os.listdir(lib_dir):
                sp = os.path.join(lib_dir, entry, 'site-packages')
                if os.path.isdir(sp) and sp not in sys.path:
                    sys.path.insert(0, sp)

_bootstrap_environment()

import numpy as np
import networkx as nx
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

# Setup path imports
_CURR_DIR = os.path.dirname(os.path.abspath(__file__))
BASE_DIR = _CURR_DIR if os.path.exists(os.path.join(_CURR_DIR, 'agent')) else os.path.dirname(_CURR_DIR)
sys.path.append(os.path.join(BASE_DIR, 'agent'))
sys.path.append(os.path.join(BASE_DIR, 'controller'))
sys.path.append(os.path.join(BASE_DIR, 'topology'))
sys.path.append(BASE_DIR)

import config
from config import (
    PLOTS_DIR,
    DEFAULT_MODEL_PATH,
    METRICS_CSV_PATH,
    EVALUATION_RESULTS_PATH,
    STATE_SIZE,
    ACTION_SIZE,
    LEARNING_RATE,
    MEMORY_SIZE,
    BATCH_SIZE,
    TORCH_DEVICE,
    K_CANDIDATE_PATHS,
    GAMMA,
)
from dqn_router import DQNRoutingAgent
from state_manager import StateManager
from topology_library import ALL_TOPOLOGY_BUILDERS
from traditional_routing import compute_path_metrics


def build_evaluation_topology():
    """Builds the 7-switch hierarchical tree topology with cross-links."""
    g = nx.DiGraph()
    for i in range(1, 8):
        g.add_node(i)

    links = [
        (1, 2, 100.0, 2.0), (2, 1, 100.0, 2.0),
        (1, 3, 100.0, 2.0), (3, 1, 100.0, 2.0),
        (2, 4, 50.0, 3.0),  (4, 2, 50.0, 3.0),
        (2, 5, 50.0, 3.0),  (5, 2, 50.0, 3.0),
        (3, 6, 50.0, 3.0),  (6, 3, 50.0, 3.0),
        (3, 7, 50.0, 3.0),  (7, 3, 50.0, 3.0),
        # Redundant cross links
        (4, 6, 30.0, 8.0),  (6, 4, 30.0, 8.0),
        (5, 7, 30.0, 8.0),  (7, 5, 30.0, 8.0),
    ]
    for u, v, bw, lat in links:
        g.add_edge(u, v, capacity=bw, delay=lat, util=0.0)
    return g


TRAIN_RANDOM_TOPOLOGY_SEED_BASE = 100_000   # disjoint from blind-evaluation seeds
VALIDATION_WORKLOAD_SEED = 7                # test/report workloads use seed 42
_REWARD_WEIGHT_ATTRS = ('w_hops', 'w_delay', 'w_congestion', 'w_jitter', 'w_loss', 'congestion_barrier_pct')


def _training_scenario(sm, rng, core_nodes):
    """Randomised background load + congestion pattern for one episode.

    The distribution deliberately spans light load, partial/full core jams of
    varying severity, and random hotspots, so the reference benchmark condition
    (half the cores jammed at 90 %) is one point inside it rather than the only
    condition ever seen.
    """
    sm.reset_simulation()
    edges = list(sm.graph.edges())
    bg_max = rng.uniform(0.05, 0.40)
    util = {}
    for u, v in edges:
        if (v, u) in util:
            util[(u, v)] = util[(v, u)]
        else:
            util[(u, v)] = rng.uniform(0.0, bg_max)
    mode = rng.choices(['nominal', 'core_jam', 'hotspots'], weights=[0.2, 0.55, 0.25])[0]
    if mode == 'core_jam' and core_nodes:
        ratio = rng.choice([0.25, 0.5, 0.5, 0.75, 1.0])
        jammed = set(rng.sample(list(core_nodes), max(1, int(round(len(core_nodes) * ratio)))))
        lo = rng.uniform(0.55, 0.95)
        for u, v in edges:
            if u in jammed or v in jammed:
                util[(u, v)] = rng.uniform(lo, 0.98)
    elif mode == 'hotspots' and edges:
        for u, v in rng.sample(edges, max(1, len(edges) // 8)):
            level = rng.uniform(0.7, 0.98)
            util[(u, v)] = level
            if (v, u) in util:
                util[(v, u)] = level
    for e in edges:
        sm.link_utilization[e] = util[e]
        sm._recalculate_link_metrics(e)
    return mode


VALIDATION_MESH_SEEDS = (1001, 1002, 1003, 1004, 1005)  # disjoint from training (>=100000) and test (1..10)
_VALIDATION_REFERENCE = {}


def _validation_instances():
    """The five validation random meshes (the fabrics are added by the callers)."""
    from topology_library import build_random_topology
    meshes = []
    for s in VALIDATION_MESH_SEEDS:
        n_nodes = 10 + (s * 7) % 11
        g, meta = build_random_topology(num_nodes=n_nodes, p_edge=0.30, seed=s)
        meshes.append((f"val_mesh_{s}", f"Validation mesh seed {s}", g, meta))
    return meshes


def _protocols():
    """Validation workloads: the standard light-flow protocol and the heavy-flow protocol."""
    return [{}, {'demand_range': getattr(config, 'HEAVY_PROTOCOL_DEMAND_MBPS', (15.0, 60.0)),
                 'flow_count': getattr(config, 'HEAVY_PROTOCOL_FLOWS', 40)}]


def _validation_reference(seed):
    """Per-instance cost of the best load-aware heuristic (WSP or LLR) on the validation set (cached).

    Order: for each protocol (standard, heavy), the five fabrics then the five validation meshes.
    """
    from benchmark_routing_algorithms import run_routing_tournament
    if seed not in _VALIDATION_REFERENCE:
        heuristics = ['WSP (Widest Path)', 'LLR (Least Loaded)']
        ref = []
        for proto in _protocols():
            fab = run_routing_tournament(agent=None, seed=seed, algorithms=heuristics, generate_plots=False,
                                         verbose=False, save_json=False, **proto)
            mesh = run_routing_tournament(agent=None, seed=seed, algorithms=heuristics, generate_plots=False,
                                          verbose=False, save_json=False, custom_topologies=_validation_instances(),
                                          **proto)
            ref.append(([min(fab['routing_cost'][a][i] for a in heuristics) for i in range(len(fab['topologies']))],
                        [min(mesh['routing_cost'][a][i] for a in heuristics) for i in range(len(mesh['topologies']))]))
        _VALIDATION_REFERENCE[seed] = ref
    return _VALIDATION_REFERENCE[seed]


def _greedy_validation_cost(agent, seed, meshes_only=False):
    """Validation score of the greedy policy (lower is better).

    Mean, over the five reference fabrics and five validation meshes under both the
    standard (3-7 Mbps) and the heavy-flow protocol, of the policy's routing cost divided
    by the best load-aware heuristic's cost on the same instance.  1.0 means parity with
    the best heuristic.  Uses workload seed ``seed`` (7) and mesh seeds 1001-1005; test
    data (workload seed 42, mesh seeds 1-10) is never touched.  ``meshes_only`` drops the
    fabrics (used when the fabrics must stay unseen, e.g. the held-out-topology experiment).
    """
    from benchmark_routing_algorithms import run_routing_tournament
    ratios, detail = [], {'fabric_costs': [], 'mesh_costs': []}
    for proto, (fab_ref, mesh_ref) in zip(_protocols(), _validation_reference(seed)):
        if not meshes_only:
            fab = run_routing_tournament(agent=agent, seed=seed, algorithms=['DQN (Ours)'], generate_plots=False,
                                         verbose=False, save_json=False, **proto)
            costs = list(fab['routing_cost']['DQN (Ours)'])
            detail['fabric_costs'] += costs
            ratios += [c / max(1e-9, r) for c, r in zip(costs, fab_ref)]
        mesh = run_routing_tournament(agent=agent, seed=seed, algorithms=['DQN (Ours)'], generate_plots=False,
                                      verbose=False, save_json=False, custom_topologies=_validation_instances(),
                                      **proto)
        costs = list(mesh['routing_cost']['DQN (Ours)'])
        detail['mesh_costs'] += costs
        ratios += [c / max(1e-9, r) for c, r in zip(costs, mesh_ref)]
    return float(np.mean(ratios)), detail


def run_training_episodes(agent, sample_topology, episodes, rng, flows_per_episode=40, k_paths=None,
                          batch_size=None, reward_overrides=None, explore_fraction=0.6,
                          on_episode_end=None):
    """Core sequential closed-loop MDP training loop (shared by every trainer).

    ``sample_topology(ep, rng) -> (state_manager, meta, key)`` supplies the
    network for each episode.  An episode is a stream of ``flows_per_episode``
    flow arrivals; for flow t the agent observes s_t (candidate-path features
    for that flow's src/dst/demand), picks a path, the flow is placed and holds
    bandwidth for its lifetime, the simulated clock advances, expired flows
    leave, and s_{t+1} is the state of the *next* arriving flow.  Reward is
    ``routing_reward`` of the chosen path after placement (the flow's own load
    included).  ``reward_overrides`` replaces individual reward weights (used by
    the reward-sensitivity study).  Returns per-episode history.
    """
    from types import SimpleNamespace
    from reward import routing_reward

    k_val = k_paths or K_CANDIDATE_PATHS
    batch_sz = batch_size or BATCH_SIZE
    explore_end = max(1, int(episodes * explore_fraction))
    history = {k: [] for k in ('episodes', 'rewards', 'losses', 'dqn_bottleneck', 'spf_bottleneck',
                               'latency_ms', 'jitter_ms', 'packet_loss_pct', 'epsilons', 'topology', 'scenario')}

    for ep in range(1, episodes + 1):
        # Exploration: linear 1.0 -> 0.05 over the first part of training, then 0.02.
        if ep <= explore_end:
            agent.epsilon = max(0.05, 1.0 - 0.95 * (ep - 1) / max(1, explore_end - 1))
        else:
            agent.epsilon = 0.02

        sm, meta, topo_key = sample_topology(ep, rng)
        edge_nodes = meta.get('edge_nodes') or list(sm.graph.nodes())
        core_nodes = meta.get('core_nodes') or []
        scenario = _training_scenario(sm, rng, core_nodes)
        weights = sm
        if reward_overrides:
            weights = SimpleNamespace(**{a: reward_overrides.get(a, getattr(sm, a)) for a in _REWARD_WEIGHT_ATTRS})

        def draw_flow():
            src = rng.choice(edge_nodes)
            dst = rng.choice([x for x in edge_nodes if x != src])
            lo, hi = (getattr(config, 'TRAINING_HEAVY_DEMAND_MBPS', (20.0, 80.0))
                      if rng.random() < getattr(config, 'TRAINING_HEAVY_FRACTION', 0.25)
                      else getattr(config, 'TRAINING_DEMAND_MBPS', (1.5, 20.0)))
            demand = float(np.exp(rng.uniform(np.log(lo), np.log(hi))))
            return src, dst, demand, rng.uniform(5.0, 40.0)

        clock = 0.0
        flow = draw_flow()
        cands = sm.get_candidate_paths(flow[0], flow[1], k=k_val)
        state = sm.get_routing_state(flow[0], flow[1], demand_mbps=flow[2])
        ep_r, ep_l, ep_u, ep_su, ep_lat, ep_jit, ep_loss = [], [], [], [], [], [], []

        for t in range(flows_per_episode):
            demand, duration = flow[2], flow[3]
            if not cands:
                flow = draw_flow()
                cands = sm.get_candidate_paths(flow[0], flow[1], k=k_val)
                state = sm.get_routing_state(flow[0], flow[1], demand_mbps=flow[2])
                continue
            action = agent.act(state, explore=True, candidate_count=len(cands))
            chosen = cands[action]

            # Arrival view (logged for the convergence curves).
            m_pre = compute_path_metrics(chosen, sm.link_utilization, sm.link_delays, sm.link_bandwidths)
            m_spf = compute_path_metrics(cands[0], sm.link_utilization, sm.link_delays, sm.link_bandwidths)

            sm.allocate_dynamic_flow(flow_id=f"train_{ep}_{t}", path=chosen, mbps=demand,
                                     duration_sec=duration, now=clock)
            m_post = compute_path_metrics(chosen, sm.link_utilization, sm.link_delays, sm.link_bandwidths)
            reward = routing_reward(m_post, weights)

            clock += rng.uniform(0.2, 0.8)
            sm.step_dynamic_flows(current_time=clock)

            flow = draw_flow()
            next_cands = sm.get_candidate_paths(flow[0], flow[1], k=k_val)
            next_state = sm.get_routing_state(flow[0], flow[1], demand_mbps=flow[2])
            done = (t == flows_per_episode - 1)
            agent.remember(state, action, reward, next_state, done,
                           next_action_count=max(1, len(next_cands)))
            loss_val = agent.train(batch_size=batch_sz)

            state, cands = next_state, next_cands
            ep_r.append(reward)
            if loss_val is not None:
                ep_l.append(loss_val)
            ep_u.append(m_pre['bottleneck_util'] * 100.0)
            ep_su.append(m_spf['bottleneck_util'] * 100.0)
            ep_lat.append(m_pre['total_delay'])
            ep_jit.append(m_pre['jitter'])
            ep_loss.append(m_pre['packet_loss'])

        sm.clear_dynamic_flows()
        history['episodes'].append(ep)
        history['rewards'].append(float(np.sum(ep_r)) if ep_r else 0.0)
        history['losses'].append(float(np.mean(ep_l)) if ep_l else 0.0)
        history['dqn_bottleneck'].append(float(np.mean(ep_u)) if ep_u else 0.0)
        history['spf_bottleneck'].append(float(np.mean(ep_su)) if ep_su else 0.0)
        history['latency_ms'].append(float(np.mean(ep_lat)) if ep_lat else 0.0)
        history['jitter_ms'].append(float(np.mean(ep_jit)) if ep_jit else 0.0)
        history['packet_loss_pct'].append(float(np.mean(ep_loss)) if ep_loss else 0.0)
        history['epsilons'].append(agent.epsilon)
        history['topology'].append(topo_key)
        history['scenario'].append(scenario)
        if on_episode_end is not None:
            on_episode_end(ep, history)

    agent.epsilon = agent.epsilon_min
    return history


def make_topology_sampler(random_topology_fraction=0.3, seed=None, topology_ids=None):
    """Cycles the reference fabrics and mixes in random meshes (seeds disjoint from evaluation)."""
    from topology_library import build_random_topology
    fixed = {}
    for tid, builder in ALL_TOPOLOGY_BUILDERS.items():
        if topology_ids is not None and tid not in topology_ids:
            continue
        g, meta = builder()
        t_sm = StateManager()
        t_sm.set_topology(tid, g, meta)
        fixed[tid] = (t_sm, meta)
    fixed_ids = list(fixed.keys())

    def sample(ep, rng):
        if not fixed_ids or rng.random() < random_topology_fraction:
            n = rng.randint(10, 20)
            g, meta = build_random_topology(num_nodes=n, p_edge=rng.uniform(0.2, 0.35),
                                            seed=TRAIN_RANDOM_TOPOLOGY_SEED_BASE + ep + 1000 * (seed or 0))
            sm = StateManager()
            sm.set_topology('random', g, meta)
            return sm, meta, f"random{n}"
        tid = fixed_ids[(ep - 1) % len(fixed_ids)]
        sm, meta = fixed[tid]
        return sm, meta, tid
    return sample


def run_full_training(
    episodes=600,
    lr=None,
    memory_size=None,
    batch_size=None,
    save_model_path=None,
    csv_metrics_path=None,
    eval_json_path=None,
    plots_dir=None,
    device=None,
    k_paths=None,
    seed=None,
    gamma=None,
    flows_per_episode=40,
    random_topology_fraction=0.3,
    eval_every=25,
    validation_seed=VALIDATION_WORKLOAD_SEED,
):
    """Train and save the deployed D3QN router (see ``run_training_episodes``).

    Model selection: every ``eval_every`` episodes the greedy policy is scored
    on a held-out validation workload seed (never the reporting seed 42); the
    weights with the lowest validation routing cost are kept.
    """
    import torch

    print("=" * 85)
    print(f" 🚀 D3QN SEQUENTIAL TRAFFIC-ENGINEERING TRAINING ({episodes} episodes x {flows_per_episode} flows)")
    print("=" * 85)

    lr_val = lr if lr is not None else LEARNING_RATE
    mem_size = memory_size if memory_size is not None else MEMORY_SIZE
    batch_sz = batch_size if batch_size is not None else BATCH_SIZE
    save_ckpt = save_model_path or os.environ.get('SDN_MODEL_PATH', DEFAULT_MODEL_PATH)
    csv_path = csv_metrics_path or os.environ.get('SDN_METRICS_CSV', METRICS_CSV_PATH)
    eval_path = eval_json_path or os.environ.get('SDN_EVALUATION_RESULTS', EVALUATION_RESULTS_PATH)
    plots_out = plots_dir or os.environ.get('SDN_PLOTS_DIR', PLOTS_DIR)
    dev = device or TORCH_DEVICE
    gamma_val = GAMMA if gamma is None else float(gamma)

    rng = random.Random(seed)
    if seed is not None:
        random.seed(seed)
        np.random.seed(seed)
        torch.manual_seed(seed)
        print(f" • Reproducible run: seed={seed}")

    router_agent = DQNRoutingAgent(
        state_size=STATE_SIZE, action_size=ACTION_SIZE, lr=lr_val, gamma=gamma_val,
        memory_size=mem_size, epsilon_decay=1.0, device=dev,
    )
    print(f" • State size {STATE_SIZE} | actions {ACTION_SIZE} | gamma {gamma_val} | lr {lr_val} | batch {batch_sz}")

    validation_curve = []
    best = {'cost': float('inf'), 'episode': 0, 'state': None}

    def on_episode_end(ep, history):
        if ep % eval_every and ep != episodes:
            return
        val_cost, _ = _greedy_validation_cost(router_agent, validation_seed)
        validation_curve.append({'episode': ep, 'validation_cost': round(val_cost, 4)})
        marker = ''
        if val_cost < best['cost']:
            best.update(cost=val_cost, episode=ep,
                        state={k: v.detach().clone() for k, v in router_agent.model.state_dict().items()})
            marker = '  <- best'
        last = slice(-eval_every, None)
        print(f"[Ep {ep:04d}/{episodes}] return {np.mean(history['rewards'][last]):7.2f} | "
              f"loss {np.mean(history['losses'][last]):.4f} | bottleneck {np.mean(history['dqn_bottleneck'][last]):5.1f}% "
              f"(SPF {np.mean(history['spf_bottleneck'][last]):5.1f}%) | eps {router_agent.epsilon:.2f} | "
              f"val cost {val_cost:.4f}{marker}")

    start_time = time.time()
    history = run_training_episodes(
        router_agent, make_topology_sampler(random_topology_fraction, seed), episodes, rng,
        flows_per_episode=flows_per_episode, k_paths=k_paths, batch_size=batch_sz,
        on_episode_end=on_episode_end,
    )
    elapsed = time.time() - start_time
    print(f"\n[Completed] {episodes} episodes in {elapsed:.1f} s; best validation cost "
          f"{best['cost']:.4f} at episode {best['episode']}.")

    os.makedirs(os.path.dirname(os.path.abspath(csv_path)), exist_ok=True)
    with open(csv_path, 'w', newline='') as csv_file:
        csv_writer = csv.writer(csv_file)
        csv_writer.writerow(['episode', 'reward', 'loss', 'dqn_bottleneck', 'spf_bottleneck', 'latency_ms',
                             'jitter_ms', 'loss_pct', 'epsilon', 'topology', 'scenario'])
        for i, ep in enumerate(history['episodes']):
            csv_writer.writerow([ep, round(history['rewards'][i], 4), round(history['losses'][i], 5),
                                 round(history['dqn_bottleneck'][i], 2), round(history['spf_bottleneck'][i], 2),
                                 round(history['latency_ms'][i], 2), round(history['jitter_ms'][i], 3),
                                 round(history['packet_loss_pct'][i], 3), round(history['epsilons'][i], 3),
                                 history['topology'][i], history['scenario'][i]])

    if best['state'] is not None:
        router_agent.model.load_state_dict(best['state'])
        router_agent.target_model.load_state_dict(best['state'])
    os.makedirs(os.path.dirname(os.path.abspath(save_ckpt)), exist_ok=True)
    router_agent.save(save_ckpt)
    print(f"[Saved] Checkpoint saved to {save_ckpt}")

    tail = slice(-max(1, episodes // 5), None)
    eval_results = {
        'total_episodes': episodes,
        'flows_per_episode': flows_per_episode,
        'total_decisions': episodes * flows_per_episode,
        'seed': seed,
        'gamma': gamma_val,
        'state_size': STATE_SIZE,
        'formulation': 'sequential closed-loop MDP (episode = stream of flow arrivals; '
                       'next state = next flow after placement; terminal at episode end)',
        'reward': 'shared multi-objective routing_reward (controller/reward.py), post-placement',
        'model_selection': f'best validation score (mean cost ratio to the best load-aware heuristic on 5 fabrics '
                           f'+ 5 validation meshes, workload seed {validation_seed}) '
                           f'(reporting uses seed 42), evaluated every {eval_every} episodes',
        'best_validation_cost': round(best['cost'], 4),
        'best_episode': best['episode'],
        'validation_curve': validation_curve,
        'training_time_seconds': round(elapsed, 1),
        'final_mean_episode_return': round(float(np.mean(history['rewards'][tail])), 3),
        'final_mean_loss': round(float(np.mean(history['losses'][tail])), 5),
        'final_dqn_bottleneck_pct': round(float(np.mean(history['dqn_bottleneck'][tail])), 2),
        'final_spf_bottleneck_pct': round(float(np.mean(history['spf_bottleneck'][tail])), 2),
        'congestion_relief_pct': round(float(np.mean(history['spf_bottleneck'][tail])
                                             - np.mean(history['dqn_bottleneck'][tail])), 2),
        'final_latency_ms': round(float(np.mean(history['latency_ms'][tail])), 2),
        'final_jitter_ms': round(float(np.mean(history['jitter_ms'][tail])), 3),
        'final_packet_loss_pct': round(float(np.mean(history['packet_loss_pct'][tail])), 3),
        'exploration': 'linear epsilon 1.0 -> 0.05 over first 60% of episodes, then 0.02',
    }
    os.makedirs(os.path.dirname(os.path.abspath(eval_path)), exist_ok=True)
    with open(eval_path, 'w') as f:
        json.dump(eval_results, f, indent=2)

    explore_end = int(episodes * 0.6)
    plot_convergence_dashboard(history, explore_end, explore_end, episodes, plots_dir=plots_out)
    return eval_results


def plot_convergence_dashboard(history, p1_end, p2_end, total_episodes, plots_dir=None):
    """Generates 4-panel publication-grade convergence dashboard."""
    fig, axes = plt.subplots(2, 2, figsize=(14, 9))
    plt.subplots_adjust(hspace=0.32, wspace=0.25)

    total_episodes = len(history['episodes']) or total_episodes
    window = max(1, min(total_episodes, max(10, total_episodes // 50)))
    def smooth(arr):
        return np.convolve(arr, np.ones(window)/window, mode='valid')

    x_smooth = np.arange(window, total_episodes + 1)

    # 1. Episode Reward
    ax1 = axes[0, 0]
    ax1.plot(history['episodes'], history['rewards'], color='#1f77b4', alpha=0.10)
    ax1.plot(x_smooth, smooth(history['rewards']), color='#1f77b4', linewidth=2.0, label='Episode return (smoothed)')
    ax1.axvline(p1_end, color='red', linestyle='--', alpha=0.7, label='End of exploration decay')
    ax1.set_title("Episode Return (sum of per-flow rewards)", fontsize=11, fontweight='bold')
    ax1.set_ylabel("Reward")
    ax1.set_xlabel("Training Episodes")
    lo, hi = np.percentile(history['rewards'], [2, 99.5])
    pad = 0.1 * max(1e-6, hi - lo)
    ax1.set_ylim(lo - pad, hi + pad)
    ax1.grid(True, linestyle='--', alpha=0.4)
    ax1.legend(loc='lower right', fontsize=8)

    # 2. Bellman Loss
    ax2 = axes[0, 1]
    ax2.plot(history['episodes'], history['losses'], color='#d62728', alpha=0.15)
    ax2.plot(x_smooth, smooth(history['losses']), color='#d62728', linewidth=2.0, label='Smooth L1 Loss')
    ax2.axvline(p1_end, color='red', linestyle='--', alpha=0.7)
    ax2.axvline(p2_end, color='green', linestyle='--', alpha=0.7)
    ax2.set_title("Double DQN Loss Stabilization", fontsize=11, fontweight='bold')
    ax2.set_ylabel("Loss")
    ax2.set_xlabel("Training Episodes")
    ax2.grid(True, linestyle='--', alpha=0.4)
    ax2.legend(loc='upper right', fontsize=8)

    # 3. Bottleneck Congestion: DQN vs Dijkstra SPF Baseline
    ax3 = axes[1, 0]
    ax3.plot(x_smooth, smooth(history['spf_bottleneck']), color='#7f7f7f', linestyle='--', linewidth=1.8, label='SPF Baseline Load')
    ax3.plot(x_smooth, smooth(history['dqn_bottleneck']), color='#2ca02c', linewidth=2.2, label='DQN Optimized Load')
    ax3.set_title("Bottleneck Link Utilization: DQN vs SPF Baseline", fontsize=11, fontweight='bold')
    ax3.set_ylabel("Bottleneck Utilization (%)")
    ax3.set_xlabel("Training Episodes")
    ax3.grid(True, linestyle='--', alpha=0.4)
    ax3.legend(loc='upper right', fontsize=8)

    # 4. Latency, Jitter, and Packet Loss Convergence (Dual Y-Axis)
    ax4 = axes[1, 1]
    l1 = ax4.plot(x_smooth, smooth(history['latency_ms']), color='#ff7f0e', linewidth=1.8, label='Latency (ms)')
    l2 = ax4.plot(x_smooth, smooth(history['jitter_ms']), color='#9467bd', linewidth=1.8, label='Jitter (ms)')
    ax4.set_title("Latency, Jitter & Packet Loss Dynamics", fontsize=11, fontweight='bold')
    ax4.set_ylabel("Delay & Jitter (ms)")
    ax4.set_xlabel("Training Episodes")
    ax4.grid(True, linestyle='--', alpha=0.4)

    # Secondary Y-Axis for Packet Loss (%)
    ax4_loss = ax4.twinx()
    l3 = ax4_loss.plot(x_smooth, smooth(history['packet_loss_pct']), color='#e377c2', linewidth=2.0, linestyle='-.', label='Packet Loss (%)')
    ax4_loss.set_ylabel("Packet Loss (%)", color='#c51b8a', fontweight='bold', fontsize=10)
    ax4_loss.tick_params(axis='y', labelcolor='#c51b8a')
    smooth_loss = smooth(history['packet_loss_pct'])
    ax4_loss.set_ylim(0, max(4.0, float(np.max(smooth_loss)) * 1.35))

    lines = l1 + l2 + l3
    labels = [l.get_label() for l in lines]
    ax4.legend(lines, labels, loc='upper right', fontsize=8)

    plt.suptitle("Deep Q-Network Adaptive Traffic Engineering: Training Progression & Metric Convergence\n(EC499 - University of Tripoli)", fontsize=13, fontweight='bold')
    out_dir = plots_dir or PLOTS_DIR
    os.makedirs(out_dir, exist_ok=True)
    plot_file = os.path.join(out_dir, 'dqn_te_training_convergence.png')
    plt.savefig(plot_file, dpi=300, bbox_inches='tight')
    plt.close()
    print(f"[Plot] Convergence dashboard saved to {plot_file}")


def replot_convergence_from_csv(csv_path=None, plots_dir=None):
    """Re-generates publication convergence figure directly from logged metrics CSV."""
    resolved_csv = csv_path or METRICS_CSV_PATH
    if not os.path.exists(resolved_csv):
        print(f"Error: {resolved_csv} not found.")
        return
    history = {
        'episodes': [], 'rewards': [], 'losses': [],
        'dqn_bottleneck': [], 'spf_bottleneck': [],
        'latency_ms': [], 'jitter_ms': [], 'packet_loss_pct': [], 'epsilons': []
    }
    with open(resolved_csv, 'r') as f:
        reader = csv.DictReader(f)
        for row in reader:
            history['episodes'].append(int(row['episode']))
            history['rewards'].append(float(row['reward']))
            history['losses'].append(float(row['loss']))
            history['dqn_bottleneck'].append(float(row['dqn_bottleneck']))
            history['spf_bottleneck'].append(float(row['spf_bottleneck']))
            history['latency_ms'].append(float(row['latency_ms']))
            history['jitter_ms'].append(float(row['jitter_ms']))
            history['packet_loss_pct'].append(float(row['loss_pct']))
            history['epsilons'].append(float(row['epsilon']))
    episodes = len(history['episodes'])
    p1_end = int(episodes * 0.25)
    p2_end = int(episodes * 0.75)
    plot_convergence_dashboard(history, p1_end, p2_end, episodes, plots_dir=plots_dir)


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser(description="Deep Q-Network Traffic Engineering Training & Benchmarking (EC499)")
    parser.add_argument('episodes_pos', nargs='?', type=int, default=None, help="Optional positional episodes argument (default: 600)")
    parser.add_argument('--episodes', '-e', type=int, default=None, help="Number of training episodes (default: 600)")
    parser.add_argument('--replot', action='store_true', help="Re-generate convergence plots from existing CSV metrics")
    parser.add_argument('--csv-path', type=str, default=None, help=f"Path to training metrics CSV (default: {METRICS_CSV_PATH})")
    parser.add_argument('--model-path', '-m', type=str, default=None, help=f"Path to save/load trained model weights (default: {DEFAULT_MODEL_PATH})")
    parser.add_argument('--output-json', '-o', type=str, default=None, help=f"Path to save evaluation summary JSON (default: {EVALUATION_RESULTS_PATH})")
    parser.add_argument('--plots-dir', type=str, default=None, help=f"Directory to save generated convergence figures (default: {PLOTS_DIR})")
    parser.add_argument('--lr', type=float, default=None, help=f"Learning rate for Adam optimizer (default: {LEARNING_RATE})")
    parser.add_argument('--memory-size', type=int, default=None, help=f"Capacity of Prioritized Experience Replay buffer (default: {MEMORY_SIZE})")
    parser.add_argument('--batch-size', type=int, default=None, help=f"Mini-batch size for training steps (default: {BATCH_SIZE})")
    parser.add_argument('--device', type=str, default=None, help="Computation device: 'cpu', 'cuda', or auto")
    parser.add_argument('--candidate-paths', '-k', type=int, default=None, help=f"Candidate paths count K (default: {K_CANDIDATE_PATHS})")
    parser.add_argument('--seed', type=int, default=None, help="Seed Python/NumPy/PyTorch RNGs for a reproducible training run")
    parser.add_argument('--gamma', type=float, default=None, help=f"Discount factor (default: {GAMMA}; 0 = one-step bandit ablation)")
    parser.add_argument('--flows-per-episode', type=int, default=40, help="Flow arrivals per training episode (default: 40)")
    parser.add_argument('--eval-every', type=int, default=25, help="Validation interval in episodes (default: 25)")
    args = parser.parse_args()

    if args.replot:
        replot_convergence_from_csv(csv_path=args.csv_path, plots_dir=args.plots_dir)
    else:
        episodes_val = args.episodes or args.episodes_pos or 600
        run_full_training(
            episodes=episodes_val,
            lr=args.lr,
            memory_size=args.memory_size,
            batch_size=args.batch_size,
            save_model_path=args.model_path,
            csv_metrics_path=args.csv_path,
            eval_json_path=args.output_json,
            plots_dir=args.plots_dir,
            device=args.device,
            k_paths=args.candidate_paths,
            seed=args.seed,
            gamma=args.gamma,
            flows_per_episode=args.flows_per_episode,
            eval_every=args.eval_every,
        )
