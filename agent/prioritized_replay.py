import numpy as np
import random
import torch
import sys
import os

_BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _BASE_DIR not in sys.path:
    sys.path.insert(0, _BASE_DIR)

try:
    import config
except ImportError:
    config = None

class SumTree:
    """
    Binary SumTree data structure for O(log N) prioritized experience sampling.
    Optimized with iterative propagation and retrieval to eliminate Python recursion overhead.
    Leaves store transition priorities p_i.
    Internal nodes store the sum of their child subtrees.

    The tree is kept in float64: internal sums are updated incrementally
    (``+= change``), and float32 accumulates visible drift over the hundreds of
    thousands of priority updates performed during a long training run.
    """
    def __init__(self, capacity):
        capacity = int(capacity)
        if capacity <= 0:
            raise ValueError("SumTree capacity must be positive")
        self.capacity = capacity
        self.tree = np.zeros(2 * capacity - 1, dtype=np.float64)
        self.data = np.full(capacity, None, dtype=object)
        self.write_ptr = 0
        self.n_entries = 0

    def _retrieve(self, idx, s):
        """Iterative binary search traversal down to leaf node."""
        tree = self.tree
        tree_len = len(tree)
        while True:
            left = 2 * idx + 1
            if left >= tree_len:
                break
            if s <= tree[left]:
                idx = left
            else:
                s -= tree[left]
                idx = left + 1
        return idx

    def total(self):
        return self.tree[0]

    def add(self, priority, data):
        idx = self.write_ptr + self.capacity - 1
        self.data[self.write_ptr] = data
        self.update(idx, priority)

        self.write_ptr = (self.write_ptr + 1) % self.capacity
        if self.n_entries < self.capacity:
            self.n_entries += 1

    def update(self, idx, priority):
        change = priority - self.tree[idx]
        self.tree[idx] = priority
        while idx > 0:
            idx = (idx - 1) // 2
            self.tree[idx] += change

    def get(self, s):
        idx = self._retrieve(0, s)
        data_idx = idx - self.capacity + 1
        return idx, self.tree[idx], self.data[data_idx]


