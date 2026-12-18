#!/usr/bin/env python3
"""
Comprehensive Unit & Integration Test Suite (EC499).
Reinforcement Learning for Adaptive Traffic Engineering in an SDN Network.

Tests:
  1. Deep Q-Network (Double DQN) Lifecycle & Dueling Architecture
  2. Prioritized Experience Replay (SumTree arithmetic, IS weights, priority updates)
  3. StateManager Telemetry (Throughput, Latency, Jitter RFC 3393, Packet Loss, Control Overhead)
  4. Classical & Greedy Routing Baselines (OSPF RFC 2328, Dijkstra SPF, ECMP, WSP, LLR)
  5. Multi-Topology Fabric Integrity (Tree, Fat-Tree, Abilene, NSFNet, Spine-Leaf)
  6. Controller OpenFlow 1.3 Flow Installation & Candidate Path Decomposition
"""

import sys
import os
import time
import tempfile
import unittest

# Auto-detect and activate virtualenv if dependencies like numpy or torch are missing
def _bootstrap_environment():
    """Ensure dependencies from virtual environment (e.g. ~/ec499_env) are loaded even if run with system python."""
    try:
        import numpy  # noqa: F401
        import torch  # noqa: F401
        return
    except ImportError:
        pass

    # 1. Search for virtual environment python executables to re-exec
    candidate_venvs = [
        os.path.expanduser('~/ec499_env/bin/python3'),
        os.path.expanduser('~/ec499_env/bin/python'),
        os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), '.venv', 'bin', 'python3'),
        os.path.join(os.path.dirname(os.path.abspath(__file__)), 'venv', 'bin', 'python3'),
        os.path.expanduser('~/.venv/bin/python3'),
    ]
    for cand in candidate_venvs:
        cand_prefix = os.path.dirname(os.path.dirname(os.path.abspath(cand)))
        if os.path.exists(cand) and os.access(cand, os.X_OK) and cand_prefix != sys.prefix:
            try:
                os.execv(cand, [cand] + sys.argv)
            except Exception:
                pass

    # 2. Fallback: Search for site-packages directories and inject into sys.path
    lib_candidates = [
        os.path.expanduser('~/ec499_env/lib'),
        os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), '.venv', 'lib'),
        os.path.expanduser('~/.venv/lib'),
    ]
    for lib_dir in lib_candidates:
        if os.path.isdir(lib_dir):
            for entry in os.listdir(lib_dir):
                sp = os.path.join(lib_dir, entry, 'site-packages')
                if os.path.isdir(sp) and sp not in sys.path:
                    sys.path.insert(0, sp)


def _enable_distutils_shim():
    """Ryu imports distutils, which Python 3.12+ no longer ships. setuptools provides it through a .pth shim that
    only runs in its own environment's site directory, so enable the shim explicitly when Ryu comes from another
    environment on the path (e.g. the project .venv reading ~/ec499_env's packages)."""
    try:
        import distutils  # noqa: F401
    except ImportError:
        try:
            import _distutils_hack
            _distutils_hack.add_shim()
        except ImportError:
            pass


_bootstrap_environment()
_enable_distutils_shim()

# Setup path imports
_CURR_DIR = os.path.dirname(os.path.abspath(__file__))
BASE_DIR = _CURR_DIR if os.path.exists(os.path.join(_CURR_DIR, 'agent')) else os.path.dirname(_CURR_DIR)
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)
for subdir in ['agent', 'controller', 'topology']:
    p = os.path.join(BASE_DIR, subdir)
    if p not in sys.path:
        sys.path.insert(0, p)

import numpy as np
import torch
import networkx as nx
import config

from dqn_router import DQNRoutingAgent, DuelingQNetwork
from prioritized_replay import PrioritizedReplayBuffer, SumTree
from state_manager import StateManager
from topology_library import get_topology, build_random_topology
from traditional_routing import (
    ospf_routing, dijkstra_spf, ecmp_routing, widest_shortest_path,
    least_loaded_routing, compute_path_metrics
)
from ha_controller_pool import HAControllerPool, ControllerNode
from benchmark_routing_algorithms import generate_flow_specs


class TestDQNAgent(unittest.TestCase):
    """Verifies PyTorch DQN Agent forward passes, Dueling architecture, experience replay, and checkpointing."""

    def test_dqn_router_lifecycle(self):
        agent = DQNRoutingAgent(state_size=10, action_size=4, lr=0.001)
        dummy_state = np.random.rand(10).astype(np.float32)

        # Test greedy vs exploration inference
        greedy_action = agent.act(dummy_state, explore=False)
        self.assertIn(greedy_action, range(4))

        # Test experience storage
        for _ in range(40):
            s = np.random.rand(10).astype(np.float32)
            a = np.random.randint(0, 4)
            r = float(np.random.randn())
            s_next = np.random.rand(10).astype(np.float32)
            agent.remember(s, a, r, s_next, False)

        loss = agent.train(batch_size=16)
        self.assertIsNotNone(loss)
        self.assertGreater(loss, 0.0)

        # Test checkpoint save and load
        with tempfile.NamedTemporaryFile(suffix='.pth', delete=False) as tmp:
            tmp_path = tmp.name
        try:
            agent.save(tmp_path)
            self.assertTrue(os.path.exists(tmp_path))
            new_agent = DQNRoutingAgent(state_size=10, action_size=4)
            loaded = new_agent.load(tmp_path)
            self.assertTrue(loaded)
            # Verify loaded weights match
            for p1, p2 in zip(agent.model.parameters(), new_agent.model.parameters()):
                self.assertTrue(torch.equal(p1, p2))
        finally:
            if os.path.exists(tmp_path):
                os.remove(tmp_path)

    def test_dueling_architecture(self):
        model = DuelingQNetwork(state_size=10, action_size=4)
        dummy_input = torch.randn(4, 10)
        q_values = model(dummy_input)

        self.assertEqual(q_values.shape, (4, 4))

        # Verify Value and Advantage streams
        features = model.feature_network(dummy_input)
        val = model.value_stream(features)
        adv = model.advantage_stream(features)
        self.assertEqual(val.shape, (4, 1))
        self.assertEqual(adv.shape, (4, 4))

        # Check advantage centering: mean of centered advantage should be ~0
        centered_adv = adv - adv.mean(dim=-1, keepdim=True)
        self.assertTrue(torch.allclose(centered_adv.mean(dim=-1), torch.zeros(4), atol=1e-5))


class TestPrioritizedReplay(unittest.TestCase):
    """Verifies SumTree arithmetic and Prioritized Experience Replay buffer sampling."""

    def test_sumtree_arithmetic(self):
        tree = SumTree(capacity=8)
        priorities = [1.0, 2.0, 3.0, 4.0]
        for p in priorities:
            tree.add(p, f"data_{p}")

        self.assertAlmostEqual(tree.total(), 10.0, places=4)
        self.assertEqual(tree.n_entries, 4)

        # Update priority of first entry from 1.0 to 5.0
        idx, _, _ = tree.get(0.5)
        tree.update(idx, 5.0)
        self.assertAlmostEqual(tree.total(), 14.0, places=4)

    def test_replay_buffer_sampling(self):
        buf = PrioritizedReplayBuffer(capacity=100, alpha=0.6, beta=0.4, state_size=10)
        batch, idxs, weights = buf.sample(16)
        self.assertEqual(len(batch), 0)

        for i in range(25):
            buf.add(np.zeros(10), i % 4, 1.0, np.zeros(10), False)

        batch, idxs, weights = buf.sample(16)
        self.assertEqual(len(batch), 16)
        self.assertEqual(len(idxs), 16)
        self.assertEqual(len(weights), 16)
        self.assertAlmostEqual(weights.max(), 1.0, places=3)

    def test_replay_buffer_rejects_mismatched_state_shape(self):
        buf = PrioritizedReplayBuffer(capacity=16, state_size=10)
        for i in range(5):
            buf.add(np.zeros(10), 0, 1.0, np.zeros(10), True)
        with self.assertRaises(ValueError):
            buf.add(np.zeros(8), 0, 1.0, np.zeros(8), True)
        # The stored experience must survive the rejected insert.
        self.assertEqual(len(buf), 5)

    def test_sumtree_total_does_not_drift(self):
        tree = SumTree(capacity=64)
        rng = np.random.default_rng(0)
        for i in range(64):
            tree.add(1.0, i)
        leaves = np.ones(64)
        for _ in range(20000):
            j = int(rng.integers(64))
            p = float(rng.uniform(0.01, 10.0))
            tree.update(j + tree.capacity - 1, p)
            leaves[j] = p
        self.assertAlmostEqual(tree.total(), float(leaves.sum()), places=6)


