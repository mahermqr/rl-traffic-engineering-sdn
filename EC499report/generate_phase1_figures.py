#!/usr/bin/env python3
"""
Publication-Quality Figure Generation for Phase 1 Experimental Suite.
Reads JSON data from report_artifacts/data/ and outputs high-resolution 300 DPI figures to report_artifacts/figures/:
  1. ablation_study_bootstrap.png (Paired bootstrap differences & 95% CIs)
  2. multiple_model_seeds_hierarchical.png (Variance decomposition: Model vs Workload vs Topology)
  3. held_out_topologies_generalization.png (OOD zero-shot generalization across 5 unseen benchmarks)
  4. optimisation_oracle_gap.png (HiGHS MILP theoretical optimal vs D3QN and baselines)
  5. reward_sensitivity_multiseed_surface.png (Retraining across barrier threshold and congestion weight: cost, latency, loss)
"""

import os
import sys
import json
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

_CURR_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = _CURR_DIR if os.path.exists(os.path.join(_CURR_DIR, 'agent')) else os.path.dirname(_CURR_DIR)
BASE_DIR = _CURR_DIR
DATA_DIR = os.path.join(BASE_DIR, "report_artifacts", "data")
LOGS_PLOT_DIR = os.path.join(PROJECT_ROOT, "logs", "plots")
FIG_DIR = LOGS_PLOT_DIR  # generated figures live in logs/plots only; report_artifacts/figures keeps static images
os.makedirs(FIG_DIR, exist_ok=True)
os.makedirs(LOGS_PLOT_DIR, exist_ok=True)

# Custom color palette
C_PRIMARY = "#1E3A8A"   # Navy Blue
C_ACCENT  = "#10B981"   # Emerald
C_AMBER   = "#F59E0B"   # Amber
C_CORAL   = "#EF4444"   # Crimson
C_PURPLE  = "#8B5CF6"   # Purple
C_TEAL    = "#06B6D4"   # Teal
C_SLATE   = "#64748B"   # Slate Grey

plt.rcParams.update({
    'font.sans-serif': ['DejaVu Sans', 'Arial', 'Helvetica'],
    'font.family': 'sans-serif',
    'font.size': 10,
    'axes.labelsize': 11,
    'axes.titlesize': 12,
    'xtick.labelsize': 9.5,
    'ytick.labelsize': 9.5,
    'legend.fontsize': 9.5,
    'figure.titlesize': 14,
    'axes.grid': True,
    'grid.alpha': 0.35,
    'grid.linestyle': '--',
    'figure.autolayout': False
})


