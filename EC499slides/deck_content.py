#!/usr/bin/env python3
"""
Single source of the defense-deck content (EC499).

Every number on the slides is read from the saved result files through
EC499report/report_builder/results_data.py, the same module the thesis uses, so
the slides, the thesis and the README cannot disagree. Both build_slides.py
(handout and defense guide) use this list; the deck itself is built by build_deck.py.

Each slide: {"title", "cat", "img" (file in assets/, optional), "card_title",
"bullets" (list of str), "notes"}.
"""

import json
import os
import shutil
import sys
from pathlib import Path

SLIDES_DIR = Path(__file__).resolve().parent
PROJECT_DIR = SLIDES_DIR.parent
ASSETS_DIR = SLIDES_DIR / "assets"
sys.path.insert(0, str(PROJECT_DIR / "EC499report" / "report_builder"))

import results_data as rd  # noqa: E402

DQN = 'DQN (Ours)'
SHORT = {'OSPF (RFC 2328)': 'OSPF', 'Dijkstra SPF': 'Dijkstra SPF', 'ECMP': 'ECMP',
         'WSP (Widest Path)': 'WSP', 'LLR (Least Loaded)': 'LLR', 'Greedy (Min Cost)': 'Greedy', DQN: 'D3QN (base)'}

# Generated figures copied into assets/ at build time so the deck never shows a stale plot.
GENERATED_FIGURES = [
    'proposal_benchmarks_all_metrics.png', 'proposal_tournament_radar.png', 'routing_cdfs_latency_jitter.png',
    'unseen_topologies_routing_cost.png', 'dqn_te_training_convergence.png', 'ablation_study_bootstrap.png',
    'held_out_topologies_generalization.png', 'optimisation_oracle_gap.png', 'reward_sensitivity_multiseed_surface.png',
    'multiseed_paired_effects.png', 'stress_test_load_balancing.png', 'mininet_measured_trials.png',
    'ha_cluster_failover_summary.png', 'heavy_load_routing_cost.png',
]


def refresh_assets():
    """Copy the current generated figures into assets/ (logs/plots first, then report_artifacts/figures)."""
    ASSETS_DIR.mkdir(exist_ok=True)
    sources = [PROJECT_DIR / 'logs' / 'plots', PROJECT_DIR / 'EC499report' / 'report_artifacts' / 'figures']
    for name in GENERATED_FIGURES:
        for src_dir in sources:
            if (src_dir / name).exists():
                shutil.copy2(src_dir / name, ASSETS_DIR / name)
                break


def _f(x, nd=2):
    return f"{x:.{nd}f}"


def _ha():
    path = PROJECT_DIR / 'logs' / 'ha_controller_failover_results.json'
    if not path.exists():
        return None
    with open(path) as fh:
        ph = json.load(fh).get('phases', {})
    return (ph.get('phase3_failover_1', {}).get('failover_latency_ms'),
            ph.get('phase4_failover_2', {}).get('failover_latency_ms'))


def _held_out_wins():
    """Fabrics on which the held-out model is cheaper than WSP (same 5x5 instances)."""
    d, r = rd._exp('held_out_topologies_results.json'), rd._exp('baseline_reference_results.json')
    if not d or not r or d['metadata']['evaluated_topologies'] != r['metadata']['topologies']:
        return None
    import numpy as np
    ho = np.mean(np.array(d['held_out_raw']['routing_cost']), axis=0)
    wp = np.mean(np.array(r['routing_cost_matrix']['WSP (Widest Path)']), axis=0)
    return int((ho < wp).sum())


def _multiseed_ablation_bullet():
    """Five-seed ablation summary, or None when that study has not been run."""
    d = rd.multiseed_ablation()
    if not d:
        return None
    e = d['three_way_bootstrap_paired_effects'].get('full_d3qn_vs_plain_dqn', {}).get('routing_cost')
    vs = d['variant_summaries']
    n = len(d['metadata']['training_seeds'])
    txt = (f"• Repeated with {n} training seeds per variant: full D3QN {vs['full_d3qn']['routing_cost']['inter_seed_mean']:.2f}"
           f" ± {vs['full_d3qn']['routing_cost']['inter_seed_std']:.2f}, plain DQN "
           f"{vs['plain_dqn']['routing_cost']['inter_seed_mean']:.2f} ± {vs['plain_dqn']['routing_cost']['inter_seed_std']:.2f}")
    if e:
        verdict = ('the full model is cheaper' if e['ci95_low'] > 0 else
                   'plain DQN is cheaper' if e['ci95_high'] < 0 else 'no significant difference')
        txt += f"; 95 % interval of the difference [{e['ci95_low']:.2f}, {e['ci95_high']:.2f}]: {verdict}."
    return txt


