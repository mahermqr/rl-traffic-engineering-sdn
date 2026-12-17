"""D3QN-v4: Greedy (Min Cost) improved by a learned advantage network (approximate policy iteration).

The network has the v3 dueling architecture.  Its input is the 22-feature routing state plus a one-hot
flag of the candidate Greedy would take; its output, per candidate, is the predicted long-run advantage
of that candidate over Greedy's choice (symmetric-log scale), learned from a variance-reduced
sampled-future rollout of Greedy (EC499tests/v4_generate_planner_data.py).  The policy keeps Greedy's
path unless another candidate's predicted advantage exceeds ``tau``.

Load guard (V4_PROTOCOL.md, amendment 7): every training workload started with the core at 90 % load, so the
network has never seen a lightly loaded network and its corrections there are wrong.  The policy therefore
overrides Greedy only when every feature of the state lies inside the range covered by the training data
(``<model>_range.json``, written by EC499tests/make_training_range.py from the planner data alone).
"""
from __future__ import annotations

import json
import os
from typing import Any, Dict, Optional, Sequence

import numpy as np
import torch

try:
    from dqn_router import DuelingQNetwork
except ImportError:  # package import
    from agent.dqn_router import DuelingQNetwork

ACTIONS = 4
STATE_FEATURES = 22
INPUT_SIZE = STATE_FEATURES + ACTIONS


def symlog(x):
    return np.sign(x) * np.log1p(np.abs(x))


def build_input(state: Sequence[float], greedy_idx: int) -> np.ndarray:
    onehot = np.zeros(ACTIONS, dtype=np.float32)
    onehot[greedy_idx] = 1.0
    return np.concatenate([np.asarray(state, dtype=np.float32)[:STATE_FEATURES], onehot])


class V4Policy:
    """Loads a v4 checkpoint and selects paths (same call shape as policy_selector.select_dqn_path)."""

    def __init__(self, model_path: str, tau: Optional[float] = None, guard: bool = True):
        ckpt = torch.load(model_path, map_location='cpu', weights_only=False)
        self.net = DuelingQNetwork(state_size=INPUT_SIZE, action_size=ACTIONS)
        self.net.load_state_dict(ckpt['state_dict'])
        self.net.eval()
        self.tau = float(ckpt.get('tau', 0.0) if tau is None else tau)
        self.meta = {k: v for k, v in ckpt.items() if k != 'state_dict'}
        self.model_path = model_path
        self.range = None
        range_path = os.path.splitext(model_path)[0] + '_range.json'
        if guard and os.path.exists(range_path):
            with open(range_path, encoding='utf-8') as f:
                d = json.load(f)
            self.range = (np.asarray(d['min'], dtype=np.float64), np.asarray(d['max'], dtype=np.float64))

    def in_training_range(self, state: Sequence[float], n: int) -> bool:
        """True if all features of the ``n`` existing candidates and the global features were covered in training."""
        if self.range is None:
            return True
        x = np.asarray(state, dtype=np.float64)[:STATE_FEATURES]
        used = np.ones(STATE_FEATURES, dtype=bool)
        for block in range((STATE_FEATURES - 2) // ACTIONS):
            used[ACTIONS * block + n:ACTIONS * (block + 1)] = False
        lo, hi = self.range
        return bool(np.all(((x >= lo - 1e-6) & (x <= hi + 1e-6))[used]))

    def advantages(self, state, greedy_idx: int, n: int) -> np.ndarray:
        with torch.no_grad():
            pred = self.net(torch.from_numpy(build_input(state, greedy_idx)).unsqueeze(0)).numpy()[0]
        rel = pred - pred[greedy_idx]
        rel[n:] = -np.inf
        rel[greedy_idx] = 0.0
        return rel

    def select(self, state_manager: Any, src: int, dst: int, candidate_paths=None,
               demand_mbps: Optional[float] = None) -> Dict[str, Any]:
        paths = [list(p) for p in (candidate_paths or state_manager.get_candidate_paths(src, dst, k=ACTIONS))]
        paths = [p for p in paths if len(p) > 1][:ACTIONS]
        if not paths:
            return {'status': 'no_route', 'path': None, 'action': None}
        greedy_path = state_manager.greedy_min_cost_path(paths, demand_mbps)
        g_idx = paths.index(greedy_path)
        state = state_manager.get_routing_state(src, dst, demand_mbps=demand_mbps)
        rel = self.advantages(state, g_idx, len(paths))
        best = int(np.argmax(rel))
        wants = rel[best] > self.tau
        trusted = self.in_training_range(state, len(paths))
        action = best if wants and trusted else g_idx
        return {'status': 'success', 'path': paths[action], 'action': action, 'greedy_action': g_idx,
                'deviated': action != g_idx, 'guarded': bool(wants and not trusted), 'advantages': [float(x) if np.isfinite(x) else None for x in rel],
                'tau': self.tau, 'state': state}


def default_model_path():
    """The final D3QN: the retrained model (dqn_router_v5.pth, V4_PROTOCOL.md amendment 4) if present, else v4."""
    base = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    v5 = os.path.join(base, 'models', 'dqn_router_v5.pth')
    return v5 if os.path.exists(v5) else os.path.join(base, 'models', 'dqn_router_v4.pth')