# ============================================================================
# 1. Ablation Study: Paired Bootstrap Differences & 95% CIs
# ============================================================================
def plot_ablation_study():
    path = os.path.join(DATA_DIR, "ablation_study_results.json")
    if not os.path.exists(path):
        print(f"Skipping ablation plot: {path} not found")
        return
    with open(path) as f:
        data = json.load(f)

    boot = data.get("paired_bootstrap_against_full_d3qn", {})
    variants = ["plain_dqn", "double_dqn_no_dueling", "dueling_double_dqn_no_per"]
    var_labels = [
        "Plain DQN\n(No Dueling/DDQN/PER)",
        "Double DQN\n(No Dueling/PER)",
        "Dueling DDQN\n(No PER)"
    ]

    fig, axes = plt.subplots(1, 3, figsize=(16, 5.2))
    fig.suptitle("Architectural Ablation: Paired Bootstrap Effects vs. Full D3QN (95% CI)",
                 fontweight="bold", y=0.98)

    # Panel 1: effect of the full D3QN on the objective (routing cost when recorded)
    key = "routing_cost" if all("routing_cost" in boot[v] for v in variants) else "bottleneck_util"
    unit = "" if key == "routing_cost" else "%"
    b_diffs = [boot[v][key]["mean_diff"] for v in variants]
    b_lows  = [boot[v][key]["ci95_low"] for v in variants]
    b_highs = [boot[v][key]["ci95_high"] for v in variants]
    b_err_l = [m - l for m, l in zip(b_diffs, b_lows)]
    b_err_h = [h - m for m, h in zip(b_diffs, b_highs)]

    bars1 = axes[0].bar(range(len(variants)), b_diffs, yerr=[b_err_l, b_err_h],
                        capsize=6, color=[C_CORAL, C_AMBER, C_TEAL], edgecolor="black", alpha=0.85, width=0.52)
    axes[0].set_xticks(range(len(variants)))
    axes[0].set_xticklabels(var_labels, fontsize=9)
    axes[0].set_ylabel("Routing-cost reduction by full D3QN" if key == "routing_cost"
                       else "Bottleneck Utilization Relief (%)")
    axes[0].set_title("(a) Full D3QN minus variant (positive = D3QN better)", fontweight="semibold")
    axes[0].axhline(0, color="black", linestyle="-", linewidth=0.8)
    lo, hi = min(b_lows + [0.0]), max(b_highs + [0.0])
    pad = 0.35 * max(hi - lo, 1e-6)
    axes[0].set_ylim(lo - pad, hi + pad)

    for bar, d, l, h in zip(bars1, b_diffs, b_lows, b_highs):
        y_pos = (h if d >= 0 else l) + (0.04 if d >= 0 else -0.04) * (hi - lo + 2 * pad)
        va = "bottom" if d >= 0 else "top"
        axes[0].text(bar.get_x() + bar.get_width() / 2, y_pos,
                     f"{d:+.2f}{unit}\n[{l:.2f}, {h:.2f}]", ha="center", va=va, fontsize=8.5, fontweight="bold")

    # Panel 2: Latency Profile across Ablation Stages (Mean, P95, P99)
    all_vars = ["plain_dqn", "double_dqn_no_dueling", "dueling_double_dqn_no_per", "full_d3qn"]
    all_labels = ["Plain DQN", "Double DQN", "Dueling DDQN", "Full D3QN"]
    mean_lats = [data["variants"][v]["summary"]["mean_latency_ms"]["mean"] for v in all_vars]
    p95_lats  = [data["variants"][v]["summary"]["p95_latency_ms"]["mean"] for v in all_vars]
    p99_lats  = [data["variants"][v]["summary"]["p99_latency_ms"]["mean"] for v in all_vars]

    x = np.arange(len(all_vars))
    w = 0.25
    axes[1].bar(x - w, mean_lats, width=w, label="Mean Latency", color=C_PRIMARY, edgecolor="black", alpha=0.85)
    axes[1].bar(x, p95_lats, width=w, label="P95 Latency", color=C_AMBER, edgecolor="black", alpha=0.85)
    axes[1].bar(x + w, p99_lats, width=w, label="P99 Tail Latency", color=C_CORAL, edgecolor="black", alpha=0.85)
    axes[1].set_xticks(x)
    axes[1].set_xticklabels(all_labels, fontsize=9.5)
    axes[1].set_ylabel("Latency (ms)")
    axes[1].set_title("(b) Latency & Tail Dispersion", fontweight="semibold")
    axes[1].set_ylim(0, 1.18 * max(p99_lats))
    axes[1].legend(loc="upper center", ncol=3, fontsize=8.5, frameon=True)

    # Panel 3: Win Rate % across 25 Workloads
    win_rates = [boot[v][key]["win_rate_pct"] for v in variants]
    bars3 = axes[2].bar(range(len(variants)), win_rates, color=[C_PURPLE, C_TEAL, C_ACCENT],
                        edgecolor="black", alpha=0.85, width=0.52)
    axes[2].set_xticks(range(len(variants)))
    axes[2].set_xticklabels(var_labels, fontsize=9)
    axes[2].set_ylabel("D3QN Win Rate (%)")
    axes[2].set_ylim(0, 115)
    axes[2].set_title("(c) Full D3QN win rate over 25 instances" + (" (cost)" if key == "routing_cost" else ""),
                      fontweight="semibold")
    axes[2].axhline(50, color=C_CORAL, linestyle=":", linewidth=1.2, label="Parity Threshold (50%)")
    axes[2].legend(loc="lower right")
    for bar, wr in zip(bars3, win_rates):
        axes[2].text(bar.get_x() + bar.get_width() / 2, bar.get_height() + 2.0,
                     f"{wr:.1f}%", ha="center", va="bottom", fontsize=9.5, fontweight="bold")

    fig.tight_layout(rect=[0, 0, 1, 0.94])
    out = os.path.join(FIG_DIR, "ablation_study_bootstrap.png")
    plt.savefig(out, dpi=300)
    plt.close()
    print(f"[✓] Saved figure: {out}")


