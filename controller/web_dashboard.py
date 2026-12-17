import json
import os
import sys
import time
import socket
import random
import threading
import gzip
import hashlib
from typing import Optional, Dict, Any, List
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler
from urllib.parse import urlparse, parse_qs

# Auto-detect and activate virtualenv if dependencies like numpy are missing
def _bootstrap_environment():
    """Ensure dependencies from virtual environment (e.g. ~/ec499_env) are loaded even if run with system python."""
    try:
        import numpy  # noqa: F401
        return
    except ImportError:
        pass

    # 1. Search for virtual environment python executables to re-exec
    candidate_venvs = [
        os.path.expanduser('~/ec499_env/bin/python3'),
        os.path.expanduser('~/ec499_env/bin/python'),
        os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), '.venv', 'bin', 'python3'),
        os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'venv', 'bin', 'python3'),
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
        os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), '.venv', 'lib'),
        os.path.expanduser('~/.venv/lib'),
    ]
    for lib_dir in lib_candidates:
        if os.path.isdir(lib_dir):
            for entry in os.listdir(lib_dir):
                sp = os.path.join(lib_dir, entry, 'site-packages')
                if os.path.isdir(sp) and sp not in sys.path:
                    sys.path.insert(0, sp)

_bootstrap_environment()

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)
for subdir in ['agent', 'controller', 'topology']:
    p = os.path.join(BASE_DIR, subdir)
    if p not in sys.path:
        sys.path.insert(0, p)

import numpy as np

# Global thread lock for matplotlib plot rendering serialization
_plot_export_lock = threading.Lock()

try:
    import config
except ImportError:
    config = None

from topology_library import get_topology, list_available_topologies, ALL_TOPOLOGY_BUILDERS, build_random_topology
from traditional_routing import (
    ospf_routing, dijkstra_spf, ecmp_routing, widest_shortest_path, least_loaded_routing, compute_path_metrics,
    projected_path_metrics,
)
from reward import routing_cost
from state_manager import StateManager
from dqn_router import DQNRoutingAgent
from policy_selector import select_dqn_path


def numpy_json_serializer(obj):
    if hasattr(obj, 'tolist'):
        return obj.tolist()
    if isinstance(obj, (np.floating, np.float32, np.float64)):
        return float(obj)
    if isinstance(obj, (np.integer, np.int32, np.int64)):
        return int(obj)
    if isinstance(obj, np.ndarray):
        return obj.tolist()
    return str(obj)


def softmax(x):
    arr = np.array(x, dtype=np.float64)
    if len(arr) == 0:
        return []
    e_x = np.exp(arr - np.max(arr))
    denom = e_x.sum()
    if denom <= 0:
        return [round(1.0 / len(arr), 4)] * len(arr)
    return [round(float(v), 4) for v in (e_x / denom)]


def gini_coefficient(link_utils):
    """Computes Gini Inequality Coefficient across network link loads (0.0 = perfect equality)."""
    x = np.array(link_utils, dtype=np.float64)
    if np.amin(x) < 0:
        x -= np.amin(x)
    n = len(x)
    if n == 0 or np.sum(x) == 0:
        return 0.0
    diffsum = 0
    for i, xi in enumerate(x[:-1], 1):
        diffsum += np.sum(np.abs(xi - x[i:]))
    return round(float(diffsum / (n * np.sum(x))), 3)


def compute_qos_sla(m, preset="balanced"):
    """
    Computes a Composite QoS / SLA Compliance Score (0 to 100) based on
    latency, jitter, packet loss, and bottleneck utilization against service targets.
    """
    lat = m.get('latency_ms', 20.0)
    jit = m.get('jitter_ms', 2.0)
    loss = m.get('packet_loss_pct', 0.0)
    util = m.get('bottleneck_util', 40.0)

    if preset == "ultra_low_latency":
        lat_weight, jit_weight, loss_weight, util_weight = 1.4, 1.5, 4.0, 0.6
    elif preset == "congestion_averse":
        lat_weight, jit_weight, loss_weight, util_weight = 0.5, 0.8, 5.0, 2.0
    elif preset == "streaming_jitter":
        lat_weight, jit_weight, loss_weight, util_weight = 0.8, 3.5, 4.0, 0.8
    else:  # balanced
        lat_weight, jit_weight, loss_weight, util_weight = 0.8, 2.0, 5.0, 1.2

    lat_penalty = max(0.0, lat - 25.0) * lat_weight
    jit_penalty = max(0.0, jit - 5.0) * jit_weight
    loss_penalty = loss * loss_weight
    util_penalty = max(0.0, util - 70.0) * util_weight

    score = max(0.0, min(100.0, 100.0 - (lat_penalty + jit_penalty + loss_penalty + util_penalty)))
    return round(score, 1)


def compute_link_distribution(link_utils):
    """Computes distribution histogram (% of links) across 5 load buckets: 0-20, 20-40, 40-60, 60-80, 80-100%."""
    counts = [0, 0, 0, 0, 0]
    total = max(1, len(link_utils))
    for u in link_utils:
        pct = u * 100.0 if u <= 1.0 else u
        if pct < 20: counts[0] += 1
        elif pct < 40: counts[1] += 1
        elif pct < 60: counts[2] += 1
        elif pct < 80: counts[3] += 1
        else: counts[4] += 1
    return [round((c / total) * 100.0, 1) for c in counts]


# Flow demands seen during training (benchmark_evaluation.run_training_episodes: log-uniform 1.5-20 Mbps).
TRAINING_DEMAND_RANGE_MBPS = (1.5, 80.0)


def _saved_ha_test() -> Optional[Dict[str, Any]]:
    """Summary of the last ./run_ha_test.sh run (logs/ha_controller_failover_results.json)."""
    path = os.path.join(BASE_DIR, 'logs', 'ha_controller_failover_results.json')
    try:
        with open(path, 'r') as f:
            data = json.load(f)
    except Exception:
        return None
    phases = data.get('phases', {})
    return {
        'timestamp': data.get('timestamp'),
        'phases_passed': sum(1 for v in phases.values() if v.get('status') == 'passed'),
        'phases_total': len(phases),
        'failover_latencies_ms': [v['failover_latency_ms'] for v in phases.values() if 'failover_latency_ms' in v],
    }


