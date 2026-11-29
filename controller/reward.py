"""Single definition of the multi-objective routing cost and reward (EC499).

Both the offline trainer and the live Ryu controller score a routing decision
with :func:`routing_reward`, so the policy is optimised for exactly the
objective it is deployed under.

    cost = w_hops * hops
         + w_delay * end_to_end_delay_ms
         + w_congestion * (u^2 + 12 * max(0, u - threshold)^2)
         + w_jitter * jitter_ms
         + w_loss * packet_loss_pct

where ``u`` is the bottleneck utilisation of the chosen path measured after the
flow has been placed on it (so the flow's own load counts).  The quadratic
barrier above ``threshold`` (70 % by default) makes near-saturated paths
strongly undesirable without a hard discontinuity.

``reward = -REWARD_SCALE * cost`` keeps per-step rewards O(1) so discounted
returns stay in a range the Huber loss handles well.
"""

from __future__ import annotations

from typing import Any, Mapping, Optional

try:
    import config
except ImportError:  # pragma: no cover - config is always importable in-repo
    config = None

REWARD_SCALE = 0.1
BARRIER_GAIN = 12.0


def _weight(source: Any, attr: str, cfg_name: str, default: float) -> float:
    if source is not None and hasattr(source, attr):
        return float(getattr(source, attr))
    return float(getattr(config, cfg_name, default)) if config is not None else float(default)


def routing_cost(metrics: Mapping[str, float], weights_source: Optional[Any] = None) -> float:
    """Multi-objective cost of a path given ``compute_path_metrics`` output.

    ``weights_source`` is any object exposing ``w_hops``/``w_delay``/... and
    ``congestion_barrier_pct`` (normally the StateManager, whose weights the
    dashboard can tune); otherwise the values from ``config`` are used.
    """
    w_hops = _weight(weights_source, "w_hops", "W_HOPS", 0.35)
    w_delay = _weight(weights_source, "w_delay", "W_DELAY", 0.06)
    w_cong = _weight(weights_source, "w_congestion", "W_CONGESTION", 1.0)
    w_jitter = _weight(weights_source, "w_jitter", "W_JITTER", 0.25)
    w_loss = _weight(weights_source, "w_loss", "W_LOSS", 0.50)
    if weights_source is not None and hasattr(weights_source, "congestion_barrier_pct"):
        threshold = float(weights_source.congestion_barrier_pct) / 100.0
    else:
        threshold = float(getattr(config, "CONGESTION_BARRIER_THRESHOLD", 0.70)) if config else 0.70

    u = max(0.0, float(metrics.get("bottleneck_util", 0.0)))
    congestion = u * u + BARRIER_GAIN * max(0.0, u - threshold) ** 2
    return float(
        w_hops * float(metrics.get("hops", 0))
        + w_delay * float(metrics.get("total_delay", 0.0))
        + w_cong * congestion
        + w_jitter * float(metrics.get("jitter", 0.0))
        + w_loss * float(metrics.get("packet_loss", 0.0))
    )


def routing_reward(metrics: Mapping[str, float], weights_source: Optional[Any] = None) -> float:
    """Scaled negative cost used as the RL reward."""
    return -REWARD_SCALE * routing_cost(metrics, weights_source)