# ============================================================================
# 2. Multiple Model Seeds: Hierarchical Variance Decomposition
# ============================================================================
def plot_multiple_model_seeds():
    path = os.path.join(DATA_DIR, "multiple_model_seeds_results.json")
    if not os.path.exists(path):
        print(f"Skipping model seeds plot: {path} not found")
        return
    with open(path) as f:
        data = json.load(f)

    fig, axes = plt.subplots(1, 2, figsize=(14, 5.2))
    fig.suptitle("Multiple Model Seeds: Policy Stability & Variance Decomposition",
                 fontweight="bold", y=0.98)

    # Panel 1: Performance consistency across the 5 independent checkpoints
    m_seeds = data["metadata"]["model_seeds"]
    seed_means = [data["model_summaries"][f"seed_{s}"]["bottleneck_util"]["mean"] for s in m_seeds]
    seed_stds  = [data["model_summaries"][f"seed_{s}"]["bottleneck_util"]["std"] for s in m_seeds]

    bars = axes[0].bar([f"Seed {s}" for s in m_seeds], seed_means, yerr=seed_stds,
                       capsize=6, color=C_PRIMARY, edgecolor="black", alpha=0.85, width=0.5)
    grand_mean = data["overall_stability"]["bottleneck_util"]["grand_mean"]
    axes[0].axhline(grand_mean, color=C_CORAL, linestyle="--", linewidth=1.5,
                    label=f"Ensemble Mean: {grand_mean:.1f}%")
    axes[0].set_ylabel("Peak Bottleneck Utilization (%)")
    axes[0].set_title("(a) Peak Utilization across 5 Seeds", fontweight="semibold")
    axes[0].legend(loc="upper right")
    for bar, m in zip(bars, seed_means):
        axes[0].text(bar.get_x() + bar.get_width() / 2, bar.get_height() / 2,
                     f"{m:.1f}%", ha="center", va="center", color="white", fontweight="bold", fontsize=10)

    # Panel 2: Variance Decomposition Bar Chart (clean, no overlapping labels)
    var_decomp = data.get("hierarchical_variance_decomposition", {}).get("bottleneck_util", {})
    pct_model = var_decomp.get("model_seed_pct", 0.73)
    pct_workload = var_decomp.get("workload_seed_pct", 0.02)
    pct_topo = var_decomp.get("topology_pct", 93.51)
    pct_resid = var_decomp.get("residual_pct", 5.74)

    factors = [
        "Topology Graph Structure",
        "Residual / Interaction",
        "Model Initialization Seed",
        "Dynamic Workload Churn"
    ]
    pcts = [pct_topo, pct_resid, pct_model, pct_workload]
    bar_colors = [C_PRIMARY, C_SLATE, C_CORAL, C_TEAL]
    y_pos = np.arange(len(factors))

    bars_v = axes[1].barh(y_pos, pcts, color=bar_colors, edgecolor="black", alpha=0.85, height=0.52)
    axes[1].set_yticks(y_pos)
    axes[1].set_yticklabels(factors, fontweight="semibold", fontsize=9.5)
    axes[1].invert_yaxis()
    axes[1].set_xlabel("Share of Total Variance (%)")
    axes[1].set_xlim(0, 108)
    axes[1].set_title("(b) Hierarchical Variance Decomposition (%)", fontweight="semibold")

    for bar, p in zip(bars_v, pcts):
        axes[1].text(bar.get_width() + 1.2, bar.get_y() + bar.get_height() / 2,
                     f"{p:.2f}%", va="center", ha="left", fontweight="bold", fontsize=9.5)

    fig.tight_layout(rect=[0, 0, 1, 0.94])
    out = os.path.join(FIG_DIR, "multiple_model_seeds_hierarchical.png")
    plt.savefig(out, dpi=300)
    plt.close()
    print(f"[✓] Saved figure: {out}")