def _decision_ms():
    t = rd.TOURNAMENT['decision_time_ms']
    return sum(t[DQN]) / len(t[DQN])



def _all_tests():
    """'141 tests: 71 unit, 54 end-to-end, 16 API' counted from the three suites."""
    import re as _re
    root = PROJECT_DIR / 'EC499tests'
    n = [len(_re.findall(r'^\s*def test_', (root / f).read_text(), _re.M))
         for f in ('test_suite.py', 'test_e2e_opaque_box.py', 'test_challenger2_api_ha.py')]
    return f"{sum(n)} tests: {n[0]} unit, {n[1]} end-to-end, {n[2]} API"


def _final_bullet():
    rows = rd.final_model_table_rows()
    t, r = rd.final_untouched()
    if not rows or not r:
        return "4. A planner-taught final model is described in the thesis."
    h, st = r['gain']['heavy/fabric'], r['gain']['standard/fabric']
    r0 = rows[0]
    return (f"4. D3QN, the final model, learns from a slower look-ahead planner when to override the greedy rule: "
            f"{r0[1]:.2f} on the reference fabrics (Greedy {r0[3]:.2f}, {r0[4]} {r0[5]:.2f}); on its own untouched test "
            f"set it is {h['mean']:.2f} % cheaper than Greedy on heavy traffic (95 % CI {h['ci95'][0]:.2f} to "
            f"{h['ci95'][1]:.2f}) and level on standard traffic ({st['mean']:+.2f} %, CI {st['ci95'][0]:.2f} to "
            f"{st['ci95'][1]:.2f}).")


def final_model_bullets():
    """Handout section on the final D3QN."""
    rows = rd.final_model_table_rows()
    tests = rd.final_tests()
    tr = rd.v4_training() or {}
    tr1 = rd.v4_training('v4') or {}
    t, r = rd.final_untouched()
    if not rows or not r:
        return []
    n_dec = tr.get('data', {}).get('decisions', 0)
    out = [f"A look-ahead planner labelled {n_dec:,} decisions on training topologies with how much cheaper each path is "
           "than Greedy's in the long run; the same dueling network learned this and takes Greedy's path unless "
           "another path's predicted advantage exceeds a threshold chosen on validation data."
           + (f" A first version trained on {tr1['data']['instances']} instances (round 1) was replaced by this one on "
              "validation score, before its test." if rd.final_replaced() and tr1 else '')]

    def g(x):
        return f"{x['mean']:+.2f} % ({x['ci95'][0]:+.2f} to {x['ci95'][1]:+.2f})"
    out.append(f"Own untouched test ({t['name'].lower()}, run once): heavy traffic {g(r['gain']['heavy/fabric'])}, "
               f"{r['verdict']['heavy']}; standard traffic {g(r['gain']['standard/fabric'])}, {r['verdict']['standard']}.")
    prev = [tt for tt in tests if tt['untouched_for'] != 'final' and tt['final']]
    if prev:
        out.append("Test sets 1 and 2 (round 1's untouched tests; final model run afterwards): final D3QN heavy "
                   + ' / '.join(f"{tt['final']['gain']['heavy/fabric']['mean']:+.2f} %" for tt in prev)
                   + ", standard " + ' / '.join(f"{tt['final']['gain']['standard/fabric']['mean']:+.2f} %" for tt in prev)
                   + f" (beats Greedy in {sum(tt['final']['verdict'][w] == 'beats Greedy' for tt in prev for w in ('standard', 'heavy'))} of 4, never worse); "
                   "round 1 standard " + ' / '.join(f"{tt['round1']['gain']['standard/fabric']['mean']:+.2f} %" for tt in prev if tt['round1'])
                   + " (both beat Greedy), heavy level.")
    mf = rd.mininet_final()
    if mf:
        p = mf['pairs']
        tc = p.get(('tree', 'tcp', 'd3qn_final_vs_greedy'), {}).get('throughput_mbps', {})
        tu = p.get(('tree', 'udp', 'd3qn_final_vs_greedy'), {}).get('throughput_mbps', {})
        if tc and tu:
            who = 'final model' if mf['model'] == 'final' else 'round-1 model'
            out.append(f"Mininet ({mf['trials']} trials, {who}): on the Tree, {tc['mean_improvement']:+.1f} Mbps (TCP) "
                       f"and {tu['mean_improvement']:+.1f} Mbps (UDP) against Greedy; its corrections do not transfer to "
                       "the Tree's 30 Mbps bypass links"
                       + (" (the round-1 model did the same)." if mf.get('round1') and mf['model'] == 'final' else "."))
    out.append(rd.final_existing_sentence(latex=False))
    return out