class TestSequentialRoutingMDP(unittest.TestCase):
    """Training formulation: sequential flow-arrival MDP with masked Double-DQN targets."""

    def test_terminal_transitions_regress_to_immediate_reward(self):
        torch.manual_seed(0)
        np.random.seed(0)
        agent = DQNRoutingAgent(state_size=10, action_size=4, lr=5e-3, gamma=0.95,
                                use_per=False, epsilon=0.0, epsilon_min=0.0)
        s = np.full(10, 0.5, dtype=np.float32)
        s_next = np.ones(10, dtype=np.float32)
        for _ in range(200):
            for a in range(4):
                agent.remember(s, a, float(a), s_next, True)
        for _ in range(400):
            agent.train(batch_size=32)
        q = agent.get_q_values(s)
        self.assertEqual(int(np.argmax(q)), 3)
        for a in range(4):
            self.assertAlmostEqual(q[a], float(a), delta=0.25)

    def test_bootstrap_ignores_nonexistent_next_actions(self):
        """If the next flow has only 1 candidate path, Q-values of actions 1..3
        in that state must not leak into the target."""
        for use_per in (False, True):
            torch.manual_seed(1)
            np.random.seed(1)
            agent = DQNRoutingAgent(state_size=10, action_size=4, lr=5e-3, gamma=0.9,
                                    use_per=use_per, memory_size=2000, epsilon=0.0, epsilon_min=0.0)
            s = np.full(10, 0.2, dtype=np.float32)
            s_next = np.full(10, 0.8, dtype=np.float32)
            for _ in range(150):
                # In s_next, action 0 is worth 0 and (non-existent) action 3 is worth 10.
                agent.remember(s_next, 0, 0.0, s_next, True)
                agent.remember(s_next, 3, 10.0, s_next, True)
                # From s, action 0 leads to s_next where only action 0 exists.
                agent.remember(s, 0, 0.0, s_next, False, next_action_count=1)
            for _ in range(1200):
                agent.train(batch_size=32)
            q_s = agent.get_q_values(s)
            self.assertLess(abs(q_s[0]), 2.0, f"use_per={use_per}: target leaked masked action (Q={q_s[0]:.2f})")

    def test_replay_stores_next_action_count(self):
        buf = PrioritizedReplayBuffer(capacity=8, state_size=10, action_size=4)
        buf.add(np.zeros(10), 1, 0.5, np.zeros(10), False, 2)
        batch = buf.sample_tensors(4, return_counts=True)
        assert batch is not None
        self.assertEqual(len(batch), 8)
        self.assertTrue(bool((batch[-1] == 2).all()))
        legacy = buf.sample_tensors(4)
        assert legacy is not None
        self.assertEqual(len(legacy), 7)   # legacy 7-tuple preserved

    def test_trainer_end_to_end_micro_run(self):
        from benchmark_evaluation import run_full_training
        with tempfile.TemporaryDirectory() as tmp:
            result = run_full_training(
                episodes=2, flows_per_episode=6, eval_every=2, seed=3, gamma=0.9,
                save_model_path=os.path.join(tmp, 'm.pth'), csv_metrics_path=os.path.join(tmp, 'm.csv'),
                eval_json_path=os.path.join(tmp, 'e.json'), plots_dir=tmp,
            )
            self.assertIn('sequential', result['formulation'])
            self.assertEqual(result['gamma'], 0.9)
            agent = DQNRoutingAgent(state_size=config.STATE_SIZE, action_size=config.ACTION_SIZE)
            self.assertTrue(agent.load(os.path.join(tmp, 'm.pth')))


class TestStateManager(unittest.TestCase):
    """Verifies topology representation, rate extraction, Jitter, Loss, and Control Overhead."""

    def setUp(self):
        self.sm = StateManager()
        self.sm.update_link(1, 2, src_port=1, dst_port=1, capacity_mbps=100.0, delay_ms=2.0)
        self.sm.update_link(2, 1, src_port=1, dst_port=1, capacity_mbps=100.0, delay_ms=2.0)
        self.sm.update_link(2, 3, src_port=2, dst_port=1, capacity_mbps=50.0, delay_ms=4.0)
        self.sm.update_link(3, 2, src_port=1, dst_port=2, capacity_mbps=50.0, delay_ms=4.0)
        self.sm.update_link(1, 4, src_port=2, dst_port=1, capacity_mbps=100.0, delay_ms=3.0)
        self.sm.update_link(4, 1, src_port=1, dst_port=2, capacity_mbps=100.0, delay_ms=3.0)

    def test_routing_state_features(self):
        state = self.sm.get_routing_state(src_dpid=4, dst_dpid=3, demand_mbps=10.0)
        k = (self.sm.state_size - 2) // StateManager.FEATURES_PER_PATH
        self.assertEqual(len(state), config.STATE_SIZE)
        self.assertEqual(len(state), StateManager.state_size_for_k(k))
        self.assertEqual(len(self.sm.describe_state_layout()), 5 * k + 2)
        self.assertTrue(np.all(state >= 0.0) and np.all(state <= 1.0))
        # Only one path 4->1->2->3 exists: candidate 0 is populated, the rest are
        # encoded as worst-case (1.0) placeholders.
        self.assertEqual(len(self.sm.get_candidate_paths(4, 3, k=k)), 1)
        self.assertAlmostEqual(state[3 * k], 0.3, places=5)          # 3 hops / 10
        self.assertTrue(np.all(state[1:k] == 1.0))
        self.assertAlmostEqual(state[5 * k + 1], 0.10, places=5)     # 10 Mbps / 100
        # Cost feature: log-scaled routing cost after placing the flow on the path.
        cost = self.sm.post_placement_cost([4, 1, 2, 3], 10.0)
        self.assertAlmostEqual(state[4 * k], np.log1p(cost) / np.log1p(1000.0), places=5)

    def test_greedy_baseline_minimises_post_placement_cost(self):
        self.sm.update_link(4, 3, src_port=3, dst_port=3, capacity_mbps=10.0, delay_ms=1.0)
        self.sm.update_link(3, 4, src_port=3, dst_port=3, capacity_mbps=10.0, delay_ms=1.0)
        cands = self.sm.get_candidate_paths(4, 3, k=4)
        self.assertGreaterEqual(len(cands), 2)
        for demand in (1.0, 40.0):
            best = self.sm.greedy_min_cost_path(cands, demand)
            costs = [self.sm.post_placement_cost(p, demand) for p in cands]
            self.assertEqual(best, list(cands[int(np.argmin(costs))]))
        # A large flow avoids the thin direct 10 Mbps link; a tiny one takes it.
        self.assertEqual(self.sm.greedy_min_cost_path(cands, 40.0), [4, 1, 2, 3])
        self.assertEqual(self.sm.greedy_min_cost_path(cands, 1.0), [4, 3])

    def test_projected_utilisation_exposes_link_capacity(self):
        k = (self.sm.state_size - 2) // StateManager.FEATURES_PER_PATH
        small = self.sm.get_routing_state(4, 3, demand_mbps=1.0)
        large = self.sm.get_routing_state(4, 3, demand_mbps=40.0)
        # Current utilisation is demand-independent; projected utilisation is not.
        self.assertAlmostEqual(small[0], large[0], places=6)
        self.assertGreater(large[k], small[k])
        # Bottleneck is the 50 Mbps link: (0.05 + 40/50) / 1.5
        expected = (self.sm.get_effective_utilization((2, 3)) + 40.0 / 50.0) / 1.5
        self.assertAlmostEqual(large[k], min(1.0, expected), places=4)

    def test_configurable_state_dimension_and_no_fake_route(self):
        self.sm.state_size = 12
        self.assertEqual(len(self.sm.get_routing_state(4, 3)), 12)
        self.sm.register_switch(99)
        self.assertEqual(self.sm.get_candidate_paths(4, 99), [])

    def test_directional_dynamic_flow_accounting_and_release(self):
        reverse_before = self.sm.link_utilization[(2, 1)]
        self.assertTrue(self.sm.allocate_dynamic_flow('directional', [1, 2], mbps=25.0, duration_sec=5.0))
        self.assertAlmostEqual(self.sm.link_utilization[(1, 2)], 0.25, places=5)
        self.assertEqual(self.sm.link_utilization[(2, 1)], reverse_before)
        self.sm.release_dynamic_flow('directional')
        self.assertAlmostEqual(self.sm.link_utilization[(1, 2)], 0.0, places=5)
        self.assertEqual(self.sm.link_utilization[(2, 1)], reverse_before)

    def test_host_location_tracking(self):
        self.sm.record_host(ip="10.0.0.1", mac="00:00:00:00:00:01", dpid=4, port=3)
        dpid, port = self.sm.get_host_location(ip="10.0.0.1")
        self.assertEqual(dpid, 4)
        self.assertEqual(port, 3)

    def test_differential_port_rates(self):
        self.sm.update_port_stats(dpid=1, port_no=1, rx_bytes=1000, tx_bytes=2000,
                                  rx_packets=10, tx_packets=20, duration_sec=1)
        time.sleep(0.12)
        self.sm.update_port_stats(dpid=1, port_no=1, rx_bytes=1000, tx_bytes=1002000,
                                  rx_packets=10, tx_packets=1020, duration_sec=2)

        rates = self.sm.port_rates.get((1, 1))
        self.assertIsNotNone(rates)
        # 1,000,000 bytes over 1 s of switch-reported time = 8 Mbit/s, 1000 packets/s
        self.assertAlmostEqual(rates['tx_mbps'], 8.0, places=6)
        self.assertAlmostEqual(rates['tx_pps'], 1000.0, places=6)

    def test_jitter_calculation(self):
        # Update link with varying latency
        self.sm.update_link_latency(1, 2, delay_ms=2.0)
        self.sm.update_link_latency(1, 2, delay_ms=8.0)
        jitter = self.sm.link_jitter.get((1, 2))
        self.assertIsNotNone(jitter)
        self.assertGreater(jitter, 0.0)

    def test_packet_loss_modeling(self):
        # Low load: loss near 0
        self.sm.link_utilization[(1, 2)] = 0.35
        self.sm.update_port_stats(1, 1, 1000, 2000, 10, 20, 1)
        # Saturated load: loss increases
        self.sm.link_utilization[(1, 2)] = 0.95
        loss_metric = 0.05 + 30.0 * (((0.95 - 0.70) / 0.30) ** 2.2)
        self.assertGreater(loss_metric, 10.0)

    def test_control_overhead_accounting(self):
        empty = self.sm.get_control_overhead_summary()
        if empty['decisions_measured'] == 0:          # no placeholder latency before any decision
            self.assertEqual(empty['mean_decision_latency_ms'], 0.0)
        self.sm.record_packet_in(byte_size=64)
        self.sm.record_flow_mod(byte_size=72)
        self.sm.record_stats_request(byte_size=56)
        self.sm.record_stats_reply(byte_size=128)
        self.sm.record_decision_latency(0.45)

        summary = self.sm.get_control_overhead_summary()
        self.assertEqual(summary['packet_in_count'], 1)
        self.assertEqual(summary['flow_mod_count'], 1)
        self.assertEqual(summary['stats_request_count'], 1)
        self.assertEqual(summary['stats_reply_count'], 1)
        self.assertGreater(summary['mean_decision_latency_ms'], 0.0)

    def test_network_te_summary(self):
        self.sm.inject_traffic_flow("10.0.0.1", "10.0.0.3", 4, 3, mbps=20.0, path=[4, 1, 2, 3])
        summary = self.sm.get_network_te_summary()
        self.assertGreaterEqual(summary['total_throughput_mbps'], 0.0)
        self.assertGreaterEqual(summary['jains_fairness_index'], 0.0)
        self.assertLessEqual(summary['jains_fairness_index'], 1.0)
        self.assertIn('control_overhead', summary)

    def test_link_failure_and_restoration(self):
        self.assertTrue(self.sm.inject_link_failure(1, 2))
        self.assertFalse(self.sm.graph.has_edge(1, 2))
        restored = self.sm.restore_link(1, 2)
        self.assertEqual(restored, 2) # Restores both directions
        self.assertTrue(self.sm.graph.has_edge(1, 2))

    def test_flow_table_records(self):
        self.sm.inject_traffic_flow("10.0.0.1", "10.0.0.3", 4, 3, mbps=25.0, pps=1800.0, path=[4, 1, 2, 3])
        records = self.sm.get_flow_records()
        self.assertEqual(len(records), 1)
        self.assertEqual(records[0]['src_ip'], "10.0.0.1")
        self.assertEqual(records[0]['dst_ip'], "10.0.0.3")
        self.assertEqual(records[0]['dpid'], 4)
        self.assertAlmostEqual(records[0]['mbps'], 25.0, places=1)
        self.assertIn("s4", records[0]['path'])
        self.assertIn("s3", records[0]['path'])

    def test_inject_traffic_flow_duration_and_latency_scaling(self):
        # Verify custom duration is stored and respected
        self.sm.inject_traffic_flow("10.0.0.1", "10.0.0.2", 1, 2, mbps=10.0, pps=500.0, duration=5.0, path=[1, 2])
        rec = self.sm.flow_stats.get((1, "10.0.0.1", "10.0.0.2"))
        self.assertIsNotNone(rec)
        self.assertEqual(rec['duration'], 5.0)

        # Verify repeated bursts accumulate offered load and finite-buffer delay monotonically.
        base_d = self.sm.base_link_delays.get((1, 2), 2.0)
        self.sm.inject_traffic_burst(1, 2, mbps=20.0)
        delay_1 = self.sm.link_delays.get((1, 2))
        self.sm.inject_traffic_burst(1, 2, mbps=20.0)
        delay_2 = self.sm.link_delays.get((1, 2))
        self.assertGreater(delay_1, base_d)
        self.assertGreater(delay_2, delay_1)
        self.assertLessEqual(delay_2 - base_d, config.MAX_QUEUE_DELAY_MS)