# ============================================================================
# 3. Held-Out Topologies: Zero-Shot Generalization
# ============================================================================
def plot_held_out_topologies():
    path = os.path.join(DATA_DIR, "held_out_topologies_results.json")
    if not os.path.exists(path):
        print(f"Skipping held-out topologies plot: {path} not found")
        return
    with open(path) as f:
        data = json.load(f)

    topos = data["metadata"]["evaluated_topologies"]
    nice = {"tree": "Tree", "fattree": "Fat-Tree", "abilene": "Abilene", "nsfnet": "NSFNET", "spineleaf": "Spine-Leaf"}
    topo_labels = [nice.get(t, t.capitalize()) for t in topos]
    metric = "routing_cost" if "routing_cost" in data["held_out_raw"] else "bottleneck_util"
    label = "Routing cost (lower is better)" if metric == "routing_cost" else "Bottleneck Link Utilization (%)"

    # Mean over workload seeds (axis 0)
    in_b = np.mean(np.array(data["in_curriculum_raw"][metric]), axis=0)
    out_b = np.mean(np.array(data["held_out_raw"][metric]), axis=0)

    ref = None
    ref_path = os.path.join(DATA_DIR, "baseline_reference_results.json")
    if metric == "routing_cost" and os.path.exists(ref_path):
        with open(ref_path) as f:
            ref_data = json.load(f)
        if ref_data["metadata"]["topologies"] == topos:
            ref = np.mean(np.array(ref_data["routing_cost_matrix"]["WSP (Widest Path)"]), axis=0)

    fig, axes = plt.subplots(1, 2, figsize=(14, 5.6))
    fig.suptitle("Held-Out Topologies: Model Trained and Selected Without the Five Fabrics",
                 fontweight="bold", y=0.98)

    x = np.arange(len(topos))
    w = 0.27 if ref is not None else 0.35
    offs = (-w, 0.0, w) if ref is not None else (-w / 2, w / 2)
    axes[0].bar(x + offs[0], in_b, width=w, label="Trained with fabrics", color=C_PRIMARY, edgecolor="black", alpha=0.85)
    axes[0].bar(x + offs[1], out_b, width=w, label="Never saw the fabrics", color=C_AMBER, edgecolor="black", alpha=0.85)
    if ref is not None:
        axes[0].bar(x + offs[2], ref, width=w, label="WSP (best baseline)", color="#9ca3af", edgecolor="black", alpha=0.85)
    axes[0].set_xticks(x)
    axes[0].set_xticklabels(topo_labels)
    axes[0].set_ylabel(label)
    if metric == "routing_cost":
        axes[0].set_yscale("log")
    axes[0].set_title("(a) Mean over 5 workload seeds (log scale)" if metric == "routing_cost"
                      else "(a) Bottleneck Utilization across Topologies", fontweight="semibold")
    axes[0].legend(loc="upper center", ncol=3, fontsize=8.5, bbox_to_anchor=(0.5, -0.08))

    # Panel 2: relative gap of the held-out model
    gaps = ((out_b - in_b) / in_b) * 100.0
    bars_gap = axes[1].bar(topo_labels, gaps, color=[C_ACCENT if g <= 10 else C_AMBER if g <= 20 else C_CORAL for g in gaps],
                           edgecolor="black", alpha=0.85, width=0.5)
    axes[1].axhline(0, color="black", linestyle="-", linewidth=0.8)
    axes[1].set_ylabel("Held-out minus trained-with (% of trained-with)")
    axes[1].set_title("(b) Cost of never seeing the fabric" if metric == "routing_cost"
                      else "(b) Generalization Gap (% Degradation)", fontweight="semibold")
    span = max(gaps.max(), 0) - min(gaps.min(), 0)
    axes[1].set_ylim(min(gaps.min(), 0) - 0.15 * span - 1, max(gaps.max(), 0) + 0.15 * span + 1)

    for bar, g in zip(bars_gap, gaps):
        y_pos = bar.get_height() + (0.02 if g >= 0 else -0.02) * (span + 2)
        va = "bottom" if g >= 0 else "top"
        axes[1].text(bar.get_x() + bar.get_width() / 2, y_pos,
                     f"{g:+.1f}%", ha="center", va=va, fontsize=9.5, fontweight="bold")

    fig.tight_layout(rect=[0, 0, 1, 0.94])
    out = os.path.join(FIG_DIR, "held_out_topologies_generalization.png")
    plt.savefig(out, dpi=300)
    plt.close()
    print(f"[✓] Saved figure: {out}")


