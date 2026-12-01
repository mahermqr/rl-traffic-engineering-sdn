#!/usr/bin/env python3
"""Re-create the controller's first routing decision of the Mininet Tree trials offline (thesis Section mininet_final).

Builds the state manager from the trial's link specification (Tree with bypass links: 100/50/30 Mbps), routes the
first flow (switch 7 -> 4, default demand) with Greedy and with both planner-taught models, and prints the
candidates, Greedy's choice, the model's choice and its predicted advantages over Greedy (threshold tau).
"""
import json
import os
import sys

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for sub in ('', 'controller', 'agent', 'topology'):
    sys.path.insert(0, os.path.join(BASE, sub))
from state_manager import StateManager  # noqa: E402
from v4_policy import V4Policy  # noqa: E402

RUN = os.path.join(BASE, 'logs', 'mininet_trials', 'mininet_20261129T235822Z_seed2031', '0003_tree_d3qn_final_udp')


def main():
    specs = json.load(open(os.path.join(RUN, 'link_specs.json')))
    sm = StateManager()
    port = 1
    for link in specs:
        for a, b in ((link['src'], link['dst']), (link['dst'], link['src'])):
            sm.update_link(a, b, port, port + 1, capacity_mbps=link['capacity_mbps'], delay_ms=link['delay_ms'])
            port += 2
    src, dst = 7, 4
    cands = sm.get_candidate_paths(src, dst, k=4)
    for name in ('dqn_router_v4.pth', 'dqn_router_v5.pth'):
        path = os.path.join(BASE, 'models', name)
        if not os.path.exists(path):
            continue
        d = V4Policy(path).select(sm, src, dst, candidate_paths=cands, demand_mbps=sm.traffic_flow_rate_mbps)
        print(f"{name}: candidates {cands}")
        print(f"  greedy -> {cands[d['greedy_action']]}, model -> {d['path']} (tau {d['tau']:g}); "
              f"advantages {[None if a is None else round(a, 2) for a in d['advantages']]}")


if __name__ == '__main__':
    main()