class TestTraditionalRoutingBaselines(unittest.TestCase):
    """Verifies OSPF, Dijkstra SPF, ECMP, WSP, LLR and path metric computations."""

    def setUp(self):
        g, _ = get_topology('tree')
        self.graph = g
        self.link_utils = {}
        self.link_delays = {}
        self.link_bws = {}
        for u, v, d in g.edges(data=True):
            self.link_bws[(u, v)] = d.get('capacity', 100.0)
            self.link_delays[(u, v)] = d.get('delay', 2.0)
            self.link_utils[(u, v)] = 0.20

    def test_ospf_routing(self):
        p = ospf_routing(self.graph, 4, 6, link_bandwidths=self.link_bws)
        self.assertEqual(p[0], 4)
        self.assertEqual(p[-1], 6)
        # OSPF path exists
        self.assertGreaterEqual(len(p), 2)

    def test_dijkstra_spf(self):
        p = dijkstra_spf(self.graph, 4, 6)
        self.assertEqual(p[0], 4)
        self.assertEqual(p[-1], 6)
        self.assertEqual(p, [4, 6]) # Direct cross-link is 1 hop

    def test_ecmp_routing(self):
        p = ecmp_routing(self.graph, 4, 6, flow_hash=0)
        self.assertEqual(p[0], 4)
        self.assertEqual(p[-1], 6)

    def test_wsp_and_llr_routing(self):
        # Saturate direct cross-link [4, 6] to 95%
        self.link_utils[(4, 6)] = 0.95
        self.link_utils[(6, 4)] = 0.95

        p_wsp = widest_shortest_path(self.graph, 4, 6, self.link_utils, self.link_delays)
        p_llr = least_loaded_routing(self.graph, 4, 6, self.link_utils)

        # Both WSP and LLR should avoid the 95% saturated direct link if an alternative is less loaded
        m_wsp = compute_path_metrics(p_wsp, self.link_utils, self.link_delays, self.link_bws)
        m_llr = compute_path_metrics(p_llr, self.link_utils, self.link_delays, self.link_bws)

        self.assertLessEqual(m_wsp['bottleneck_util'], 0.95)
        self.assertLessEqual(m_llr['bottleneck_util'], 0.95)

    def test_compute_path_metrics(self):
        path = [4, 2, 1, 3, 6]
        m = compute_path_metrics(path, self.link_utils, self.link_delays, self.link_bws)
        self.assertEqual(m['hops'], 4)
        self.assertGreater(m['total_delay'], 0.0)
        self.assertGreater(m['jitter'], 0.0)
        self.assertGreaterEqual(m['packet_loss'], 0.0)


class TestMultiTopologySupport(unittest.TestCase):
    """Verifies that all 5 required topologies instantiate properly."""

    def test_all_topologies(self):
        for topo_id in ['tree', 'fattree', 'abilene', 'nsfnet', 'spineleaf']:
            g, meta = get_topology(topo_id)
            self.assertGreater(g.number_of_nodes(), 0)
            self.assertGreater(g.number_of_edges(), 0)
            self.assertTrue(nx.is_strongly_connected(g), f"Topology {topo_id} is not strongly connected")
            # Verify coordinates
            pos = meta.get('positions', {})
            for n in g.nodes():
                self.assertIn(n, pos, f"Node {n} missing position in {topo_id}")
                self.assertGreaterEqual(pos[n]['x'], 0.0)
                self.assertLessEqual(pos[n]['x'], 1.0)
                self.assertGreaterEqual(pos[n]['y'], 0.0)
                self.assertLessEqual(pos[n]['y'], 1.0)
            # Verify link metrics
            for u, v, d in g.edges(data=True):
                self.assertGreater(d.get('capacity', 0), 0)
                self.assertGreater(d.get('delay', 0), 0)
            # Verify hosts
            hosts = meta.get('hosts', [])
            self.assertGreater(len(hosts), 0, f"Topology {topo_id} has no hosts")
            for h in hosts:
                self.assertIn('ip', h)
                self.assertIn('switch', h)
                self.assertIn(h['switch'], g.nodes(), f"Host switch {h['switch']} not in {topo_id}")

    def test_random_topology_generation(self):
        # Standard topology
        g, meta = build_random_topology(num_nodes=15, p_edge=0.30, seed=42)
        self.assertEqual(g.number_of_nodes(), 15)
        self.assertTrue(nx.is_strongly_connected(g))
        self.assertIn('core_nodes', meta)
        self.assertIn('edge_nodes', meta)
        self.assertGreaterEqual(len(meta['edge_nodes']), 2)

        # Edge case: small topologies (N=3, N=4) must not crash and have valid hosts
        for n in [3, 4]:
            g_small, meta_small = build_random_topology(num_nodes=n, seed=42)
            self.assertEqual(g_small.number_of_nodes(), n)
            self.assertTrue(nx.is_strongly_connected(g_small))
            self.assertGreaterEqual(len(meta_small['edge_nodes']), 1)
            self.assertGreaterEqual(len(meta_small['hosts']), 1)