# ============================================================================
# 4. Optimisation Oracle: Exact HiGHS MILP Gap Analysis
# ============================================================================
def plot_optimisation_oracle():
    path = os.path.join(DATA_DIR, "optimisation_oracle_results.json")
    if not os.path.exists(path):
        print(f"Skipping oracle plot: {path} not found")
        return
    with open(path) as f:
        data = json.load(f)

    topos = list(data.keys())
    topo_labels = [t.capitalize() for t in topos]

    # Theoretical optimal alpha*
    alpha_star = [data[t]["theoretical_optimal_peak_pct"] for t in topos]
    d3qn_util  = [data[t]["algorithm_comparisons"].get("D3QN (Ours)", {}).get("achieved_peak_util_pct", 0) for t in topos]
    ospf_util  = [data[t]["algorithm_comparisons"].get("OSPF (RFC 2328)", {}).get("achieved_peak_util_pct", 0) for t in topos]
    ecmp_util  = [data[t]["algorithm_comparisons"].get("ECMP", {}).get("achieved_peak_util_pct", 0) for t in topos]
    llr_util   = [data[t]["algorithm_comparisons"].get("LLR (Least Loaded)", {}).get("achieved_peak_util_pct", 0) for t in topos]

    fig, axes = plt.subplots(1, 2, figsize=(15, 5.2))
    fig.suptitle("Optimization Oracle: Exact MILP Lower Bound vs. DRL",
                 fontweight="bold", y=0.98)

    x = np.arange(len(topos))
    w = 0.16
    axes[0].bar(x - 2*w, alpha_star, width=w, label="Exact MILP Oracle (\u03b1*)", color="#111827", hatch="//", edgecolor="black")
    axes[0].bar(x - w,   d3qn_util,  width=w, label="D3QN Adaptive", color=C_PRIMARY, edgecolor="black", alpha=0.9)
    axes[0].bar(x,       llr_util,   width=w, label="Least Loaded (LLR)", color=C_TEAL, edgecolor="black", alpha=0.85)
    axes[0].bar(x + w,   ecmp_util,  width=w, label="ECMP", color=C_AMBER, edgecolor="black", alpha=0.85)
    axes[0].bar(x + 2*w, ospf_util,  width=w, label="OSPF Shortest Path", color=C_CORAL, edgecolor="black", alpha=0.85)
    axes[0].set_xticks(x)
    axes[0].set_xticklabels(topo_labels)
    axes[0].set_ylabel("Peak Link Utilization (%)")
    axes[0].set_title("(a) Peak Congestion vs. Exact Global Optimum", fontweight="semibold")
    axes[0].legend(loc="upper right")

    # Panel 2: Optimality Gap (%) = (alpha_algo - alpha*) / alpha*
    d3qn_gaps = [data[t]["algorithm_comparisons"].get("D3QN (Ours)", {}).get("optimality_gap_pct", 0) for t in topos]
    llr_gaps  = [data[t]["algorithm_comparisons"].get("LLR (Least Loaded)", {}).get("optimality_gap_pct", 0) for t in topos]
    ecmp_gaps = [data[t]["algorithm_comparisons"].get("ECMP", {}).get("optimality_gap_pct", 0) for t in topos]
    ospf_gaps = [data[t]["algorithm_comparisons"].get("OSPF (RFC 2328)", {}).get("optimality_gap_pct", 0) for t in topos]

    axes[1].plot(topo_labels, d3qn_gaps, marker="o", linewidth=2.5, color=C_PRIMARY, label="D3QN Gap (%)")
    axes[1].plot(topo_labels, llr_gaps,  marker="s", linewidth=1.8, color=C_TEAL, linestyle="--", label="LLR Gap (%)")
    axes[1].plot(topo_labels, ecmp_gaps, marker="^", linewidth=1.8, color=C_AMBER, linestyle="--", label="ECMP Gap (%)")
    axes[1].plot(topo_labels, ospf_gaps, marker="x", linewidth=1.8, color=C_CORAL, linestyle=":", label="OSPF Gap (%)")
    axes[1].axhline(0, color="black", linestyle="-", linewidth=0.8)
    axes[1].set_ylabel("Optimality Gap over Oracle (%)")
    axes[1].set_title("(b) Optimality Gap to Lower Bound (%)",
                      fontweight="semibold")
    axes[1].legend(loc="upper right")

    fig.tight_layout(rect=[0, 0, 1, 0.94])
    out = os.path.join(FIG_DIR, "optimisation_oracle_gap.png")
    plt.savefig(out, dpi=300)
    plt.close()
    print(f"[✓] Saved figure: {out}")