def build_slides_data():
    K = rd.key_numbers()
    base = SHORT[K['best_baseline']]
    ms = rd.MULTISEED
    g0 = ms['summary'].get('gamma=0', {})
    g9 = ms['summary'].get('gamma=0.9', {})
    bt = {a: b for a, b in ms['baselines_test'].items() if a in rd.CLASSICAL}
    gr = ms['baselines_test'].get(rd.GREEDY)
    fab_beat = sum(r['test']['routing_cost'] < min(b['routing_cost'] for b in bt.values()) for r in ms['runs'])
    uns_best = min(b['unseen_routing_cost'] for b in bt.values())
    uns_beat = sum(r['test']['unseen_routing_cost'] < uns_best for r in ms['runs'])
    g_fab_beat = sum(r['test']['routing_cost'] < gr['routing_cost'] for r in ms['runs']) if gr else None
    fresh = rd.fresh_test()
    fg = fresh['workloads']['standard']['fabric']['vs_greedy_pct'] if fresh else None
    vg = K['vs_greedy_pct']
    n_runs = len(ms['runs'])
    fr, ur = K['fab_ratio'], K['unseen_ratio']
    ref = rd.baseline_reference() or {}
    ab = rd.ablation() or {}
    ho = rd.held_out() or {}
    oracle = rd.oracle() or {}
    rs = rd.reward_sensitivity() or {}
    ha = _ha()
    mnp = rd.mininet_phrases()
    hv = rd.heavy_load()

    t = rd.TOURNAMENT
    margins = []
    for i, topo in enumerate(t['topologies']):
        costs = {a: t['routing_cost'][a][i] for a in t['routing_cost']}
        best_a = min(costs, key=lambda a: costs[a])
        if best_a != DQN:
            margins.append(f"{rd._short(topo)} ({SHORT[best_a]} cheaper by "
                           f"{100 * (costs[DQN] - costs[best_a]) / costs[best_a]:.1f}%)")

    gaps = {a: [e['algorithm_comparisons'][a]['optimality_gap_pct'] for e in oracle.values()
                if a in e['algorithm_comparisons']] for a in ('WSP (Widest Path)', 'LLR (Least Loaded)', 'D3QN (Ours)')}
    abl_cost = {k: v['routing_cost']['mean'] for k, v in ab.items() if 'routing_cost' in v}
    ms_sweep = rd.multiseed_sweep()
    if ms_sweep:
        rs_cost = {k: v['routing_cost']['mean'] for k, v in ms_sweep.items()}
        sweep_seeds = len(next(iter(ms_sweep.values()))['seeds_evaluated'])
    else:
        rs_cost = {k: v['metrics']['routing_cost_mean'] for k, v in rs.items() if 'routing_cost_mean' in v.get('metrics', {})}
        sweep_seeds = 1

    slides = [
        {
            "title": "Summary: What Was Built and What It Achieves",
            "cat": "PROJECT OVERVIEW",
            "img": "proposal_benchmarks_all_metrics.png",
            "card_title": "Contributions",
            "bullets": [
                f"1. A Dueling Double DQN path selector (27,269 parameters) inside a Ryu OpenFlow 1.3 controller; "
                f"one routing decision takes about {_f(_decision_ms(), 2)} ms on a CPU.",
                f"2. Trained as a sequential closed-loop MDP: {K['episodes']:,} episodes of {K['flows_per_episode']} flow "
                f"arrivals ({K['decisions']:,} decisions), one shared reward for training, controller and benchmarks.",
                f"3. D3QN (base), the first model: lower mean routing cost than the five classical methods on the reference fabrics "
                f"({_f(K['dqn_cost'])} vs {_f(K['base_cost'])} for {base}) and on {K['unseen_classical_wins']} of "
                f"{K['unseen_count']} unseen meshes; {abs(vg):.1f} % {'above' if vg > 0 else 'below'} a greedy "
                f"minimum-cost rule ({_f(K['greedy_cost'])})"
                + (f" on the original test set and {abs(fg):.1f} % {'above' if fg > 0 else 'below'} it on the fresh one, "
                   "so level with it rather than better." if fg is not None else ", which it does not beat."),
                _final_bullet(),
                "5. Web dashboard, active/standby controller pool, and automated tests "
                f"({_all_tests()}).",
                "6. All results are produced by scripts and stored in logs/; the thesis and these slides read them directly.",
            ],
            "notes": "Summarise the contribution: a learned path selector inside a real SDN controller, trained on "
                     "streams of flows, evaluated against six baselines with held-out and fresh test sets.",
        },
        {
            "title": "Problem: Load-Blind Routing Wastes Capacity",
            "cat": "MOTIVATION",
            "img": "routing_cdfs_latency_jitter.png",
            "card_title": "Why shortest-path routing is not enough",
            "bullets": [
                "• OSPF / Dijkstra send every flow between two switches over the same shortest path, whatever its load.",
                "• ECMP splits only across equal-cost paths and can hash several large flows onto one link.",
                "• Widest-path (WSP) and least-loaded (LLR) routing look at the current snapshot only and ignore "
                "the size of the flow being routed.",
                "• Goal: choose, per flow, the path that keeps a combined cost of hops, delay, jitter, loss and "
                "congestion lowest over a stream of arriving flows.",
            ],
            "notes": "Motivate with the shortest-path failure mode, then explain why the strong heuristics (WSP, "
                     "LLR) are the real competitors.",
        },
        {
            "title": "System Architecture: Closed Control Loop",
            "cat": "ARCHITECTURE",
            "img": "dashboard_topology_telemetry.png",
            "card_title": "From telemetry to flow rules",
            "bullets": [
                "• Ryu controller collects port and flow statistics (OpenFlow 1.3) and keeps the topology graph.",
                "• StateManager builds up to K = 4 loop-free candidate paths per flow (shortest, 2nd shortest, "
                "most edge-disjoint, load-aware) and a 22-feature state.",
                "• The D3QN picks one candidate; invalid actions are masked when fewer than 4 paths exist.",
                "• RoutingModule installs the path as OpenFlow rules; the same reward drives optional online learning.",
            ],
            "notes": "Walk through the loop: measure, describe the candidates, decide, install.",
        },
        {
            "title": "State: 22 Features (5 per Candidate Path + 2 Global)",
            "cat": "METHOD",
            "img": None,
            "card_title": "s = 5K + 2 features, K = 4",
            "bullets": [
                "For each candidate path:",
                "  1. current bottleneck utilisation",
                "  2. projected bottleneck utilisation with this flow's demand added (exposes link capacity)",
                "  3. log-scaled end-to-end delay",
                "  4. hop count",
                "  5. routing cost after placing the flow (the same cost the reward uses)",
                "Global: peak network utilisation and the flow's demand.",
                "• The size of the state does not depend on the number of switches, so one model runs on every topology.",
                "• The projected-utilisation feature is what lets the agent avoid thin links that look idle.",
            ],
            "notes": "Explain each feature and why the projected utilisation matters: a lightly loaded but low "
                     "capacity link becomes congested once the flow is placed.",
        },
        {
            "title": "Reward: One Composite Routing Cost",
            "cat": "METHOD",
            "img": None,
            "card_title": "controller/reward.py",
            "bullets": [
                "cost = w_H·hops + w_D·delay + w_C·(u² + 12·max(0, u − θ)²) + w_J·jitter + w_L·loss",
                "reward = −0.1 × cost, measured after the flow is placed (its own load counts)",
                "Defaults: w_H = 0.35, w_D = 0.06, w_C = 1.0, w_J = 0.25, w_L = 0.50, θ = 0.70",
                "• The quadratic barrier makes near-saturated paths expensive without a hard cut-off.",
                "• The same function scores every algorithm in every benchmark, so comparisons use one objective.",
            ],
            "notes": "Stress that baselines are judged on the same cost; D3QN is not graded on its own reward.",
        },
        {
            "title": "Learning: Dueling Double DQN with Prioritized Replay",
            "cat": "METHOD",
            "img": "dqn_te_training_convergence.png",
            "card_title": "Training procedure",
            "bullets": [
                "• Dueling Q-network with LayerNorm (27,269 parameters); Double-DQN targets with invalid next "
                "actions masked; Polyak target updates; SumTree prioritized replay (float64).",
                f"• Episode = stream of {K['flows_per_episode']} flows; each placed flow holds bandwidth for its "
                "lifetime, so earlier decisions change what later flows see.",
                "• Training mixes the five fabrics and random meshes, with nominal, core-jam and hotspot scenarios.",
                f"• Checkpoint chosen by a validation score (5 fabrics + 5 validation meshes, workload seed 7); "
                f"deployed run: γ = {K['deployed_gamma']:g}, seed {K['deployed_seed']}.",
                f"• Training time: {K['train_time_s']:.0f} s on a CPU.",
            ],
            "notes": "Explain validation versus test: model selection never sees workload seed 42 or the unseen "
                     "meshes.",
        },
        {
            "title": "Evaluation Protocol",
            "cat": "EXPERIMENTS",
            "img": "proposal_tournament_radar.png",
            "card_title": "Same conditions for every algorithm",
            "bullets": [
                "• Baselines: OSPF, Dijkstra SPF, ECMP, widest-shortest path (WSP), least-loaded routing (LLR), "
                "and Greedy: the candidate with the lowest routing cost after placement (D3QN's own objective, one flow at a time).",
                "• Five reference fabrics: Tree, Fat-Tree, Abilene, NSFNET, Spine-Leaf; plus 10 unseen random "
                "meshes (10–20 switches) never used in training or selection.",
                "• Half of the core is jammed at 90 %; 150 flows of 3–7 Mbps arrive every 0.4 s and hold "
                "bandwidth for 15–30 s; every algorithm routes the identical flow stream on its own network copy.",
                "• Test workload seed 42; a fresh test set (seed 2031, meshes 11–20) was fixed before the final "
                "training. Delay and loss come from an analytical M/M/1/K queue model.",
            ],
            "notes": "Make clear these are software-model results; Mininet comes later and is labelled.",
        },
        {
            "title": "Results on the Five Reference Fabrics",
            "cat": "RESULTS",
            "img": "proposal_benchmarks_all_metrics.png",
            "card_title": f"D3QN vs strongest classical method ({base}) and Greedy",
            "bullets": [
                f"• Routing cost: {_f(K['dqn_cost'])} vs {_f(K['base_cost'])} (OSPF {_f(K['ospf_cost'])}).",
                f"• Mean delay: {_f(K['dqn_lat'], 1)} ms vs {_f(K['base_lat'], 1)} ms (OSPF {_f(K['ospf_lat'], 1)} ms).",
                f"• Mean loss: {_f(K['dqn_loss'])} % vs {_f(K['base_loss'])} % (OSPF {_f(K['ospf_loss'])} %).",
                f"• Bottleneck utilisation {_f(K['dqn_util'], 1)} % vs {_f(K['base_util'], 1)} %; "
                f"Jain fairness {_f(K['dqn_jain'], 3)} vs {_f(K['base_jain'], 3)}.",
                f"• Greedy: cost {_f(K['greedy_cost'])}, delay {_f(K['greedy_lat'], 1)} ms, loss {_f(K['greedy_loss'])} %; "
                f"D3QN is {abs(vg):.1f} % {'more expensive' if vg > 0 else 'cheaper'}.",
                f"• Cheapest algorithm per fabric: " + "; ".join(margins) + "." if margins else
                f"• D3QN is cheapest on all {K['topo_count']} fabrics.",
                f"• Normalised score (1.000 = cheapest on every fabric): D3QN {_f(fr[DQN], 3)}, "
                f"Greedy {_f(fr[rd.GREEDY], 3)}, {base} {_f(fr[K['best_baseline']], 3)}.",
            ],
            "notes": "Present the result honestly: better than classical routing on average (not reliably better than WSP), a few percent worse than "
                     "Greedy, which optimises the same cost directly. The tree fabric drives most of the margin.",
        },
        {
            "title": "Generalisation: Ten Unseen Random Meshes",
            "cat": "RESULTS",
            "img": "unseen_topologies_routing_cost.png",
            "card_title": "Never seen in training or model selection",
            "bullets": [
                f"• D3QN is cheaper than every classical method on {K['unseen_classical_wins']} of {K['unseen_count']} "
                f"meshes; Greedy is cheapest on {rd.UNSEEN['summary']['routing_cost_wins'].get(rd.GREEDY, 0)}.",
                f"• Mean cost {_f(K['unseen_dqn_cost'], 3)} vs {_f(K['unseen_base_cost'], 3)} for "
                f"{SHORT[K['unseen_best_base']]} and {_f(K['unseen_greedy_cost'], 3)} for Greedy.",
                f"• Normalised score {_f(ur[DQN], 3)} (1.000 = cheapest on every mesh).",
                "• The meshes come from the same random-graph family as part of the training data: this shows "
                "generalisation to unseen instances, not to arbitrary network classes.",
                *([f"• Fresh test set: {rd.fresh_sentence(latex=False)}"] if fresh else []),
            ],
            "notes": "Emphasise the caveat in the last bullet before the committee raises it.",
        },
        *([{
            "title": "Heavy Flows and Measured-Rate Re-Routing",
            "cat": "RESULTS",
            "img": "heavy_load_routing_cost.png",
            "card_title": f"{hv['flows']} flows of {hv['demand'][0]:g}–{hv['demand'][1]:g} Mbps per fabric",
            "bullets": [
                f"• Mean cost: D3QN {_f(hv['means'][DQN])}, Greedy {_f(hv['means'].get(rd.GREEDY, float('nan')))}, "
                f"best classical {_f(min(v for a, v in hv['means'].items() if a in rd.CLASSICAL))}; "
                f"D3QN lowest on {hv['wins']} of {hv['n']} fabrics.",
                f"• Normalised score {_f(hv['ratios'][DQN], 3)} vs "
                f"{_f(min(v for a, v in hv['ratios'].items() if a != DQN), 3)} for the best other algorithm.",
                "• Training includes flows up to 80 Mbps, and checkpoints are validated on light and heavy "
                "workloads (seed 7); this test uses seed 42.",
                "• In the live controller every policy re-decides a flow once its measured rate is known, "
                "with its own load removed from the current path.",
            ],
            "notes": "Explain why heavy flows matter: packet-level tests carry tens of Mbps per flow.",
        }] if hv else []),
        {
            "title": "Robustness Across Training Seeds",
            "cat": "RESULTS",
            "img": "multiseed_paired_effects.png",
            "card_title": f"{n_runs} independently trained models",
            "bullets": [
                f"• γ = 0: fabric cost {_f(g0.get('routing_cost_mean', float('nan')))} ± "
                f"{_f(g0.get('routing_cost_std', float('nan')))}, unseen {_f(g0.get('unseen_routing_cost_mean', float('nan')), 3)}.",
                f"• γ = 0.9: fabric cost {_f(g9.get('routing_cost_mean', float('nan')))} ± "
                f"{_f(g9.get('routing_cost_std', float('nan')))}, unseen {_f(g9.get('unseen_routing_cost_mean', float('nan')), 3)}.",
                f"• {fab_beat} of {n_runs} models beat the best classical method on the fabrics; {uns_beat} of {n_runs} on "
                f"the unseen meshes; {g_fab_beat} of {n_runs} beat Greedy on the fabrics.",
                "• Selection history (disclosed): validation meshes, heavy flows and, last, the post-placement-cost "
                "feature were added after earlier studies; each earlier study is archived.",
            ],
            "notes": "This slide answers 'did you get lucky with one seed?' and discloses the selection change.",
        },
        {
            "title": "Ablation and Held-Out Topologies",
            "cat": "ANALYSIS",
            "img": "held_out_topologies_generalization.png",
            "card_title": "Same training procedure for every variant",
            "bullets": [
                ("• Ablation cost (5 workload seeds × 5 fabrics): " + ", ".join(
                    f"{n} {_f(abl_cost[k])}" for k, n in [('plain_dqn', 'plain DQN'), ('double_dqn_no_dueling', 'double DQN'),
                                                           ('dueling_double_dqn_no_per', 'dueling DDQN'), ('full_d3qn', 'full D3QN')]
                    if k in abl_cost) + (f"; WSP {_f(ref['WSP (Widest Path)'])}." if ref else "."))
                if abl_cost else "• Ablation results not available.",
                _multiseed_ablation_bullet() or
                ("• With one training seed per variant the paired 95 % intervals do not separate plain DQN from the full "
                 "model, so the dueling/PER extras are not shown to help here"
                 + (f"; all {sum(v < ref['WSP (Widest Path)'] for v in abl_cost.values())} of {len(abl_cost)} variants "
                    "are cheaper than WSP on average." if ref and abl_cost else ".")),
                (f"• Held-out model (never saw the fabrics): cost {_f(ho['routing_cost']['held_out_mean'])} vs "
                 f"{_f(ho['routing_cost']['in_curriculum_mean'])} when trained with them"
                 + (f"; WSP {_f(ref['WSP (Widest Path)'])} on average, but WSP is cheaper on {5 - _held_out_wins()} of 5 "
                    "fabrics (the mean is driven by the high-cost Tree fabric)." if ref and _held_out_wins() is not None else "."))
                if 'routing_cost' in ho else "• Held-out results not available.",
            ],
            "notes": "Be candid: the architectural extras are not shown to matter in this setting; the learned "
                     "policy and the state design do.",
        },
        {
            "title": "Reward Sensitivity and the MILP Reference",
            "cat": "ANALYSIS",
            "img": "reward_sensitivity_multiseed_surface.png",
            "card_title": "How sensitive, how far from optimal",
            "bullets": [
                (f"• Retraining over θ ∈ {{0.6, 0.7, 0.8}} × w_C ∈ {{0.5, 1, 2}}"
                 f"{f' ({sweep_seeds} training seeds per setting)' if sweep_seeds > 1 else ''}: mean cost "
                 f"{_f(min(rs_cost.values()))}–{_f(max(rs_cost.values()))}"
                 + ((f", all below WSP ({_f(ref['WSP (Widest Path)'])})" if max(rs_cost.values()) < ref['WSP (Widest Path)']
                     else f"; WSP costs {_f(ref['WSP (Widest Path)'])}") if ref else "")
                 + "; the defaults were not re-tuned on these results.")
                if rs_cost else "• Sweep results not available.",
                (f"• Exact MILP (HiGHS) minimising peak utilisation on static 20-flow instances: D3QN is "
                 f"{min(gaps['D3QN (Ours)']):.0f}–{max(gaps['D3QN (Ours)']):.0f} % above that optimum, WSP "
                 f"{min(gaps['WSP (Widest Path)']):.0f}–{max(gaps['WSP (Widest Path)']):.0f} %, LLR "
                 f"{min(gaps['LLR (Least Loaded)']):.0f}–{max(gaps['LLR (Least Loaded)']):.0f} %.")
                if gaps['D3QN (Ours)'] else "• Oracle results not available.",
                "• The MILP optimises a different objective (peak utilisation only), so it is a reference point, "
                "not a bound on D3QN's composite cost.",
            ],
            "notes": "Expect a question on the oracle gap: D3QN trades peak utilisation for lower delay and loss.",
        },
        {
            "title": "Packet-Level Mininet Trials" + ("" if mnp['current'] else " (Previous Model Version)"),
            "cat": "EMULATION",
            "img": "mininet_measured_trials.png",
            "card_title": f"{mnp['n']} trials, Tree and Fat-Tree, TCP and UDP",
            "bullets": [
                f"• 2 topologies × 2 protocols × {len(mnp.get('policies') or ['d3qn', 'llr', 'spf'])} policies "
                f"({', '.join(p.upper() if p != 'd3qn' else 'D3QN' for p in (mnp.get('policies') or ['d3qn', 'llr', 'spf']))}) "
                "× 10 replicates on Open vSwitch, "
                "randomized order; paired by replicate with bootstrap 95 % intervals.",
                "• " + mnp['summary'],
                "• TCP retransmissions are not instrumented; ICMP echo loss is a reachability diagnostic, not TCP loss.",
                *([] if mnp['link_specs'] else [
                    "• Caveat: this run assumed 100 Mbps / 2 ms for every link (real: 30–100 Mbps, 2–8 ms); "
                    "the controller now loads the real link parameters and the trials should be repeated."]),
                ("• Measured with the deployed checkpoint (model hash recorded by the run)." if mnp['current'] else
                 "• These trials used a previous model; they must be repeated with the current checkpoint before "
                 "packet-level claims are made for it."),
            ],
            "notes": ("Packet-level results with the current model: present them as supporting evidence and point out "
                      "where least-loaded routing is as good or better." if mnp['current'] else
                      "Do not present these as evidence for the current model."),
        },
        {
            "title": "Controller Availability and Dashboard",
            "cat": "SYSTEM",
            "img": "ha_cluster_failover_summary.png",
            "card_title": "Active/standby pool",
            "bullets": [
                "• Three controller endpoints (primary + 2 standbys); clients fail over to the next healthy one.",
                (f"• Measured client recovery: {ha[0]:.1f} ms after the primary crash, {ha[1]:.1f} ms after a second crash."
                 if ha and ha[0] is not None else "• Failover suite results not available."),
                "• The pool does not replicate controller state and the tests do not measure OpenFlow reconnection "
                "or packet continuity.",
                "• Dashboard: live topology, explainable route predictor (Q-values, per-path cost), fault injection, "
                "and a tournament that reproduces the official benchmark exactly.",
            ],
            "notes": "Show the dashboard live after this slide.",
        },
        {
            "title": "Limitations",
            "cat": "HONEST ASSESSMENT",
            "img": None,
            "card_title": "What the results do not show",
            "bullets": [
                "• Main results come from an analytical queue model, not hardware or packet-level measurement.",
                ("• Packet-level trials cover two topologies on one virtual machine"
                 + "".join(f"; {b} is better on {' and '.join(sorted({x[0] for x in w}))}"
                           for b, w in rd.mininet_losses().items() if w) + "." if mnp['current'] else
                 "• Packet-level trials have not been repeated with the current model."),
                *([] if mnp['link_specs'] else [
                    "• The reported packet trials ran before the controller used the real emulated link sizes."]),
                *([] if ((rd._exp('mininet_measured_trials.json') or {}).get('environment', {})
                         .get('flow_reroute_enabled')) else [
                    "• The reported packet trials predate heavy-flow training and measured-rate re-routing; "
                    "least-loaded routing did better under their UDP load."]),
                "• At most four candidate paths per flow; the agent cannot choose a path outside that set.",
                "• No consistent gain over Greedy, which computes the same cost directly"
                + (f" ({vg:+.1f} % on the original test set, {fg:+.1f} % on the fresh one)" if fg is not None else "")
                + "; the learned policy approximates one-step cost minimisation rather than improving on it.",
                "• Against classical routing the advantage is only on average: no single classical method is best "
                "everywhere, but the best one for a given fabric is often cheaper than D3QN.",
                ("• The ablation shows the dueling and PER components are not what drives the result."
                 if rd.multiseed_ablation() else "• Ablation and reward sweep use one training seed per setting."),
                "• The controller pool is not a replicated, consistent control plane.",
            ],
            "notes": "State the limitations before the committee does.",
        },
        {
            "title": "Conclusion and Future Work",
            "cat": "CONCLUSION",
            "img": "dashboard_upper_panoramic.png",
            "card_title": "Summary",
            "bullets": [
                f"• A learned per-flow path selector beats the five classical methods on average in the closed-loop "
                f"model ({_f(K['dqn_cost'])} vs {_f(K['base_cost'])}) and on {K['unseen_classical_wins']}/"
                f"{K['unseen_count']} unseen meshes, and is level with the Greedy minimum-cost rule "
                f"({vg:+.1f} % on the original test set" + (f", {fg:+.1f} % on the fresh one" if fg is not None else "")
                + ").",
                ("• Next steps: study the packet-level conditions where a simpler policy is as good or better, "
                 if (mnp or {}).get('current') else
                 "• Next steps: rerun the Mininet trials with the current model, ")
                + "give the agent information Greedy cannot use (demand forecasts, flow durations), add more "
                "candidate paths, and test on hardware or larger-scale emulation.",
                "• Thanks to Dr. Suad El-Geder and the Department of Computer Engineering, University of Tripoli.",
                "• Live demo: dashboard at http://127.0.0.1:8080.",
            ],
            "notes": "Close with the result, the main caveat, and invite questions.",
        },
    ]
    return slides


if __name__ == '__main__':
    for i, s in enumerate(build_slides_data(), start=2):
        print(f"--- Slide {i}: {s['title']}")
        for b in s['bullets']:
            print('   ', b)