class PrioritizedReplayBuffer:
    """
    Proportional Prioritized Experience Replay (PER) Buffer.
    P(i) = p_i^alpha / sum(p_k^alpha)
    w_i = (N * P(i))^(-beta) / max(w_j)
    Optimized with contiguous NumPy arrays for zero-copy PyTorch tensor sampling.
    """
    def __init__(self, capacity=None, alpha=None, beta=None, beta_increment=None, epsilon=0.01, state_size=None,
                 action_size=None):
        cap = capacity if capacity is not None else (config.MEMORY_SIZE if config else 5000)
        self.capacity = cap
        self.state_size = state_size if state_size is not None else (config.STATE_SIZE if config else 10)
        self.alpha = alpha if alpha is not None else (config.PER_ALPHA if config else 0.6)
        self.beta = beta if beta is not None else (config.PER_BETA if config else 0.4)
        self.beta_increment = beta_increment if beta_increment is not None else (config.PER_BETA_INCREMENT if config else 0.001)
        self.epsilon = epsilon
        self.max_priority = 1.0
        self.action_size = int(action_size if action_size is not None else (config.ACTION_SIZE if config else 4))

        self.tree = SumTree(cap)

        # Contiguous NumPy buffers for ultra-fast vectorized tensor conversion
        self.states = np.zeros((cap, self.state_size), dtype=np.float32)
        self.actions = np.zeros(cap, dtype=np.int64)
        self.rewards = np.zeros(cap, dtype=np.float32)
        self.next_states = np.zeros((cap, self.state_size), dtype=np.float32)
        self.dones = np.zeros(cap, dtype=np.float32)
        # Number of valid actions in next_state (actions >= count do not exist and
        # must be excluded from the bootstrap max).
        self.next_counts = np.full(cap, self.action_size, dtype=np.int64)

    def add(self, state, action, reward, next_state, done, next_action_count=None):
        s = np.asarray(state, dtype=np.float32)
        ns = np.asarray(next_state, dtype=np.float32)
        ptr = self.tree.write_ptr

        # Reject mismatched dimensionality instead of silently discarding the
        # stored experience (a wrong-sized state is always a caller bug).
        if s.shape != (self.state_size,) or ns.shape != (self.state_size,):
            raise ValueError(
                f"Transition state shapes {s.shape}/{ns.shape} do not match "
                f"buffer state_size ({self.state_size},)"
            )

        self.states[ptr] = s
        self.actions[ptr] = int(action)
        self.rewards[ptr] = float(reward)
        self.next_states[ptr] = ns
        self.dones[ptr] = float(done)
        count = self.action_size if next_action_count is None else int(next_action_count)
        count = max(1, min(self.action_size, count))
        self.next_counts[ptr] = count

        # Maintain tuple in tree for full backward compatibility
        transition = (s, int(action), float(reward), ns, bool(done), count)
        priority = float(self.max_priority)
        self.tree.add(priority, transition)

    def sample(self, batch_size=32):
        if self.tree.n_entries == 0:
            return [], [], np.array([], dtype=np.float32)

        batch = []
        idxs = []
        priorities = []
        total_p = max(1e-5, float(self.tree.total()))
        segment = total_p / batch_size

        self.beta = min(1.0, self.beta + self.beta_increment)

        offsets = np.arange(batch_size, dtype=np.float64) * segment
        targets = np.minimum(offsets + np.random.uniform(0.0, segment, size=batch_size), total_p)

        for s in targets:
            idx, priority, data = self.tree.get(s)

            # Fallback if unpopulated leaf
            if data is None or isinstance(data, (int, float)):
                rand_idx = random.randint(0, max(0, self.tree.n_entries - 1))
                data = self.tree.data[rand_idx]
                priority = self.max_priority
                idx = rand_idx + self.capacity - 1

            idxs.append(idx)
            priorities.append(priority)
            batch.append(data)

        # Compute Importance Sampling (IS) weights
        sampling_probabilities = np.array(priorities, dtype=np.float32) / total_p
        is_weights = np.power(max(1, self.tree.n_entries) * sampling_probabilities, -self.beta)
        max_w = is_weights.max()
        if max_w > 1e-5:
            is_weights /= max_w
        else:
            is_weights = np.ones_like(is_weights)

        return batch, idxs, is_weights

    def sample_tensors(self, batch_size=32, device='cpu', return_counts=False):
        """Returns a prioritised mini-batch as contiguous PyTorch tensors.

        With ``return_counts=True`` an 8th element is appended: the number of
        valid actions in each next state (for masked Double-DQN targets).
        """
        if self.tree.n_entries == 0:
            return None

        idxs = []
        priorities = []
        data_idxs = []
        total_p = max(1e-5, float(self.tree.total()))
        segment = total_p / batch_size

        self.beta = min(1.0, self.beta + self.beta_increment)

        offsets = np.arange(batch_size, dtype=np.float64) * segment
        targets = np.minimum(offsets + np.random.uniform(0.0, segment, size=batch_size), total_p)

        for s in targets:
            idx, priority, _ = self.tree.get(s)
            d_idx = idx - self.capacity + 1
            if d_idx < 0 or d_idx >= self.tree.n_entries:
                d_idx = random.randint(0, max(0, self.tree.n_entries - 1))
                idx = d_idx + self.capacity - 1
                priority = self.max_priority
            idxs.append(idx)
            priorities.append(priority)
            data_idxs.append(d_idx)

        d_idxs = np.array(data_idxs, dtype=np.int64)
        states = torch.as_tensor(self.states[d_idxs], device=device)
        actions = torch.as_tensor(self.actions[d_idxs], device=device).unsqueeze(1)
        rewards = torch.as_tensor(self.rewards[d_idxs], device=device)
        next_states = torch.as_tensor(self.next_states[d_idxs], device=device)
        dones = torch.as_tensor(self.dones[d_idxs], device=device)

        sampling_probabilities = np.array(priorities, dtype=np.float32) / total_p
        is_weights = np.power(max(1, self.tree.n_entries) * sampling_probabilities, -self.beta)
        max_w = is_weights.max()
        if max_w > 1e-5:
            is_weights /= max_w
        else:
            is_weights = np.ones_like(is_weights)
        weights = torch.as_tensor(is_weights, device=device)

        if return_counts:
            counts = torch.as_tensor(self.next_counts[d_idxs], device=device)
            return states, actions, rewards, next_states, dones, idxs, weights, counts
        return states, actions, rewards, next_states, dones, idxs, weights

    def update_priorities(self, idxs, td_errors):
        priorities = (np.abs(np.asarray(td_errors, dtype=np.float64)) + self.epsilon) ** self.alpha
        max_p = float(np.max(priorities))
        if max_p > self.max_priority:
            self.max_priority = max_p
        for idx, priority in zip(idxs, priorities):
            self.tree.update(idx, priority)

    def __len__(self):
        return self.tree.n_entries