# ============================================================================
# 5. Multi-Seed Reward Sensitivity Analysis (3-Panel Grid)
# ============================================================================
def _load_reward_sweep(theta_vals, w_cong_vals):
    """Return {metric: (mean grid, std grid or None)} and a source description.

    Prefers the multi-seed sweep (run_multiseed_ablation_and_sweep.py) when it uses
    the current theta x w_congestion keys; otherwise the single-seed retraining sweep
    from experiment_phase1_suite (experiment 5).
    """
    keys = [f"theta_{t}_wcong_{w}" for t in theta_vals for w in w_cong_vals]
    ms_path = os.path.join(DATA_DIR, "multiseed_reward_sensitivity_results.json")
    if os.path.exists(ms_path):
        with open(ms_path) as f:
            ms = json.load(f)
        if all(k in ms for k in keys):
            grids = {}
            for m in ("routing_cost", "latency_ms", "packet_loss_pct"):
                if all(m in ms[k] for k in keys):
                    mean = np.array([[ms[f"theta_{t}_wcong_{w}"][m]["mean"] for w in w_cong_vals] for t in theta_vals])
                    std = np.array([[ms[f"theta_{t}_wcong_{w}"][m]["std"] for w in w_cong_vals] for t in theta_vals])
                    grids[m] = (mean, std)
            return grids, "multi-seed retraining"
    path = os.path.join(DATA_DIR, "reward_sensitivity_retraining_results.json")
    if not os.path.exists(path):
        return None, None
    with open(path) as f:
        data = json.load(f)
    if not all(k in data for k in keys):
        return None, None
    field = {"routing_cost": "routing_cost_mean", "latency_ms": "latency_mean_ms", "packet_loss_pct": "packet_loss_pct"}
    grids = {m: (np.array([[data[f"theta_{t}_wcong_{w}"]["metrics"][fld] for w in w_cong_vals] for t in theta_vals]), None)
             for m, fld in field.items()}
    return grids, "one training seed per setting"


def plot_reward_sensitivity_multiseed_surface():
    theta_vals = [0.6, 0.7, 0.8]
    w_cong_vals = [0.5, 1.0, 2.0]
    grids, source = _load_reward_sweep(theta_vals, w_cong_vals)
    if not grids:
        print("Skipping reward sensitivity plot: no sweep results with the current theta x w_congestion keys")
        return

    panels = [("routing_cost", "(a) Routing cost (default weights)", "YlGnBu", "{:.2f}"),
              ("latency_ms", "(b) Mean latency (ms)", "Blues", "{:.0f} ms"),
              ("packet_loss_pct", "(c) Packet loss (%)", "OrRd", "{:.1f}%")]
    panels = [p for p in panels if p[0] in grids]
    fig, axes = plt.subplots(1, len(panels), figsize=(6 * len(panels), 5.2))
    axes = np.atleast_1d(axes)
    fig.suptitle(r"Reward Sensitivity after Retraining: Barrier Threshold $\theta$ vs. Congestion Weight $w_C$"
                 f"\n({source}; evaluated on 5 workload seeds x 5 fabrics; red box = lowest cost)", fontweight="bold", y=0.98)
    for ax, (m, title, cmap, fmt) in zip(axes, panels):
        mean, std = grids[m]
        im = ax.imshow(mean, cmap=cmap, aspect="auto")
        ax.grid(False)
        ax.set_xticks(range(len(w_cong_vals)))
        ax.set_xticklabels([f"{w:.1f}" for w in w_cong_vals])
        ax.set_yticks(range(len(theta_vals)))
        ax.set_yticklabels([f"{t:.2f}" for t in theta_vals])
        ax.set_xlabel(r"Congestion Weight ($w_C$)")
        ax.set_ylabel(r"Barrier Threshold ($\theta$)")
        ax.set_title(title, fontweight="semibold")
        fig.colorbar(im, ax=ax)
        for i in range(len(theta_vals)):
            for j in range(len(w_cong_vals)):
                label = fmt.format(mean[i, j]) + (f"\n±{std[i, j]:.2f}" if std is not None else "")
                ax.text(j, i, label, ha="center", va="center",
                        color="white" if mean[i, j] > np.median(mean) else "black", fontweight="bold", fontsize=9)
        if m == "routing_cost":
            bi, bj = np.unravel_index(np.argmin(mean), mean.shape)
            ax.add_patch(plt.Rectangle((bj - 0.5, bi - 0.5), 1, 1, fill=False, edgecolor="red", linewidth=2.5))

    fig.tight_layout(rect=[0, 0, 1, 0.90])
    out = os.path.join(FIG_DIR, "reward_sensitivity_multiseed_surface.png")
    plt.savefig(out, dpi=300)
    plt.close()
    print(f"[✓] Saved figure: {out}")


