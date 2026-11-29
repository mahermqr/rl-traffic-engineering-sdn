#!/usr/bin/env python3
"""
Regenerate the Results tables in README.md from the saved benchmark JSON files.

Reads logs/routing_tournament_results.json, logs/unseen_topologies_results.json and
logs/multiseed_summary.json, and rewrites the block between the RESULTS markers
(or the RESULTS_PLACEHOLDER line on first use). Numbers are never typed by hand.

Usage:  python scripts/update_readme_results.py
"""

import json
import os
import re

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LOGS = os.path.join(BASE, 'logs')
README = os.path.join(BASE, 'README.md')
START, END = '<!-- RESULTS:START -->', '<!-- RESULTS:END -->'

CLASSICAL = ['OSPF (RFC 2328)', 'Dijkstra SPF', 'ECMP', 'WSP (Widest Path)', 'LLR (Least Loaded)']
ORDER = CLASSICAL + ['Greedy (Min Cost)', 'DQN (Ours)']
SHORT = {'OSPF (RFC 2328)': 'OSPF', 'Dijkstra SPF': 'Dijkstra SPF', 'ECMP': 'ECMP',
         'WSP (Widest Path)': 'WSP', 'LLR (Least Loaded)': 'LLR', 'Greedy (Min Cost)': 'Greedy',
         'DQN (Ours)': '**D3QN (ours)**'}
# (key, header, lower_is_better, format)
METRICS = [('routing_cost', 'Cost ↓', True, '{:.2f}'),
           ('bottleneck_util', 'Bottleneck util % ↓', True, '{:.1f}'),
           ('latency_ms', 'Latency ms ↓', True, '{:.2f}'),
           ('jitter_ms', 'Jitter ms ↓', True, '{:.2f}'),
           ('packet_loss_pct', 'Loss % ↓', True, '{:.3f}'),
           ('jains_fairness', "Jain's fairness ↑", False, '{:.3f}')]


def _load(name):
    with open(os.path.join(LOGS, name)) as f:
        return json.load(f)


def _mean(xs):
    xs = [x for x in xs if x is not None]
    return sum(xs) / len(xs) if xs else float('nan')


def _metric_table(data, title_note):
    algos = [a for a in ORDER if a in data['routing_cost']]
    means = {m: {a: _mean(data[m][a]) for a in algos} for m, *_ in METRICS}
    best = {m: (min if low else max)(means[m].values()) for m, _, low, _ in METRICS}
    lines = [f'| Algorithm | ' + ' | '.join(h for _, h, _, _ in METRICS) + ' |',
             '|---|' + '---:|' * len(METRICS)]
    for a in algos:
        cells = []
        for m, _, _, fmt in METRICS:
            v = fmt.format(means[m][a])
            cells.append(f'**{v}**' if abs(means[m][a] - best[m]) < 1e-9 else v)
        lines.append(f'| {SHORT[a]} | ' + ' | '.join(cells) + ' |')
    return f'{title_note}\n\n' + '\n'.join(lines)


def _per_topology(data, label_fn):
    algos = [a for a in ORDER if a in data['routing_cost']]
    topos = data['topologies']
    lines = ['| Topology | ' + ' | '.join(SHORT[a].strip('*') for a in algos) + ' | Winner |',
             '|---|' + '---:|' * len(algos) + '---|']
    dqn_wins = 0
    for i, t in enumerate(topos):
        vals = {a: data['routing_cost'][a][i] for a in algos}
        win = min(vals, key=lambda a: vals[a])
        dqn_wins += win == 'DQN (Ours)'
        cells = [(f'**{vals[a]:.2f}**' if a == win else f'{vals[a]:.2f}') for a in algos]
        lines.append(f'| {label_fn(t, i)} | ' + ' | '.join(cells) + f' | {SHORT[win].strip("*")} |')
    # Normalised score: every topology counts equally (cost / best cost on that topology).
    ratios = {a: _mean([data['routing_cost'][a][i] / min(data['routing_cost'][b][i] for b in algos)
                        for i in range(len(topos))]) for a in algos}
    best_ratio = min(ratios.values())
    cells = [(f'**{ratios[a]:.3f}**' if ratios[a] == best_ratio else f'{ratios[a]:.3f}') for a in algos]
    lines.append('| *Mean ratio to per-topology best* | ' + ' | '.join(cells) +
                 f' | {SHORT[min(ratios, key=lambda a: ratios[a])].strip("*")} |')
    return '\n'.join(lines), dqn_wins, len(topos)


def _topo_name(t, i):
    if isinstance(t, dict):
        return t.get('name') or t.get('id') or f'topology {i + 1}'
    return str(t)