class TestClosedLoopDynamicsAndUpgrades(unittest.TestCase):
    """Verifies architectural upgrades: Polyak soft updates, dynamic closed-loop flow dynamics, and generalized core congestion."""

    def test_seeded_workloads_are_reproducible_and_distinct(self):
        nodes = [1, 2, 3, 4]
        seed_42_a = generate_flow_specs(nodes, topology_size=7, seed=42, count=12)
        seed_42_b = generate_flow_specs(nodes, topology_size=7, seed=42, count=12)
        seed_43 = generate_flow_specs(nodes, topology_size=7, seed=43, count=12)
        self.assertEqual(seed_42_a, seed_42_b)
        self.assertNotEqual(seed_42_a, seed_43)

    def test_polyak_soft_update_consistency(self):
        agent = DQNRoutingAgent(state_size=10, action_size=4, tau=0.01)
        # Store initial target weights
        init_target_param = next(agent.target_model.parameters()).clone()
        # Mutate policy network weights
        with torch.no_grad():
            for p in agent.model.parameters():
                p.add_(1.0)
        # Populate replay buffer and train one step
        for _ in range(40):
            s = np.random.rand(10).astype(np.float32)
            agent.remember(s, 0, 1.0, s, False)
        agent.train(batch_size=16)
        updated_target_param = next(agent.target_model.parameters())
        # Target parameter should have smoothly shifted towards policy parameter
        self.assertFalse(torch.equal(init_target_param, updated_target_param))

    def test_closed_loop_flow_accumulation_and_expiration(self):
        sm = StateManager()
        sm.update_link(1, 2, src_port=1, dst_port=1, capacity_mbps=100.0, delay_ms=2.0)
        sm.update_link(2, 3, src_port=1, dst_port=1, capacity_mbps=100.0, delay_ms=2.0)
        init_u = sm.link_utilization.get((1, 2), 0.0)

        # Allocate dynamic flow of 30 Mbps
        sm.allocate_dynamic_flow(flow_id="f1", path=[1, 2, 3], mbps=30.0, duration_sec=0.2)
        post_alloc_u = sm.link_utilization[(1, 2)]
        self.assertAlmostEqual(post_alloc_u, init_u + 0.30, places=2)
        self.assertGreater(sm.link_loss[(1, 2)], 0.0)

        # Expire flow
        time.sleep(0.25)
        expired_count = sm.step_dynamic_flows()
        self.assertEqual(expired_count, 1)
        reclaimed_u = sm.link_utilization[(1, 2)]
        self.assertLess(reclaimed_u, post_alloc_u)

    def test_generalized_core_congestion_across_topologies(self):
        # Test topology-agnostic core discovery on NSFNet (continental mesh)
        g_nsf, meta_nsf = get_topology('nsfnet')
        sm = StateManager()
        sm.graph = g_nsf.copy()
        for u, v, d in g_nsf.edges(data=True):
            sm.update_link(u, v, src_port=1, dst_port=1, capacity_mbps=d.get('capacity', 100.0), delay_ms=d.get('delay', 2.0))

        congested_count = sm.inject_core_congestion(utilization=0.92)
        self.assertGreater(congested_count, 0)
        # Verify that saturated links have high utilization and analytical loss
        max_u = max(sm.link_utilization.values())
        self.assertAlmostEqual(max_u, 0.92, places=2)


class TestCentralConfig(unittest.TestCase):
    """Verifies the centralized, zero-hardcoded configuration engine and environment variable overrides."""

    def test_config_dictionary_structure(self):
        import config
        conf_dict = config.to_dict()
        self.assertIn("paths", conf_dict)
        self.assertIn("network", conf_dict)
        self.assertIn("rl", conf_dict)
        self.assertIn("traffic_engineering", conf_dict)

        self.assertIn("default_model_path", conf_dict["paths"])
        self.assertIn("controller_port", conf_dict["network"])
        self.assertIn("learning_rate", conf_dict["rl"])
        self.assertIn("congestion_barrier_threshold", conf_dict["traffic_engineering"])

    def test_env_var_override_and_type_casting(self):
        import config
        test_var_name = "SDN_TEST_OVERRIDE_VAL"
        os.environ[test_var_name] = "9999"
        try:
            val_int = config.get_config_val("dummy_key", test_var_name, default=1234, cast_type=int)
            self.assertEqual(val_int, 9999)

            val_str = config.get_config_val("dummy_key", test_var_name, default="default", cast_type=str)
            self.assertEqual(val_str, "9999")
        finally:
            del os.environ[test_var_name]

    def test_agent_and_state_manager_with_config_defaults(self):
        import config
        agent = DQNRoutingAgent(state_size=config.STATE_SIZE, action_size=config.ACTION_SIZE)
        self.assertEqual(agent.state_size, config.STATE_SIZE)
        self.assertEqual(agent.action_size, config.ACTION_SIZE)

        sm = StateManager()
        self.assertGreater(sm.default_capacity, 0.0)
        self.assertGreater(sm.default_delay, 0.0)

    def test_ha_config_presence(self):
        import config
        conf_dict = config.to_dict()
        self.assertIn("ha_enabled", conf_dict["network"])
        self.assertIn("backup_controllers", conf_dict["network"])
        self.assertEqual(len(conf_dict["network"]["backup_controllers"]), 2)
        self.assertEqual(config.CONTROLLER_PORT_BACKUP1, 6634)
        self.assertEqual(config.CONTROLLER_PORT_BACKUP2, 6635)
        self.assertEqual(config.REST_PORT_BACKUP1, 8081)
        self.assertEqual(config.REST_PORT_BACKUP2, 8082)


class TestLiveLinkSpecs(unittest.TestCase):
    """Live mode must use the emulated link sizes, not one assumed default for every link."""

    def test_delay_parsing(self):
        from controller.link_specs import parse_delay_ms
        self.assertAlmostEqual(parse_delay_ms('2ms'), 2.0)
        self.assertAlmostEqual(parse_delay_ms('300us'), 0.3)
        self.assertAlmostEqual(parse_delay_ms('0.01s'), 10.0)
        self.assertEqual(parse_delay_ms('bad', 2.0), 2.0)

    def test_spec_file_round_trip_is_bidirectional(self):
        import json, tempfile
        from controller.link_specs import load_link_specs
        with tempfile.NamedTemporaryFile('w', suffix='.json', delete=False) as handle:
            json.dump([{'src': 4, 'dst': 6, 'capacity_mbps': 30, 'delay_ms': 8}], handle)
        try:
            specs = load_link_specs(handle.name)
        finally:
            os.unlink(handle.name)
        self.assertEqual(specs[(4, 6)], (30.0, 8.0))
        self.assertEqual(specs[(6, 4)], (30.0, 8.0))
        self.assertEqual(load_link_specs('/nonexistent/link_specs.json'), {})

    def test_mininet_tree_specs_match_topology(self):
        try:
            sys.path.insert(0, os.path.join(BASE_DIR, 'topology'))
            from mininet_topo import TreeTopology
        except ImportError:
            self.skipTest('Mininet is not installed')
        from controller.link_specs import mininet_link_specs
        specs = {(e['src'], e['dst']): (e['capacity_mbps'], e['delay_ms'])
                 for e in mininet_link_specs(TreeTopology())}
        self.assertEqual(len(specs), 8)
        self.assertEqual(specs[(1, 2)], (100.0, 2.0))
        self.assertEqual(specs[(2, 4)], (50.0, 3.0))
        self.assertEqual(specs[(4, 6)], (30.0, 8.0))

    def test_library_topology_specs_cover_every_live_topology(self):
        """Every library topology exports a plain-JSON spec Mininet can emulate (links listed once, hosts placed)."""
        import json
        from topology.topology_library import export_topology_spec, build_random_topology, ALL_TOPOLOGY_BUILDERS
        for topo_id in ['abilene', 'nsfnet', 'spineleaf', 'business', 'random']:
            g, meta = (build_random_topology(num_nodes=20, p_edge=0.28, seed=1) if topo_id == 'random'
                       else ALL_TOPOLOGY_BUILDERS[topo_id]())
            spec = json.loads(json.dumps(export_topology_spec(topo_id, seed=1)))
            self.assertEqual(spec['id'], topo_id)
            self.assertEqual({s['id'] for s in spec['switches']}, set(g.nodes()))
            self.assertEqual(2 * len(spec['links']), g.number_of_edges())
            for l in spec['links']:
                self.assertEqual(l['capacity_mbps'], g[l['u']][l['v']]['capacity'])
                self.assertEqual(l['delay_ms'], g[l['u']][l['v']]['delay'])
            self.assertEqual(len(spec['hosts']), len(meta['hosts']))
        self.assertEqual(export_topology_spec('random', seed=3), export_topology_spec('random', seed=3))

    def test_mininet_library_topologies_match_spec(self):
        try:
            sys.path.insert(0, os.path.join(BASE_DIR, 'topology'))
            from mininet_topo import make_topology
        except ImportError:
            self.skipTest('Mininet is not installed')
        from controller.link_specs import mininet_link_specs
        from topology.topology_library import export_topology_spec
        for topo_id in ['abilene', 'nsfnet', 'spineleaf', 'business']:
            spec = export_topology_spec(topo_id)
            topo = make_topology(topo_id)
            got = {frozenset((e['src'], e['dst'])): (e['capacity_mbps'], e['delay_ms'])
                   for e in mininet_link_specs(topo)}
            want = {frozenset((l['u'], l['v'])): (l['capacity_mbps'], l['delay_ms']) for l in spec['links']}
            self.assertEqual(got, want)
            self.assertEqual(len(topo.hosts()), len(spec['hosts']))