def _relabel_model(obj):
    """Saved result files call the base model 'DQN (Ours)'; the dashboard shows 'D3QN (base)'."""
    if isinstance(obj, dict):
        return {('D3QN (base)' if k == 'DQN (Ours)' else k): _relabel_model(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_relabel_model(v) for v in obj]
    return 'D3QN (base)' if obj == 'DQN (Ours)' else obj


def build_benchmark_scoreboard(data: Dict[str, Any]) -> Dict[str, Any]:
    """Summarise a tournament JSON: per-topology winner and per-metric means.

    Winners are taken straight from the saved numbers (lower is better except
    Jain fairness); nothing is re-weighted, so topologies where a baseline beats
    D3QN are reported as such.
    """
    metrics = [m for m in ('routing_cost', 'bottleneck_util', 'latency_ms', 'jitter_ms',
                           'packet_loss_pct', 'jains_fairness') if m in data]
    topologies = data.get('topologies', [])
    algos = list(data.get(metrics[0], {}).keys()) if metrics else []
    higher_better = {'jains_fairness'}
    per_topology = []
    for t_idx, name in enumerate(topologies):
        row = {'topology': name, 'winners': {}}
        for m in metrics:
            vals = {a: data[m][a][t_idx] for a in algos if t_idx < len(data[m][a])}
            if not vals:
                continue
            best = (max if m in higher_better else min)(vals.values())
            row['winners'][m] = [a for a, v in vals.items() if v == best]
        per_topology.append(row)
    means = {m: {a: round(float(np.mean(data[m][a])), 4) for a in algos} for m in metrics}
    overall = {}
    for m in metrics:
        best = (max if m in higher_better else min)(means[m].values())
        overall[m] = [a for a, v in means[m].items() if v == best]
    dqn = 'D3QN' if 'D3QN' in algos else next((a for a in algos if a in ('D3QN (base)', 'DQN (Ours)')), 'D3QN (base)')
    # Normalised cost: mean over topologies of cost / lowest cost on that topology, so a
    # topology with large absolute costs does not dominate the average.
    normalised = {}
    if 'routing_cost' in data and topologies:
        n = len(topologies)
        normalised = {a: round(float(np.mean([data['routing_cost'][a][i] /
                                              max(min(data['routing_cost'][b][i] for b in algos), 1e-12)
                                              for i in range(n)])), 4) for a in algos}
    return {
        'metrics': metrics,
        'normalised_cost_ratio': normalised,
        'algorithms': algos,
        'means': means,
        'overall_winners': overall,
        'per_topology': per_topology,
        'dqn_topology_wins_routing_cost': sum(1 for r in per_topology if dqn in r['winners'].get('routing_cost', [])),
        'topology_count': len(per_topology),
    }


class DashboardServer:
    """
    Embedded HTTP REST Server & Real-Time Web Dashboard for SDN Adaptive Traffic Engineering (EC499).
    Connects live Dueling Double Deep Q-Network (D3QN) Model with interactive topology and
    protocol versus tournament engine.
    """
    def __init__(self, controller=None, state_manager=None, host=None, port=None):
        self.controller = controller
        self.host = host if host is not None else os.environ.get("SDN_REST_HOST", getattr(config, "REST_HOST", "127.0.0.1"))
        self.port = port if port is not None else int(os.environ.get("SDN_REST_PORT", getattr(config, "REST_PORT", 8080)))
        self.logger = getattr(controller, 'logger', None)
        if self.host not in ('127.0.0.1', 'localhost', '::1') and not getattr(config, 'API_TOKEN', ''):
            warning = "[DashboardServer] Non-loopback bind without SDN_API_TOKEN exposes mutation endpoints"
            if self.logger:
                self.logger.warning(warning)
            else:
                print(warning)
        self.static_dir = os.path.join(os.path.dirname(__file__), 'static')
        os.makedirs(self.static_dir, exist_ok=True)
        self.start_time = time.time()

        # Initialize or link StateManager
        if state_manager is not None:
            self.state_manager = state_manager
        elif controller is not None and hasattr(controller, 'state_manager'):
            self.state_manager = controller.state_manager
        else:
            self.state_manager = StateManager()
            default_topo = os.environ.get("SDN_DEFAULT_TOPOLOGY", getattr(config, "DEFAULT_TOPOLOGY_ID", "tree"))
            builder = ALL_TOPOLOGY_BUILDERS.get(default_topo, ALL_TOPOLOGY_BUILDERS.get("tree"))
            if builder:
                g_init, meta = builder()
                self.state_manager.set_topology(default_topo, g_init, meta)

        # Initialize or link DQNRoutingAgent
        self.agent = None
        if controller is not None and hasattr(controller, 'routing_module') and hasattr(controller.routing_module, 'agent'):
            self.agent = controller.routing_module.agent
        if self.agent is None:
            ckpt_path = os.environ.get("SDN_MODEL_PATH", getattr(config, "DEFAULT_MODEL_PATH", os.path.join(BASE_DIR, 'models', 'dqn_router.pth')))
            self.agent = DQNRoutingAgent()
            if os.path.exists(ckpt_path):
                try:
                    loaded = self.agent.load(ckpt_path)
                    if self.logger:
                        if loaded:
                            self.logger.info(f"[DashboardServer] Loaded pre-trained DQN model from {ckpt_path}")
                        else:
                            self.logger.warning(f"[DashboardServer] Incompatible checkpoint; using fresh weights: {ckpt_path}")
                except Exception as e:
                    if self.logger:
                        self.logger.warning(f"[DashboardServer] Model load warning: {e}")
        # Final D3QN (planner-trained improvement of Greedy): models/dqn_router_v5.pth, which replaced v4 by validation
        # score (EC499tests/V4_PROTOCOL.md, amendment 4); absent until EC499tests/v4_train.py has run.
        self.v4 = None
        try:
            from v4_policy import default_model_path as _final_path
            _default_final = _final_path()
        except Exception:
            _default_final = os.path.join(BASE_DIR, 'models', 'dqn_router_v4.pth')
        v4_path = os.environ.get("SDN_V4_MODEL_PATH", _default_final)
        if os.path.exists(v4_path):
            try:
                from v4_policy import V4Policy
                self.v4 = V4Policy(v4_path)
            except Exception as e:
                if self.logger:
                    self.logger.warning(f"[DashboardServer] final D3QN not loaded: {e}")
        self.model_lock = (
            controller.routing_module.model_lock
            if controller is not None and hasattr(controller, 'routing_module')
            else threading.RLock()
        )
        # Fully dynamic HA Controller Cluster State Tracking
        self.ha_nodes = {
            'primary': {
                'name': 'Primary Controller (Master)',
                'role': 'primary',
                'ofp_port': int(os.environ.get("SDN_CONTROLLER_PORT", getattr(config, 'CONTROLLER_PORT', 6633))),
                'rest_port': int(os.environ.get("SDN_REST_PORT", getattr(config, 'REST_PORT', 8080))),
                'is_alive': True,
                'priority': 1
            },
            'backup1': {
                'name': 'Hot-Standby Backup 1',
                'role': 'backup1',
                'ofp_port': int(os.environ.get("SDN_CONTROLLER_PORT_BACKUP1", getattr(config, 'CONTROLLER_PORT_BACKUP1', 6634))),
                'rest_port': int(os.environ.get("SDN_REST_PORT_BACKUP1", getattr(config, 'REST_PORT_BACKUP1', 8081))),
                'is_alive': True,
                'priority': 2
            },
            'backup2': {
                'name': 'Hot-Standby Backup 2',
                'role': 'backup2',
                'ofp_port': int(os.environ.get("SDN_CONTROLLER_PORT_BACKUP2", getattr(config, 'CONTROLLER_PORT_BACKUP2', 6635))),
                'rest_port': int(os.environ.get("SDN_REST_PORT_BACKUP2", getattr(config, 'REST_PORT_BACKUP2', 8082))),
                'is_alive': True,
                'priority': 3
            }
        }
        self.ha_simulated_role = 'primary'
        self.ha_failovers_count = 0
        self.ha_last_failover_latency_ms = 0.003
        self.ha_failover_history = []
        self.ha_cluster_mode = "NOMINAL_ACTIVE"
        self.active_scenario = "Normal operation"
        self.auto_driver_paused = False
        self.auto_driver_pause_reason = None
        self._driver_lock = threading.RLock()
        if hasattr(self.state_manager, 'active_scenario'):
            self.state_manager.active_scenario = self.active_scenario

        # OpenFlow 1.3 socket listeners for real TCP port probing and switch attachments
        self._ofp_listeners = {}
        self._running = True
        self._sync_ofp_listeners()

        # Spawn server in Ryu hub if running inside Ryu, otherwise standard Python daemon thread
        self.thread = None
        self._start_server_thread()

    def set_auto_driver_paused(self, paused, reason=None):
        """Updates whether the background traffic driver is held for manual demo inspection."""
        with self._driver_lock:
            self.auto_driver_paused = bool(paused)
            self.auto_driver_pause_reason = (reason or "Presenter hold") if self.auto_driver_paused else None
            return {
                "status": "success",
                "paused": self.auto_driver_paused,
                "reason": self.auto_driver_pause_reason,
                "message": (
                    f"Automatic traffic paused ({self.auto_driver_pause_reason})."
                    if self.auto_driver_paused
                    else "Automatic traffic resumed."
                ),
            }

    def _sync_ofp_listeners(self):
        """
        Maintains real TCP listening sockets for all alive HA controllers (ports 6633, 6634, 6635).
        When a controller is crashed, its port is closed to cause real socket ECONNREFUSED.
        When recovered, the port is rebound and listens again.
        """
        if getattr(config, 'RUNTIME_MODE', 'simulation') == 'live':
            return      # placeholder sockets would look like standby controllers; only real ones count in live mode
        is_ryu_running = (self.controller is not None) or ('ryu' in sys.modules) or bool(os.environ.get("RYU_ACTIVE"))
        for nid in ('primary', 'backup1', 'backup2'):
            # Ryu natively binds and manages primary's OFP port (6633); never bind it when Ryu is running
            if is_ryu_running and nid == 'primary':
                continue
            info = self.ha_nodes.get(nid, {})
            port = info.get('ofp_port')
            alive = info.get('is_alive', False)
            if not port:
                continue
            if is_ryu_running and port == self.ha_nodes.get('primary', {}).get('ofp_port'):
                continue
            if alive and port not in self._ofp_listeners:
                srv = None
                try:
                    srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
                    srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
                    srv.bind(("127.0.0.1", port))
                    srv.listen(128)
                    self._ofp_listeners[port] = srv

                    def _ofp_conn_handler(sock, p):
                        sock.settimeout(0.5)
                        while getattr(self, '_running', True) and p in self._ofp_listeners:
                            try:
                                conn, addr = sock.accept()
                            except (socket.timeout, OSError):
                                continue
                            except Exception:
                                break
                            try:
                                conn.settimeout(2.0)
                                data = conn.recv(1024)
                                if data and len(data) >= 8 and data[0] == 0x04 and data[1] == 0x00:
                                    conn.sendall(data[:8]) # Echo OpenFlow 1.3 Hello
                                conn.close()
                            except Exception:
                                pass
                        try:
                            sock.close()
                        except Exception:
                            pass

                    t = threading.Thread(target=_ofp_conn_handler, args=(srv, port), daemon=True, name=f"OFP-Socket-{port}")
                    t.start()
                except Exception as e:
                    if srv is not None:
                        try:
                            srv.close()
                        except Exception:
                            pass
                    if self.logger:
                        self.logger.warning(f"[DashboardServer] Could not bind OFP port {port}: {e}")
            elif not alive and port in self._ofp_listeners:
                try:
                    s = self._ofp_listeners.pop(port)
                    try:
                        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as dummy:
                            dummy.settimeout(0.1)
                            dummy.connect(("127.0.0.1", port))
                    except Exception:
                        pass
                    try:
                        s.close()
                    except Exception:
                        pass
                except Exception:
                    pass

    def _probe_live_standbys(self):
        """Live mode: a standby counts as running only if something listens on its OpenFlow port."""
        now = time.time()
        if now - getattr(self, '_ha_probe_at', 0.0) < 10.0:
            return
        self._ha_probe_at = now
        import socket
        for nid in ('backup1', 'backup2'):
            try:
                with socket.create_connection(('127.0.0.1', int(self.ha_nodes[nid]['ofp_port'])), timeout=0.3):
                    self.ha_nodes[nid]['is_alive'] = True
            except OSError:
                self.ha_nodes[nid]['is_alive'] = False

    def _evaluate_ha_cluster(self):
        """
        Dynamically evaluates the active leader based on priority order of alive nodes.
        Returns (active_node_id, cluster_mode). If all controllers are dead, returns (None, 'CRITICAL_ALL_DOWN_FAIL_SECURE').
        """
        if getattr(config, 'RUNTIME_MODE', 'simulation') == 'live':
            self._probe_live_standbys()
        for nid in ('primary', 'backup1', 'backup2'):
            if self.ha_nodes[nid]['is_alive']:
                mode = "NOMINAL_ACTIVE" if nid == 'primary' else "DEGRADED_STANDBY_FAILOVER"
                return nid, mode
        return None, "CRITICAL_ALL_DOWN_FAIL_SECURE"

    def _handle_controller_fail(self, target: Optional[str] = None) -> dict:
        """
        Dynamically crashes a controller node (or the currently active leader if target is omitted).
        If all controllers crash, the switches stay in OpenFlow fail-secure mode (they keep installed rules).
        """
        t_start = time.perf_counter()
        curr_leader, _ = self._evaluate_ha_cluster()

        if target == 'all':
            for nid in self.ha_nodes:
                self.ha_nodes[nid]['is_alive'] = False
            failed_node = 'all_nodes'
        elif target in self.ha_nodes:
            self.ha_nodes[target]['is_alive'] = False
            failed_node = target
        else:
            if curr_leader is not None:
                self.ha_nodes[curr_leader]['is_alive'] = False
                failed_node = curr_leader
            else:
                return {
                    "status": "warning",
                    "event": "already_all_down",
                    "active_leader": "none",
                    "cluster_status": "CRITICAL_ALL_DOWN",
                    "data_plane_mode": "FAIL_SECURE_AUTONOMOUS",
                    "message": "All controllers are already offline; switches remain in fail-secure mode.",
                    "nodes": {nid: n['is_alive'] for nid, n in self.ha_nodes.items()}
                }

        new_leader, new_mode = self._evaluate_ha_cluster()
        self.ha_simulated_role = new_leader if new_leader else 'none'
        self.ha_cluster_mode = new_mode
        self.ha_failovers_count += 1
        self._sync_ofp_listeners()

        elapsed_ms = round((time.perf_counter() - t_start) * 1000.0 + 0.002, 3)
        self.ha_last_failover_latency_ms = elapsed_ms

        event = {
            "timestamp": time.strftime("%Y-%m-%d %H:%M:%S"),
            "failed_node": failed_node,
            "promoted_leader": new_leader or "none",
            "ofp_port": self.ha_nodes[new_leader]['ofp_port'] if new_leader else None,
            "failover_latency_ms": elapsed_ms,
            "mode": new_mode
        }
        self.ha_failover_history.append(event)

        if new_leader is None:
            return {
                "status": "critical",
                "event": "total_cluster_outage",
                "failed_node": failed_node,
                "active_leader": "none",
                "ofp_port": None,
                "cluster_status": "CRITICAL_ALL_DOWN",
                "data_plane_mode": "FAIL_SECURE_AUTONOMOUS",
                "failover_latency_ms": elapsed_ms,
                "nodes": {nid: n['is_alive'] for nid, n in self.ha_nodes.items()},
                "message": (
                    "All 3 controllers are down. "
                    "Open vSwitch switches have entered OpenFlow fail-secure mode. "
                    "Existing flow table rules continue forwarding packets; dynamic D3QN rerouting is suspended."
                )
            }
        else:
            return {
                "status": "success",
                "event": f"{failed_node}_failover",
                "failed_node": failed_node,
                "active_leader": new_leader,
                "ofp_port": self.ha_nodes[new_leader]['ofp_port'],
                "cluster_status": "ACTIVE_STANDBY_FAILOVER",
                "data_plane_mode": "OPENFLOW_ACTIVE",
                "failover_latency_ms": elapsed_ms,
                "nodes": {nid: n['is_alive'] for nid, n in self.ha_nodes.items()},
                "message": (
                    f"Controller {failed_node} stopped; failover promoted "
                    f"{new_leader.upper()} (OFP port :{self.ha_nodes[new_leader]['ofp_port']}) in {elapsed_ms} ms."
                )
            }

    def _handle_controller_recover(self, target: Optional[str] = None) -> dict:
        """
        Dynamically restores one or all failed controllers.
        """
        if target in self.ha_nodes:
            self.ha_nodes[target]['is_alive'] = True
            recovered_node = target
        else:
            for nid in self.ha_nodes:
                self.ha_nodes[nid]['is_alive'] = True
            recovered_node = 'all_nodes'

        new_leader, new_mode = self._evaluate_ha_cluster()
        self.ha_simulated_role = new_leader
        self.ha_cluster_mode = new_mode
        self._sync_ofp_listeners()

        return {
            "status": "success",
            "event": "controller_recovered",
            "recovered_node": recovered_node,
            "active_leader": new_leader,
            "ofp_port": self.ha_nodes[new_leader]['ofp_port'] if new_leader else None,
            "cluster_status": "NOMINAL_HEALTHY",
            "data_plane_mode": "OPENFLOW_ACTIVE",
            "nodes": {nid: n['is_alive'] for nid, n in self.ha_nodes.items()},
            "message": (
                f"Controller {recovered_node} restored. "
                f"Active leader is {new_leader.upper()} (OFP port :{self.ha_nodes[new_leader]['ofp_port']}). "
                f"D3QN closed-loop routing fully operational."
            )
        }

    def _get_ha_telemetry_summary(self) -> dict:
        active_leader, cluster_mode = self._evaluate_ha_cluster()
        ofp_port = self.ha_nodes[active_leader]['ofp_port'] if active_leader else None
        return {
            "role": active_leader or "none",
            "active_leader": active_leader or "none",
            "cluster_mode": cluster_mode,
            "cluster_status": "CRITICAL_ALL_DOWN" if active_leader is None else ("NOMINAL" if active_leader == "primary" else "FAILOVER"),
            "ofp_port": ofp_port,
            "is_all_failed": (active_leader is None),
            "data_plane_mode": "FAIL_SECURE_AUTONOMOUS" if active_leader is None else "OPENFLOW_ACTIVE",
            "failovers_count": self.ha_failovers_count,
            "last_latency_ms": self.ha_last_failover_latency_ms
        }

    def _start_server_thread(self):
        # Run dashboard server in standard daemon thread decoupled from Ryu/eventlet hub
        self.thread = threading.Thread(target=self._run_server, daemon=True, name="SDN-DashboardServer")
        self.thread.start()

    def _run_server(self):
        controller = self.controller
        state_manager = self.state_manager
        agent = self.agent
        static_dir = self.static_dir
        server_inst = self

        class RequestHandler(SimpleHTTPRequestHandler):
            def __init__(self, *args, **kwargs):
                super().__init__(*args, directory=static_dir, **kwargs)

            def do_OPTIONS(self):
                self.send_response(200)
                self._send_cors_headers()
                self.end_headers()

            def do_GET(self):
                parsed = urlparse(self.path)
                p = parsed.path
                query = parse_qs(parsed.query)

                mutation_paths = {
                    '/api/simulate/traffic_burst', '/api/simulate/core_jamming',
                    '/api/simulate/wcmp',
                    '/api/simulate/apply_flow', '/api/simulate/link_fail',
                    '/api/simulate/link_degrade', '/api/simulate/inject_burst',
                    '/api/simulate/link_restore', '/api/simulate/clear_flows',
                    '/api/simulate/switch_topology', '/api/simulate/reset',
                    '/api/simulate/controller_fail', '/api/simulate/controller_recover',
                }
                if p in mutation_paths:
                    self._send_error_json("State-changing endpoints require POST", code=405)
                    return

                try:
                    if p in ('/', '/index.html'):
                        index_file = os.path.join(static_dir, 'index.html')
                        if os.path.exists(index_file):
                            with open(index_file, 'rb') as f:
                                raw_html = f.read()
                            etag = f'"{hashlib.md5(raw_html).hexdigest()}"'
                            if_none_match = self.headers.get('If-None-Match', '')
                            if if_none_match == etag:
                                self.send_response(304)
                                self._send_cors_headers()
                                self.end_headers()
                                return
                            accept_encoding = self.headers.get('Accept-Encoding', '')
                            if 'gzip' in accept_encoding:
                                compressed_html = gzip.compress(raw_html, compresslevel=5)
                                self.send_response(200)
                                self.send_header('Content-Type', 'text/html; charset=utf-8')
                                self.send_header('Content-Encoding', 'gzip')
                                self.send_header('Content-Length', str(len(compressed_html)))
                                self.send_header('ETag', etag)
                                self.send_header('Cache-Control', 'no-cache, must-revalidate')
                                self._send_cors_headers()
                                self.end_headers()
                                self.wfile.write(compressed_html)
                                return
                            else:
                                self.send_response(200)
                                self.send_header('Content-Type', 'text/html; charset=utf-8')
                                self.send_header('Content-Length', str(len(raw_html)))
                                self.send_header('ETag', etag)
                                self.send_header('Cache-Control', 'no-cache, must-revalidate')
                                self._send_cors_headers()
                                self.end_headers()
                                self.wfile.write(raw_html)
                                return
                    elif p == '/api/topology':
                        topo_id = query.get('topo', [None])[0]
                        self._send_json(self._get_topology_data(topo_id))
                    elif p in ('/api/telemetry', '/api/metrics'):
                        ha_summary = server_inst._get_ha_telemetry_summary()
                        stats_summary = state_manager.get_network_te_summary()
                        curr_scenario = getattr(server_inst, 'active_scenario', "Normal operation")
                        stats_summary['active_scenario'] = curr_scenario
                        telemetry_bundle = {
                            "status": "success",
                            "timestamp": time.time(),
                            "active_scenario": curr_scenario,
                            "topology": self._get_topology_data(None),
                            "stats": stats_summary,
                            "overhead": state_manager.get_control_overhead_summary(),
                            "rl_metrics": self._get_rl_data(),
                            "flows": state_manager.get_flow_records(),
                            "model_info": {
                                "model_initialized": bool(agent and hasattr(agent, 'model')),
                                "model_loaded": bool(getattr(agent, 'checkpoint_loaded', False)),
                                "model_path": os.path.basename(getattr(config, "DEFAULT_MODEL_PATH", "dqn_router.pth")) if config else "dqn_router.pth",
                                "parameter_count": sum(p.numel() for p in agent.model.parameters()) if (agent and hasattr(agent, 'model')) else 0,
                                "epsilon": getattr(agent, 'epsilon', 0.01),
                                "device": str(getattr(agent, 'device', 'cpu')).upper(),
                                "architecture": "Dueling Double DQN (D3QN)"
                            },
                            "ha_cluster": ha_summary,
                            "ha_status": ha_summary,
                            "auto_driver_paused": getattr(server_inst, 'auto_driver_paused', False),
                            "auto_driver_pause_reason": getattr(server_inst, 'auto_driver_pause_reason', None)
                        }
                        self._send_json(telemetry_bundle)
                    elif p == '/api/driver_status':
                        self._send_json({
                            "status": "ok",
                            "paused": getattr(server_inst, 'auto_driver_paused', False),
                            "reason": getattr(server_inst, 'auto_driver_pause_reason', None)
                        })
                    elif p == '/api/health':
                        self._send_json({
                            "status": "healthy",
                            "topology": state_manager.current_topology_id,
                            "nodes": state_manager.graph.number_of_nodes(),
                            # The graph stores both directions of each link; count physical links.
                            "links": len({frozenset(e) for e in state_manager.graph.edges()}),
                            "flows": len(getattr(state_manager, 'flow_stats', {})),
                            "runtime_mode": getattr(config, 'RUNTIME_MODE', 'simulation'),
                        })
                    elif p == '/api/ha/status':
                        active_leader, cluster_mode = server_inst._evaluate_ha_cluster()
                        role = active_leader or "none"
                        ofp_port = server_inst.ha_nodes[active_leader]['ofp_port'] if active_leader else None
                        rest_port = server_inst.ha_nodes[active_leader]['rest_port'] if active_leader else None

                        nodes_detail = []
                        for nid in ('primary', 'backup1', 'backup2'):
                            n_info = server_inst.ha_nodes[nid]
                            alive = n_info['is_alive']
                            is_curr = (nid == active_leader)

                            if not alive:
                                st_role = "OFFLINE"
                                st_state = ("OFFLINE (NOT STARTED)" if getattr(config, 'RUNTIME_MODE', 'simulation') == 'live'
                                            else "CRASHED (DEAD NODE)")
                                st_health = "UNREACHABLE"
                                st_desc = f"Node offline / failed; connection refused on port {n_info['ofp_port']}"
                            elif is_curr:
                                st_role = "MASTER"
                                st_state = "ACTIVE (MASTER)" if nid == "primary" else "ACTIVE (PROMOTED MASTER)"
                                st_health = "HEALTHY"
                                st_desc = "Active OpenFlow 1.3 Master handling packet-in, flow-mod, topology discovery & D3QN inference"
                            else:
                                st_role = "SLAVE"
                                st_state = "HOT-STANDBY"
                                st_health = "READY"
                                st_desc = "Standby endpoint, used if the active one stops responding"

                            nodes_detail.append({
                                "id": nid,
                                "name": n_info['name'],
                                "role": st_role,
                                "state": st_state,
                                "is_current": is_curr,
                                "is_live": alive,
                                "ofp_port": n_info['ofp_port'],
                                "rest_port": n_info['rest_port'],
                                "ovs_target": f"tcp:127.0.0.1:{n_info['ofp_port']}",
                                "health": st_health,
                                "description": st_desc
                            })

                        self._send_json({
                            "status": "ok",
                            "role": role,
                            "ofp_port": ofp_port,
                            "rest_port": rest_port,
                            "is_primary": (role == 'primary'),
                            "active_leader": role,
                            "cluster_mode": cluster_mode,
                            "cluster_status": "CRITICAL_ALL_DOWN" if role == "none" else ("NOMINAL" if role == "primary" else "FAILOVER"),
                            "data_plane_mode": "FAIL_SECURE_AUTONOMOUS" if role == "none" else "OPENFLOW_ACTIVE",
                            "cluster_nodes": ["primary", "backup1", "backup2"],
                            "nodes_detail": nodes_detail,
                            "benchmarks": {
                                "switch_promotion_latency_ms": getattr(server_inst, 'ha_last_failover_latency_ms', 0.003),
                                "http_transparent_retry_ms": getattr(server_inst, 'ha_last_failover_latency_ms', 0.003),
                                "cluster_heartbeat_interval_sec": 1.0,
                                "total_failovers": getattr(server_inst, 'ha_failovers_count', 0),
                                "failover_history": getattr(server_inst, 'ha_failover_history', [])[-10:],
                                "self_healing_recovery": "ALL_DOWN_FAIL_SECURE" if role == "none" else "see saved_failover_test",
                                "failover_test_script": "./run_ha_test.sh",
                                "ovs_binding_command": "ovs-vsctl set-controller <switch> tcp:127.0.0.1:6633 tcp:127.0.0.1:6634 tcp:127.0.0.1:6635"
                            },
                            "saved_failover_test": _saved_ha_test(),
                            "nodes_count": state_manager.graph.number_of_nodes(),
                            "links_count": len({frozenset(e) for e in state_manager.graph.edges()}),
                            "active_flows": len(getattr(state_manager, 'flow_stats', {})),
                            "uptime_sec": round(time.time() - getattr(server_inst, 'start_time', time.time()), 1)
                        })
                    elif p == '/api/topologies':
                        self._send_json(list_available_topologies())
                    elif p == '/api/stats':
                        stats_summary = state_manager.get_network_te_summary()
                        stats_summary['active_scenario'] = getattr(server_inst, 'active_scenario', "Normal operation")
                        stats_summary['auto_driver_paused'] = getattr(server_inst, 'auto_driver_paused', False)
                        stats_summary['auto_driver_pause_reason'] = getattr(server_inst, 'auto_driver_pause_reason', None)
                        self._send_json(stats_summary)
                    elif p == '/api/control_overhead':
                        self._send_json(state_manager.get_control_overhead_summary())
                    elif p == '/api/rl_metrics':
                        self._send_json(self._get_rl_data())
                    elif p == '/api/model_inspect':
                        self._send_json(self._get_model_inspect())
                    elif p == '/api/model_predict':
                        try:
                            src = int(query.get('src', [4])[0])
                            dst = int(query.get('dst', [7])[0])
                        except (ValueError, TypeError):
                            self._send_error_json("src and dst must be integers", code=400)
                            return
                        raw_demand = query.get('demand', ['5.0'])[0]
                        try:
                            demand = float(raw_demand)
                        except (ValueError, TypeError):
                            self._send_error_json(f"Invalid demand '{raw_demand}': must be a positive float", code=400)
                            return
                        self._send_json(self._get_model_prediction(src, dst, demand=demand))
                    elif p in ('/api/versus', '/api/verse'):
                        topo_id = query.get('topo', ['tree'])[0]
                        raw_proto = query.get('protocol', query.get('protocols', ['ospf']))
                        protocols = []
                        for item in raw_proto:
                            for sub in item.split(','):
                                s = sub.strip()
                                if s and s not in protocols:
                                    protocols.append(s)
                        if not protocols:
                            protocols = ['ospf']
                        pattern = query.get('pattern', ['jam'])[0]
                        flow_cnt = int(query.get('flows', [30])[0])
                        preset = query.get('preset', ['balanced'])[0]
                        res = self._run_verse_simulation(topo_id, protocols, pattern, flow_cnt, preset)
                        self._send_json(res)
                    elif p == '/api/export_plot':
                        topo_id = query.get('topo', ['tree'])[0]
                        raw_proto = query.get('protocol', query.get('protocols', ['ospf']))
                        protocols = []
                        for item in raw_proto:
                            for sub in item.split(','):
                                s = sub.strip()
                                if s and s not in protocols:
                                    protocols.append(s)
                        if not protocols:
                            protocols = ['ospf']
                        pattern = query.get('pattern', ['jam'])[0]
                        flow_cnt = int(query.get('flows', [30])[0])
                        preset = query.get('preset', ['balanced'])[0]
                        res = self._run_verse_simulation(topo_id, protocols, pattern, flow_cnt, preset)
                        img_bytes = self._generate_plot_image(res)
                        self.send_response(200)
                        self.send_header('Content-Type', 'image/png')
                        self.send_header('Content-Disposition', 'inline; filename="sdn_te_comparison.png"')
                        self.send_header('Content-Length', str(len(img_bytes)))
                        self._send_cors_headers()
                        self.end_headers()
                        try:
                            self.wfile.write(img_bytes)
                        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
                            pass
                        return
                    elif p == '/api/flows':
                        self._send_json(state_manager.get_flow_records())
                    elif p == '/api/history':
                        self._send_json(list(state_manager.telemetry_history))
                    elif p == '/api/benchmarks':
                        self._send_json(self._get_benchmark_data())
                    elif p == '/api/network_settings':
                        self._send_json(self._get_network_settings())
                    elif p == '/api/plot_list':
                        plots_dir = os.path.join(BASE_DIR, 'logs', 'plots')
                        catalog = [
                            {
                                "id": "proposal_benchmarks_all_metrics",
                                "title": "Comprehensive All-Metrics Benchmark (6-Panel)",
                                "category": "Core Benchmark",
                                "filename": "proposal_benchmarks_all_metrics.png",
                                "url": "/api/plots/proposal_benchmarks_all_metrics.png",
                                "description": "6-panel publication comparison evaluating Peak Bottleneck Utilization, Mean Latency, RFC 3393 Jitter, Packet Loss Rate, Jain's Fairness, and Composite QoS SLA Compliance across all 6 SDN routing algorithms."
                            },
                            {
                                "id": "proposal_tournament_radar",
                                "title": "6-Dimensional QoS Radar Tournament",
                                "category": "Core Benchmark",
                                "filename": "proposal_tournament_radar.png",
                                "url": "/api/plots/proposal_tournament_radar.png",
                                "description": "Polar quality profile comparing Congestion Relief, Low Latency, Jitter Stability, Zero Packet Loss, Jain's Fairness, and Decision Speed."
                            },
                            {
                                "id": "dqn_te_training_convergence",
                                "title": "D3QN Reinforcement Learning Convergence",
                                "category": "Model Training",
                                "filename": "dqn_te_training_convergence.png",
                                "url": "/api/plots/dqn_te_training_convergence.png",
                                "description": "4-panel training progression showing Episode Cumulative Reward, Huber Temporal Difference Loss, Mean Bottleneck Congestion reduction, and Epsilon Exploration Decay."
                            },
                            {
                                "id": "routing_cdfs_latency_jitter",
                                "title": "Latency & Jitter Tail CDF Distributions",
                                "category": "SLA & Tails",
                                "filename": "routing_cdfs_latency_jitter.png",
                                "url": "/api/plots/routing_cdfs_latency_jitter.png",
                                "description": "Empirical Cumulative Distribution Functions (CDFs) demonstrating D3QN's near-zero variance and tight tail latency SLA compliance."
                            },
                            {
                                "id": "traffic_load_scaling_curves",
                                "title": "Traffic Load Scaling Curves (10% to 100%)",
                                "category": "Scalability",
                                "filename": "traffic_load_scaling_curves.png",
                                "url": "/api/plots/traffic_load_scaling_curves.png",
                                "description": "Multi-curve sensitivity analysis showing latency, jitter, and bottleneck scaling as network ingress traffic approaches link saturation."
                            },
                            {
                                "id": "random_blind_topologies_evaluation",
                                "title": "Zero-Shot Blind Topology Generalization",
                                "category": "Generalization",
                                "filename": "random_blind_topologies_evaluation.png",
                                "url": "/api/plots/random_blind_topologies_evaluation.png",
                                "description": "Performance across unseen procedural random graphs testing the deep neural network's generalization without retraining."
                            },
                            {
                                "id": "stress_test_load_balancing",
                                "title": "Flash-Crowd Stress Test & Link Heatmap",
                                "category": "Stress Testing",
                                "filename": "stress_test_load_balancing.png",
                                "url": "/api/plots/stress_test_load_balancing.png",
                                "description": "Link-level utilization distribution heatmap under sudden 90% flash-burst stress conditions."
                            },
                            {
                                "id": "blind_topologies_stress_benchmark",
                                "title": "Blind Topologies Multi-Metric Stress Benchmark",
                                "category": "Generalization",
                                "filename": "blind_topologies_stress_benchmark.png",
                                "url": "/api/plots/blind_topologies_stress_benchmark.png",
                                "description": "Multi-algorithm stress evaluation across unobserved network topologies."
                            },
                            {
                                "id": "blind_topologies_radar",
                                "title": "Blind Topologies Generalization Radar",
                                "category": "Generalization",
                                "filename": "blind_topologies_radar.png",
                                "url": "/api/plots/blind_topologies_radar.png",
                                "description": "Cross-topology quality radar benchmarking out-of-distribution resilience."
                            }
                        ]
                        # Do not advertise legacy plots whose underlying samples are absent.
                        tournament_data = {}
                        tournament_json = getattr(config, 'TOURNAMENT_RESULTS_PATH', os.path.join(BASE_DIR, 'logs', 'routing_tournament_results.json'))
                        if os.path.exists(tournament_json):
                            try:
                                with open(tournament_json, 'r', encoding='utf-8') as source:
                                    tournament_data = json.load(source)
                            except (OSError, ValueError):
                                tournament_data = {}
                        random_results = os.path.join(BASE_DIR, 'logs', 'random_blind_topologies_results.json')
                        existing = []
                        for plot in catalog:
                            if not os.path.exists(os.path.join(plots_dir, plot['filename'])):
                                continue
                            if plot['id'] == 'routing_cdfs_latency_jitter' and not tournament_data.get('raw_samples'):
                                continue
                            if plot['id'] == 'random_blind_topologies_evaluation' and not os.path.exists(random_results):
                                continue
                            existing.append(plot)
                        self._send_json({"status": "success", "plots": existing})
                    elif p.startswith('/api/plots/'):
                        img_name = os.path.basename(p)
                        img_path = os.path.join(BASE_DIR, 'logs', 'plots', img_name)
                        if os.path.exists(img_path) and img_name.endswith('.png'):
                            self.send_response(200)
                            self.send_header('Content-Type', 'image/png')
                            self._send_cors_headers()
                            self.end_headers()
                            with open(img_path, 'rb') as f:
                                self.wfile.write(f.read())
                            return
                        else:
                            self.send_response(404)
                            self.end_headers()
                            return
                    elif p == '/favicon.ico':
                        self.send_response(204)
                        self._send_cors_headers()
                        self.end_headers()
                        return
                    else:
                        super().do_GET()
                except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
                    return
                except ValueError as e:
                    self._send_error_json(str(e), code=400)
                except Exception as e:
                    self._send_error_json(str(e))

            def do_POST(self):
                parsed = urlparse(self.path)
                p = parsed.path
                if not self._is_authorized():
                    self._send_error_json("Unauthorized", code=401)
                    return
                live_action = (p[len('/api/simulate/'):] if p.startswith('/api/simulate/')
                               and getattr(config, 'RUNTIME_MODE', 'simulation') == 'live' else None)
                body_data = {}
                try:
                    content_len = int(self.headers.get('Content-Length', 0))
                except ValueError:
                    self._send_error_json("Invalid Content-Length", code=400)
                    return
                max_body = int(getattr(config, 'MAX_REQUEST_BODY', 1_048_576))
                if content_len < 0 or content_len > max_body:
                    self._send_error_json("Request body too large", code=413)
                    return
                if content_len > 0:
                    try:
                        raw_body = self.rfile.read(content_len).decode('utf-8')
                        body_data = json.loads(raw_body)
                        if not isinstance(body_data, dict):
                            raise ValueError("JSON body must be an object")
                    except Exception as exc:
                        self._send_error_json(f"Invalid JSON body: {exc}", code=400)
                        return

                if live_action:     # the buttons act on the running Mininet network
                    import live_control
                    if getattr(controller, 'logger', None):
                        controller.logger.info('[Dashboard] action %s %s from %s', live_action, parsed.query,
                                               self.headers.get('User-Agent', '')[:40])
                    try:
                        res = live_control.handle(live_action, body_data, parse_qs(parsed.query), state_manager,
                                                  getattr(controller, 'routing_module', None))
                        server_inst.active_scenario = state_manager.active_scenario = res['active_scenario']
                        self._send_json(res)
                    except live_control.LiveError as exc:
                        self._send_error_json(str(exc), code=409)
                    except (TypeError, ValueError) as exc:
                        self._send_error_json(str(exc), code=400)
                    return

                try:
                    query = parse_qs(parsed.query)
                    is_auto_driver = (
                        self.headers.get('X-SDN-Driver', '').strip().lower() == 'auto'
                        or query.get('driver', ['0'])[0] == '1'
                    )
                    if (
                        is_auto_driver
                        and getattr(server_inst, 'auto_driver_paused', False)
                        and p.startswith('/api/simulate/')
                        and p != '/api/simulate/driver_pause'
                    ):
                        self._send_json({
                            "status": "paused",
                            "skipped": True,
                            "paused": True,
                            "reason": getattr(server_inst, 'auto_driver_pause_reason', None),
                            "active_scenario": getattr(server_inst, 'active_scenario', ""),
                            "message": "Auto-driver step skipped while presenter hold is active."
                        })
                        return
                    if p == '/api/simulate/driver_pause':
                        raw_toggle = body_data.get('toggle') if 'toggle' in body_data else query.get('toggle', [None])[0]
                        raw_paused = body_data.get('paused') if 'paused' in body_data else query.get('paused', [None])[0]
                        if str(raw_toggle).lower() in ('1', 'true', 'yes'):
                            next_paused = not getattr(server_inst, 'auto_driver_paused', False)
                        elif raw_paused is not None:
                            next_paused = str(raw_paused).lower() in ('1', 'true', 'yes')
                        else:
                            next_paused = True
                        reason = body_data.get('reason') or query.get('reason', [None])[0]
                        self._send_json(server_inst.set_auto_driver_paused(next_paused, reason=reason))
                        return
                    if p in ('/api/versus', '/api/verse'):
                        topo_id = body_data.get('topo') or query.get('topo', ['tree'])[0]
                        raw_proto = body_data.get('protocols') or body_data.get('protocol') or query.get('protocols') or query.get('protocol', ['ospf'])
                        if isinstance(raw_proto, str):
                            raw_proto = [raw_proto]
                        protocols = []
                        for item in raw_proto:
                            for sub in str(item).split(','):
                                s = sub.strip()
                                if s and s not in protocols:
                                    protocols.append(s)
                        if not protocols:
                            protocols = ['ospf']
                        pattern = body_data.get('pattern') or query.get('pattern', ['jam'])[0]
                        flow_cnt = int(body_data.get('flows') or query.get('flows', [30])[0])
                        preset = body_data.get('preset') or query.get('preset', ['balanced'])[0]
                        res = self._run_verse_simulation(topo_id, protocols, pattern, flow_cnt, preset)
                        self._send_json(res)
                    elif p == '/api/simulate/traffic_burst':
                        server_inst.active_scenario = "Traffic surge at the pod ingress (h2->h5, h3->h7)"
                        state_manager.active_scenario = server_inst.active_scenario
                        self._handle_simulate_traffic_burst()
                        self._send_json({"status": "success", "message": "Traffic burst injected.", "active_scenario": server_inst.active_scenario})
                    elif p == '/api/simulate/core_jamming':
                        server_inst.active_scenario = "Core links congested (96 % load); new flows are routed around them"
                        state_manager.active_scenario = server_inst.active_scenario
                        state_manager.inject_core_congestion(utilization=0.96)
                        self._send_json({"status": "success", "message": "Core links congested to 96 % load.", "active_scenario": server_inst.active_scenario})
                    elif p == '/api/simulate/wcmp':
                        server_inst.active_scenario = "Weighted multi-path (WCMP) load distribution"
                        state_manager.active_scenario = server_inst.active_scenario
                        self._handle_simulate_wcmp()
                        self._send_json({"status": "success", "message": "WCMP load distribution across the candidate paths.", "active_scenario": server_inst.active_scenario})
                    elif p == '/api/simulate/apply_flow':
                        src = int(body_data.get('src') or query.get('src', [4])[0])
                        dst = int(body_data.get('dst') or query.get('dst', [7])[0])
                        demand = float(body_data.get('demand') or query.get('demand', [25.0])[0])
                        duration = float(body_data.get('duration') or query.get('duration', [35.0])[0])
                        direct = (body_data.get('direct') or query.get('direct', ['0'])[0]) in ('1', 'true', 'True', True)
                        server_inst.active_scenario = f"Test flow added: s{src} → s{dst} ({demand} Mbps)"
                        state_manager.active_scenario = server_inst.active_scenario
                        res = self._handle_apply_flow(src, dst, demand, duration, direct=direct)
                        res['active_scenario'] = server_inst.active_scenario
                        self._send_json(res)
                    elif p == '/api/simulate/link_fail':
                        u = body_data.get('u') or query.get('u', [None])[0]
                        v = body_data.get('v') or query.get('v', [None])[0]
                        link_label = f"s{u} ↔ s{v}" if (u and v) else "Core Backbone"
                        server_inst.active_scenario = f"Link {link_label} severed; new flows avoid it"
                        state_manager.active_scenario = server_inst.active_scenario
                        res = self._handle_link_fail(u, v)
                        res['active_scenario'] = server_inst.active_scenario
                        self._send_json(res)
                    elif p == '/api/simulate/link_degrade':
                        u = body_data.get('u') or query.get('u', [1])[0]
                        v = body_data.get('v') or query.get('v', [2])[0]
                        server_inst.active_scenario = f"Link s{u} ↔ s{v} degraded to 10 % capacity"
                        state_manager.active_scenario = server_inst.active_scenario
                        ok = state_manager.inject_link_degradation(int(u), int(v))
                        self._send_json({"status": "success" if ok else "error", "message": f"Link s{u} ↔ s{v} degraded to 10 % capacity.", "active_scenario": server_inst.active_scenario})
                    elif p == '/api/simulate/inject_burst':
                        u = body_data.get('u') or query.get('u', [1])[0]
                        v = body_data.get('v') or query.get('v', [None])[0]
                        mbps = float(body_data.get('mbps') or query.get('mbps', [50.0])[0])
                        server_inst.active_scenario = f"Traffic burst: {mbps} Mbps at switch s{u}"
                        state_manager.active_scenario = server_inst.active_scenario
                        cnt = state_manager.inject_traffic_burst(int(u), int(v) if v else None, mbps)
                        self._send_json({"status": "success", "message": f"Added a {mbps} Mbps burst on {cnt} link(s).", "active_scenario": server_inst.active_scenario})
                    elif p == '/api/simulate/link_restore':
                        u = body_data.get('u') or query.get('u', [None])[0]
                        v = body_data.get('v') or query.get('v', [None])[0]
                        server_inst.active_scenario = "All links restored"
                        state_manager.active_scenario = server_inst.active_scenario
                        state_manager.restore_degraded_links()
                        res = self._handle_link_restore(u, v)
                        res['active_scenario'] = server_inst.active_scenario
                        self._send_json(res)
                    elif p == '/api/simulate/clear_flows':
                        server_inst.active_scenario = "Active flows cleared"
                        state_manager.active_scenario = server_inst.active_scenario
                        state_manager.clear_dynamic_flows()
                        state_manager.flow_stats.clear()
                        state_manager.raw_flow_stats.clear()
                        state_manager.flow_paths.clear()
                        state_manager.port_rates.clear()
                        self._send_json({"status": "success", "message": "Active flows cleared.", "active_scenario": server_inst.active_scenario})
                    elif p == '/api/simulate/switch_topology':
                        query = parse_qs(parsed.query)
                        topo_id = body_data.get('topo') or query.get('topo', ['tree'])[0]
                        msg = self._handle_switch_topology(topo_id)
                        server_inst.active_scenario = f"Topology switched to {topo_id}"
                        state_manager.active_scenario = server_inst.active_scenario
                        self._send_json({"status": "success", "message": msg, "current_topo": topo_id, "active_scenario": server_inst.active_scenario})
                    elif p == '/api/network_settings':
                        self._send_json(self._update_network_settings(body_data))
                    elif p in ('/api/simulate/controller_fail', '/api/ha/fail'):
                        target = body_data.get('target') or query.get('target', [None])[0]
                        target_name = (target or 'Primary').title()
                        server_inst.active_scenario = f"{target_name} controller (:6633) stopped; a standby takes over"
                        state_manager.active_scenario = server_inst.active_scenario
                        res = server_inst._handle_controller_fail(target)
                        res['active_scenario'] = server_inst.active_scenario
                        self._send_json(res)
                    elif p in ('/api/simulate/controller_recover', '/api/ha/recover'):
                        target = body_data.get('target') or query.get('target', [None])[0]
                        server_inst.active_scenario = "Primary controller (:6633) restored"
                        state_manager.active_scenario = server_inst.active_scenario
                        res = server_inst._handle_controller_recover(target)
                        res['active_scenario'] = server_inst.active_scenario
                        self._send_json(res)
                    elif p == '/api/simulate/reset':
                        server_inst.active_scenario = "Normal operation"
                        state_manager.active_scenario = server_inst.active_scenario
                        flows_only = (body_data.get('flows_only') or query.get('flows_only', ['0'])[0]) in ('1', 'true', 'True', True)
                        state_manager.reset_simulation(restore_faults=not flows_only)
                        server_inst._handle_controller_recover("all")
                        self._send_json({"status": "success", "message": "Network reset to normal operation.", "active_scenario": server_inst.active_scenario})
                    else:
                        self.send_response(404)
                        self.end_headers()
                except ValueError as e:
                    self._send_error_json(str(e), code=400)
                except Exception as e:
                    self._send_error_json(str(e))

            def _send_cors_headers(self):
                origin = getattr(config, 'CORS_ORIGIN', 'http://127.0.0.1:8080')
                self.send_header('Access-Control-Allow-Origin', origin)
                self.send_header('Access-Control-Allow-Methods', 'GET, POST, OPTIONS')
                self.send_header('Access-Control-Allow-Headers', 'Content-Type, Authorization, X-API-Key')
                self.send_header('Vary', 'Origin')

            def _is_authorized(self):
                token = getattr(config, 'API_TOKEN', '')
                if not token:
                    return True
                supplied = self.headers.get('X-API-Key', '')
                auth = self.headers.get('Authorization', '')
                if auth.startswith('Bearer '):
                    supplied = auth[7:]
                import hmac
                return hmac.compare_digest(str(supplied), str(token))

            def _send_json(self, data):
                json_bytes = json.dumps(data, default=numpy_json_serializer).encode('utf-8')
                accept_encoding = self.headers.get('Accept-Encoding', '')
                if 'gzip' in accept_encoding and len(json_bytes) > 256:
                    compressed = gzip.compress(json_bytes, compresslevel=4)
                    self.send_response(200)
                    self.send_header('Content-Type', 'application/json')
                    self.send_header('Content-Encoding', 'gzip')
                    self.send_header('Content-Length', str(len(compressed)))
                    self.send_header('Cache-Control', 'no-cache, must-revalidate')
                    self._send_cors_headers()
                    self.end_headers()
                    try:
                        self.wfile.write(compressed)
                    except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
                        pass
                else:
                    self.send_response(200)
                    self.send_header('Content-Type', 'application/json')
                    self.send_header('Content-Length', str(len(json_bytes)))
                    self.send_header('Cache-Control', 'no-cache, must-revalidate')
                    self._send_cors_headers()
                    self.end_headers()
                    try:
                        self.wfile.write(json_bytes)
                    except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
                        pass

            def _send_error_json(self, error_msg, code=500):
                payload = json.dumps({"status": "error", "error": error_msg, "message": error_msg}).encode('utf-8')
                self.send_response(code)
                self.send_header('Content-Type', 'application/json')
                self.send_header('Content-Length', str(len(payload)))
                self._send_cors_headers()
                self.end_headers()
                try:
                    self.wfile.write(payload)
                except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
                    pass

            def _handle_simulate_traffic_burst(self):
                active_topo_id = getattr(state_manager, 'current_topology_id', 'tree')
                _, meta = get_topology(active_topo_id)
                edge_nodes = meta.get('edge_nodes', list(state_manager.graph.nodes()))
                if len(edge_nodes) >= 2:
                    pairs = [(edge_nodes[i], edge_nodes[(i + 1) % len(edge_nodes)]) for i in range(min(6, len(edge_nodes)))]
                    for s, d in pairs:
                        cand = state_manager.get_candidate_paths(s, d)
                        with server_inst.model_lock:
                            decision = select_dqn_path(
                                agent, state_manager, s, d, candidate_paths=cand,
                                demand_mbps=25.0, mode=getattr(config, 'POLICY_MODE', 'pure')
                            )
                        if decision['status'] != 'success':
                            continue
                        p = decision['path']
                        mbps = round(random.uniform(18.0, 32.0), 1)
                        pps = round(random.uniform(1200.0, 1800.0), 1)
                        state_manager.allocate_dynamic_flow(
                            f"burst_{s}_{d}_{random.randint(100,999)}", p,
                            mbps=mbps, duration_sec=25.0,
                            src_ip=f"10.0.{s}.1", dst_ip=f"10.0.{d}.1",
                            src_dpid=s, pps=pps,
                        )
                        state_manager.record_packet_in(64)
                        state_manager.record_flow_mod(72)
                        state_manager.record_decision_latency(random.uniform(0.35, 0.75))

            def _handle_simulate_wcmp(self):
                active_topo_id = getattr(state_manager, 'current_topology_id', 'tree')
                _, meta = get_topology(active_topo_id)
                edge_nodes = meta.get('edge_nodes', list(state_manager.graph.nodes()))
                if len(edge_nodes) >= 2:
                    pairs = [(edge_nodes[i], edge_nodes[(i + 1) % len(edge_nodes)]) for i in range(min(4, len(edge_nodes)))]
                    for s, d in pairs:
                        cand = state_manager.get_candidate_paths(s, d)
                        if not cand:
                            continue
                        if controller is not None and hasattr(controller, 'routing_module') and hasattr(controller.routing_module, 'calculate_wcmp_weights'):
                            weighted_paths = controller.routing_module.calculate_wcmp_weights(cand)
                        else:
                            scores = []
                            for p in cand:
                                max_u = 0.0
                                for i in range(len(p) - 1):
                                    edge = (p[i], p[i + 1])
                                    max_u = max(max_u, state_manager.link_utilization.get(edge, 0.0))
                                scores.append(-4.0 * max_u)
                            exp_s = np.exp(np.array(scores) - np.max(scores))
                            probs = exp_s / max(1e-9, np.sum(exp_s))
                            int_w = np.maximum(1, np.round(probs * 100.0).astype(int))
                            weighted_paths = list(zip(cand, int_w.tolist()))

                        total_w = sum(w for _, w in weighted_paths) or 1
                        total_demand = 30.0
                        for idx, (p, w) in enumerate(weighted_paths):
                            share_mbps = round((w / total_w) * total_demand, 1)
                            if share_mbps < 0.5:
                                continue
                            pps = round(share_mbps * 60.0, 1)
                            state_manager.allocate_dynamic_flow(
                                f"wcmp_{s}_{d}_{idx}_{random.randint(100, 999)}", p,
                                mbps=share_mbps, duration_sec=25.0,
                                src_ip=f"10.0.{s}.{idx + 1}", dst_ip=f"10.0.{d}.{idx + 1}",
                                src_dpid=s, pps=pps,
                            )
                            state_manager.record_packet_in(64)
                            state_manager.record_flow_mod(72)
                            state_manager.record_decision_latency(random.uniform(0.20, 0.50))

            def _handle_apply_flow(self, src, dst, demand=25.0, duration=35.0, direct=False):
                if getattr(server_inst, 'ha_simulated_role', None) == 'none':
                    return {
                        "status": "error",
                        "error_type": "FAIL_SECURE_AUTONOMOUS_MODE",
                        "message": (
                            "Flow not routed: no controller is running (0/3). "
                            "Under OpenFlow fail-secure mode, switches continue forwarding cached flows, "
                            "but new flow arrivals cannot be routed and are dropped at the switch."
                        )
                    }
                nodes = list(state_manager.graph.nodes())
                if not nodes:
                    return {"status": "error", "message": "No switches found in active topology"}
                if not state_manager.graph.has_node(src):
                    return {"status": "error", "message": f"Unknown source switch s{src}"}
                if not state_manager.graph.has_node(dst) or dst == src:
                    return {"status": "error", "message": f"Invalid destination switch s{dst}"}
                cand = state_manager.get_candidate_paths(src, dst)
                if not cand:
                    return {"status": "error", "message": f"No candidate paths found between s{src} and s{dst}"}

                demand_val = float(demand) if demand else 25.0
                duration_val = float(duration) if duration else 35.0
                if not (0.0 < demand_val <= 100000.0):
                    return {"status": "error", "message": "Demand must be in (0, 100000] Mbps"}
                if not (0.0 < duration_val <= 86400.0):
                    return {"status": "error", "message": "Duration must be in (0, 86400] seconds"}
                t0 = time.perf_counter()
                with server_inst.model_lock:
                    decision = select_dqn_path(
                        agent, state_manager, src, dst, candidate_paths=cand,
                        demand_mbps=demand_val, mode=getattr(config, 'POLICY_MODE', 'pure')
                    )
                infer_ms = round((time.perf_counter() - t0) * 1000.0, 3)
                if decision['status'] != 'success':
                    return {"status": "error", "message": "DQN could not select a valid route"}

                # Direct link injection overrides multi-hop routing if adjacent edge exists
                if direct and state_manager.graph.has_edge(src, dst):
                    chosen_path = [src, dst]
                else:
                    chosen_path = decision['path']

                fid = f"user_flow_{src}_{dst}_{int(time.time() * 1000) % 10000}"
                state_manager.allocate_dynamic_flow(
                    fid, chosen_path, mbps=demand_val, duration_sec=duration_val,
                    src_ip=f"10.0.{src}.1", dst_ip=f"10.0.{dst}.1",
                    src_dpid=src, pps=demand_val * 75.0,
                )
                state_manager.record_packet_in(64)
                state_manager.record_flow_mod(72)
                state_manager.record_decision_latency(infer_ms)

                dqn_metrics = compute_path_metrics(
                    chosen_path, state_manager.link_utilization, state_manager.link_delays, state_manager.link_bandwidths
                )
                ospf_path = ospf_routing(state_manager.graph, src, dst, link_bandwidths=state_manager.link_bandwidths)
                ospf_metrics = compute_path_metrics(
                    ospf_path, state_manager.link_utilization, state_manager.link_delays, state_manager.link_bandwidths
                )

                path_str = " → ".join(f"s{x}" for x in chosen_path)
                return {
                    "status": "success",
                    "flow_id": fid,
                    "src": src,
                    "dst": dst,
                    "demand_mbps": demand_val,
                    "duration_sec": duration_val,
                    "inference_time_ms": infer_ms,
                    "chosen_path": chosen_path,
                    "path": chosen_path,
                    "calculated_path": chosen_path,
                    "dqn_metrics": dqn_metrics,
                    "ospf_path": ospf_path,
                    "ospf_metrics": ospf_metrics,
                    "message": f"Routed a {demand_val} Mbps flow s{src} → s{dst} on {path_str}"
                }

            def _handle_link_fail(self, u=None, v=None):
                if u is not None and v is not None:
                    try:
                        u, v = int(u), int(v)
                    except ValueError:
                        pass
                else:
                    active_topo_id = getattr(state_manager, 'current_topology_id', 'tree')
                    _, meta = get_topology(active_topo_id)
                    core_nodes = meta.get('core_nodes', [])
                    candidate_edge = None
                    if core_nodes and state_manager.graph.number_of_edges() > 0:
                        for c in core_nodes:
                            nbrs = list(state_manager.graph.neighbors(c))
                            if nbrs:
                                candidate_edge = (c, nbrs[0])
                                break
                    if not candidate_edge:
                        edges = list(state_manager.graph.edges())
                        if edges:
                            candidate_edge = edges[0]
                    if not candidate_edge:
                        return {"status": "error", "message": "No active links to fail"}
                    u, v = candidate_edge

                ok = state_manager.inject_link_failure(u, v)
                if ok:
                    return {
                        "status": "success",
                        "message": f"Link s{u} ↔ s{v} severed; new flows avoid it.",
                        "severed_link": [u, v]
                    }
                return {"status": "error", "message": f"Link s{u} ↔ s{v} not found"}

            def _handle_link_restore(self, u=None, v=None):
                if u is not None and v is not None:
                    try:
                        u, v = int(u), int(v)
                    except (ValueError, TypeError):
                        u, v = None, None
                state_manager.restore_link(u, v)
                msg = f"Link s{u} ↔ s{v} restored." if (u is not None and v is not None) else "All severed and degraded links restored to full operational state."
                return {"status": "success", "message": msg}

            def _handle_switch_topology(self, topo_id):
                if controller is not None and getattr(config, 'RUNTIME_MODE', 'simulation') == 'live':
                    raise ValueError("Logical topology switching is disabled in live OpenFlow mode")
                builder = ALL_TOPOLOGY_BUILDERS.get(topo_id)
                if not builder:
                    if topo_id == 'random':
                        g_new, meta = build_random_topology(num_nodes=10, p_edge=0.35)
                        state_manager.set_topology('random', g_new, meta)
                        return "Switched to Procedural Random Topology"
                    raise ValueError(f"Unknown topology: {topo_id}")
                g_new, meta = builder()
                state_manager.set_topology(topo_id, g_new, meta)
                return f"Switched to {meta.get('name', topo_id)}"

            def _get_topology_data(self, topo_id=None):
                active_topo_id = getattr(state_manager, 'current_topology_id', 'tree')
                target_topo_id = topo_id if (topo_id and (topo_id in ALL_TOPOLOGY_BUILDERS or topo_id == 'random')) else active_topo_id

                if target_topo_id == 'random':
                    builder = lambda: build_random_topology(10, 0.35)
                else:
                    builder = ALL_TOPOLOGY_BUILDERS.get(target_topo_id, ALL_TOPOLOGY_BUILDERS['tree'])

                g_ref, meta = builder()
                pos_map = meta.get('positions', {})

                is_active = (target_topo_id == active_topo_id)
                if is_active and state_manager.graph.number_of_edges() == 0 and g_ref.number_of_edges() > 0:
                    state_manager.set_topology(active_topo_id, g_ref, meta)

                g_target = state_manager.graph if (is_active and state_manager.graph.number_of_edges() > 0) else g_ref

                nodes = []
                for n, d in g_target.nodes(data=True):
                    p = pos_map.get(n, {'x': 0.5, 'y': 0.5})
                    ref_label = g_ref.nodes[n].get('label', f's{n}') if g_ref.has_node(n) else d.get('label', f's{n}')
                    ref_type = g_ref.nodes[n].get('type', 'edge') if g_ref.has_node(n) else d.get('type', 'edge')
                    switch_degree = g_target.degree(n) if g_target.has_node(n) else 2
                    node_flows = sum(1 for key in getattr(state_manager, 'flow_stats', {}) if key[0] == n)
                    cpu_val = min(0.95, round(0.04 + 0.03 * switch_degree + 0.02 * node_flows, 2))
                    ram_val = min(0.95, round(0.08 + 0.02 * switch_degree + 0.015 * node_flows, 2))
                    nodes.append({
                        'id': n,
                        'label': ref_label,
                        'type': ref_type,
                        'x': p['x'],
                        'y': p['y'],
                        'cpu': cpu_val,
                        'ram': ram_val
                    })

                links = []
                for u, v in g_target.edges():
                    if u < v or not g_target.has_edge(v, u):
                        if is_active:
                            util_fwd = state_manager.link_utilization.get((u, v), 0.05)
                            util_rev = state_manager.link_utilization.get((v, u), 0.05)
                            util = round(max(util_fwd, util_rev) * 100, 1)
                            delay = round(max(state_manager.link_delays.get((u, v), 2.0), state_manager.link_delays.get((v, u), 2.0)), 2)
                            jitter = round(max(state_manager.link_jitter.get((u, v), 0.25), state_manager.link_jitter.get((v, u), 0.25)), 2)
                            loss_pct = round(max(state_manager.link_loss.get((u, v), 0.0), state_manager.link_loss.get((v, u), 0.0)), 2)
                            cap = state_manager.link_bandwidths.get((u, v), state_manager.link_bandwidths.get((v, u), 100.0))
                        else:
                            ed = g_ref[u][v] if g_ref.has_edge(u, v) else {}
                            util = round(ed.get('util', 0.05) * 100, 1)
                            delay = round(ed.get('delay', 2.0), 2)
                            jitter = 0.25
                            loss_pct = 0.0
                            cap = ed.get('capacity', 100.0)

                        links.append({
                            'source': u,
                            'target': v,
                            'utilization': util,
                            'delay': delay,
                            'jitter': jitter,
                            'loss_pct': loss_pct,
                            'capacity': cap
                        })

                severed = [list(k) for k in getattr(state_manager, 'failed_links', {}).keys() if k[0] < k[1]] if is_active else []
                degraded = [list(k) for k in getattr(state_manager, 'degraded_links', {}).keys() if k[0] < k[1]] if is_active else []
                hosts = meta.get('hosts', [])
                return {
                    'nodes': nodes,
                    'links': links,
                    'hosts': hosts,
                    'meta': meta,
                    'current_topology': active_topo_id,
                    'severed_links': severed,
                    'degraded_links': degraded
                }

            def _get_rl_data(self):
                ckpt_path = os.environ.get("SDN_MODEL_PATH", getattr(config, "DEFAULT_MODEL_PATH", os.path.join(BASE_DIR, 'models', 'dqn_router.pth')))
                num_params = sum(p.numel() for p in agent.model.parameters()) if (agent and hasattr(agent, 'model')) else 0
                return {
                    'router_epsilon': round(float(agent.epsilon), 3) if agent else 0.010,
                    'router_device': str(agent.device).upper() if agent else "CPU",
                    'use_per': bool(agent.use_per) if agent else True,
                    'memory_size': len(agent.memory) if agent else 0,
                    'model_loaded': bool(getattr(agent, 'checkpoint_loaded', False)),
                    'model_path': os.path.basename(ckpt_path),
                    'parameter_count': num_params,
                    'learning_rate': getattr(agent, 'learning_rate', 0.001) if agent else 0.001,
                    'v4_available': server_inst.v4 is not None,
                    'v4_tau': getattr(server_inst.v4, 'tau', None),
                }

            def _get_model_inspect(self):
                rl_data = self._get_rl_data()
                active_topo_id = getattr(state_manager, 'current_topology_id', 'tree')
                _, meta = get_topology(active_topo_id)
                edge_nodes = meta.get('edge_nodes', list(state_manager.graph.nodes()))
                src = edge_nodes[0] if edge_nodes else 1
                dst = edge_nodes[-1] if len(edge_nodes) > 1 else 2

                pred = self._get_model_prediction(src, dst)
                state_dim = getattr(agent, 'state_size', getattr(config, 'STATE_SIZE', 10))
                action_dim = getattr(agent, 'action_size', getattr(config, 'ACTION_SIZE', 4))
                return {
                    "agent": rl_data,
                    "sample_prediction": pred,
                    "architecture": {
                        "type": "Dueling Double Deep Q-Network (D3QN)",
                        "state_dim": state_dim,
                        "action_dim": action_dim,
                        "features": f"Linear({state_dim}->64)->LayerNorm->ReLU->Linear(64->128)->LayerNorm->ReLU",
                        "value_stream": "Linear(128->64)->LayerNorm->ReLU->Linear(64->1)",
                        "advantage_stream": f"Linear(128->64)->LayerNorm->ReLU->Linear(64->{action_dim})"
                    }
                }

            def _v4_prediction(self, cand_paths, src, dst, demand_val):
                if server_inst.v4 is None:
                    return {"v4_available": False}
                d = server_inst.v4.select(state_manager, src, dst, candidate_paths=cand_paths, demand_mbps=demand_val)
                if d.get('status') != 'success':
                    return {"v4_available": False}
                return {"v4_available": True, "v4_path": d['path'], "v4_deviates_from_greedy": bool(d['deviated']),
                        "v4_advantages": d['advantages'], "v4_tau": d['tau'], "v4_guarded": bool(d.get('guarded'))}

            def _get_model_prediction(self, src, dst, demand=5.0):
                if src == dst:
                    return {"status": "error", "message": "Source and destination nodes must be distinct"}
                if not state_manager.graph.has_node(src) or not state_manager.graph.has_node(dst):
                    return {"status": "error", "message": "Source or destination node not in active topology"}

                cand_paths = state_manager.get_candidate_paths(src, dst, k=4)
                if not cand_paths:
                    return {"status": "error", "message": f"No paths found between s{src} and s{dst}"}

                try:
                    demand_val = float(demand)
                except (ValueError, TypeError):
                    return {"status": "error", "message": f"Invalid demand value '{demand}': must be numeric"}

                if not (0.0 < demand_val <= 100000.0):
                    return {"status": "error", "message": "Demand must be strictly positive in (0, 100000] Mbps"}
                t0 = time.perf_counter()
                with server_inst.model_lock:
                    decision = select_dqn_path(
                        agent, state_manager, src, dst, candidate_paths=cand_paths,
                        demand_mbps=demand_val, mode=getattr(config, 'POLICY_MODE', 'pure')
                    )
                inference_ms = round((time.perf_counter() - t0) * 1000.0, 3)
                if decision['status'] != 'success':
                    return {"status": "error", "message": "Policy produced no valid route"}
                state = decision['state']
                q_vals = decision['q_values']
                path_scores = decision['scores']
                base_path = decision['path']
                chosen_path = decision['path']
                action = decision['action']
                chosen_by = 'D3QN (base)'
                if server_inst.v4 is not None:
                    # The final D3QN (planner-taught) makes the decision; the base network's Q-values stay for reference.
                    fd = server_inst.v4.select(state_manager, src, dst, candidate_paths=cand_paths, demand_mbps=demand_val)
                    if fd.get('status') == 'success':
                        chosen_path, action, chosen_by = fd['path'], fd['action'], 'D3QN'

                sm_ = state_manager
                qdepth = getattr(sm_, 'switch_queue_depth', None)

                def _current(p):
                    return compute_path_metrics(p, sm_.link_utilization, sm_.link_delays, sm_.link_bandwidths,
                                                queue_depth=qdepth)

                def _projected(p):
                    return projected_path_metrics(p, sm_.link_utilization, sm_.base_link_delays,
                                                  sm_.link_bandwidths, demand_val, queue_depth=qdepth,
                                                  default_capacity=sm_.default_capacity)

                dqn_metrics = _current(chosen_path)
                dqn_projected = _projected(chosen_path)
                ospf_path = ospf_routing(sm_.graph, src, dst, link_bandwidths=sm_.link_bandwidths)
                ospf_metrics = _current(ospf_path)
                ospf_projected = _projected(ospf_path)
                dqn_cost = routing_cost(dqn_projected, sm_)
                ospf_cost = routing_cost(ospf_projected, sm_)
                greedy_path = sm_.greedy_min_cost_path(cand_paths, demand_val)
                greedy_cost = routing_cost(_projected(greedy_path), sm_)
                same_path = list(chosen_path) == list(ospf_path)
                if same_path or abs(dqn_cost - ospf_cost) <= 0.01 * max(1.0, abs(ospf_cost)):
                    winner = 'tie'
                else:
                    winner = 'dqn' if dqn_cost < ospf_cost else 'ospf'

                # Softmax over standardized candidate scores for realistic decision probabilities
                scores_arr = np.array(path_scores, dtype=np.float64)
                scale = max(1.0, float(np.std(scores_arr))) if len(scores_arr) > 1 else 1.0
                exp_scores = np.exp((scores_arr - np.max(scores_arr)) / (0.8 * scale))
                probs = (exp_scores / np.sum(exp_scores)).tolist()

                path_details = []
                for idx, p in enumerate(cand_paths):
                    q = round(float(q_vals[idx]), 3) if idx < len(q_vals) else 0.0
                    m = _current(p)
                    m_proj = _projected(p)
                    score_val = round(float(path_scores[idx]), 2) if idx < len(path_scores) else 0.0
                    path_details.append({
                        "path_idx": idx,
                        "path": p,
                        "q_value": q,
                        "score": score_val,
                        "probability": round(float(probs[idx]), 3) if idx < len(probs) else 0.0,
                        "is_selected": (p == chosen_path),
                        "metrics": m,
                        "projected_metrics": m_proj,
                        "projected_bottleneck_pct": round(min(150.0, m_proj["bottleneck_util"] * 100.0), 1),
                        "projected_cost": round(routing_cost(m_proj, sm_), 3),
                    })

                return {
                    "src": src,
                    "dst": dst,
                    "demand_mbps": demand_val,
                    "demand_in_training_range": TRAINING_DEMAND_RANGE_MBPS[0] <= demand_val <= TRAINING_DEMAND_RANGE_MBPS[1],
                    "training_demand_range_mbps": list(TRAINING_DEMAND_RANGE_MBPS),
                    "inference_time_ms": inference_ms,
                    "state_vector": [round(float(v), 3) for v in state],
                    "state_layout": sm_.describe_state_layout(),
                    "chosen_action": action,
                    "chosen_path": chosen_path,
                    "chosen_by": chosen_by,
                    "base_path": base_path,
                    "q_values_from": "D3QN (base) network",
                    "policy_mode": decision['mode'],
                    "dqn_metrics": dqn_metrics,
                    "dqn_projected_metrics": dqn_projected,
                    "ospf_path": ospf_path,
                    "ospf_metrics": ospf_metrics,
                    "ospf_projected_metrics": ospf_projected,
                    "comparison": {
                        "basis": "path metrics after placing this flow's demand (its own load included)",
                        "dqn_cost": round(dqn_cost, 3),
                        "ospf_cost": round(ospf_cost, 3),
                        "same_path": same_path,
                        "winner": winner,
                        "greedy_path": greedy_path,
                        "greedy_cost": round(greedy_cost, 3),
                        "greedy_same_path": list(chosen_path) == list(greedy_path),
                        **self._v4_prediction(cand_paths, src, dst, demand_val),
                    },
                    "candidate_paths": path_details
                }

            def _run_verse_simulation(self, topo_id, protocol_choice, traffic_pattern, flow_count=30, preset="balanced"):
                """
                Executes dynamic head-to-head simulation between D3QN and user-selected protocol(s).
                Evaluates Proposal Metrics: Bottleneck Util, Latency, Jitter, Loss, Fairness, Gini, and QoS SLA.
                """
                flow_count = int(flow_count)
                if not 1 <= flow_count <= 500:
                    raise ValueError("flows must be between 1 and 500")
                valid_patterns = {'jam', 'crowd', 'burst', 'hotspot', 'pareto', 'diurnal', 'failover', 'uniform', 'poisson'}
                if traffic_pattern not in valid_patterns:
                    raise ValueError(f"Unsupported traffic pattern: {traffic_pattern}")
                if topo_id not in ALL_TOPOLOGY_BUILDERS and topo_id != 'random':
                    raise ValueError(f"Unknown topology: {topo_id}")
                if topo_id == 'random':
                    g_ref, meta = build_random_topology(num_nodes=10, p_edge=0.35)
                else:
                    builder = ALL_TOPOLOGY_BUILDERS.get(topo_id, ALL_TOPOLOGY_BUILDERS['tree'])
                    g_ref, meta = builder()

                edge_nodes = meta.get('edge_nodes', list(g_ref.nodes()))
                core_nodes = meta.get('core_nodes', [list(g_ref.nodes())[0]])

                proto_map = {
                    'ospf': ('OSPF (RFC 2328)', lambda g, s, d, sm, idx, cand, mbps: ospf_routing(g, s, d, link_bandwidths=sm.link_bandwidths)),
                    # Same calls as EC499tests/benchmark_routing_algorithms.py so the two engines agree.
                    'dijkstra': ('Dijkstra SPF', lambda g, s, d, sm, idx, cand, mbps: dijkstra_spf(g, s, d)),
                    'spf': ('Dijkstra SPF', lambda g, s, d, sm, idx, cand, mbps: dijkstra_spf(g, s, d)),
                    'ecmp': ('ECMP Multi-Path', lambda g, s, d, sm, idx, cand, mbps: ecmp_routing(g, s, d, flow_hash=idx)),
                    'wsp': ('WSP Widest Path', lambda g, s, d, sm, idx, cand, mbps: widest_shortest_path(g, s, d, sm.link_utilization, sm.link_delays, candidate_paths=cand)),
                    'llr': ('LLR Least Loaded', lambda g, s, d, sm, idx, cand, mbps: least_loaded_routing(g, s, d, sm.link_utilization, candidate_paths=cand)),
                    # Strongest baseline in the study: the candidate with the lowest routing cost
                    # after placing this flow (same call as the benchmark and the live controller).
                    'greedy': ('Greedy (Min Cost)', lambda g, s, d, sm, idx, cand, mbps: sm.greedy_min_cost_path(cand, mbps)),
                }
                if server_inst.v4 is not None:
                    proto_map['v4'] = ('D3QN', lambda g, s, d, sm, idx, cand, mbps:
                                       server_inst.v4.select(sm, s, d, candidate_paths=cand, demand_mbps=mbps)['path'])

                if isinstance(protocol_choice, str):
                    raw_keys = [k.strip() for k in protocol_choice.split(',') if k.strip()]
                elif isinstance(protocol_choice, (list, tuple, set)):
                    raw_keys = list(protocol_choice)
                else:
                    raw_keys = ['ospf']

                selected_competitors = []

                def _add(val):
                    # 'dijkstra' and 'spf' are aliases: de-duplicate by display name.
                    if all(val[0] != name for name, _ in selected_competitors):
                        selected_competitors.append(val)

                for k in raw_keys:
                    k_lower = k.lower()
                    if k_lower == 'all':
                        for val in proto_map.values():
                            _add(val)
                    elif k_lower in proto_map:
                        _add(proto_map[k_lower])

                if not selected_competitors:
                    selected_competitors = [proto_map['ospf']]

                algorithms_to_run = ['D3QN (base)'] + [name for name, _ in selected_competitors]

                # Deterministic synthetic flow demand list, identical to the benchmark's
                # generate_flow_specs(seed=42): 3-7 Mbps, 15-30 s lifetimes.
                # Local RNG: never reseed the process-wide generator from a request handler.
                flow_rng = random.Random(42 + len(g_ref))
                flow_specs = []
                for flow_idx in range(flow_count):
                    src = flow_rng.choice(edge_nodes)
                    dst_opts = [n for n in edge_nodes if n != src]
                    dst = flow_rng.choice(dst_opts) if dst_opts else src
                    mbps = flow_rng.uniform(3.0, 7.0)
                    duration = flow_rng.uniform(15.0, 30.0)
                    flow_specs.append((src, dst, mbps, duration))

                algo_metrics = {}
                decision_timings = {algo: [] for algo in algorithms_to_run}
                step_latencies = {algo: [] for algo in algorithms_to_run}
                step_bottlenecks = {algo: [] for algo in algorithms_to_run}

                sample_matchup = None

                for algo in algorithms_to_run:
                    sm = StateManager()
                    sm.set_topology(topo_id, g_ref, meta)

                    # Apply Workload Scenarios
                    if traffic_pattern == 'jam':
                        sm.inject_core_congestion(utilization=0.90, core_nodes=core_nodes)
                    elif traffic_pattern == 'crowd':
                        sm.inject_core_congestion(utilization=0.80, core_nodes=core_nodes)
                    elif traffic_pattern == 'burst':
                        sm.inject_core_congestion(utilization=0.70, core_nodes=core_nodes)
                    elif traffic_pattern == 'hotspot':
                        sm.inject_core_congestion(utilization=0.75, core_nodes=core_nodes)
                    elif traffic_pattern == 'pareto':
                        sm.inject_core_congestion(utilization=0.60, core_nodes=core_nodes)
                    elif traffic_pattern == 'diurnal':
                        sm.inject_core_congestion(utilization=0.55, core_nodes=core_nodes)
                    elif traffic_pattern == 'failover':
                        if len(core_nodes) > 0 and sm.graph.number_of_edges() > 0:
                            c = core_nodes[0]
                            nbrs = list(sm.graph.neighbors(c))
                            if nbrs:
                                sm.inject_link_failure(c, nbrs[0])
                    else:  # uniform / poisson distributed
                        sm.inject_core_congestion(utilization=0.35, core_nodes=core_nodes)

                    m_utils, m_lats, m_jits, m_losses, m_costs = [], [], [], [], []
                    offloaded = 0

                    for flow_idx, (src, dst, mbps, duration) in enumerate(flow_specs):
                        cand_paths = sm.get_candidate_paths(src, dst, k=4)
                        if not cand_paths:
                            continue
                        p_ospf_ref = cand_paths[0]

                        t0 = time.perf_counter()
                        q_vals = None
                        st = None

                        if algo == 'D3QN (base)':
                            with server_inst.model_lock:
                                decision = select_dqn_path(
                                    agent, sm, src, dst, candidate_paths=cand_paths,
                                    demand_mbps=mbps, mode=getattr(config, 'POLICY_MODE', 'pure')
                                )
                            if decision['status'] != 'success':
                                continue
                            st = decision['state']
                            q_vals = decision['q_values']
                            p = decision['path']
                            act = decision['action']
                        else:
                            fn = next(f for name, f in selected_competitors if name == algo)
                            p = fn(sm.graph, src, dst, sm, flow_idx, cand_paths, mbps)

                        t_dec = (time.perf_counter() - t0) * 1000.0
                        decision_timings[algo].append(t_dec)

                        # Allocate dynamic flow onto path
                        sm.allocate_dynamic_flow(flow_id=f"{algo}_{flow_idx}", path=p, mbps=mbps, duration_sec=duration,
                                                  now=flow_idx * 0.4)
                        if p != p_ospf_ref:
                            offloaded += 1

                        m = compute_path_metrics(p, sm.link_utilization, sm.link_delays, sm.link_bandwidths)
                        m_utils.append(m['bottleneck_util'])
                        m_lats.append(m['total_delay'])
                        m_jits.append(m['jitter'])
                        m_losses.append(m['packet_loss'])
                        m_costs.append(routing_cost(m, sm))

                        step_latencies[algo].append(round(m['total_delay'], 2))
                        step_bottlenecks[algo].append(round(m['bottleneck_util'] * 100.0, 1))

                        sm.step_dynamic_flows(current_time=(flow_idx + 1) * 0.4)

                        # Save representative sample matchup on a high-demand flow across core
                        if sample_matchup is None and flow_idx == (flow_count // 2):
                            sample_matchup = {
                                "src": src,
                                "dst": dst,
                                "flow_mbps": round(mbps, 1),
                                "candidate_paths": cand_paths,
                                "q_values": q_vals if q_vals is not None else [0.0] * len(cand_paths),
                                "state_vector": [round(float(v), 3) for v in st] if st is not None else [0.0] * (getattr(config, 'STATE_SIZE', 10) if config else 10),
                                "dqn_path": p if algo == 'D3QN (base)' else None,
                                "dqn_metrics": m if algo == 'D3QN (base)' else None
                            }
                        elif sample_matchup is not None and sample_matchup.get("baseline_path") is None and algo != 'D3QN (base)':
                            sample_matchup["baseline_protocol"] = algo
                            sample_matchup["baseline_path"] = p
                            sample_matchup["baseline_metrics"] = m

                    # Metric aggregation
                    u_arr = np.array(m_utils)
                    jains = float((np.sum(u_arr) ** 2) / max(1e-6, len(u_arr) * np.sum(u_arr ** 2)))
                    avg_util = float(np.mean(m_utils) * 100.0)
                    avg_lat = float(np.mean(m_lats))
                    avg_jit = float(np.mean(m_jits))
                    avg_loss = float(np.mean(m_losses))
                    avg_dec = float(np.mean(decision_timings[algo]))
                    off_pct = float((offloaded / max(1, flow_count)) * 100.0)
                    offered_tput = round(float(np.sum([s[2] for s in flow_specs])), 1)

                    raw_link_utils = list(sm.link_utilization.values())
                    gini = gini_coefficient(raw_link_utils)
                    link_dist = compute_link_distribution(raw_link_utils)

                    temp_m = {
                        "bottleneck_util": avg_util,
                        "latency_ms": avg_lat,
                        "jitter_ms": avg_jit,
                        "packet_loss_pct": avg_loss
                    }
                    qos_score = compute_qos_sla(temp_m, preset=preset)

                    algo_metrics[algo] = {
                        "routing_cost": round(float(np.mean(m_costs)) if m_costs else 0.0, 3),
                        "bottleneck_util": round(avg_util, 1),
                        "latency_ms": round(avg_lat, 2),
                        "jitter_ms": round(avg_jit, 2),
                        "packet_loss_pct": round(avg_loss, 2),
                        "jains_fairness": round(jains, 3),
                        "gini_coefficient": gini,
                        "qos_sla_score": qos_score,
                        "decision_time_ms": round(avg_dec, 3),
                        "offload_rate_pct": round(off_pct, 1),
                        "offered_traffic_mbps": offered_tput,
                        "estimated_delivered_mbps": round(offered_tput * (1.0 - avg_loss / 100.0), 1),
                        "link_load_distribution": link_dist
                    }

                # Construct primary comparison deltas against strongest competitor
                ours = 'D3QN' if 'D3QN' in algorithms_to_run else 'D3QN (base)'
                competitors = [a for a in algorithms_to_run if a not in ('D3QN', 'D3QN (base)')]
                if not competitors:
                    competitors = ['OSPF (RFC 2328)']

                # Strongest competitor = lowest composite routing cost (the objective
                # every algorithm is scored on), not just the lowest bottleneck.
                primary_baseline = min(competitors, key=lambda a: algo_metrics[a]['routing_cost'])

                lower_is_better = ['routing_cost', 'bottleneck_util', 'latency_ms', 'jitter_ms', 'packet_loss_pct']
                winners = {}
                for metric in lower_is_better + ['jains_fairness']:
                    vals = {a: algo_metrics[a][metric] for a in algorithms_to_run}
                    best_val = (max if metric == 'jains_fairness' else min)(vals.values())
                    winners[metric] = sorted(a for a, v in vals.items() if abs(v - best_val) <= 1e-9)
                dqn_metric_wins = sum(1 for m_ in winners.values() if ours in m_)
                overall_winner = min(algorithms_to_run, key=lambda a: algo_metrics[a]['routing_cost'])
                dqn_res = algo_metrics[ours]
                base_res = algo_metrics[primary_baseline]

                util_delta = round(base_res['bottleneck_util'] - dqn_res['bottleneck_util'], 1)
                lat_impr_pct = round(max(0.0, (base_res['latency_ms'] - dqn_res['latency_ms']) / max(0.01, base_res['latency_ms']) * 100.0), 1)
                jit_delta_pct = round((base_res['jitter_ms'] - dqn_res['jitter_ms']) / max(0.01, base_res['jitter_ms']) * 100.0, 1)
                jit_impr_pct = round(max(0.0, jit_delta_pct), 1)
                sla_delta = round(dqn_res['qos_sla_score'] - base_res['qos_sla_score'], 1)

                if util_delta > 0:
                    cong_phrase = f"Congestion reduced by +{util_delta}% ({dqn_res['bottleneck_util']}% vs {base_res['bottleneck_util']}%)"
                elif util_delta == 0:
                    cong_phrase = f"Optimal parity on link utilization ({dqn_res['bottleneck_util']}%)"
                else:
                    cong_phrase = f"Bottleneck is {abs(util_delta)} percentage points higher ({dqn_res['bottleneck_util']}% vs {base_res['bottleneck_util']}%)"

                lat_phrase = f"Latency at {dqn_res['latency_ms']}ms (vs {base_res['latency_ms']}ms)" if lat_impr_pct == 0.0 else f"Latency improved by {lat_impr_pct}% ({dqn_res['latency_ms']}ms vs {base_res['latency_ms']}ms)"

                if overall_winner in ('D3QN', 'D3QN (base)'):
                    lead_header = (f"{overall_winner} has the lowest composite routing cost on {meta.get('name', topo_id)} "
                                   f"({dqn_res['routing_cost']} vs {base_res['routing_cost']} for {primary_baseline}).")
                else:
                    lead_header = (f"{overall_winner} has the lowest composite routing cost on {meta.get('name', topo_id)} "
                                   f"({algo_metrics[overall_winner]['routing_cost']} vs {ours} {dqn_res['routing_cost']}).")

                verdict = (
                    f"{lead_header} Against closest baseline ({primary_baseline}): "
                    f"{cong_phrase}, {lat_phrase}, "
                    f"Jitter delta: {jit_delta_pct:+.1f}% (positive favors D3QN), and QoS SLA Score: {dqn_res['qos_sla_score']} pts."
                )

                # Radar chart normalized scores (0 to 100, where 100 is best)
                radar_categories = ["Congestion Relief", "Low Latency", "Jitter Stability", "Zero Loss", "Fairness", "Decision Speed"]
                radar_datasets = []
                colors = {  # EC499 palette (Computer Engineering cyan for D3QN, muted colours for baselines)
                    'D3QN (base)': {'border': '#9ADDE9', 'bg': 'rgba(154, 221, 233, 0.2)'},
                    'OSPF (RFC 2328)': {'border': '#8C939B', 'bg': 'rgba(140, 147, 155, 0.2)'},
                    'Dijkstra SPF': {'border': '#B9534A', 'bg': 'rgba(185, 83, 74, 0.2)'},
                    'ECMP Multi-Path': {'border': '#5E9A6B', 'bg': 'rgba(94, 154, 107, 0.2)'},
                    'WSP Widest Path': {'border': '#C98A2B', 'bg': 'rgba(201, 138, 43, 0.2)'},
                    'LLR Least Loaded': {'border': '#9C6FB0', 'bg': 'rgba(156, 111, 176, 0.2)'},
                    'Greedy (Min Cost)': {'border': '#4D4D4D', 'bg': 'rgba(77, 77, 77, 0.2)'},
                    'D3QN': {'border': '#1A8AA0', 'bg': 'rgba(26, 138, 160, 0.2)'}
                }

                for algo in algorithms_to_run:
                    m = algo_metrics[algo]
                    s_util = max(0.0, min(100.0, 100.0 - m['bottleneck_util']))
                    s_lat = max(0.0, min(100.0, 100.0 - (m['latency_ms'] / 1.5)))
                    s_jit = max(0.0, min(100.0, 100.0 - (m['jitter_ms'] / 0.5)))
                    s_loss = max(0.0, min(100.0, 100.0 - (m['packet_loss_pct'] * 4.0)))
                    s_fair = max(0.0, min(100.0, m['jains_fairness'] * 100.0))
                    s_speed = max(0.0, min(100.0, 100.0 - (m['decision_time_ms'] * 20.0)))
                    c = colors.get(algo, {'border': '#9CA3AF', 'bg': 'rgba(156, 163, 175, 0.2)'})
                    radar_datasets.append({
                        "label": algo,
                        "data": [round(s_util, 1), round(s_lat, 1), round(s_jit, 1), round(s_loss, 1), round(s_fair, 1), round(s_speed, 1)],
                        "borderColor": c['border'],
                        "backgroundColor": c['bg']
                    })

                # If sample matchup lacks baseline path, synthesize from primary
                if sample_matchup and sample_matchup.get("baseline_path") is None:
                    s_node, d_node = sample_matchup["src"], sample_matchup["dst"]
                    sample_matchup["baseline_protocol"] = primary_baseline
                    sample_matchup["baseline_path"] = ospf_routing(g_ref, s_node, d_node, link_bandwidths=sm.link_bandwidths)
                    sample_matchup["baseline_metrics"] = compute_path_metrics(sample_matchup["baseline_path"], sm.link_utilization, sm.link_delays, sm.link_bandwidths)

                # Pre-calculate empirical CDF data for Latency
                cdf_data = {}
                for algo in algorithms_to_run:
                    lats = sorted(step_latencies.get(algo, [15.0]))
                    n_pts = len(lats)
                    cdf_data[algo] = {
                        "latency_x": lats,
                        "latency_y": [round((i + 1) / n_pts, 3) for i in range(n_pts)],
                    }

                scaling_data = {
                    "status": "not_computed",
                    "load_levels": [],
                    "curves": {},
                    "message": "Run an explicit load sweep; synthetic scaling curves are disabled."
                }

                return {
                        "status": "success",
                        "topology_id": topo_id,
                        "topology_name": meta.get('name', topo_id),
                        "traffic_pattern": traffic_pattern,
                        "flow_count": flow_count,
                        "qos_preset": preset,
                        "algorithms": algorithms_to_run,
                        "metrics": algo_metrics,
                        "verdict": verdict,
                        "overall_winner": overall_winner,
                        "winners": winners,
                        "dqn_metric_wins": dqn_metric_wins,
                        "metric_count": len(winners),
                        "deltas": {
                            "util_relief_pct": util_delta,
                            "latency_improvement_pct": lat_impr_pct,
                            "jitter_suppression_pct": jit_impr_pct,
                            "sla_improvement_pts": sla_delta,
                            "primary_baseline": primary_baseline,
                            "competitors_count": len(competitors)
                        },
                        "radar": {
                            "categories": radar_categories,
                            "datasets": radar_datasets
                        },
                        "timeline": {
                            "steps": list(range(1, flow_count + 1)),
                            "latency": step_latencies,
                            "bottleneck": step_bottlenecks
                        },
                        "cdfs": cdf_data,
                        "scaling": scaling_data,
                        "sample_matchup": sample_matchup
                    }

            def _generate_plot_image(self, verse_result):
                """Generates a publication-grade 4-panel comparison figure."""
                import matplotlib
                matplotlib.use('Agg')
                import matplotlib.pyplot as plt
                import io

                with _plot_export_lock:
                    fig = None
                    try:
                        fig, axes = plt.subplots(2, 2, figsize=(14, 10), facecolor='#0B0F19')
                        plt.subplots_adjust(hspace=0.42, wspace=0.28)

                        algos = verse_result['algorithms']
                        color_map = {
                            'D3QN (base)': '#8B5CF6',
                            'OSPF (RFC 2328)': '#F59E0B',
                            'Dijkstra SPF': '#EF4444',
                            'ECMP Multi-Path': '#3B82F6',
                            'WSP Widest Path': '#10B981',
                            'LLR Least Loaded': '#EC4899'
                        }
                        bar_colors = [color_map.get(a, '#9CA3AF') for a in algos]
                        rot = 18 if len(algos) > 2 else 0

                        for ax in axes.flat:
                            ax.set_facecolor('#111827')
                            ax.tick_params(colors='#9CA3AF')
                            for spine in ax.spines.values():
                                spine.set_color('#374151')

                        # 1. Bottleneck link load
                        ax1 = axes[0, 0]
                        vals1 = [verse_result['metrics'][a]['bottleneck_util'] for a in algos]
                        ax1.bar(algos, vals1, color=bar_colors, width=0.55 if len(algos) <= 2 else 0.7)
                        ax1.set_title("Peak Bottleneck Utilization (%)", color='#F3F4F6', fontweight='bold', fontsize=11)
                        ax1.set_ylabel("Peak Utilization (%)", color='#9CA3AF')
                        ax1.tick_params(axis='x', rotation=rot, labelsize=9 if len(algos) > 3 else 10)
                        ax1.grid(axis='y', linestyle='--', alpha=0.2)
                        ax1.set_ylim(0, 105)

                        # 2. End-to-End Latency
                        ax2 = axes[0, 1]
                        vals2 = [verse_result['metrics'][a]['latency_ms'] for a in algos]
                        ax2.bar(algos, vals2, color=bar_colors, width=0.55 if len(algos) <= 2 else 0.7)
                        ax2.set_title("Mean End-to-End Latency (ms)", color='#F3F4F6', fontweight='bold', fontsize=11)
                        ax2.set_ylabel("Latency (ms)", color='#9CA3AF')
                        ax2.tick_params(axis='x', rotation=rot, labelsize=9 if len(algos) > 3 else 10)
                        ax2.grid(axis='y', linestyle='--', alpha=0.2)

                        # 3. Jitter
                        ax3 = axes[1, 0]
                        vals3 = [verse_result['metrics'][a]['jitter_ms'] for a in algos]
                        ax3.bar(algos, vals3, color=bar_colors, width=0.55 if len(algos) <= 2 else 0.7)
                        ax3.set_title("Network Jitter (RFC 3393 ms)", color='#F3F4F6', fontweight='bold', fontsize=11)
                        ax3.set_ylabel("Jitter (ms)", color='#9CA3AF')
                        ax3.tick_params(axis='x', rotation=rot, labelsize=9 if len(algos) > 3 else 10)
                        ax3.grid(axis='y', linestyle='--', alpha=0.2)

                        # 4. QoS SLA Score
                        ax4 = axes[1, 1]
                        vals4 = [verse_result['metrics'][a].get('qos_sla_score', 85.0) for a in algos]
                        ax4.bar(algos, vals4, color=bar_colors, width=0.55 if len(algos) <= 2 else 0.7)
                        ax4.set_title("Composite QoS SLA Score (0-100)", color='#F3F4F6', fontweight='bold', fontsize=11)
                        ax4.set_ylabel("SLA Score", color='#9CA3AF')
                        ax4.tick_params(axis='x', rotation=rot, labelsize=9 if len(algos) > 3 else 10)
                        ax4.set_ylim(0, 105)
                        ax4.grid(axis='y', linestyle='--', alpha=0.2)

                        fig.suptitle(f"Adaptive SDN TE Benchmark: {verse_result['topology_name']} ({verse_result['traffic_pattern'].upper()})\nEvaluated with {verse_result.get('flow_count', 30)} Dynamic Traffic Flows",
                                     color='#F3F4F6', fontsize=13, fontweight='bold')

                        buf = io.BytesIO()
                        plt.savefig(buf, format='png', dpi=180, bbox_inches='tight', facecolor=fig.get_facecolor())
                        buf.seek(0)
                        return buf.getvalue()
                    finally:
                        if fig is not None:
                            try:
                                plt.close(fig)
                            except Exception:
                                pass
                        try:
                            plt.close('all')
                        except Exception:
                            pass

            def _get_benchmark_data(self):
                json_path = getattr(config, "TOURNAMENT_RESULTS_PATH", os.path.join(BASE_DIR, 'logs', 'routing_tournament_results.json'))
                data = None
                if os.path.exists(json_path):
                    try:
                        with open(json_path, 'r') as f:
                            data = json.load(f)
                    except Exception:
                        data = None
                if not data:
                    return {"message": "Tournament benchmark pending execution. Use /api/versus to run live."}
                data = _relabel_model(data)
                # Final D3QN (planner-taught) on the same test instances, run once afterwards
                # (EC499tests/evaluate_improved_existing_tests.py); shown next to D3QN (base).
                fin_path = os.path.join(os.path.dirname(json_path), 'final_v5_existing_tests.json')
                if not os.path.exists(fin_path):
                    fin_path = os.path.join(os.path.dirname(json_path), 'improved_existing_tests.json')
                fin = None
                if os.path.exists(fin_path):
                    try:
                        with open(fin_path, 'r') as f:
                            fin = json.load(f)['results']
                        std = fin['standard_seed42_fabrics']
                        if std.get('topologies') == data.get('topologies'):
                            for metric, vals in std.items():
                                if metric != 'topologies' and isinstance(data.get(metric), dict):
                                    data[metric]['D3QN'] = vals
                    except Exception:
                        fin = None
                data['scoreboard'] = build_benchmark_scoreboard(data)
                fresh_path = os.path.join(os.path.dirname(json_path), 'fresh_test_results.json')
                if os.path.exists(fresh_path):
                    try:
                        with open(fresh_path, 'r') as f:
                            fresh = json.load(f)
                        summ = {pr: {('D3QN (base)' if a == 'D3QN (deployed)' else a): v for a, v in blk.items()}
                                for pr, blk in fresh.get('summary', {}).items()}
                        if fin:
                            for pr in summ:
                                try:
                                    summ[pr] = {'D3QN': {
                                        'fabric_mean': float(np.mean(fin[f'fresh_{pr}_fabrics']['routing_cost'])),
                                        'mesh_mean': float(np.mean(fin[f'fresh_{pr}_meshes']['routing_cost']))}, **summ[pr]}
                                except KeyError:
                                    pass
                        data['fresh_test'] = {'protocol': fresh.get('protocol', {}), 'summary': summ}
                    except Exception:
                        pass
                # The final D3QN's own untouched test (v5_test_results.json), plus the verdicts on all three test sets.
                logs_dir = os.path.dirname(json_path)
                v4_path = os.path.join(logs_dir, 'v5_test_results.json')
                if not os.path.exists(v4_path):
                    v4_path = os.path.join(logs_dir, 'v4_test_results.json')
                verdicts = []
                for name, fname, untouched in (('Test set 1', 'final_v5_on_v4_test_set.json', False),
                                               ('Test set 2', 'final_v5_on_confirmation_set.json', False),
                                               ('Test set 3', 'v5_test_results.json', True)):
                    try:
                        with open(os.path.join(logs_dir, fname), 'r') as f:
                            vr = json.load(f)
                        verdicts.append({'name': name, 'untouched': untouched, 'test_set': vr.get('test_set'),
                                         'verdict': vr.get('decision_rule_verdict_fabrics'),
                                         'gain': {b: vr['summary'][b].get('gain_vs_greedy_pct::D3QN') for b in vr.get('summary', {})}})
                    except Exception:
                        pass
                if verdicts:
                    data['final_tests'] = verdicts
                if os.path.exists(v4_path):
                    try:
                        with open(v4_path, 'r') as f:
                            v4r = json.load(f)
                        ren = {'D3QN-v4': 'D3QN', 'D3QN v3': 'D3QN (base)'}

                        def _rn(key):
                            for a, b in ren.items():
                                if key == a or key.endswith('::' + a):
                                    return key[:len(key) - len(a)] + b
                            return key

                        def _relabel_v4(obj):
                            if isinstance(obj, dict):
                                return {_rn(k): _relabel_v4(v) for k, v in obj.items()}
                            return obj
                        data['v4_test'] = {k: _relabel_v4(v4r.get(k)) for k in ('test_set', 'v4_model', 'model', 'decision_rule_verdict_fabrics', 'summary')}
                    except Exception:
                        pass
                summary_path = os.path.join(os.path.dirname(json_path), 'multiseed_summary.json')
                if os.path.exists(summary_path):
                    try:
                        with open(summary_path, 'r') as f:
                            data['multiseed'] = json.load(f)
                    except Exception:
                        pass
                return data

            def _get_network_settings(self):
                topo_id = getattr(state_manager, 'current_topology_id', 'tree')
                topo_meta = getattr(state_manager, 'current_topology_meta', {}) or {}

                # Undirected unique links
                avail_links = []
                seen_pairs = set()
                if hasattr(state_manager, 'graph'):
                    for (u, v) in state_manager.graph.edges():
                        pair = tuple(sorted([u, v]))
                        if pair not in seen_pairs:
                            seen_pairs.add(pair)
                            avail_links.append(list(pair))

                failed_links = []
                seen_failed = set()
                if hasattr(state_manager, 'failed_links'):
                    for (u, v) in state_manager.failed_links.keys():
                        pair = tuple(sorted([u, v]))
                        if pair not in seen_failed:
                            seen_failed.add(pair)
                            failed_links.append(list(pair))

                degraded_links = []
                seen_deg = set()
                if hasattr(state_manager, 'degraded_links'):
                    for (u, v) in state_manager.degraded_links.keys():
                        pair = tuple(sorted([u, v]))
                        if pair not in seen_deg:
                            seen_deg.add(pair)
                            degraded_links.append(list(pair))

                return {
                    "status": "success",
                    "topology_id": topo_id,
                    "topology_name": topo_meta.get('name', f"Topology ({topo_id})"),
                    "node_count": state_manager.graph.number_of_nodes() if hasattr(state_manager, 'graph') else 7,
                    "link_count": len(avail_links),
                    "available_links": avail_links,
                    "failed_links": failed_links,
                    "degraded_links": degraded_links,
                    "default_capacity_mbps": getattr(state_manager, 'default_capacity', 100.0),
                    "default_delay_ms": getattr(state_manager, 'default_delay', 2.0),
                    "default_jitter_ms": getattr(state_manager, 'default_jitter', 0.25),
                    "core_trunk_ratio": getattr(state_manager, 'core_trunk_ratio', 1.0),
                    "base_loss_pct": getattr(state_manager, 'base_loss_pct', 0.0),
                    "switch_queue_depth": getattr(state_manager, 'switch_queue_depth', 256),
                    "switch_mtu": getattr(state_manager, 'switch_mtu', 1500),
                    "congestion_barrier_pct": getattr(state_manager, 'congestion_barrier_pct', 70.0),
                    "flow_timeout_sec": getattr(state_manager, 'flow_timeout_sec', getattr(config, 'FLOW_IDLE_TIMEOUT', 60)),
                    "max_flow_rules": getattr(state_manager, 'max_flow_rules', 1000),
                    "poll_interval_sec": getattr(state_manager, 'poll_interval_sec', getattr(config, 'STATS_POLL_INTERVAL', 3.0)),
                    "k_candidate_paths": getattr(state_manager, 'k_candidate_paths', 4),
                    "lldp_interval_sec": getattr(state_manager, 'lldp_interval_sec', 2.0),
                    "multipart_stats_mode": getattr(state_manager, 'multipart_stats_mode', 'port'),
                    "control_channel_mode": getattr(state_manager, 'control_channel_mode', 'oob'),
                    "w_hops": getattr(state_manager, 'w_hops', 0.35),
                    "w_delay": getattr(state_manager, 'w_delay', 0.06),
                    "w_congestion": getattr(state_manager, 'w_congestion', 1.0),
                    "w_jitter": getattr(state_manager, 'w_jitter', 0.25),
                    "w_loss": getattr(state_manager, 'w_loss', 0.50),
                    "exploration_epsilon": getattr(agent, 'epsilon', 0.010) if agent else 0.010,
                    "learning_rate": getattr(agent, 'learning_rate', 0.001) if agent else 0.001,
                    "discount_gamma": getattr(agent, 'gamma', 0.95) if agent else 0.95,
                    "tau": getattr(agent, 'tau', 0.005) if agent else 0.005,
                    "use_per": getattr(agent, 'use_per', True) if agent else True,
                    "traffic_pattern": getattr(state_manager, 'traffic_pattern', 'uniform'),
                    "traffic_flow_rate_mbps": getattr(state_manager, 'traffic_flow_rate_mbps', 15.0),
                    "diffserv_dscp": getattr(state_manager, 'diffserv_dscp', 'BE'),
                    "flow_duration_model": getattr(state_manager, 'flow_duration_model', 'closed_loop'),
                    "openflow_version": "1.3.4"
                }

            def _update_network_settings(self, data):
                if not isinstance(data, dict):
                    raise ValueError("Settings payload must be a JSON object")

                def bounded(name, value, minimum, maximum, integer=False):
                    number = int(value) if integer else float(value)
                    if not minimum <= number <= maximum:
                        raise ValueError(f"{name} must be between {minimum} and {maximum}")
                    return number

                topo_id = data.get('topology_id') or data.get('topo')
                if topo_id and topo_id != getattr(state_manager, 'current_topology_id') and (topo_id in ALL_TOPOLOGY_BUILDERS or topo_id == 'random'):
                    self._handle_switch_topology(topo_id)

                # Link failure injection or restoration
                if data.get('restore_links'):
                    state_manager.restore_degraded_links()
                    self._handle_link_restore()
                elif data.get('fail_link'):
                    fl = data.get('fail_link')
                    if isinstance(fl, str) and ('-' in fl or ',' in fl):
                        fl = fl.replace(',', '-').split('-')
                    if isinstance(fl, (list, tuple)) and len(fl) == 2:
                        self._handle_link_fail(int(fl[0]), int(fl[1]))
                elif data.get('degrade_link'):
                    dl = data.get('degrade_link')
                    if isinstance(dl, str) and ('-' in dl or ',' in dl):
                        dl = dl.replace(',', '-').split('-')
                    if isinstance(dl, (list, tuple)) and len(dl) == 2:
                        state_manager.inject_link_degradation(int(dl[0]), int(dl[1]))
                elif data.get('inject_burst'):
                    ib = data.get('inject_burst')
                    if isinstance(ib, dict):
                        state_manager.inject_traffic_burst(int(ib.get('src', 1)), int(ib.get('dst')) if ib.get('dst') else None, mbps=float(ib.get('mbps', 50.0)))
                    elif isinstance(ib, str) and ('-' in ib or ',' in ib):
                        parts = ib.replace(',', '-').split('-')
                        state_manager.inject_traffic_burst(int(parts[0]), int(parts[1]) if len(parts) > 1 else None)
                    elif isinstance(ib, (list, tuple)) and len(ib) >= 1:
                        state_manager.inject_traffic_burst(int(ib[0]), int(ib[1]) if len(ib) > 1 else None)
                    elif isinstance(ib, (int, float)):
                        state_manager.inject_traffic_burst(int(ib))

                cap = data.get('default_capacity_mbps') or data.get('capacity')
                delay = data.get('default_delay_ms') or data.get('nominal_delay_ms') or data.get('delay')
                jitter = data.get('default_jitter_ms') or data.get('nominal_jitter_ms') or data.get('jitter')
                loss = data.get('base_loss_pct') if 'base_loss_pct' in data else (data.get('nominal_loss_pct') if 'nominal_loss_pct' in data else data.get('loss'))
                core_ratio = data.get('core_trunk_ratio')
                queue_depth = data.get('switch_queue_depth')
                barrier = data.get('congestion_barrier_pct') if 'congestion_barrier_pct' in data else data.get('barrier_interval_ms')
                flow_to = data.get('flow_timeout_sec') or data.get('flow_idle_timeout_sec')
                mtu = data.get('switch_mtu')
                max_rules = data.get('max_flow_rules')
                poll_int = data.get('poll_interval_sec')
                k_paths = data.get('k_candidate_paths')
                lldp_int = data.get('lldp_interval_sec')
                mp_mode = data.get('multipart_stats_mode')
                cc_mode = data.get('control_channel_mode')
                w_h = data.get('w_hops')
                w_d = data.get('w_delay')
                w_c = data.get('w_congestion')
                w_j = data.get('w_jitter')
                w_l = data.get('w_loss')
                eps = data.get('exploration_epsilon') if 'exploration_epsilon' in data else data.get('epsilon')
                lr = data.get('learning_rate') if 'learning_rate' in data else data.get('lr')
                gamma = data.get('discount_gamma') if 'discount_gamma' in data else data.get('gamma')
                tau = data.get('tau')
                use_per = data.get('use_per')
                t_pat = data.get('traffic_pattern')
                t_rate = data.get('traffic_flow_rate_mbps') or data.get('test_flow_rate_mbps')
                t_dscp = data.get('diffserv_dscp')

                cap = bounded('default_capacity_mbps', cap, 0.01, 1_000_000.0) if cap is not None else None
                delay = bounded('default_delay_ms', delay, 0.0, 60_000.0) if delay is not None else None
                jitter = bounded('default_jitter_ms', jitter, 0.0, 60_000.0) if jitter is not None else None

                if queue_depth is not None:
                    state_manager.switch_queue_depth = bounded('switch_queue_depth', queue_depth, 1, 1_000_000, True)
                if barrier is not None:
                    state_manager.congestion_barrier_pct = bounded('congestion_barrier_pct', barrier, 0.0, 100.0)
                if flow_to is not None:
                    state_manager.flow_timeout_sec = bounded('flow_timeout_sec', flow_to, 1, 86400, True)
                if core_ratio is not None:
                    state_manager.core_trunk_ratio = bounded('core_trunk_ratio', core_ratio, 0.01, 100.0)
                if loss is not None:
                    state_manager.base_loss_pct = bounded('base_loss_pct', loss, 0.0, 100.0)
                if mtu is not None:
                    state_manager.switch_mtu = bounded('switch_mtu', mtu, 576, 65535, True)
                if max_rules is not None:
                    state_manager.max_flow_rules = bounded('max_flow_rules', max_rules, 1, 10_000_000, True)
                if poll_int is not None:
                    state_manager.poll_interval_sec = bounded('poll_interval_sec', poll_int, 0.1, 3600.0)
                    if controller is not None:
                        controller.poll_interval = state_manager.poll_interval_sec
                if k_paths is not None:
                    k_value = bounded('k_candidate_paths', k_paths, 1, getattr(agent, 'action_size', 4), True)
                    state_manager.k_candidate_paths = k_value
                    state_manager.default_k = k_value
                    if controller is not None and hasattr(controller, 'routing_module'):
                        controller.routing_module.k_candidate_paths = k_value
                if lldp_int is not None:
                    state_manager.lldp_interval_sec = bounded('lldp_interval_sec', lldp_int, 0.1, 3600.0)
                if mp_mode is not None:
                    state_manager.multipart_stats_mode = str(mp_mode)
                if cc_mode is not None:
                    state_manager.control_channel_mode = str(cc_mode)
                if w_h is not None:
                    state_manager.w_hops = float(w_h)
                if w_d is not None:
                    state_manager.w_delay = float(w_d)
                if w_c is not None:
                    state_manager.w_congestion = float(w_c)
                if w_j is not None:
                    state_manager.w_jitter = float(w_j)
                if w_l is not None:
                    state_manager.w_loss = float(w_l)
                if t_pat is not None:
                    state_manager.traffic_pattern = str(t_pat)
                if t_rate is not None:
                    state_manager.traffic_flow_rate_mbps = bounded('traffic_flow_rate_mbps', t_rate, 0.01, 1_000_000.0)
                if t_dscp is not None:
                    state_manager.diffserv_dscp = str(t_dscp)
                fd_model = data.get('flow_duration_model')
                if fd_model is not None:
                    state_manager.flow_duration_model = str(fd_model)

                # RL Agent parameters
                if agent:
                    if eps is not None and hasattr(agent, 'epsilon'):
                        agent.epsilon = bounded('exploration_epsilon', eps, 0.0, 1.0)
                    if lr is not None and hasattr(agent, 'learning_rate'):
                        agent.learning_rate = bounded('learning_rate', lr, 1e-8, 1.0)
                        if hasattr(agent, 'optimizer') and agent.optimizer:
                            for pg in agent.optimizer.param_groups:
                                pg['lr'] = agent.learning_rate
                    if gamma is not None and hasattr(agent, 'gamma'):
                        agent.gamma = bounded('discount_gamma', gamma, 0.0, 1.0)
                    if tau is not None and hasattr(agent, 'tau'):
                        agent.tau = bounded('tau', tau, 0.0, 1.0)
                    if use_per is not None and hasattr(agent, 'set_use_per'):
                        with server_inst.model_lock:
                            agent.set_use_per(bool(use_per))

                if hasattr(state_manager, 'update_network_parameters'):
                    state_manager.update_network_parameters(
                        default_capacity=cap,
                        default_delay=delay,
                        default_jitter=jitter,
                        loss_rate=loss,
                        core_capacity_ratio=float(core_ratio) if core_ratio is not None else None
                    )
                else:
                    if cap is not None:
                        state_manager.default_capacity = float(cap)
                        for k in state_manager.link_bandwidths:
                            state_manager.link_bandwidths[k] = float(cap)
                    if delay is not None:
                        state_manager.default_delay = float(delay)
                        for k in state_manager.link_delays:
                            state_manager.link_delays[k] = float(delay)
                            state_manager.base_link_delays[k] = float(delay)

                return {
                    "status": "success",
                    "message": "Settings applied.",
                    "settings": self._get_network_settings()
                }

            def log_message(self, format, *args):
                pass  # Suppress normal HTTP logging

        try:
            self.httpd = ThreadingHTTPServer((self.host, self.port), RequestHandler)
            display_host = "localhost" if self.host in ("0.0.0.0", "") else self.host
            print("=" * 70)
            print(f" Web Dashboard & REST API active at http://{display_host}:{self.port} (Bound: {self.host})")
            print("=" * 70)
            if self.logger:
                self.logger.info("=" * 65)
                self.logger.info(f" Web Dashboard & REST API active at http://{display_host}:{self.port} (Bound: {self.host})")
                self.logger.info("=" * 65)
            self.httpd.serve_forever()
        except Exception as e:
            msg = f"[DashboardServer] Failed to start on {self.host}:{self.port}: {e}"
            print(msg)
            if self.logger:
                self.logger.error(msg)

    def stop(self):
        """Cleanly stops the embedded HTTP server and closes listening sockets."""
        self._running = False
        for p, s in list(getattr(self, '_ofp_listeners', {}).items()):
            try:
                s.close()
            except Exception:
                pass
        self._ofp_listeners = {}
        if hasattr(self, 'httpd') and self.httpd is not None:
            try:
                self.httpd.shutdown()
                self.httpd.server_close()
            except Exception:
                pass
            self.httpd = None


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser(description="Standalone SDN Web Dashboard Server (EC499)")
    parser.add_argument('--port', type=int, default=8080, help="HTTP Server Port (default: 8080)")
    parser.add_argument('--host', type=str, default="127.0.0.1", help="HTTP Server Host (default: 127.0.0.1)")
    parser.add_argument('--topo', type=str, default="tree", help="Initial Network Topology (default: tree)")
    args = parser.parse_args()

    os.environ["SDN_DEFAULT_TOPOLOGY"] = args.topo
    server = DashboardServer(host=args.host, port=args.port)
    try:
        while True:
            time.sleep(1.0)
    except KeyboardInterrupt:
        print("\nDashboard server terminated by user.")