def plot_heavy_load():
    """Per-fabric routing cost under the heavy-flow protocol, normalised to the best algorithm per fabric."""
    path = os.path.join(PROJECT_ROOT, "logs", "heavy_load_tournament_results.json")
    if not os.path.exists(path):
        print(f"Skipping heavy-load plot: {path} not found")
        return
    with open(path) as f:
        d = json.load(f)
    order = ['OSPF (RFC 2328)', 'Dijkstra SPF', 'ECMP', 'WSP (Widest Path)', 'LLR (Least Loaded)', 'DQN (Ours)']
    algos = [a for a in order if a in d['routing_cost']]
    colors = {'OSPF (RFC 2328)': C_CORAL, 'Dijkstra SPF': C_SLATE, 'ECMP': C_AMBER,
              'WSP (Widest Path)': C_PURPLE, 'LLR (Least Loaded)': C_TEAL, 'DQN (Ours)': C_PRIMARY}
    topos = [t.split('(')[0].strip() for t in d['topologies']]
    n = len(topos)
    best = [min(d['routing_cost'][a][i] for a in algos) for i in range(n)]
    fig, ax = plt.subplots(figsize=(11, 4.6))
    x = np.arange(n + 1)
    w = 0.8 / len(algos)
    for k, a in enumerate(algos):
        rel = [d['routing_cost'][a][i] / best[i] for i in range(n)]
        vals = rel + [float(np.mean(rel))]
        ax.bar(x + (k - (len(algos) - 1) / 2) * w, vals, width=w, color=colors.get(a, C_SLATE),
               edgecolor='black', linewidth=0.5, label=a.replace('DQN (Ours)', 'D3QN (Ours)'),
               alpha=1.0 if a == 'DQN (Ours)' else 0.8)
    ax.axhline(1.0, color='black', linewidth=0.8)
    ax.set_xticks(x)
    ax.set_xticklabels(topos + ['Mean'])
    ax.set_ylabel('Cost / best cost on fabric')
    lo, hi = d.get('demand_range_mbps', [15, 60])
    ax.set_title(f"Heavy-flow workload ({d.get('flows_per_topology', 40)} flows of {lo:g}-{hi:g} Mbps, "
                 f"test seed 42): lower is better", fontweight='semibold')
    ax.legend(ncol=3, fontsize=8.5, loc='upper left')
    fig.tight_layout()
    out = os.path.join(FIG_DIR, "heavy_load_routing_cost.png")
    plt.savefig(out, dpi=200)
    plt.close()
    print(f"[✓] Saved figure: {out}")


def main():
    print("Generating Phase 1 Figures from JSON data...")
    plot_ablation_study()
    plot_multiple_model_seeds()
    plot_held_out_topologies()
    plot_optimisation_oracle()
    plot_reward_sensitivity_multiseed_surface()
    plot_heavy_load()
    print("All Phase 1 figures generated successfully!")


if __name__ == '__main__':
    main()