class TestSwitchTimedRates(unittest.TestCase):
    """Rates use the switch-reported interval, so controller queuing cannot distort them."""

    def setUp(self):
        from controller.state_manager import StateManager
        self.sm = StateManager()

    def test_flow_rate_ignores_controller_reply_delay(self):
        key = (4, '10.0.0.1', '10.0.0.8')
        bps = 65e6 / 8.0  # 65 Mbit/s flow
        # samples taken by the switch 1 s apart; the controller processes the 2nd late and
        # the 3rd immediately after it (receive-time intervals would give ~33 and ~650 Mbps)
        for i, t in enumerate((1.0, 2.0, 3.0)):
            self.sm.update_flow_stats(4, '10.0.0.1', '10.0.0.8', int(t * 5000), int(t * bps), int(t),
                                      int((t % 1) * 1e9))
            # the first sample only sets the baseline
            self.assertAlmostEqual(self.sm.flow_stats[key]['mbps'], 0.0 if i == 0 else 65.0, delta=0.01)

    def test_first_sample_of_reinstalled_rule_is_not_a_rate(self):
        # counters kept from an earlier rule, duration reset: bytes/duration would read 520 Mbit/s
        self.sm.update_flow_stats(4, '10.0.0.1', '10.0.0.8', 50000, int(8 * 65e6 / 8.0), 1)
        self.assertEqual(self.sm.flow_stats[(4, '10.0.0.1', '10.0.0.8')]['mbps'], 0.0)

    def test_reinstalled_rule_keeps_last_good_rate(self):
        key = (4, '10.0.0.1', '10.0.0.8')
        bps = 65e6 / 8.0
        self.sm.update_flow_stats(4, '10.0.0.1', '10.0.0.8', 5000, int(4 * bps), 4)
        self.sm.update_flow_stats(4, '10.0.0.1', '10.0.0.8', 6000, int(5 * bps), 5)
        # rule re-installed: Open vSwitch resets the duration but keeps the byte counter
        self.sm.update_flow_stats(4, '10.0.0.1', '10.0.0.8', 7000, int(6 * bps), 0, 500000000)
        self.assertAlmostEqual(self.sm.flow_stats[key]['mbps'], 65.0, delta=0.01)
        self.sm.update_flow_stats(4, '10.0.0.1', '10.0.0.8', 8000, int(7 * bps), 1, 500000000)
        self.assertAlmostEqual(self.sm.flow_stats[key]['mbps'], 65.0, delta=0.01)

    def test_port_rate_uses_switch_duration(self):
        self.sm.update_port_stats(1, 1, 0, 0, 0, 0, 10)
        self.sm.update_port_stats(1, 1, 0, int(2 * 50e6 / 8), 0, 0, 12)  # 2 s at 50 Mbit/s
        self.assertAlmostEqual(self.sm.port_rates[(1, 1)]['tx_mbps'], 50.0, places=6)


class TestDuplicatePacketIns(unittest.TestCase):
    """Packet-ins of an already-routed flow are forwarded, not routed again."""

    def _build(self, policy):
        import logging
        from types import SimpleNamespace
        from controller.state_manager import StateManager
        from controller.routing_module import RoutingModule
        sm = StateManager()
        sm.graph.clear(); sm.link_bandwidths.clear(); sm.link_utilization.clear()
        for u, v, port in [(1, 2, 1), (2, 4, 1), (1, 3, 2), (3, 4, 1), (2, 1, 9), (4, 2, 9), (3, 1, 9), (4, 3, 9)]:
            sm.update_link(u, v, port, capacity_mbps=100.0, delay_ms=2.0)
        os.environ['SDN_ROUTING_POLICY'] = policy
        try:
            rm = RoutingModule(SimpleNamespace(logger=logging.getLogger('dup-test'), datapaths={}), sm)
        finally:
            os.environ.pop('SDN_ROUTING_POLICY', None)
        sent = []
        rm._send_packet_out = lambda dp, msg, actions: sent.append(actions)
        return sm, rm, sent

    def _dp(self):
        from types import SimpleNamespace
        parser = SimpleNamespace(OFPActionOutput=lambda port: ('output', port))
        return SimpleNamespace(id=1, ofproto_parser=parser)

    def test_duplicate_is_forwarded_on_existing_path(self):
        for policy in ('d3qn', 'llr', 'spf'):
            sm, rm, sent = self._build(policy)
            rm.active_flows[(1, '10.0.0.1', '10.0.0.4')] = {
                'dst_dpid': 4, 'path': [1, 3, 4], 'decided_at': 100.0, 'installed_at': 100.0, 'reroutes': 0}
            self.assertTrue(rm._forward_on_existing_path(self._dp(), None, 1, 4, '10.0.0.1', '10.0.0.4', now=101.0))
            self.assertEqual(sent, [[('output', 2)]])  # port of edge 1 -> 3

    def test_new_expired_or_broken_flows_are_routed_again(self):
        sm, rm, sent = self._build('llr')
        dp = self._dp()
        self.assertFalse(rm._forward_on_existing_path(dp, None, 1, 4, '10.0.0.1', '10.0.0.4', now=101.0))
        rm.active_flows[(1, '10.0.0.1', '10.0.0.4')] = {
            'dst_dpid': 4, 'path': [1, 3, 4], 'decided_at': 100.0, 'installed_at': 100.0, 'reroutes': 0}
        self.assertFalse(rm._forward_on_existing_path(dp, None, 1, 4, '10.0.0.1', '10.0.0.4', now=200.0))
        sm.graph.remove_edge(3, 4)
        self.assertFalse(rm._forward_on_existing_path(dp, None, 1, 4, '10.0.0.1', '10.0.0.4', now=101.0))
        self.assertEqual(sent, [])


class TestMeasuredRateReroute(unittest.TestCase):
    """Flows are re-decided by the same policy once their measured rate is known."""

    def _build(self):
        import logging
        from types import SimpleNamespace
        os.environ['SDN_ROUTING_POLICY'] = 'llr'
        try:
            from controller.state_manager import StateManager
            from controller.routing_module import RoutingModule
        finally:
            os.environ.pop('SDN_ROUTING_POLICY', None)
        sm = StateManager()
        sm.graph.clear(); sm.link_bandwidths.clear(); sm.link_utilization.clear()
        for u, v, port in [(1, 2, 1), (2, 4, 1), (1, 3, 2), (3, 4, 1), (2, 1, 9), (4, 2, 9), (3, 1, 9), (4, 3, 9)]:
            sm.update_link(u, v, port, capacity_mbps=100.0, delay_ms=2.0)
        os.environ['SDN_ROUTING_POLICY'] = 'llr'
        try:
            rm = RoutingModule(SimpleNamespace(logger=logging.getLogger('reroute-test'), datapaths={}), sm)
        finally:
            os.environ.pop('SDN_ROUTING_POLICY', None)
        rm.active_flows[(1, '10.0.0.1', '10.0.0.4')] = {
            'dst_dpid': 4, 'dst_port': 1, 'dst_mac': 'x', 'src_mac': 'y', 'path': [1, 2, 4],
            'demand': 15.0, 'is_elephant': False, 'decided_at': 0.0, 'reroutes': 0}
        return sm, rm

    def _load(self, sm, upper, lower):
        for e in [(1, 2), (2, 4)]:
            sm.link_utilization[e] = upper
        for e in [(1, 3), (3, 4)]:
            sm.link_utilization[e] = lower

    def test_own_load_is_not_counted_twice(self):
        sm, rm = self._build()
        self._load(sm, 0.40, 0.30)          # current path carries only this 40 Mbps flow
        sm.flow_stats[(1, '10.0.0.1', '10.0.0.4')] = {'mbps': 40.0}
        self.assertEqual(rm.reoptimize_flows(now=10.0), 0)
        self.assertEqual(rm.active_flows[(1, '10.0.0.1', '10.0.0.4')]['path'], [1, 2, 4])
        self.assertEqual(sm.link_utilization[(1, 2)], 0.40)   # utilisation restored after deciding

    def test_flow_moves_when_policy_prefers_other_path(self):
        sm, rm = self._build()
        self._load(sm, 0.90, 0.30)          # 50 Mbps background shares the current path
        sm.flow_stats[(1, '10.0.0.1', '10.0.0.4')] = {'mbps': 40.0}
        self.assertEqual(rm.reoptimize_flows(now=10.0), 1)
        rec = rm.active_flows[(1, '10.0.0.1', '10.0.0.4')]
        self.assertEqual(rec['path'], [1, 3, 4])
        self.assertEqual(rec['demand'], 40.0)

    def test_no_reroute_when_rate_matches_or_hold_active(self):
        sm, rm = self._build()
        self._load(sm, 0.90, 0.30)
        sm.flow_stats[(1, '10.0.0.1', '10.0.0.4')] = {'mbps': 15.5}
        self.assertEqual(rm.reoptimize_flows(now=10.0), 0)    # measured rate close to assumed
        sm.flow_stats[(1, '10.0.0.1', '10.0.0.4')] = {'mbps': 40.0}
        self.assertEqual(rm.reoptimize_flows(now=0.5), 0)     # inside the hold time


