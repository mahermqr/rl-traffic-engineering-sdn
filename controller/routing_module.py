import sys
import os
import time
import threading
import zlib
import numpy as np

# Add agent and controller to path
sys.path.append(os.path.join(os.path.dirname(__file__), '..', 'agent'))
sys.path.append(os.path.dirname(__file__))
sys.path.append(os.path.join(os.path.dirname(__file__), '..'))

try:
    import config
except ImportError:
    config = None

from dqn_router import DQNRoutingAgent
from policy_selector import select_dqn_path
from traditional_routing import dijkstra_spf, least_loaded_routing, compute_path_metrics
from reward import routing_reward
from ryu.lib.packet import ethernet, ipv4, ether_types

class RoutingModule:
    """
    Adaptive Unicast Routing Engine powered by Deep Q-Network (Double DQN) for SDN Traffic Engineering (EC499).
    Dynamically routes traffic across multi-hop paths to maximize throughput, balance link loads,
    minimize latency, reduce jitter, and prevent packet loss.
    """
    def __init__(self, controller, state_manager):
        self.controller = controller
        self.state_manager = state_manager
        self.logger = controller.logger

        # Initialize Double DQN Agent with configurable dimensions
        state_size = getattr(config, 'STATE_SIZE', 10)
        action_size = getattr(config, 'ACTION_SIZE', 4)
        lr = getattr(config, 'LEARNING_RATE', 0.001)
        self.k_candidate_paths = min(action_size, getattr(config, 'K_CANDIDATE_PATHS', action_size))
        self.policy_mode = getattr(config, 'POLICY_MODE', 'pure')
        self.routing_policy = os.environ.get('SDN_ROUTING_POLICY', 'd3qn').strip().lower()
        if self.routing_policy not in {'d3qn', 'd3qn_final', 'llr', 'spf', 'greedy'}:
            raise ValueError(
                "SDN_ROUTING_POLICY must be one of: d3qn, d3qn_final, llr, spf, greedy "
                f"(received {self.routing_policy!r})"
            )

        self.agent = None
        # Last D3QN decision awaiting its reward: (state, action, candidate_paths).
        # Decisions form one sequential stream, exactly like the offline trainer:
        # the reward of decision t is measured when decision t+1 arrives, and the
        # state of decision t+1 is its successor state.
        self.prev_experience = None
        # Installed flows, keyed (ingress_dpid, src_ip, dst_ip), for measured-rate re-optimisation.
        self.active_flows = {}

        # Asynchronous background training worker to prevent blocking OpenFlow PacketIn processing
        self.model_lock = threading.Lock()
        self._training_active = False
        self._training_thread = None

        if self.routing_policy == 'd3qn':
            self.agent = DQNRoutingAgent(state_size=state_size, action_size=action_size, lr=lr)
            # Auto-load trained checkpoint if available (supports SDN_MODEL_PATH env var)
            default_ckpt = getattr(
                config, 'DEFAULT_MODEL_PATH',
                os.path.join(os.path.dirname(__file__), '..', 'models', 'dqn_router.pth'),
            )
            ckpt_path = os.environ.get("SDN_MODEL_PATH", default_ckpt)
            if os.path.exists(ckpt_path):
                if self.agent.load(ckpt_path):
                    self.logger.info("[RoutingModule] Loaded pre-trained Double DQN checkpoint from %s", ckpt_path)
                else:
                    self.logger.warning("[RoutingModule] Checkpoint is incompatible; using fresh weights: %s", ckpt_path)
            self.start_training_worker()

        # Final D3QN (planner-taught): Greedy's path unless the learned advantage of another path exceeds tau.
        # Frozen during operation (no online training), so packet-level trials test exactly the evaluated model.
        self.final_policy = None
        if self.routing_policy == 'd3qn_final':
            try:
                from v4_policy import V4Policy, default_model_path
            except ImportError:
                from agent.v4_policy import V4Policy, default_model_path
            guard = os.environ.get('SDN_D3QN_LOAD_GUARD', 'true').strip().lower() not in ('0', 'false', 'no')
            self.final_policy = V4Policy(os.environ.get('SDN_V4_MODEL_PATH', default_model_path()), guard=guard)
            # Warm-up pass so the first routed flow does not pay PyTorch's lazy initialisation.
            import numpy as _np
            self.final_policy.advantages(_np.zeros(22, dtype=_np.float32), 0, 4)
            self.logger.info("[RoutingModule] Loaded final D3QN (tau=%.2f, load guard %s)", self.final_policy.tau,
                             "on" if self.final_policy.range is not None else "off")

        self.logger.info(
            "[RoutingModule] Initialized policy=%s, D3QN mode=%s, device=%s",
            self.routing_policy, self.policy_mode,
            self.agent.device if self.agent is not None else "not-applicable",
        )

    def start_training_worker(self):
        """Starts decoupled background worker thread for PyTorch policy optimization."""
        if not self._training_active:
            self._training_active = True
            self._training_thread = threading.Thread(target=self._training_loop, daemon=True)
            self._training_thread.start()
            self.logger.info("[RoutingModule] Asynchronous background training worker started.")

    def stop_training_worker(self):
        """Halts background training worker gracefully."""
        self._training_active = False
        if self._training_thread and self._training_thread.is_alive():
            self._training_thread.join(timeout=3.0)

    def _training_loop(self):
        """Background thread executing periodic Double DQN policy updates."""
        while self._training_active:
            try:
                time.sleep(2.0)
                if self.agent is not None and hasattr(self.agent, 'memory') and len(self.agent.memory) >= 32:
                    with self.model_lock:
                        loss = self.agent.train(batch_size=32)
                    if loss is not None:
                        self.logger.debug("[RoutingModule-Worker] Asynchronous DQN Loss: %.4f | Epsilon: %.3f", loss, self.agent.epsilon)
            except Exception as e:
                self.logger.error("[RoutingModule-Worker] Training exception: %s", e)

    def handle_unicast(self, ev, pkt):
        """Processes unicast packets, computes optimal path via DQN, and installs multi-hop flows."""
        msg = ev.msg
        datapath = msg.datapath
        dpid = datapath.id
        ofproto = datapath.ofproto
        parser = datapath.ofproto_parser
        in_port = msg.match['in_port']

        eth_pkt = pkt.get_protocols(ethernet.ethernet)[0]
        src_mac = eth_pkt.src
        dst_mac = eth_pkt.dst

        ip_pkt = pkt.get_protocol(ipv4.ipv4)
        src_ip = ip_pkt.src if ip_pkt else None
        dst_ip = ip_pkt.dst if ip_pkt else None

        # Learn host location
        self.state_manager.record_host(src_ip, src_mac, dpid, in_port)

        # Lookup destination host location
        dst_dpid, dst_port = self.state_manager.get_host_location(ip=dst_ip, mac=dst_mac)

        if dst_dpid is None or dst_port is None:
            # Destination not yet learned: flood packet to discover host
            self._flood(datapath, msg, in_port)
            return

        # Case 1: Source and destination are connected to the same switch
        if dpid == dst_dpid:
            actions = [parser.OFPActionOutput(dst_port)]
            match = parser.OFPMatch(in_port=in_port, eth_dst=dst_mac)
            self.controller.add_flow(datapath, priority=10, match=match, actions=actions, idle_timeout=30)
            self._send_packet_out(datapath, msg, actions)
            return

        # Case 2: Multi-hop routing across SDN fabric
        # Packets that left the host before the flow's rules were installed reach the controller
        # as extra packet-ins.  They belong to a flow that already has a path: forward them on it
        # instead of deciding, reserving bandwidth and installing rules again for every packet.
        if self._forward_on_existing_path(datapath, msg, dpid, dst_dpid, src_ip, dst_ip):
            return
        if self._forward_mid_path(datapath, msg, dpid, src_ip, dst_ip):
            return

        # Discover diversity-aware candidate paths using StateManager
        candidate_paths = self.state_manager.get_candidate_paths(dpid, dst_dpid, k=self.k_candidate_paths)
        if not candidate_paths:
            self.logger.warning("[RoutingModule] No path found between switch %s and %s; dropping known-destination packet.", dpid, dst_dpid)
            return
        t0 = time.perf_counter()
        decision = self._decide(dpid, dst_dpid, candidate_paths, self.state_manager.traffic_flow_rate_mbps)
        decision_time_ms = (time.perf_counter() - t0) * 1000.0
        self.state_manager.record_decision_latency(decision_time_ms)
        if decision['status'] != 'success':
            self.logger.warning("[RoutingModule] Policy could not select a valid path: %s", decision['status'])
            return
        state = decision['state']
        action = decision['action']
        selected_path = decision['path']

        # Online experience: the previous decision's reward is measured now, after
        # its flow has loaded the network, and the current decision's state is its
        # successor.  This is the same sequential MDP the offline trainer uses.
        if self.routing_policy == 'd3qn' and state is not None:
            if self.prev_experience is not None:
                prev_s, prev_a, prev_paths = self.prev_experience
                if 0 <= prev_a < len(prev_paths):
                    reward = self._calculate_reward(prev_paths[prev_a])
                    with self.model_lock:
                        self.agent.remember(prev_s, prev_a, reward, state, done=False,
                                            next_action_count=len(candidate_paths))
            self.prev_experience = (state, action, candidate_paths)

        self.logger.info(
            "[RoutingModule] Policy=%s routing %s -> %s via path: %s | Action: %d | Decision: %.2f ms",
            self.routing_policy, src_ip or src_mac, dst_ip or dst_mac,
            selected_path, action, decision_time_ms,
        )

        # Install OpenFlow 1.3 flow rules along the entire path
        is_elephant = False
        flow_key = (dpid, src_ip, dst_ip)
        if flow_key in self.state_manager.flow_stats:
            flow_mbps = self.state_manager.flow_stats[flow_key].get('mbps', 0.0)
            is_elephant = bool(flow_mbps >= 5.0)

        self._install_selected(selected_path, candidate_paths, dpid, dst_port, dst_mac,
                               src_ip, dst_ip, src_mac, is_elephant)
        if src_ip and dst_ip:
            self.state_manager.record_flow_path(dpid, src_ip, dst_ip, selected_path)
            # Remember the decision so it can be revisited once the flow's real rate is measured.
            self.active_flows[(dpid, src_ip, dst_ip)] = {
                'dst_dpid': dst_dpid, 'dst_port': dst_port, 'dst_mac': dst_mac, 'src_mac': src_mac,
                'path': list(selected_path), 'demand': float(self.state_manager.traffic_flow_rate_mbps),
                'is_elephant': is_elephant, 'decided_at': time.time(), 'installed_at': time.time(),
                'reroutes': 0,
            }

        # Active Closed-Loop Shadow Reservation to damp micro-herd pileup between telemetry polls
        self.state_manager.record_flow_reservation(selected_path)

        # Forward the current packet out of the first hop
        first_hop = selected_path[1]
        edge_data = self.state_manager.graph.get_edge_data(dpid, first_hop)
        if not edge_data or 'port' not in edge_data:
            self.logger.error("[RoutingModule] Missing egress port for valid edge %s -> %s", dpid, first_hop)
            return
        out_port = edge_data['port']

        actions = [parser.OFPActionOutput(out_port)]
        self._send_packet_out(datapath, msg, actions)

    def _forward_mid_path(self, datapath, msg, dpid, src_ip, dst_ip, now=None):
        """Packet-in from a switch in the middle of a routed flow's path; True if it was handled.

        The path is decided once, at the sender's switch.  A second decision here would be re-routed on its own later
        and could contradict the first one.  If this switch lost its rule, the rest of the path is installed again.
        """
        ingress = self.state_manager.ip_to_location.get(src_ip, (None, None))[0]
        rec = self.active_flows.get((ingress, src_ip, dst_ip)) if ingress not in (None, dpid) else None
        if not rec or dpid not in rec['path'][1:-1]:
            return False
        rest = rec['path'][rec['path'].index(dpid):]
        graph = self.state_manager.graph
        if any(not graph.has_edge(u, v) or 'port' not in graph[u][v] for u, v in zip(rest, rest[1:])):
            return False
        now = time.time() if now is None else now
        if now - rec.get('installed_at', rec['decided_at']) > float(getattr(config, 'FLOW_PACKET_IN_DEDUP_SEC', 5.0)):
            self._install_path(rest, rec['dst_port'], rec['dst_mac'], ip_src=src_ip, ip_dst=dst_ip,
                               is_elephant=rec['is_elephant'])
        self._send_packet_out(datapath, msg, [datapath.ofproto_parser.OFPActionOutput(graph[dpid][rest[1]]['port'])])
        return True

    def _forward_on_existing_path(self, datapath, msg, dpid, dst_dpid, src_ip, dst_ip, now=None):
        """Forward a duplicate packet-in of a recently routed flow; True if it was handled."""
        if not (src_ip and dst_ip):
            return False
        rec = self.active_flows.get((dpid, src_ip, dst_ip))
        if not rec or rec['dst_dpid'] != dst_dpid:
            return False
        now = time.time() if now is None else now
        window = float(getattr(config, 'FLOW_PACKET_IN_DEDUP_SEC', 5.0))
        if now - rec.get('installed_at', rec['decided_at']) > window:
            return False  # rules may have expired: route it again
        path = rec['path']
        graph = self.state_manager.graph
        if len(path) < 2 or any(not graph.has_edge(u, v) for u, v in zip(path, path[1:])):
            return False  # the path broke: route it again
        edge_data = graph.get_edge_data(dpid, path[1])
        if not edge_data or 'port' not in edge_data:
            return False
        self.duplicate_packet_ins = getattr(self, 'duplicate_packet_ins', 0) + 1
        self._send_packet_out(datapath, msg, [datapath.ofproto_parser.OFPActionOutput(edge_data['port'])])
        return True

    # ------------------------------------------------------------------
    # Policy decision and measured-rate re-optimisation
    # ------------------------------------------------------------------
    def _decide(self, dpid, dst_dpid, candidate_paths, demand_mbps):
        """Run the configured policy (d3qn / llr / spf / greedy) for one flow."""
        if self.routing_policy == 'd3qn':
            with self.model_lock:
                return select_dqn_path(
                    self.agent, self.state_manager, dpid, dst_dpid,
                    candidate_paths=candidate_paths, demand_mbps=demand_mbps, mode=self.policy_mode,
                )
        if self.routing_policy == 'd3qn_final':
            d = self.final_policy.select(self.state_manager, dpid, dst_dpid, candidate_paths=candidate_paths,
                                         demand_mbps=demand_mbps)
            return {'status': d['status'], 'path': d.get('path'), 'action': d.get('action', -1), 'state': None}
        if self.routing_policy == 'greedy':
            # Greedy baseline: lowest routing cost after placement (the D3QN reward's cost).
            selected = self.state_manager.greedy_min_cost_path(candidate_paths, demand_mbps)
        elif self.routing_policy == 'llr':
            selected = least_loaded_routing(
                self.state_manager.graph, dpid, dst_dpid,
                self.state_manager.link_utilization, candidate_paths=candidate_paths,
            )
        else:
            selected = dijkstra_spf(self.state_manager.graph, dpid, dst_dpid)
        return {
            'status': 'success' if selected else 'no_path',
            'path': selected,
            'action': candidate_paths.index(selected) if selected in candidate_paths else -1,
            'state': None,
        }

    def _install_selected(self, selected_path, candidate_paths, dpid, dst_port, dst_mac,
                          src_ip, dst_ip, src_mac, is_elephant):
        backup_path = next(
            (path for path in candidate_paths
             if path != selected_path and len(path) > 1 and path[1] != selected_path[1]),
            None,
        )
        if getattr(config, 'ENABLE_FAST_FAILOVER', True) and backup_path:
            group_key = f"{dpid}:{src_ip or src_mac}:{dst_ip or dst_mac}".encode('utf-8')
            group_id = 600 + (zlib.crc32(group_key) % 100000)
            self.install_fast_failover_path(
                selected_path, backup_path, dst_port, dst_mac,
                ip_src=src_ip, ip_dst=dst_ip, group_id=group_id,
            )
        else:
            self._install_path(selected_path, dst_port, eth_dst=dst_mac, ip_src=src_ip, ip_dst=dst_ip,
                               is_elephant=is_elephant)

    def reoptimize_flows(self, now=None):
        """
        Revisit routing decisions once a flow's real rate is known.

        A path is chosen on a flow's first packet, before its rate can be measured, so the
        decision uses the configured default demand.  After OpenFlow flow statistics report
        the measured rate, the same policy (D3QN, LLR, SPF or greedy alike) is asked again with that
        rate, with the flow's own load removed from its current path so it is not counted
        twice.  The flow is moved only if the policy now prefers another path.
        Returns the number of flows moved.
        """
        if not getattr(config, 'ENABLE_FLOW_REROUTE', True):
            return 0
        now = time.time() if now is None else now
        hold = float(getattr(config, 'REROUTE_HOLD_SEC', 2.0))
        min_change = float(getattr(config, 'REROUTE_MIN_CHANGE_MBPS', 2.0))
        max_moves = int(getattr(config, 'REROUTE_MAX_PER_FLOW', 3))
        sm = self.state_manager
        moved = 0
        for key, rec in list(self.active_flows.items()):
            stats = sm.flow_stats.get(key)
            if not stats or rec['reroutes'] >= max_moves or now - rec['decided_at'] < hold:
                continue
            measured = float(stats.get('mbps', 0.0))
            if measured < 1.0 or abs(measured - rec['demand']) < max(min_change, 0.25 * rec['demand']):
                continue
            ingress, src_ip, dst_ip = key
            candidate_paths = sm.get_candidate_paths(ingress, rec['dst_dpid'], k=self.k_candidate_paths)
            if not candidate_paths:
                continue
            # Remove this flow's own measured load from its current path while deciding.
            own = {}
            for edge in zip(rec['path'], rec['path'][1:]):
                if edge in sm.link_utilization:
                    cap = max(1.0, float(sm.link_bandwidths.get(edge, sm.default_capacity)))
                    own[edge] = sm.link_utilization[edge]
                    sm.link_utilization[edge] = max(0.0, own[edge] - measured / cap)
            try:
                decision = self._decide(ingress, rec['dst_dpid'], candidate_paths, measured)
            finally:
                sm.link_utilization.update(own)
            rec['demand'], rec['decided_at'] = measured, now
            new_path = decision.get('path')
            if decision.get('status') != 'success' or not new_path or list(new_path) == rec['path']:
                continue
            self._install_selected(new_path, candidate_paths, ingress, rec['dst_port'], rec['dst_mac'],
                                   src_ip, dst_ip, rec['src_mac'], rec['is_elephant'])
            self.logger.info("[Reroute] Policy=%s %s -> %s at %.1f Mbps: %s -> %s",
                             self.routing_policy, src_ip, dst_ip, measured, rec['path'], list(new_path))
            rec['path'] = list(new_path)
            rec['installed_at'] = now
            rec['reroutes'] += 1
            sm.record_flow_path(ingress, src_ip, dst_ip, new_path)
            sm.reroute_count = getattr(sm, 'reroute_count', 0) + 1
            moved += 1
        return moved

    def forget_flows(self):
        """Delete the IPv4 rules of all flows on every switch, with their records (after the traffic was stopped).

        Rules outlive their traffic by up to a minute; a new flow between the same hosts would silently reuse them.
        """
        for dp in list(self.controller.datapaths.values()):
            ofp, parser = dp.ofproto, dp.ofproto_parser
            dp.send_msg(parser.OFPFlowMod(datapath=dp, command=ofp.OFPFC_DELETE, out_port=ofp.OFPP_ANY, out_group=ofp.OFPG_ANY,
                                          match=parser.OFPMatch(eth_type=ether_types.ETH_TYPE_IP)))
        sm = self.state_manager
        for store in (self.active_flows, sm.flow_paths, sm.flow_stats, sm.raw_flow_stats, sm.__dict__.get('_rate_samples', {})):
            store.clear()
        self.logger.info("[RoutingModule] Flow rules and records cleared")

    def handle_link_down(self, u, v):
        """Re-route the running flows whose path used the failed link; returns how many were moved."""
        sm, moved, now = self.state_manager, 0, time.time()
        for key, rec in list(self.active_flows.items()):
            if not any({a, b} == {u, v} for a, b in zip(rec['path'], rec['path'][1:])):
                continue
            ingress, src_ip, dst_ip = key
            seen = sm.raw_flow_stats.get(key, {}).get('timestamp', rec['installed_at'])
            candidate_paths = sm.get_candidate_paths(ingress, rec['dst_dpid'], k=self.k_candidate_paths)
            if not candidate_paths or now - max(seen, rec['installed_at']) > 15.0:
                self.active_flows.pop(key, None)      # finished, or no route left: decide afresh if it returns
                sm.flow_paths.pop(key, None)
                continue
            decision = self._decide(ingress, rec['dst_dpid'], candidate_paths, rec['demand'])
            path = decision.get('path')
            if decision.get('status') != 'success' or not path:
                continue
            self._install_selected(path, candidate_paths, ingress, rec['dst_port'], rec['dst_mac'],
                                   src_ip, dst_ip, rec['src_mac'], rec['is_elephant'])
            self.logger.info("[LinkDown] %s -> %s: %s -> %s", src_ip, dst_ip, rec['path'], list(path))
            rec.update(path=list(path), decided_at=now, installed_at=now)
            sm.record_flow_path(ingress, src_ip, dst_ip, path)
            sm.reroute_count = getattr(sm, 'reroute_count', 0) + 1
            moved += 1
        return moved

    def _calculate_reward(self, path):
        """Reward for having routed a flow on ``path``, using the shared
        multi-objective definition in ``controller/reward.py`` (identical to the
        offline trainer)."""
        sm = self.state_manager
        metrics = compute_path_metrics(
            path, sm.link_utilization, sm.link_delays, sm.link_bandwidths,
            queue_depth=getattr(sm, 'switch_queue_depth', None),
        )
        return float(routing_reward(metrics, sm))

    def _install_path(self, path, final_port, eth_dst, ip_src=None, ip_dst=None, is_elephant=False):
        """
        Pushes flow rules across all switches along the calculated path.
        Implements Hierarchical TCAM-Conscious Flow Table Allocation:
        - Elephant flows (>5 Mbps) receive fine-grained priority=20 rules with 60s idle timeout.
        - Mice/standard flows receive priority=10 rules with aggressive 15s idle timeout to prevent TCAM exhaustion.
        """
        if is_elephant:
            idle_to = getattr(config, 'FLOW_IDLE_TIMEOUT_ELEPHANT', 60)
            priority = 20
        else:
            idle_to = getattr(config, 'FLOW_IDLE_TIMEOUT_MICE', 15)
            priority = 10
        hard_to = getattr(config, 'FLOW_HARD_TIMEOUT', 120)

        for i in range(len(path)):
            cur_dpid = path[i]
            dp = self.controller.datapaths.get(cur_dpid)
            if not dp:
                continue

            parser = dp.ofproto_parser

            # Determine egress port for this hop
            if i < len(path) - 1:
                next_dpid = path[i+1]
                edge_data = self.state_manager.graph.get_edge_data(cur_dpid, next_dpid)
                if not edge_data or 'port' not in edge_data:
                    self.logger.error("[RoutingModule] Cannot install path: missing edge/port %s -> %s", cur_dpid, next_dpid)
                    return False
                out_port = edge_data['port']
            else:
                out_port = final_port

            actions = [parser.OFPActionOutput(out_port)]
            if ip_dst and ip_src:
                match = parser.OFPMatch(eth_type=ether_types.ETH_TYPE_IP, ipv4_src=ip_src, ipv4_dst=ip_dst)
            elif ip_dst:
                match = parser.OFPMatch(eth_type=ether_types.ETH_TYPE_IP, ipv4_dst=ip_dst)
            else:
                match = parser.OFPMatch(eth_dst=eth_dst)

            self.controller.add_flow(dp, priority=priority, match=match, actions=actions, idle_timeout=idle_to, hard_timeout=hard_to)
            dp.send_msg(parser.OFPBarrierRequest(dp))
        return True

    def calculate_wcmp_weights(self, candidate_paths, beta=None):
        """
        Calculates Weighted Cost Multi-Path (WCMP) distribution weights
        using Softmax over inverse bottleneck utilization and latency.
        """
        if beta is None:
            beta = getattr(config, 'WCMP_BETA', 4.0)
        if not candidate_paths:
            return []
        if len(candidate_paths) == 1:
            return [(candidate_paths[0], 100)]

        scores = []
        for p in candidate_paths:
            max_u = 0.0
            total_d = 0.0
            for i in range(len(p) - 1):
                edge = (p[i], p[i+1])
                u = self.state_manager.link_utilization.get(edge, 0.0)
                d = self.state_manager.link_delays.get(edge, getattr(config, 'DEFAULT_LINK_DELAY', 2.0))
                max_u = max(max_u, u)
                total_d += d
            score = - (beta * max_u + 0.05 * total_d)
            scores.append(score)

        scores = np.array(scores, dtype=np.float64)
        exp_scores = np.exp(scores - np.max(scores))
        probs = exp_scores / max(1e-9, np.sum(exp_scores))
        int_weights = np.maximum(1, np.round(probs * 100.0).astype(int))
        return list(zip(candidate_paths, int_weights.tolist()))

    def install_wcmp_multipath(self, candidate_paths, final_port, eth_dst, ip_src=None, ip_dst=None, group_id=None):
        """
        Installs an OpenFlow 1.3 OFPGT_SELECT Group on the ingress switch,
        distributing flows across multiple paths according to WCMP weights.
        """
        if group_id is None:
            group_id = getattr(config, 'WCMP_GROUP_ID', 500)
        if not candidate_paths:
            return False

        weighted_paths = self.calculate_wcmp_weights(candidate_paths)
        ingress_dpid = candidate_paths[0][0]
        dp_ingress = self.controller.datapaths.get(ingress_dpid)

        # Install intermediate downstream rules for each path
        for path, _ in weighted_paths:
            if len(path) > 2:
                self._install_path(path[1:], final_port, eth_dst, ip_src=ip_src, ip_dst=ip_dst)

        if not dp_ingress:
            return True

        ofproto = dp_ingress.ofproto
        parser = dp_ingress.ofproto_parser

        buckets = []
        for path, weight in weighted_paths:
            if len(path) > 1:
                next_dpid = path[1]
                edge_data = self.state_manager.graph.get_edge_data(ingress_dpid, next_dpid)
                out_port = edge_data['port'] if edge_data else ofproto.OFPP_FLOOD
            else:
                out_port = final_port

            bucket_actions = [parser.OFPActionOutput(out_port)]
            bucket = parser.OFPBucket(weight=int(weight), actions=bucket_actions)
            buckets.append(bucket)

        try:
            del_mod = parser.OFPGroupMod(dp_ingress, ofproto.OFPGC_DELETE, ofproto.OFPGT_SELECT, group_id)
            dp_ingress.send_msg(del_mod)
        except Exception:
            pass

        group_mod = parser.OFPGroupMod(
            dp_ingress, ofproto.OFPGC_ADD, ofproto.OFPGT_SELECT, group_id, buckets=buckets
        )
        dp_ingress.send_msg(group_mod)

        actions = [parser.OFPActionGroup(group_id)]
        if ip_dst and ip_src:
            match = parser.OFPMatch(eth_type=ether_types.ETH_TYPE_IP, ipv4_src=ip_src, ipv4_dst=ip_dst)
        elif ip_dst:
            match = parser.OFPMatch(eth_type=ether_types.ETH_TYPE_IP, ipv4_dst=ip_dst)
        else:
            match = parser.OFPMatch(eth_dst=eth_dst)

        self.controller.add_flow(dp_ingress, priority=15, match=match, actions=actions, idle_timeout=60)
        self.logger.info("[RoutingModule] Installed WCMP Multipath Group %d on Switch %s with %d buckets",
                         group_id, ingress_dpid, len(buckets))
        return True

    def install_fast_failover_path(self, primary_path, backup_path, final_port, eth_dst, ip_src=None, ip_dst=None, group_id=600):
        """
        Installs an OpenFlow 1.3 OFPGT_FF (Fast Failover) Group on the ingress switch.
        Open vSwitch uses the backup bucket when the primary watch port goes down, without a controller
        round-trip. Not enabled in the reported packet trials and not evaluated.
        """
        ingress_dpid = primary_path[0]
        dp_ingress = self.controller.datapaths.get(ingress_dpid)

        if len(primary_path) > 2:
            self._install_path(primary_path[1:], final_port, eth_dst, ip_src=ip_src, ip_dst=ip_dst)
        if len(backup_path) > 2:
            self._install_path(backup_path[1:], final_port, eth_dst, ip_src=ip_src, ip_dst=ip_dst)

        if not dp_ingress:
            return True

        ofproto = dp_ingress.ofproto
        parser = dp_ingress.ofproto_parser

        p_next = primary_path[1] if len(primary_path) > 1 else primary_path[0]
        p_edge = self.state_manager.graph.get_edge_data(ingress_dpid, p_next)
        p_port = p_edge['port'] if p_edge and 'port' in p_edge else 1

        b_next = backup_path[1] if len(backup_path) > 1 else backup_path[0]
        b_edge = self.state_manager.graph.get_edge_data(ingress_dpid, b_next)
        b_port = b_edge['port'] if b_edge and 'port' in b_edge else 2

        b1 = parser.OFPBucket(watch_port=p_port, watch_group=ofproto.OFPG_ANY,
                              actions=[parser.OFPActionOutput(p_port)])
        b2 = parser.OFPBucket(watch_port=b_port, watch_group=ofproto.OFPG_ANY,
                              actions=[parser.OFPActionOutput(b_port)])

        try:
            del_mod = parser.OFPGroupMod(dp_ingress, ofproto.OFPGC_DELETE, ofproto.OFPGT_FF, group_id)
            dp_ingress.send_msg(del_mod)
        except Exception:
            pass

        ff_mod = parser.OFPGroupMod(
            dp_ingress, ofproto.OFPGC_ADD, ofproto.OFPGT_FF, group_id, buckets=[b1, b2]
        )
        dp_ingress.send_msg(ff_mod)

        actions = [parser.OFPActionGroup(group_id)]
        if ip_dst and ip_src:
            match = parser.OFPMatch(eth_type=ether_types.ETH_TYPE_IP, ipv4_src=ip_src, ipv4_dst=ip_dst)
        elif ip_dst:
            match = parser.OFPMatch(eth_type=ether_types.ETH_TYPE_IP, ipv4_dst=ip_dst)
        else:
            match = parser.OFPMatch(eth_dst=eth_dst)

        self.controller.add_flow(dp_ingress, priority=20, match=match, actions=actions, idle_timeout=60)
        self.logger.info("[RoutingModule] Installed Fast Failover Group %d on Switch %s (Primary port %d, Backup port %d)",
                         group_id, ingress_dpid, p_port, b_port)
        return True

    def _flood(self, datapath, msg, in_port):
        """Safely floods packet to edge host ports only to avoid broadcast storms."""
        for dp in list(self.controller.datapaths.values()):
            dp_trunk_ports = set()
            if self.state_manager.graph.has_node(dp.id):
                for _, _, edge_data in self.state_manager.graph.out_edges(dp.id, data=True):
                    if 'port' in edge_data:
                        dp_trunk_ports.add(edge_data['port'])

            for p_no in dp.ports:
                if p_no <= dp.ofproto.OFPP_MAX and p_no not in dp_trunk_ports:
                    if dp.id == datapath.id and p_no == in_port:
                        continue
                    dp_parser = dp.ofproto_parser
                    actions = [dp_parser.OFPActionOutput(p_no)]
                    out = dp_parser.OFPPacketOut(
                        datapath=dp, buffer_id=dp.ofproto.OFP_NO_BUFFER,
                        in_port=dp.ofproto.OFPP_CONTROLLER, actions=actions, data=msg.data
                    )
                    dp.send_msg(out)

    def _send_packet_out(self, datapath, msg, actions):
        """Sends OFPPacketOut message."""
        parser = datapath.ofproto_parser
        ofproto = datapath.ofproto
        data = None if msg.buffer_id != ofproto.OFP_NO_BUFFER else msg.data
        out = parser.OFPPacketOut(datapath=datapath, buffer_id=msg.buffer_id,
                                 in_port=msg.match['in_port'], actions=actions, data=data)
        datapath.send_msg(out)