def build():
    tour = _load('routing_tournament_results.json')
    unseen = _load('unseen_topologies_results.json')
    multi = _load('multiseed_summary.json')
    out = []

    out.append('### 1. Reference fabrics (test workload, seed 42)')
    out.append(_metric_table(tour, 'Mean over the five reference topologies (Tree, Fat-Tree, NSFNet, '
                                   'Spine-Leaf, Abilene); best value per column in bold.'))
    table, wins, n = _per_topology(tour, _topo_name)
    out.append(f'Routing cost per topology (D3QN lowest on **{wins}/{n}**):\n\n{table}')

    out.append('### 2. Unseen random meshes (never seen in training or selection)')
    out.append(_metric_table(unseen, f'Mean over {len(unseen["topologies"])} random meshes '
                                     '(topology seeds 1–10, 10–20 switches, workload seed 42).'))
    table, wins, n = _per_topology(unseen, _topo_name)
    out.append(f'Routing cost per mesh (D3QN lowest on **{wins}/{n}**):\n\n{table}')

    out.append('### 3. Seed robustness (10 independently trained models)')
    base = multi['baselines_test']
    best_base = min((a for a in base if a in CLASSICAL), key=lambda a: base[a]['routing_cost'])
    best_unseen = min((a for a in base if a in CLASSICAL), key=lambda a: base[a].get('unseen_routing_cost') or float('inf'))
    lines = ['| Configuration | n | Fabric cost (mean ± sd) | Unseen-mesh cost (mean ± sd) | Runs beating best classical method (fabric / unseen) |',
             '|---|---:|---:|---:|---:|']
    for key, s in multi['summary'].items():
        g = float(key.split('=')[1])
        runs = [r for r in multi['runs'] if r['gamma'] == g]
        fab_beat = sum(r['test']['routing_cost'] < base[best_base]['routing_cost'] for r in runs)
        uns_beat = sum(r['test']['unseen_routing_cost'] < base[best_unseen]['unseen_routing_cost'] for r in runs)
        lines.append(f'| D3QN, γ = {g:g} | {s["n"]} | {s["routing_cost_mean"]:.2f} ± {s["routing_cost_std"]:.2f} | '
                     f'{s["unseen_routing_cost_mean"]:.3f} ± {s["unseen_routing_cost_std"]:.3f} | '
                     f'{fab_beat}/{len(runs)} / {uns_beat}/{len(runs)} |')
    for a in ORDER:
        if a in base:
            lines.append(f'| {SHORT[a]} | – | {base[a]["routing_cost"]:.2f} | {base[a]["unseen_routing_cost"]:.3f} | – |')
    dep = multi['deployed']
    out.append('\n'.join(lines))
    out.append(f'The deployed checkpoint (`models/dqn_router.pth`) is run γ = {dep["gamma"]:g}, seed {dep["seed"]}, '
               f'chosen by validation score {dep["best_validation_cost"]:.4f} (lower than 1 means cheaper than the best '
               'load-aware heuristic on the validation instances). Test results played no part in choosing it.')

    fresh_path = os.path.join(LOGS, 'fresh_test_results.json')
    if os.path.exists(fresh_path):
        fr = _load('fresh_test_results.json')
        p = fr['protocol']
        out.append(f'### 4. Fresh test set (fixed before the final training, evaluated once)')
        lines = [f'Workload seed {p["workload_seed"]}, unseen meshes {p["mesh_seeds"][0]}–{p["mesh_seeds"][-1]}; '
                 'mean routing cost, lower is better.', '',
                 '| Algorithm | Standard: fabrics | Standard: meshes | Heavy: fabrics | Heavy: meshes |',
                 '|---|---:|---:|---:|---:|']
        names = [a for a in ORDER if a in fr['summary']['standard']] + ['D3QN (deployed)']
        for a in names:
            cells = []
            for w in ('standard', 'heavy'):
                for part, fmt in (('fabric_mean', '{:.2f}'), ('mesh_mean', '{:.3f}')):
                    col = {k: v[part] for k, v in fr['summary'][w].items()}
                    v = col[a]
                    cells.append(f'**{fmt.format(v)}**' if abs(v - min(col.values())) < 1e-9 else fmt.format(v))
            lines.append(f'| {SHORT.get(a, "**" + a + "**")} | ' + ' | '.join(cells) + ' |')
        out.append('\n'.join(lines))

    analysis_path = os.path.join(BASE, 'EC499report', 'report_artifacts', 'data', 'mininet_measured_analysis.json')
    if os.path.exists(analysis_path):
        import sys
        sys.path.insert(0, os.path.join(BASE, 'EC499report', 'report_builder'))
        import results_data as rd
        mnp = rd.mininet_phrases()
        run_id = (rd.mininet() or {}).get('environment', {}).get('run_id', '?')
        out.append('### 5. Packet-level Mininet trials')
        out.append('\n'.join(
            [f'{mnp["n"]} trials (run `{run_id}`, {mnp["version"]}; 2 topologies × TCP/UDP × '
             f'{len(mnp["policies"])} policies × 10 replicates, random order, real emulated link capacities and '
             'delays, measured-rate re-routing on for every policy). Paired by replicate on throughput and UDP loss, '
             '95 % bootstrap intervals:', '']
            + [f'* {s}' for s in rd.mininet_brief()]))
    return '\n\n'.join(out)


def main():
    with open(README) as f:
        text = f.read()
    block = f'{START}\n{build()}\n{END}'
    if START in text:
        text = re.sub(re.escape(START) + r'.*?' + re.escape(END), lambda _: block, text, flags=re.S)
    elif 'RESULTS_PLACEHOLDER' in text:
        text = text.replace('RESULTS_PLACEHOLDER', block, 1)
    else:
        raise SystemExit('README has neither RESULTS markers nor RESULTS_PLACEHOLDER')
    with open(README, 'w') as f:
        f.write(text)
    print('README results updated')


if __name__ == '__main__':
    main()