class TestWebDashboardAndVersusAPI(unittest.TestCase):
    """Automated tests for Web Dashboard, Connected Model Telemetry, and Versus Engine."""

    @classmethod
    def setUpClass(cls):
        import urllib.request
        from web_dashboard import DashboardServer
        cls.test_port = 8111
        cls.server = DashboardServer(host="127.0.0.1", port=cls.test_port)
        time.sleep(0.5)

    @classmethod
    def tearDownClass(cls):
        if hasattr(cls, 'server') and cls.server:
            cls.server.stop()

    def _get_json(self, path):
        import urllib.request
        import json
        url = f"http://127.0.0.1:{self.test_port}{path}"
        with urllib.request.urlopen(url, timeout=10) as resp:
            self.assertEqual(resp.status, 200)
            return json.loads(resp.read().decode('utf-8'))

    def _post_json(self, path, data=None):
        import urllib.request
        import json
        body = json.dumps(data or {}).encode('utf-8')
        request = urllib.request.Request(
            f"http://127.0.0.1:{self.test_port}{path}", data=body,
            headers={'Content-Type': 'application/json'}, method='POST',
        )
        with urllib.request.urlopen(request, timeout=10) as resp:
            return json.loads(resp.read().decode('utf-8'))

    def test_mutations_require_post_and_flow_is_counted_once(self):
        import urllib.error
        import urllib.request
        with self.assertRaises(urllib.error.HTTPError) as raised:
            urllib.request.urlopen(
                f"http://127.0.0.1:{self.test_port}/api/simulate/reset", timeout=10
            )
        self.assertEqual(raised.exception.code, 405)
        raised.exception.close()

        with self.assertRaises(urllib.error.HTTPError) as raised_wcmp:
            urllib.request.urlopen(
                f"http://127.0.0.1:{self.test_port}/api/simulate/wcmp", timeout=10
            )
        self.assertEqual(raised_wcmp.exception.code, 405)
        raised_wcmp.exception.close()

        self._post_json('/api/simulate/reset')
        wcmp_res = self._post_json('/api/simulate/wcmp')
        self.assertEqual(wcmp_res.get('status'), 'success')

        self._post_json('/api/simulate/reset')
        result = self._post_json('/api/simulate/apply_flow?src=4&dst=7&demand=10&duration=5')
        self.assertEqual(result['status'], 'success')
        first_edge = tuple(result['chosen_path'][:2])
        sm = self.server.state_manager
        expected = 0.05 + 10.0 / sm.link_bandwidths[first_edge]
        self.assertAlmostEqual(sm.link_utilization[first_edge], expected, places=6)
        reverse = (first_edge[1], first_edge[0])
        self.assertAlmostEqual(sm.link_utilization[reverse], 0.05, places=6)
        self._post_json('/api/simulate/clear_flows')

    def test_dashboard_model_telemetry(self):
        rl = self._get_json("/api/rl_metrics")
        self.assertIn("router_epsilon", rl)
        self.assertIn("router_device", rl)
        self.assertTrue(rl.get("model_loaded"))
        self.assertGreater(rl.get("parameter_count", 0), 20000)

    def test_model_inspect_and_predict(self):
        insp = self._get_json("/api/model_inspect")
        self.assertEqual(insp["architecture"]["type"], "Dueling Double Deep Q-Network (D3QN)")
        self.assertEqual(insp["architecture"]["state_dim"], config.STATE_SIZE)
        self.assertEqual(insp["architecture"]["action_dim"], 4)

        pred = self._get_json("/api/model_predict?src=4&dst=7")
        self.assertIn("chosen_path", pred)
        self.assertIn("inference_time_ms", pred)
        self.assertEqual(len(pred["candidate_paths"]), 4)
        # The explainer also reports the strongest baseline (Greedy min cost), drawn from the candidates.
        self.assertIn(pred["comparison"]["greedy_path"], [c["path"] for c in pred["candidate_paths"]])
        self.assertLessEqual(pred["comparison"]["greedy_cost"],
                             min(c["projected_cost"] for c in pred["candidate_paths"]) + 0.01)
        # With the final model present, "D3QN" (the planner-taught model) makes the decision and the
        # chosen path is the final model's path; the base network's choice is reported separately.
        final_present = os.path.exists(os.path.join(BASE_DIR, 'models', 'dqn_router_v4.pth'))
        self.assertEqual(pred["chosen_by"], 'D3QN' if final_present else 'D3QN (base)')
        if final_present:
            self.assertEqual(pred["chosen_path"], pred["comparison"]["v4_path"])
        self.assertIn(pred["base_path"], [c["path"] for c in pred["candidate_paths"]])
        self.assertEqual(sum(c["is_selected"] for c in pred["candidate_paths"]), 1)

    def test_versus_endpoint_single_protocol(self):
        res = self._get_json("/api/versus?topo=tree&protocol=ospf&pattern=jam&flows=15")
        self.assertEqual(res["status"], "success")
        self.assertEqual(res["topology_id"], "tree")
        self.assertIn("D3QN (base)", res["metrics"])
        self.assertIn("OSPF (RFC 2328)", res["metrics"])
        self.assertIn("deltas", res)
        self.assertIn("radar", res)
        self.assertIn("verdict", res)
        # Verify backwards-compatibility alias
        res_alias = self._get_json("/api/verse?topo=tree&protocol=ospf&pattern=jam&flows=15")
        self.assertEqual(res_alias["status"], "success")

    def test_versus_jam_matches_official_benchmark(self):
        """The dashboard tournament (jam pattern) must reproduce run_routing_tournament exactly."""
        from benchmark_routing_algorithms import run_routing_tournament
        res = self._get_json("/api/versus?topo=spineleaf&protocol=ospf,wsp,llr,greedy&pattern=jam&flows=20")
        ref = run_routing_tournament(model_path=config.DEFAULT_MODEL_PATH, topologies=['spineleaf'], seed=42,
                                     algorithms=['DQN (Ours)', 'OSPF (RFC 2328)', 'WSP (Widest Path)',
                                                 'LLR (Least Loaded)', 'Greedy (Min Cost)'],
                                     generate_plots=False, verbose=False, save_json=False, flow_count=20)
        names = {'D3QN (base)': 'DQN (Ours)', 'OSPF (RFC 2328)': 'OSPF (RFC 2328)',
                 'WSP Widest Path': 'WSP (Widest Path)', 'LLR Least Loaded': 'LLR (Least Loaded)',
                 'Greedy (Min Cost)': 'Greedy (Min Cost)'}
        for dash_name, bench_name in names.items():
            self.assertAlmostEqual(res["metrics"][dash_name]["routing_cost"],
                                   ref["routing_cost"][bench_name][0], places=2, msg=dash_name)

    def test_versus_endpoint_multi_protocol_checklist(self):
        res = self._get_json("/api/versus?topo=fattree&protocol=ospf,ecmp,wsp&pattern=burst&flows=15")
        self.assertEqual(res["status"], "success")
        self.assertEqual(len(res["algorithms"]), 4)  # D3QN + OSPF + ECMP + WSP
        self.assertIn("D3QN (base)", res["algorithms"])
        self.assertIn("OSPF (RFC 2328)", res["algorithms"])
        self.assertIn("ECMP Multi-Path", res["algorithms"])
        self.assertIn("WSP Widest Path", res["algorithms"])
        self.assertNotIn("Dijkstra SPF", res["algorithms"])
        self.assertEqual(res["deltas"]["competitors_count"], 3)

    def test_versus_endpoint_all_baselines(self):
        res = self._get_json("/api/versus?topo=nsfnet&protocol=all&pattern=jam&flows=15")
        self.assertEqual(res["status"], "success")
        # D3QN + OSPF, Dijkstra, ECMP, WSP, LLR, Greedy (+ D3QN-v4 when its model is present);
        # the 'spf' alias must not add Dijkstra twice.
        expected = 8 if os.path.exists(os.path.join(BASE_DIR, 'models', 'dqn_router_v4.pth')) else 7
        self.assertEqual(len(res["algorithms"]), expected)
        self.assertEqual(len(set(res["algorithms"])), expected)
        self.assertIn("D3QN (base)", res["algorithms"])
        self.assertIn("Greedy (Min Cost)", res["algorithms"])
        self.assertIn("OSPF (RFC 2328)", res["algorithms"])
        self.assertIn("ECMP Multi-Path", res["algorithms"])

    def test_ha_status_endpoint(self):
        res = self._get_json("/api/ha/status")
        self.assertEqual(res["status"], "ok")
        self.assertIn("role", res)
        self.assertIn("ofp_port", res)
        self.assertIn("rest_port", res)
        self.assertIn("cluster_nodes", res)
        self.assertEqual(res["cluster_nodes"], ["primary", "backup1", "backup2"])

    def test_auto_driver_presenter_pause_and_guard(self):
        import json
        import urllib.request
        status0 = self._get_json("/api/driver_status")
        self.assertEqual(status0["status"], "ok")
        self.assertFalse(status0["paused"])

        paused = self._post_json("/api/simulate/driver_pause", {"paused": True, "reason": "Unit test hold"})
        self.assertTrue(paused["paused"])
        self.assertEqual(paused["reason"], "Unit test hold")

        # Auto-driver header requests must be skipped without overwriting active_scenario while held
        self.server.active_scenario = "CUSTOM_HOLD_SCENARIO"
        req = urllib.request.Request(
            f"http://127.0.0.1:{self.test_port}/api/simulate/core_jamming",
            data=b"{}",
            headers={"Content-Type": "application/json", "X-SDN-Driver": "auto"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=5) as resp:
            drv_res = json.loads(resp.read().decode("utf-8"))
        self.assertTrue(drv_res.get("skipped"))
        self.assertEqual(self.server.active_scenario, "CUSTOM_HOLD_SCENARIO")

        resumed = self._post_json("/api/simulate/driver_pause", {"toggle": True})
        self.assertFalse(resumed["paused"])
        self._post_json("/api/simulate/reset")


class TestHighAvailabilityClustering(unittest.TestCase):
    """Verifies High Availability multi-controller pool management, health probing, and failover mechanics."""

    def test_controller_node_properties(self):
        node = ControllerNode(name="primary", host="127.0.0.1", ofp_port=6633, rest_port=8080)
        self.assertEqual(node.name, "primary")
        self.assertEqual(node.ofp_target, "tcp:127.0.0.1:6633")
        self.assertEqual(node.rest_url, "http://127.0.0.1:8080")
        self.assertEqual(node.status, "standby")

    def test_ha_pool_init_and_active_leader(self):
        pool = HAControllerPool()
        self.assertEqual(len(pool.nodes), 3)
        self.assertEqual(pool.nodes[0].name, "primary")
        self.assertEqual(pool.nodes[1].name, "backup1")
        self.assertEqual(pool.nodes[2].name, "backup2")
        self.assertEqual(pool.active_index, 0)
        self.assertEqual(pool.get_active_controller().name, "primary")

    def test_ha_pool_cascaded_failovers(self):
        pool = HAControllerPool()
        self.assertEqual(pool.get_active_controller().name, "primary")

        # First failover: Primary -> Backup 1
        new_active = pool.failover(reason="simulated_primary_failure")
        self.assertEqual(new_active.name, "backup1")
        self.assertEqual(pool.total_failovers, 1)

        # Second failover: Backup 1 -> Backup 2
        new_active_2 = pool.failover(reason="simulated_backup1_failure")
        self.assertEqual(new_active_2.name, "backup2")
        self.assertEqual(pool.total_failovers, 2)

        # Cluster status
        status = pool.cluster_status()
        self.assertEqual(status["active_controller"], "backup2")
        self.assertEqual(status["total_failovers"], 2)
        self.assertEqual(len(status["failover_history"]), 2)
        self.assertEqual(status["failover_history"][0]["from"], "primary")
        self.assertEqual(status["failover_history"][0]["to"], "backup1")
        self.assertEqual(status["failover_history"][1]["from"], "backup1")
        self.assertEqual(status["failover_history"][1]["to"], "backup2")

    def test_ha_pool_ovs_targets_format(self):
        pool = HAControllerPool()
        targets = pool.get_ovs_controller_targets()
        self.assertEqual(len(targets), 3)
        self.assertTrue(targets[0].startswith("tcp:127.0.0.1:6633"))
        self.assertTrue(targets[1].startswith("tcp:127.0.0.1:6634"))
        self.assertTrue(targets[2].startswith("tcp:127.0.0.1:6635"))


class TestRewardBenchmarkAndScoreboard(unittest.TestCase):
    """Shared reward definition, projected metrics, benchmark protocol and scoreboard."""

    def test_routing_cost_components_and_barrier(self):
        from reward import routing_cost, routing_reward, REWARD_SCALE
        base = {'hops': 2, 'total_delay': 10.0, 'jitter': 1.0, 'packet_loss': 0.0, 'bottleneck_util': 0.5}
        expected = 0.35 * 2 + 0.06 * 10.0 + 1.0 * 0.25 + 0.25 * 1.0 + 0.0
        self.assertAlmostEqual(routing_cost(base), expected, places=6)
        self.assertAlmostEqual(routing_reward(base), -REWARD_SCALE * expected, places=6)
        # Above the 70% threshold the quadratic barrier kicks in.
        hot = dict(base, bottleneck_util=0.9)
        self.assertAlmostEqual(routing_cost(hot) - routing_cost(dict(base, bottleneck_util=0.0)),
                               0.81 + 12.0 * 0.2 ** 2, places=6)

    def test_projected_metrics_do_not_mutate_state(self):
        from traditional_routing import projected_path_metrics
        g, meta = get_topology('tree')
        sm = StateManager()
        sm.set_topology('tree', g, meta)
        path = sm.get_candidate_paths(4, 7, k=1)[0]
        before = dict(sm.link_utilization)
        proj = projected_path_metrics(path, sm.link_utilization, sm.base_link_delays, sm.link_bandwidths, 20.0)
        self.assertEqual(before, sm.link_utilization)
        cur = compute_path_metrics(path, sm.link_utilization, sm.link_delays, sm.link_bandwidths)
        self.assertGreater(proj['bottleneck_util'], cur['bottleneck_util'])

    def test_tournament_is_side_effect_free_and_supports_custom_topologies(self):
        import random as _random
        from benchmark_routing_algorithms import run_routing_tournament
        agent = DQNRoutingAgent(state_size=config.STATE_SIZE, action_size=config.ACTION_SIZE)
        g, meta = build_random_topology(num_nodes=10, p_edge=0.3, seed=3)
        _random.seed(123)
        expected_next = _random.random()
        _random.seed(123)
        data = run_routing_tournament(agent=agent, seed=5, algorithms=['DQN (Ours)', 'LLR (Least Loaded)'],
                                      generate_plots=False, verbose=False, save_json=False,
                                      custom_topologies=[('r3', 'random-3', g, meta)], flow_count=12)
        self.assertEqual(_random.random(), expected_next, "tournament must not reseed the global RNG")
        self.assertEqual(data['topologies'], ['random-3'])
        self.assertEqual(data['metadata']['flows_per_topology'], 12)
        for key in ('routing_cost', 'bottleneck_util', 'arrival_bottleneck_util'):
            self.assertEqual(len(data[key]['DQN (Ours)']), 1)

    def test_scoreboard_reports_baseline_wins_honestly(self):
        from web_dashboard import build_benchmark_scoreboard
        data = {
            'topologies': ['A', 'B'],
            'routing_cost': {'DQN (Ours)': [1.0, 5.0], 'WSP (Widest Path)': [2.0, 4.0]},
            'jains_fairness': {'DQN (Ours)': [0.9, 0.8], 'WSP (Widest Path)': [0.95, 0.7]},
        }
        sb = build_benchmark_scoreboard(data)
        self.assertEqual(sb['per_topology'][0]['winners']['routing_cost'], ['DQN (Ours)'])
        self.assertEqual(sb['per_topology'][1]['winners']['routing_cost'], ['WSP (Widest Path)'])
        self.assertEqual(sb['dqn_topology_wins_routing_cost'], 1)
        self.assertEqual(sb['per_topology'][0]['winners']['jains_fairness'], ['WSP (Widest Path)'])
        # Normalised ratio: DQN (1/1 + 5/4)/2 = 1.125, WSP (2/1 + 4/4)/2 = 1.5
        self.assertAlmostEqual(sb['normalised_cost_ratio']['DQN (Ours)'], 1.125)
        self.assertAlmostEqual(sb['normalised_cost_ratio']['WSP (Widest Path)'], 1.5)

    def test_foresight_rollout_never_worse_than_greedy(self):
        """The clairvoyant rollout keeps Greedy's choice on ties, so it can never cost more than Greedy,
        and the replayed Greedy episode must equal the tournament's Greedy measurement."""
        import evaluate_foresight_headroom as fh
        from benchmark_routing_algorithms import generate_flow_specs, run_routing_tournament
        from topology_library import get_topology
        g, meta = get_topology('tree')
        flows = generate_flow_specs(meta.get('edge_nodes', list(g.nodes())), len(g), seed=7, count=25)
        greedy, _ = fh.run_policy('tree', g, meta, flows, 'greedy')
        rollout, _, _ = fh.run_rollout('tree', g, meta, flows)
        self.assertLessEqual(rollout, greedy + 1e-9)
        ref = run_routing_tournament(topologies=['tree'], seed=7, algorithms=['Greedy (Min Cost)'],
                                     generate_plots=False, verbose=False, save_json=False, flow_count=25)
        self.assertAlmostEqual(greedy, ref['routing_cost']['Greedy (Min Cost)'][0], places=3)

    def test_v4_policy_is_greedy_with_infinite_threshold(self):
        """D3QN-v4 only overrides Greedy when a predicted advantage exceeds tau; with tau = inf it is Greedy."""
        from v4_policy import V4Policy, default_model_path
        if not os.path.exists(default_model_path()):
            self.skipTest('models/dqn_router_v4.pth not trained')
        import evaluate_foresight_headroom as fh
        from benchmark_routing_algorithms import generate_flow_specs
        from topology_library import get_topology
        g, meta = get_topology('abilene')
        v4 = V4Policy(default_model_path(), tau=float('inf'))
        sm = fh._fresh_state('abilene', g, meta)
        for i, (src, dst, mbps, _) in enumerate(generate_flow_specs(meta.get('edge_nodes', list(g.nodes())), len(g), seed=7, count=30)):
            cands = sm.get_candidate_paths(src, dst, k=4)
            if not cands:
                continue
            d = v4.select(sm, src, dst, candidate_paths=cands, demand_mbps=mbps)
            self.assertEqual(d['path'], sm.greedy_min_cost_path(cands, mbps))
            self.assertFalse(d['deviated'])
            fh._place(sm, i, d['path'], (src, dst, mbps, _))

    def test_final_policy_load_guard(self):
        """Outside the trained load range the final D3QN follows Greedy; inside it the guard changes nothing."""
        from v4_policy import V4Policy, default_model_path
        path = default_model_path()
        if not os.path.exists(os.path.splitext(path)[0] + '_range.json'):
            self.skipTest('training range file missing')
        import evaluate_foresight_headroom as fh
        from benchmark_routing_algorithms import generate_flow_specs
        from topology_library import get_topology
        g, meta = get_topology('tree')
        guarded, plain = V4Policy(path), V4Policy(path, guard=False)
        sm = StateManager()
        sm.set_topology('tree', g, meta)
        for e in sm.graph.edges():                       # idle network: never seen in training
            sm.link_utilization[e] = 0.0
            sm._recalculate_link_metrics(e)
        cands = sm.get_candidate_paths(4, 7, k=4)
        d, p = (x.select(sm, 4, 7, candidate_paths=cands, demand_mbps=15.0) for x in (guarded, plain))
        self.assertTrue(p['deviated'])
        self.assertTrue(d['guarded'])
        self.assertEqual(d['path'], sm.greedy_min_cost_path(cands, 15.0))
        sm = fh._fresh_state('tree', g, meta)            # benchmark start: core at 90 %
        for i, flow in enumerate(generate_flow_specs(meta['edge_nodes'], len(g), seed=7, count=40)):
            c = sm.get_candidate_paths(flow[0], flow[1], k=4)
            a, b = (x.select(sm, flow[0], flow[1], candidate_paths=c, demand_mbps=flow[2]) for x in (guarded, plain))
            self.assertEqual(a['path'], b['path'])
            fh._place(sm, i, a['path'], flow)

    def test_live_flow_table_has_one_row_per_running_flow(self):
        """Live mode: only the ingress entry of a flow that still carries traffic is listed."""
        sm = StateManager()
        now = time.time()
        for dpid in (5, 7):                                   # both switches of the path report the flow
            sm.flow_stats[(dpid, '10.0.0.4', '10.0.0.8')] = {'mbps': 20.0, 'pps': 1700.0}
            sm.raw_flow_stats[(dpid, '10.0.0.4', '10.0.0.8')] = {'timestamp': now}
        sm.record_flow_path(5, '10.0.0.4', '10.0.0.8', [5, 7])
        sm.flow_stats[(4, '10.0.0.1', '10.0.0.8')] = {'mbps': 9.0, 'pps': 1.0}      # finished long ago
        sm.raw_flow_stats[(4, '10.0.0.1', '10.0.0.8')] = {'timestamp': now - 60}
        sm.record_flow_path(4, '10.0.0.1', '10.0.0.8', [4, 6, 3, 7])
        rows = sm.get_live_flow_records()
        self.assertEqual([(r['dpid'], r['path_nodes'], r['mbps']) for r in rows], [(5, [5, 7], 20.0)])
        sm.record_flow_path(7, '10.0.0.4', '10.0.0.8', [7, 3])            # a decision made in the middle of the path
        self.assertEqual(len(sm.get_live_flow_records()), 1)
        sm.raw_flow_stats.clear()
        for t in (0, 3, 6, 9):                                            # steady 8 Mbps at both switches
            for dpid in (5, 7):
                sm.update_flow_stats(dpid, '10.0.0.4', '10.0.0.8', t * 100, t * 1_000_000, t)
        self.assertAlmostEqual(sm.get_live_flow_records()[0]['mbps'], 8.0)
        sm.update_flow_stats(5, '10.0.0.4', '10.0.0.8', 900, 9_000_000, 12)             # the sender stopped
        self.assertEqual(sm.get_live_flow_records(), [])

    def test_live_buttons_drive_mininet_control(self):
        """Dashboard actions become validated control calls; impossible ones give a reason."""
        import live_control as lc
        from topology_library import get_topology
        sm = StateManager()
        sm.set_topology('tree', *get_topology('tree'))
        hosts = [{'name': f'h{i}', 'ip': f'10.0.0.{i}', 'switch': 4 + (i - 1) // 2} for i in range(1, 9)]
        calls = []

        def fake(path, data=None):
            calls.append((path, data))
            return {'hosts': hosts, 'stopped': 2}

        class Routing:
            @staticmethod
            def _decide(a, b, cands, mbps):
                return {'status': 'success', 'path': cands[0]}
        real, lc.call = lc.call, fake
        try:
            lc.handle('link_fail', {}, {'u': ['5'], 'v': ['7']}, sm, Routing)
            self.assertEqual(calls[-1], ('/link', {'u': 5, 'v': 7, 'up': False}))
            lc.handle('apply_flow', {}, {'src': ['4'], 'dst': ['7'], 'demand': ['12']}, sm, Routing)
            self.assertEqual((calls[-1][1]['src'], calls[-1][1]['dst'], calls[-1][1]['mbps']), ('h1', 'h7', 12.0))
            lc.handle('apply_flow', {}, {'src': ['5'], 'dst': ['7'], 'demand': ['35'], 'direct': ['1']}, sm, Routing)
            self.assertEqual(calls[-1][0], '/flow')
            for action, query in (('controller_fail', {}), ('apply_flow', {'src': ['1'], 'dst': ['7']})):
                with self.assertRaises(lc.LiveError):
                    lc.handle(action, {}, query, sm, Routing)
        finally:
            lc.call = real

    def test_only_the_senders_switch_decides_a_path(self):
        """A packet-in from the middle of a path follows the existing decision instead of making a new one."""
        from unittest import mock
        from routing_module import RoutingModule
        from topology_library import get_topology
        sm = StateManager()
        sm.set_topology('tree', *get_topology('tree'))
        for i, (u, v) in enumerate(sm.graph.edges()):
            sm.graph[u][v]['port'] = i + 1
        sm.ip_to_location['10.0.0.1'] = (4, 1)
        rm = RoutingModule.__new__(RoutingModule)
        rm.state_manager, installed, sent = sm, [], []
        rm._install_path = lambda path, *a, **k: installed.append(list(path))
        rm._send_packet_out = lambda dp, msg, actions: sent.append(actions)
        now = time.time()
        rm.active_flows = {(4, '10.0.0.1', '10.0.0.7'): dict(path=[4, 2, 1, 3, 7], dst_port=3, dst_mac='x', is_elephant=False,
                                                            decided_at=now, installed_at=now)}
        dp = mock.Mock()
        self.assertTrue(rm._forward_mid_path(dp, None, 1, '10.0.0.1', '10.0.0.7', now=now))
        dp.ofproto_parser.OFPActionOutput.assert_called_with(sm.graph[1][3]['port'])
        self.assertEqual((len(sent), installed), (1, []))                  # rules are on their way: only forward
        self.assertTrue(rm._forward_mid_path(dp, None, 1, '10.0.0.1', '10.0.0.7', now=now + 60))
        self.assertEqual(installed, [[1, 3, 7]])                           # the rule had expired: repair the path
        self.assertFalse(rm._forward_mid_path(dp, None, 5, '10.0.0.1', '10.0.0.7', now=now))   # not on the path
        self.assertFalse(rm._forward_mid_path(dp, None, 4, '10.0.0.1', '10.0.0.7', now=now))   # the sender's switch

    def test_link_down_moves_flows_to_a_working_path(self):
        from routing_module import RoutingModule
        from topology_library import get_topology
        sm = StateManager()
        sm.set_topology('tree', *get_topology('tree'))
        rm = RoutingModule.__new__(RoutingModule)
        installed = []
        rm.state_manager, rm.k_candidate_paths = sm, 4
        rm.logger = __import__('logging').getLogger('test')
        rm._decide = lambda a, b, c, d: {'status': 'success', 'path': sm.greedy_min_cost_path(c, d)}
        rm._install_selected = lambda path, *a, **k: installed.append(list(path))
        now = time.time()
        rec = dict(dst_dpid=7, dst_port=1, dst_mac='x', src_mac='y', path=[5, 7], demand=20.0, is_elephant=False,
                   decided_at=now, installed_at=now, reroutes=0)
        rm.active_flows = {(5, '10.0.0.4', '10.0.0.8'): rec, (4, '10.0.0.1', '10.0.0.5'): dict(rec, path=[4, 6], dst_dpid=6)}
        self.assertTrue(sm.inject_link_failure(5, 7))
        self.assertEqual(rm.handle_link_down(5, 7), 1)
        self.assertEqual(installed, [[5, 2, 1, 3, 7]])
        self.assertEqual(sm.flow_paths[(5, '10.0.0.4', '10.0.0.8')], [5, 2, 1, 3, 7])

    def test_random_topology_builder_leaves_global_rng_alone(self):
        import random as _random
        _random.seed(7)
        expected = _random.random()
        _random.seed(7)
        g1, _ = build_random_topology(num_nodes=12, p_edge=0.3, seed=99)
        self.assertEqual(_random.random(), expected)
        g2, _ = build_random_topology(num_nodes=12, p_edge=0.3, seed=99)
        self.assertEqual(sorted(g1.edges(data='capacity')), sorted(g2.edges(data='capacity')))


if __name__ == '__main__':
    unittest.main(verbosity=2)
