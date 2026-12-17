"""Results tables for the report, generated from the saved benchmark JSON files.

Every number quoted in the results chapter comes from here, so the report
cannot drift from the artifacts produced by ``run_benchmarks.py`` and
``train_multiseed.py``.  Regenerate those, then rebuild the report.
"""

import json
import os

PROJECT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))  # project root
LOGS = os.path.join(PROJECT, 'logs')

DQN = 'DQN (Ours)'
GREEDY = 'Greedy (Min Cost)'
# Classical and load-aware routing methods. Greedy (Min Cost) is kept apart: it scores every candidate
# path with the very cost the reward uses and picks the cheapest, so it is the one-step optimum of
# D3QN's own objective rather than a conventional routing method.
CLASSICAL = ['OSPF (RFC 2328)', 'Dijkstra SPF', 'ECMP', 'WSP (Widest Path)', 'LLR (Least Loaded)']
ORDER = CLASSICAL + [GREEDY, DQN]
LABEL = {DQN: 'D3QN (base)'}
TOPO_SHORT = {'tree': 'Tree', 'fat': 'Fat-Tree', 'abilene': 'Abilene', 'nsf': 'NSFNET', 'spine': 'Spine-Leaf'}


def _load(name):
    with open(os.path.join(LOGS, name)) as f:
        return json.load(f)


def _short(topo):
    t = topo.lower()
    for k in ('fat', 'spine', 'abilene', 'nsf', 'tree'):
        if k in t:
            return TOPO_SHORT[k]
    return topo


def _mean(xs):
    return sum(xs) / len(xs)


TOURNAMENT = _load('routing_tournament_results.json')
MULTISEED = _load('multiseed_summary.json')
UNSEEN = _load('unseen_topologies_results.json')
EVAL = _load('evaluation_results.json')

METRICS = [('routing_cost', 'Cost', 2, False), ('bottleneck_util', 'Bottleneck (\\%)', 1, False),
           ('latency_ms', 'Latency (ms)', 1, False), ('jitter_ms', 'Jitter (ms)', 2, False),
           ('packet_loss_pct', 'Loss (\\%)', 2, False), ('jains_fairness', 'Jain', 3, True)]


def _best(values, higher):
    return max(values) if higher else min(values)


def tournament_table():
    d = TOURNAMENT
    algos = [a for a in ORDER if a in d['routing_cost']]
    rows = []
    for t_idx, topo in enumerate(d['topologies']):
        best = {m: _best([d[m][a][t_idx] for a in algos], hi) for m, _, _, hi in METRICS}
        for i, a in enumerate(algos):
            cells = []
            for m, _, nd, _ in METRICS:
                v = d[m][a][t_idx]
                txt = f"{v:.{nd}f}"
                cells.append(f"\\textbf{{{txt}}}" if round(v, nd) == round(best[m], nd) else txt)
            first = f"\\textbf{{{_short(topo)}}}" if i == 0 else ''
            name = LABEL.get(a, a)
            rows.append(f"{first} & {name} & " + ' & '.join(cells) + ' \\\\')
        rows.append('\\midrule')
    # Means over topologies
    means = {m: {a: _mean(d[m][a]) for a in algos} for m, _, _, _ in METRICS}
    for i, a in enumerate(algos):
        cells = []
        for m, _, nd, hi in METRICS:
            v = means[m][a]
            txt = f"{v:.{nd}f}"
            cells.append(f"\\textbf{{{txt}}}" if round(v, nd) == round(_best(list(means[m].values()), hi), nd) else txt)
        first = '\\textbf{Mean}' if i == 0 else ''
        rows.append(f"{first} & {LABEL.get(a, a)} & " + ' & '.join(cells) + ' \\\\')
    header = ' & '.join(f"\\textbf{{{lbl}}}" for _, lbl, _, _ in METRICS)
    return (
        "\\begin{table}[htbp]\n\\centering\n"
        "\\caption{Closed-loop routing tournament on the five reference fabrics (test workload, seed "
        f"{d['metadata'].get('seed')}, {d['metadata'].get('flows_per_topology')} flows per fabric). "
        "Per-flow metrics are measured after the flow is placed. Best value per topology in bold; "
        "lower is better except Jain.}\n"
        "\\label{tab:tournament_results}\n\\scriptsize\n"
        "\\begin{tabularx}{\\textwidth}{l l *{6}{>{\\centering\\arraybackslash}X}}\n\\toprule\n"
        f"\\textbf{{Topology}} & \\textbf{{Algorithm}} & {header} \\\\\n\\midrule\n"
        + '\n'.join(rows) + "\n\\bottomrule\n\\end{tabularx}\n\\end{table}\n"
    )


def multiseed_table():
    s = MULTISEED['summary']
    base = MULTISEED['baselines_test']
    best_base = min(base, key=lambda a: base[a]['routing_cost'])
    cols = [('routing_cost', 'Cost (fabrics)', 2), ('unseen_routing_cost', 'Cost (unseen meshes)', 3),
            ('bottleneck_util', 'Bottleneck (\\%)', 1), ('latency_ms', 'Latency (ms)', 1),
            ('packet_loss_pct', 'Loss (\\%)', 2)]
    rows = []
    for key, entry in s.items():
        cells = []
        for m, _, nd in cols:
            mean = entry['routing_cost_mean'] if m == 'routing_cost' else entry[f'{m}_mean']
            std = entry['routing_cost_std'] if m == 'routing_cost' else entry[f'{m}_std']
            cells.append(f"{mean:.{nd}f} $\\pm$ {std:.{nd}f}")
        g = key.split('=')[1]
        rows.append(f"D3QN, $\\gamma={g}$ (n={entry['n']}) & " + ' & '.join(cells) + ' \\\\')
    best_base = min((a for a in base if a in CLASSICAL), key=lambda a: base[a]['routing_cost'])
    for name, tag in ((best_base, 'best classical'), (GREEDY, None)):
        if name not in base:
            continue
        cells = [f"{base[name][m]:.{nd}f}" if base[name].get(m) is not None else '--' for m, _, nd in cols]
        rows.append(f"{name}{f' ({tag})' if tag else ''} & " + ' & '.join(cells) + ' \\\\')
    header = ' & '.join(f"\\textbf{{{lbl}}}" for _, lbl, _ in cols)
    return (
        "\\begin{table}[htbp]\n\\centering\n"
        "\\caption{Training-seed robustness on the test set: mean $\\pm$ standard deviation over independently trained "
        "models (fabric metrics are means over the five reference fabrics; the unseen column is the mean cost over the "
        "ten unseen test meshes). Checkpoints were selected on the separate validation set.}\n"
        "\\label{tab:multiseed}\n\\scriptsize\n"
        "\\begin{tabularx}{\\textwidth}{p{3.6cm} *{5}{>{\\centering\\arraybackslash}X}}\n\\toprule\n"
        f"\\textbf{{Configuration}} & {header} \\\\\n\\midrule\n" + '\n'.join(rows) +
        "\n\\bottomrule\n\\end{tabularx}\n\\end{table}\n"
    )


def unseen_table():
    sm = UNSEEN['summary']
    algos = [a for a in ORDER if a in sm['means']['routing_cost']]
    rows = []
    best_cost = min(sm['means']['routing_cost'][a] for a in algos)
    for a in algos:
        c = sm['means']['routing_cost'][a]
        txt = f"{c:.3f}"
        txt = f"\\textbf{{{txt}}}" if round(c, 3) == round(best_cost, 3) else txt
        rows.append(f"{LABEL.get(a, a)} & {txt} & {sm['means']['bottleneck_util'][a]:.1f} & "
                    f"{sm['means']['latency_ms'][a]:.1f} & {sm['means']['packet_loss_pct'][a]:.2f} & "
                    f"{sm['routing_cost_wins'][a]} \\\\")
    return (
        "\\begin{table}[htbp]\n\\centering\n"
        f"\\caption{{Unseen random meshes ({sm['topology_count']} graphs, 10--20 nodes, topology seeds disjoint "
        "from training). Same closed-loop protocol as Table~\\ref{tab:tournament_results}; "
        "``Wins'' counts graphs on which the algorithm has the lowest routing cost.}\n"
        "\\label{tab:unseen}\n\\scriptsize\n"
        "\\begin{tabularx}{\\textwidth}{l *{5}{>{\\centering\\arraybackslash}X}}\n\\toprule\n"
        "\\textbf{Algorithm} & \\textbf{Cost} & \\textbf{Bottleneck (\\%)} & \\textbf{Latency (ms)} & "
        "\\textbf{Loss (\\%)} & \\textbf{Wins} \\\\\n\\midrule\n" + '\n'.join(rows) +
        "\n\\bottomrule\n\\end{tabularx}\n\\end{table}\n"
    )


def heavy_load():
    """Heavy-flow protocol on the five fabrics (test seed 42), or None if it has not been run."""
    path = os.path.join(LOGS, 'heavy_load_tournament_results.json')
    if not os.path.exists(path):
        return None
    d = _load('heavy_load_tournament_results.json')
    algos = [a for a in ORDER if a in d['routing_cost']]
    n = len(d['topologies'])
    means = {a: _mean(d['routing_cost'][a]) for a in algos}
    best_base = min((a for a in algos if a != DQN), key=lambda a: means[a])
    wins = sum(1 for i in range(n) if d['routing_cost'][DQN][i] <= min(d['routing_cost'][a][i] for a in algos))
    return {'data': d, 'algos': algos, 'means': means, 'best_base': best_base, 'wins': wins, 'n': n,
            'ratios': normalised_ratios(d), 'demand': d.get('demand_range_mbps', [15, 60]),
            'flows': d.get('flows_per_topology', 40)}


def heavy_sentence():
    """One data-driven sentence on the heavy-flow protocol for the abstract/conclusion ('' if not run)."""
    h = heavy_load()
    if not h:
        return ''
    lo, hi = h['demand']
    m = h['means']
    cb = min((a for a in CLASSICAL if a in m), key=lambda a: m[a])
    s = (f"With {h['flows']} heavy flows of {lo:g}--{hi:g}~Mbps per topology its mean cost is {m[DQN]:.1f}, "
         f"against {m[cb]:.1f} for the best classical method ({LABEL.get(cb, cb)})")
    if GREEDY in m:
        s += f" and {m[GREEDY]:.1f} for Greedy"
    return s + "."


def heavy_table():
    h = heavy_load()
    if not h:
        return ''
    d, algos = h['data'], h['algos']
    head = ' & '.join(_short(t) for t in d['topologies'])
    rows = []
    for a in algos:
        cells = []
        for i in range(h['n']):
            v = d['routing_cost'][a][i]
            best = min(d['routing_cost'][b][i] for b in algos)
            cells.append(f"\\textbf{{{v:.2f}}}" if round(v, 2) == round(best, 2) else f"{v:.2f}")
        m = h['means'][a]
        mb = min(h['means'].values())
        r = h['ratios'][a]
        rb = min(h['ratios'].values())
        cells.append(f"\\textbf{{{m:.2f}}}" if round(m, 2) == round(mb, 2) else f"{m:.2f}")
        cells.append(f"\\textbf{{{r:.3f}}}" if round(r, 3) == round(rb, 3) else f"{r:.3f}")
        rows.append(f"{LABEL.get(a, a)} & " + ' & '.join(cells) + ' \\\\')
    return ('\\begin{table}[htbp]\n\\centering\n\\caption{Heavy-flow workload: composite routing cost per fabric '
            '(test seed 42; lower is better). Ratio = mean of cost / best cost per fabric.}\n'
            '\\label{tab:heavy_load}\n\\footnotesize\n\\setlength{\\tabcolsep}{4pt}\n'
            '\\begin{tabular}{l' + 'r' * (h['n'] + 2) + '}\n\\toprule\n'
            f"Algorithm & {head} & Mean & Ratio \\\\\n\\midrule\n" + '\n'.join(rows)
            + '\n\\bottomrule\n\\end{tabular}\n\\end{table}\n')


def normalised_ratios(d):
    """Mean over topologies of cost / best cost on that topology (every topology weighs equally)."""
    algos = [a for a in ORDER if a in d['routing_cost']]
    n = len(d['topologies'])
    return {a: sum(d['routing_cost'][a][i] / min(d['routing_cost'][b][i] for b in algos)
                   for i in range(n)) / n for a in algos}


def _pct(a, b):
    """Relative difference of a to b in percent (negative = a is lower)."""
    return 100.0 * (a - b) / b


def key_numbers():
    """Headline numbers. ``best_baseline`` is the best *classical* method; Greedy is reported apart."""
    d = TOURNAMENT
    algos = [a for a in ORDER if a in d['routing_cost']]
    means = {m: {a: _mean(d[m][a]) for a in algos} for m, _, _, _ in METRICS}
    classical = [a for a in CLASSICAL if a in algos]
    best_base = min(classical, key=lambda a: means['routing_cost'][a])
    wins = 0
    lost_topos = []
    for i, topo in enumerate(d['topologies']):
        best = min(d['routing_cost'][a][i] for a in algos)
        if d['routing_cost'][DQN][i] == best:
            wins += 1
        else:
            lost_topos.append(_short(topo))
    greedy_topo_wins = sum(1 for i in range(len(d['topologies']))
                           if GREEDY in algos and d['routing_cost'][DQN][i] <= d['routing_cost'][GREEDY][i])
    dep = MULTISEED['deployed']
    fab_r, uns_r = normalised_ratios(d), normalised_ratios(UNSEEN)
    if not means['routing_cost'][DQN] < means['routing_cost'][best_base]:
        raise RuntimeError(
            "The report text states that D3QN has a lower mean routing cost than every classical baseline, but the "
            f"saved tournament says {best_base} is lower. Revise the abstract/conclusion before building.")
    um = UNSEEN['summary']['means']['routing_cost']
    unseen_classical = min((a for a in CLASSICAL if a in um), key=lambda a: um[a])
    g = GREEDY if GREEDY in algos else None
    ud = UNSEEN['routing_cost'] if 'routing_cost' in UNSEEN else None

    def _beats_classical(data):
        if not data:
            return None
        n = len(next(iter(data.values())))
        return sum(1 for i in range(n) if data[DQN][i] < min(data[a][i] for a in CLASSICAL if a in data))
    return {
        'topo_classical_wins': _beats_classical(d['routing_cost']),
        'unseen_classical_wins': _beats_classical(ud),
        'best_baseline': best_base,
        'dqn_cost': means['routing_cost'][DQN], 'base_cost': means['routing_cost'][best_base],
        'ospf_cost': means['routing_cost']['OSPF (RFC 2328)'],
        'dqn_lat': means['latency_ms'][DQN], 'base_lat': means['latency_ms'][best_base],
        'ospf_lat': means['latency_ms']['OSPF (RFC 2328)'],
        'dqn_loss': means['packet_loss_pct'][DQN], 'base_loss': means['packet_loss_pct'][best_base],
        'ospf_loss': means['packet_loss_pct']['OSPF (RFC 2328)'],
        'dqn_util': means['bottleneck_util'][DQN], 'base_util': means['bottleneck_util'][best_base],
        'dqn_jit': means['jitter_ms'][DQN], 'base_jit': means['jitter_ms'][best_base],
        'dqn_jain': means['jains_fairness'][DQN], 'base_jain': means['jains_fairness'][best_base],
        'vs_base_pct': _pct(means['routing_cost'][DQN], means['routing_cost'][best_base]),
        'greedy_cost': means['routing_cost'][g] if g else None,
        'greedy_lat': means['latency_ms'][g] if g else None,
        'greedy_loss': means['packet_loss_pct'][g] if g else None,
        'vs_greedy_pct': _pct(means['routing_cost'][DQN], means['routing_cost'][g]) if g else None,
        'greedy_topo_wins': greedy_topo_wins,
        'topo_wins': wins, 'topo_count': len(d['topologies']), 'lost_topos': lost_topos,
        'unseen_wins': UNSEEN['summary']['routing_cost_wins'][DQN],
        'unseen_count': UNSEEN['summary']['topology_count'],
        'unseen_best_base': unseen_classical,
        'unseen_dqn_cost': um[DQN],
        'unseen_base_cost': um[unseen_classical],
        'unseen_greedy_cost': um.get(GREEDY),
        'fab_ratio': fab_r, 'unseen_ratio': uns_r,
        'deployed_gamma': dep['gamma'], 'deployed_seed': dep['seed'],
        'episodes': EVAL['total_episodes'], 'flows_per_episode': EVAL['flows_per_episode'],
        'decisions': EVAL['total_decisions'], 'train_time_s': EVAL['training_time_seconds'],
        'multiseed': MULTISEED['summary'],
    }


def fresh_test():
    """Fresh test set fixed before v3 training (evaluate_fresh_test.py), or None if not run.

    Returns, per workload ('standard', 'heavy'), the mean cost of the deployed model, of every trained
    gamma=0 model (mean and spread), of Greedy and of the best classical method, on fabrics and meshes.
    """
    path = os.path.join(LOGS, 'fresh_test_results.json')
    if not os.path.exists(path):
        return None
    d = _load('fresh_test_results.json')
    out = {'protocol': d['protocol'], 'deployed': d['deployed'], 'workloads': {}}
    g0 = [r for r in d['runs'] if r['gamma'] == d['deployed']['gamma']]
    for w, row in d['summary'].items():
        entry = {}
        for part in ('fabric', 'mesh'):
            key = f'{part}_mean'
            classical = {a: v[key] for a, v in row.items() if a in CLASSICAL}
            cb = min(classical, key=classical.get)
            runs = [r[f'{part}_mean_cost'][w] for r in g0]
            dq = row['D3QN (deployed)'][key]
            gr = row[GREEDY][key] if GREEDY in row else None
            entry[part] = {'dqn': dq, 'greedy': gr, 'classical_best': cb, 'classical_cost': classical[cb],
                           'runs_mean': _mean(runs), 'runs_min': min(runs), 'runs_max': max(runs),
                           'runs_n': len(runs),
                           'runs_below_greedy': sum(1 for x in runs if gr is not None and x < gr),
                           'vs_classical_pct': _pct(dq, classical[cb]),
                           'vs_greedy_pct': _pct(dq, gr) if gr else None,
                           'all': {a: v[key] for a, v in row.items()}}
        out['workloads'][w] = entry
    return out


def fresh_table():
    """LaTeX table for the fresh test set ('' if it has not been run)."""
    f = fresh_test()
    if not f:
        return ''
    d = _load('fresh_test_results.json')
    names = [a for a in CLASSICAL + [GREEDY] if a in d['summary']['standard']] + ['D3QN (deployed)']
    rows = []
    for a in names:
        cells = []
        for w in ('standard', 'heavy'):
            for part in ('fabric', 'mesh'):
                vals = f['workloads'][w][part]['all']
                v, best = vals[a], min(vals.values())
                txt = f"{v:.2f}" if part == 'fabric' else f"{v:.3f}"
                cells.append(f"\\textbf{{{txt}}}" if abs(v - best) < 1e-9 else txt)
        rows.append(f"{LABEL.get(a, a)} & " + ' & '.join(cells) + ' \\\\')
    st, hv = f['workloads']['standard'], f['workloads']['heavy']
    rows.append('\\midrule')
    rows.append(f"D3QN, all {st['fabric']['runs_n']} $\\gamma={f['deployed']['gamma']:g}$ models (mean) & "
                + ' & '.join(f"{x['runs_mean']:.2f}" if i % 2 == 0 else f"{x['runs_mean']:.3f}"
                             for i, x in enumerate([st['fabric'], st['mesh'], hv['fabric'], hv['mesh']])) + ' \\\\')
    p = f['protocol']
    return ('\\begin{table}[htbp]\n\\centering\n'
            f"\\caption{{Fresh test set, fixed before the final models were trained and evaluated once (workload seed "
            f"{p['workload_seed']}, unseen mesh seeds {p['mesh_seeds'][0]}--{p['mesh_seeds'][-1]}). Mean routing cost; "
            "lower is better; best per column in bold.}\n"
            '\\label{tab:fresh_test}\n\\footnotesize\n'
            '\\begin{tabular}{l rr rr}\n\\toprule\n'
            ' & \\multicolumn{2}{c}{Standard workload} & \\multicolumn{2}{c}{Heavy workload} \\\\\n'
            'Algorithm & Fabrics & Meshes & Fabrics & Meshes \\\\\n\\midrule\n' + '\n'.join(rows)
            + '\n\\bottomrule\n\\end{tabular}\n\\end{table}\n')


def _rel(pct, tie=1.0):
    """'x% lower' / 'x% higher' / 'about the same' from a signed percentage."""
    if abs(pct) < tie:
        return 'about the same as'
    return f"{abs(pct):.1f}\\% {'lower' if pct < 0 else 'higher'} than"


def per_fabric_classical(latex=True):
    """Per fabric: the best classical method and whether D3QN beats it (no single method is best everywhere)."""
    d = TOURNAMENT
    parts, beaten = [], 0
    for i, topo in enumerate(d['topologies']):
        cls = {a: d['routing_cost'][a][i] for a in CLASSICAL if a in d['routing_cost']}
        b = min(cls, key=cls.get)
        dq = d['routing_cost'][DQN][i]
        if dq < cls[b] - 1e-9:
            beaten += 1
        rel = _pct(dq, cls[b])
        parts.append(f"{_short(topo)}: {b.split(' (')[0]}, D3QN {'+' if rel >= 0 else '−'}{abs(rel):.1f}%")
    n = len(d['topologies'])
    s = (f"No single classical method is best on every fabric (best classical method per fabric, and D3QN's cost "
         f"relative to that method: "
         + "; ".join(parts) + f"), so D3QN's mean is lower than each method's mean although the best classical "
         f"method for a given fabric beats it on {n - beaten} of {n} fabrics.")
    return s.replace('%', '\\%').replace('−', '$-$') if latex else s


def greedy_sentence(latex=True):
    """How D3QN compares with Greedy (Min Cost) on the main test tournament ('' if Greedy was not run)."""
    K = key_numbers()
    if K['greedy_cost'] is None:
        return ''
    pct = K['vs_greedy_pct']
    d = TOURNAMENT
    le = [_short(t) for i, t in enumerate(d['topologies'])
          if d['routing_cost'][DQN][i] <= d['routing_cost'][GREEDY][i] + 1e-9]
    s = (f"A greedy baseline that computes the same routing cost for every candidate path and takes the cheapest "
         f"is a harder reference: D3QN's mean cost is {_rel(pct)} Greedy's {K['greedy_cost']:.2f}, and D3QN is at least as "
         f"cheap as Greedy on {len(le)} of {K['topo_count']} fabrics" + (f" ({', '.join(le)})" if le else '') + ", so the learned policy "
         + ("matches one-step cost minimisation but does not beat it." if abs(pct) < 1 else
            "comes close to one-step cost minimisation but does not reach it." if pct > 0 else
            "improves on one-step cost minimisation."))
    return s if latex else s.replace('\\%', '%')


def fresh_sentence(latex=True):
    """One sentence on the fresh test set ('' if it has not been run)."""
    f = fresh_test()
    if not f:
        return ''
    st = f['workloads']['standard']
    fab, mesh = st['fabric'], st['mesh']
    s = (f"On a fresh test set fixed before the final models were trained (workload seed "
         f"{f['protocol']['workload_seed']}, ten new random meshes), the deployed model's cost is "
         f"{_rel(fab['vs_classical_pct'])} the best classical method on the fabrics and {_rel(mesh['vs_classical_pct'])} "
         f"it on the meshes, and {_rel(fab['vs_greedy_pct'])} Greedy on the fabrics and {_rel(mesh['vs_greedy_pct'])} "
         f"it on the meshes")
    s += (f" ({fab['runs_below_greedy']} of {fab['runs_n']} and {mesh['runs_below_greedy']} of {mesh['runs_n']} "
          f"trained models with the deployed discount factor are cheaper than Greedy there).")
    hv = f['workloads'].get('heavy')
    if hv:
        s += (f" With heavy flows it is {_rel(hv['fabric']['vs_greedy_pct'])} Greedy on the fabrics and "
              f"{_rel(hv['mesh']['vs_greedy_pct'])} it on the meshes.")
    old = key_numbers().get('vs_greedy_pct')
    if old is not None and (old > 0) != (fab['vs_greedy_pct'] > 0):
        s += (" Because the sign of the fabric difference from Greedy changes between the two test sets, the evidence "
              "is that D3QN and Greedy are close, not that either one is consistently cheaper.")
    return s if latex else s.replace('\\%', '%')


# ---------------------------------------------------------------------------
# Experiment-suite artifacts (EC499report/report_artifacts/data)
# ---------------------------------------------------------------------------
EXP_DATA = os.path.join(PROJECT, 'EC499report', 'report_artifacts', 'data')


def _exp(name):
    path = os.path.join(EXP_DATA, name)
    if not os.path.exists(path):
        return None
    with open(path) as f:
        return json.load(f)


def test_count():
    """Number of test methods in the main suite (counted from the source)."""
    with open(os.path.join(PROJECT, 'EC499tests', 'test_suite.py')) as f:
        return sum(1 for line in f if line.lstrip().startswith('def test_'))


def p99_latency():
    raw = TOURNAMENT['raw_samples']['latency_ms']
    import numpy as np
    return {a: float(np.percentile(v, 99)) for a, v in raw.items() if v}


def workload_bootstrap():
    """Pure D3QN vs every baseline over 5 workload seeds x 5 fabrics (evaluate_multiseed.py)."""
    d = _exp('multiseed_statistical_results.json')
    if not d:
        return None
    return {'effects': d['pure_dqn_paired_effects'], 'policy_mode': d['policy_mode_ablation'],
            'summary': d['algorithm_summary'], 'n': d['methodology']['paired_topology_seed_observations']}


def variance_decomposition():
    d = _exp('multiple_model_seeds_results.json')
    return d['hierarchical_variance_decomposition'] if d else None


def ablation():
    d = _exp('ablation_study_results.json')
    if not d:
        return None
    return {k: v['summary'] for k, v in d['variants'].items()}


def oracle():
    return _exp('optimisation_oracle_results.json')


def foresight():
    """Foresight headroom over Greedy (EC499tests/evaluate_foresight_headroom.py)."""
    return _exp('foresight_headroom_results.json')


def v4_results():
    """Final v4 evaluation on the untouched v4 test set (EC499tests/evaluate_v4_test.py), if it has been run."""
    path = os.path.join(LOGS, 'v4_test_results.json')
    if not os.path.exists(path):
        return None
    with open(path) as f:
        return json.load(f)


def strong_planner_dev():
    """Variance-reduced sampled-future planner on development seeds (EC499tests/dev_strong_rollout_check.py)."""
    path = os.path.join(LOGS, 'v4_dev', 'strong_rollout_check.json')
    if not os.path.exists(path):
        return None
    with open(path) as f:
        return json.load(f)


def _pct_sign(latex):
    return '\\%' if latex else '%'


def consistency_lists():
    """(reliably beaten, not distinguishable, n) for routing cost over the paired seed-fabric cases."""
    d = _exp('multiseed_statistical_results.json')
    if not d:
        return [], [], 0
    rc = {b.split(' (')[0]: v['routing_cost'] for b, v in d['pure_dqn_paired_effects'].items() if 'routing_cost' in v}
    return ([b for b, e in rc.items() if e['ci95_low'] > 0],
            [b for b, e in rc.items() if e['ci95_low'] <= 0 <= e['ci95_high']],
            d['methodology']['paired_topology_seed_observations'])


def join_names(xs):
    xs = list(xs)
    return '' if not xs else xs[0] if len(xs) == 1 else ', '.join(xs[:-1]) + ' and ' + xs[-1]


def consistency_sentence(latex=True):
    """Which classical baselines the paired 25-case routing-cost intervals reliably favour D3QN over."""
    d = _exp('multiseed_statistical_results.json')
    if not d:
        return ''
    eff = d['pure_dqn_paired_effects']
    rc = {b.split(' (')[0]: v['routing_cost'] for b, v in eff.items() if 'routing_cost' in v}
    clear = [b for b, e in rc.items() if e['ci95_low'] > 0]
    unclear = [b for b, e in rc.items() if e['ci95_low'] <= 0 <= e['ci95_high']]

    def j(xs):
        return xs[0] if len(xs) == 1 else ', '.join(xs[:-1]) + ' and ' + xs[-1]
    n = d['methodology']['paired_topology_seed_observations']
    return (f"Over {n} paired seed{'--' if latex else '–'}fabric cases the cost advantage is reliable against {j(clear)}, "
            f"but the 95{_pct_sign(latex)} intervals against {j(unclear)} include zero.")


def _cheaper(g, P):
    """Phrase a gain over Greedy (positive = cheaper) as 'x% cheaper' / 'x% dearer'."""
    return f"{abs(g):.1f}{P} {'cheaper' if g >= 0 else 'dearer'}"


def _sp_clause(P):
    """', while a variance-reduced planner ... is x% cheaper ...' when the development check exists."""
    sp = strong_planner_dev()
    if not sp:
        return ''
    s, h = sp['summary']['standard'], sp['summary']['heavy']
    return (f"; a variance-reduced planner (32 shared futures, 75-flow horizon; development seeds) is "
            f"{_cheaper(s['mean_gain_pct'], P)} on standard flows (95{P} interval {s['ci95'][0]:.1f} to {s['ci95'][1]:.1f}) "
            f"and {_cheaper(h['mean_gain_pct'], P)} on heavy flows (interval {h['ci95'][0]:.1f} to {h['ci95'][1]:.1f})")


def foresight_abstract(latex=True):
    """One-sentence version of the foresight analysis for the abstract (empty when it has not been run)."""
    fs = foresight()
    if not fs:
        return ''
    st, hv = fs['summary']['standard'], fs['summary']['heavy']
    P = _pct_sign(latex)
    c_s, c_h = st['rollout_gain_over_greedy_pct']['mean'], hv['rollout_gain_over_greedy_pct']['mean']
    p_s, p_h = st['planner_gain_over_greedy_pct']['mean'], hv['planner_gain_over_greedy_pct']['mean']
    t_s, t_h = (st['test_model_planner_gain_over_greedy_pct']['mean'],
                hv['test_model_planner_gain_over_greedy_pct']['mean'])
    return (f"A rollout analysis finds that routing with perfect knowledge of the future flows would be "
            f"{_cheaper(c_s, P)} than Greedy (standard flows) and {_cheaper(c_h, P)} (heavy flows); a planner that "
            f"imagines the future from the agent's training traffic is {_cheaper(p_s, P)} and {_cheaper(p_h, P)}, and "
            f"one that uses the test traffic distribution is {_cheaper(t_s, P)} and {_cheaper(t_h, P)}"
            + (_sp_clause(P) or ", so no realisable policy tested here beats Greedy under random flow arrivals") + ".")


def foresight_sentence(latex=True):
    """One-paragraph reading of the foresight-headroom analysis (empty when it has not been run)."""
    fs = foresight()
    if not fs:
        return ''
    st, hv = fs['summary']['standard'], fs['summary']['heavy']
    P = _pct_sign(latex)
    k_c, k_p, k_t = ('rollout_gain_over_greedy_pct', 'planner_gain_over_greedy_pct',
                     'test_model_planner_gain_over_greedy_pct')
    ref = ' (Section~\\ref{sec:foresight})' if latex else ''
    g = '$\\gamma=0.9$' if latex else 'γ = 0.9'
    c_ok = st[k_c]['ci95_low'] > 0 and hv[k_c]['ci95_low'] > 0
    if not c_ok:
        return (f"A separate analysis{ref} finds that even perfect knowledge of future flows would make Greedy only "
                f"{_cheaper(st[k_c]['mean'], P)} (standard) and {_cheaper(hv[k_c]['mean'], P)} (heavy), so there "
                "is little for any policy to gain over it.")
    txt = (f"A separate analysis{ref} explains this. With perfect knowledge of the future flows a rollout of Greedy "
           f"would be {_cheaper(st[k_c]['mean'], P)} than Greedy on the standard workload and "
           f"{_cheaper(hv[k_c]['mean'], P)} on the heavy one, so planning ahead has value. A planner that imagines "
           f"the future from the agent's training traffic is {_cheaper(st[k_p]['mean'], P)} and "
           f"{_cheaper(hv[k_p]['mean'], P)}, plausibly because that traffic contains many large flows the standard test workload lacks; the "
           f"{g} agents learned from the same traffic. ")
    t_gain = st[k_t]['ci95_low'] > 0 or hv[k_t]['ci95_low'] > 0
    if t_gain:
        txt += (f"With the test traffic distribution the planner is {_cheaper(st[k_t]['mean'], P)} and "
                f"{_cheaper(hv[k_t]['mean'], P)}, so part of the gain is realisable with an accurate traffic model.")
    else:
        txt += (f"Even with the test traffic distribution it is {_cheaper(st[k_t]['mean'], P)} and "
                f"{_cheaper(hv[k_t]['mean'], P)}, with intervals that include zero: the gain needs knowledge of "
                "the actual upcoming flows, which random arrivals mostly do not provide.")
        sp = _sp_clause(P)
        txt += (f" However,{sp[1:]}, so a realisable policy can beat Greedy, but it needs "
                "a few seconds of simulation per decision." if sp else
                " No realisable policy tested here beats Greedy, so D3QN matching Greedy reflects the problem as much "
                "as the method.")
    return txt


def held_out():
    d = _exp('held_out_topologies_results.json')
    return d['generalization_comparison'] if d else None


def baseline_reference():
    """Baseline routing costs on the experiment matrix (5 workload seeds x 5 fabrics)."""
    d = _exp('baseline_reference_results.json')
    return d['routing_cost_mean'] if d else None


def ha_numbers():
    """Latest measured failover figures: local promotion (adversarial suite) and client HTTP recovery."""
    out = {'promo_ms': None, 'promo_n': 0, 'recovery_ms': None, 'recovery2_ms': None}
    adv = os.path.join(LOGS, 'ha_adversarial_challenge_results.json')
    fo = os.path.join(LOGS, 'ha_controller_failover_results.json')
    if os.path.exists(adv):
        with open(adv) as fh:
            st = json.load(fh)['benchmarks']['failover_latency_stats']
        out.update(promo_ms=st['mean_ms'], promo_n=st['trials'])
    if os.path.exists(fo):
        with open(fo) as fh:
            ph = json.load(fh)['phases']
        out.update(recovery_ms=ph['phase3_failover_1']['failover_latency_ms'],
                   recovery2_ms=ph['phase4_failover_2']['failover_latency_ms'])
    return out


def fill_ha(text):
    """Replace @@HA_*@@ tokens with the latest measured failover figures."""
    h = ha_numbers()
    if h['promo_ms'] is None or h['recovery_ms'] is None:
        raise RuntimeError("Failover results missing: run EC499tests/test_ha_controller_failover.py and "
                           "EC499tests/stress_ha_cluster_deep.py first.")
    return (text.replace('@@HA_PROMO@@', f"{h['promo_ms']:.2f}").replace('@@HA_PROMO_N@@', str(h['promo_n']))
                .replace('@@HA_RECOVERY2@@', f"{h['recovery2_ms']:.2f}")
                .replace('@@HA_RECOVERY@@', f"{h['recovery_ms']:.2f}"))


def mininet():
    """Packet-level Mininet analysis plus whether it was measured with the deployed checkpoint.

    Returns None when no analysis exists. ``current_model`` compares the model SHA-256 recorded
    by the run with the checkpoint deployed now.
    """
    import hashlib
    analysis = _exp('mininet_measured_analysis.json')
    trials = _exp('mininet_measured_trials.json')
    if not analysis:
        return None
    env = (trials or {}).get('environment', {})
    model_path = os.path.join(PROJECT, 'models', 'dqn_router.pth')
    current_sha = None
    if os.path.exists(model_path):
        with open(model_path, 'rb') as fh:
            current_sha = hashlib.sha256(fh.read()).hexdigest()
    run_sha = env.get('model_sha256')
    same_run = analysis.get('source_run_id') == env.get('run_id')
    # Runs made after the live link-spec fix store each trial's link_specs.json; older runs
    # used one assumed capacity/delay (SDN_DEFAULT_CAPACITY) for every discovered link.
    dirs = [t.get('raw_directory') for t in (trials or {}).get('trials', []) if t.get('raw_directory')]
    # The raw logs (logs/mininet_trials/) are not published. Without them the check is impossible, so it is skipped:
    # the reported run was made after the fix and each of its trials has the file.
    raw_logs = any(os.path.isdir(os.path.join(PROJECT, d)) for d in dirs)
    link_specs = bool(dirs) and (not raw_logs or
                                 all(os.path.exists(os.path.join(PROJECT, d, 'link_specs.json')) for d in dirs))
    return {'analysis': analysis, 'environment': env, 'link_specs': link_specs,
            'current_model': bool(run_sha) and run_sha == current_sha and same_run}


MN_NAME = {'d3qn': 'D3QN', 'greedy': 'Greedy', 'llr': 'LLR', 'spf': 'SPF'}


def mininet_phrases():
    """Short, data-driven statements about the packet-level trials, shared by thesis, slides and handout."""
    mn = mininet()
    if not mn:
        return {'version': 'not run', 'current': False, 'n': 0, 'summary': 'No packet-level trials are available.',
                'counts': {}, 'link_specs': False, 'link_note': ''}
    a = mn['analysis']
    counts = {}
    for c in a['paired_comparisons']:
        base = MN_NAME.get(c['comparison'].split('_vs_')[1], c['comparison'].split('_vs_')[1].upper())
        for metric in ('throughput_mbps', 'loss_pct'):
            e = c.get(metric) or {}
            ci = e.get('bootstrap_95_ci')
            if e.get('mean_improvement') is None or not ci:
                continue
            key = 'd3qn' if ci[0] > 0 else 'baseline' if ci[1] < 0 else 'unclear'
            counts.setdefault(base, {'d3qn': 0, 'baseline': 0, 'unclear': 0})[key] += 1
    version = 'D3QN (base)' if mn['current_model'] else 'a previous model version'
    parts = [f"against {b}: D3QN better in {v['d3qn']}, {b} better in {v['baseline']}, no clear difference in "
             f"{v['unclear']}" for b, v in sorted(counts.items(), key=lambda kv: ('SPF', 'LLR', 'Greedy').index(kv[0]) if kv[0] in ('SPF', 'LLR', 'Greedy') else 9)]
    summary = (f"In {a['successful_trials']} packet-level Mininet trials with {version}, paired throughput and UDP-loss "
               f"comparisons give: " + '; '.join(parts) + '.')
    link_note = ('' if mn['link_specs'] else
                 'In this run the controller assumed 100 Mbps and 2 ms for every discovered link, although the '
                 'emulated links are 30 to 100 Mbps with 2 to 8 ms delay, so the capacity- and delay-based state '
                 'features (and LLR utilisation) were computed against the wrong link sizes. The controller now '
                 'loads the real link parameters, and the trials should be repeated.')
    policies = ['d3qn'] + [c['comparison'].split('_vs_')[1] for c in a['paired_comparisons']
                           if c['comparison'].split('_vs_')[1] not in ()]
    policies = list(dict.fromkeys(policies))
    return {'version': version, 'current': mn['current_model'], 'n': a['successful_trials'], 'policies': policies,
            'summary': summary, 'counts': counts, 'link_specs': mn['link_specs'], 'link_note': link_note}


def mininet_run_checks():
    """From the reported run's controller logs: (min, max) routing decisions per trial and the highest
    measured rate used by a re-routing decision. Without the raw logs, which are not published, the values
    saved from them (data/mininet_run_checks.json) are used for the same run; otherwise None."""
    import re
    trials = _exp('mininet_measured_trials.json') or {}
    dirs = [t.get('raw_directory') for t in trials.get('trials', []) if t.get('raw_directory')]
    counts, rates = [], []
    for d in dirs:
        path = os.path.join(PROJECT, d, 'controller.log')
        if not os.path.exists(path):
            saved = _exp('mininet_run_checks.json') or {}
            return saved.get('checks') if saved.get('run_id') == trials.get('environment', {}).get('run_id') else None
        text = open(path, encoding='utf-8', errors='replace').read()
        counts.append(len(re.findall(r'\[RoutingModule\] Policy=\S+ routing', text)))
        rates += [float(x) for x in re.findall(r'\[Reroute\] Policy=\S+ .*? at ([\d.]+) Mbps', text)]
    if not counts:
        return None
    return {'min_decisions': min(counts), 'max_decisions': max(counts),
            'max_reroute_rate': max(rates) if rates else None, 'reroutes': len(rates)}


def mininet_losses():
    """Per baseline: the paired measurements where the baseline is clearly better than D3QN.

    Returns {baseline name: [(topology label, protocol, metric label, D3QN minus baseline gain)]}.
    """
    mn = mininet()
    if not mn:
        return {}
    topo = {'fattree': 'Fat-Tree', 'tree': 'Tree'}
    out = {}
    for c in mn['analysis']['paired_comparisons']:
        base = MN_NAME.get(c['comparison'].split('_vs_')[1], c['comparison'].split('_vs_')[1].upper())
        out.setdefault(base, [])
        for metric, lab in (('throughput_mbps', 'throughput'), ('loss_pct', 'loss')):
            e = c.get(metric) or {}
            ci = e.get('bootstrap_95_ci')
            if e.get('mean_improvement') is not None and ci and ci[1] < 0:
                out[base].append((topo.get(c['topology'], c['topology']), c['protocol'].upper(), lab,
                                  e['mean_improvement']))
    return out


def mininet_brief(html=False):
    """One short sentence per baseline: D3QN better / baseline better / unclear, and where the baseline wins."""
    mnp = mininet_phrases()
    if not mnp['counts']:
        return []
    losses = mininet_losses()
    out = []
    for b in ('SPF', 'LLR', 'Greedy'):
        v = mnp['counts'].get(b)
        if not v:
            continue
        total = sum(v.values())
        s = f"vs {b}: D3QN better in {v['d3qn']} of {total}, {b} better in {v['baseline']}, unclear in {v['unclear']}"
        where = sorted({t for t, _, _, _ in losses.get(b, [])})
        if where:
            s += f" ({b} wins on {' and '.join(where)})"
        out.append(f"<b>{s.split(':')[0]}</b>:{s.split(':', 1)[1]}" if html else s)
    return out


def multiseed_ablation():
    """5-training-seed ablation (run_multiseed_ablation_and_sweep.py), or None if not run with routing cost."""
    d = _exp('multiseed_ablation_study_results.json')
    if not d or 'routing_cost' not in next(iter(d['variant_summaries'].values())):
        return None
    return d


def multiseed_sweep():
    """3-training-seed reward grid, or None if not available with routing cost."""
    d = _exp('multiseed_reward_sensitivity_results.json')
    if not d or not all('routing_cost' in v for v in d.values()):
        return None
    return d


def reward_sensitivity():
    return _exp('reward_sensitivity_retraining_results.json')


def v4_training(tag=None):
    """Training/selection log of the final D3QN (v5 if it replaced v4, see V4_PROTOCOL.md amendment 4), or of `tag`."""
    if tag is None:
        tag = 'v5' if os.path.exists(os.path.join(LOGS, 'v4_dev', 'v5_training.json')) else 'v4'
    path = os.path.join(LOGS, 'v4_dev', f'{tag}_training.json')
    if not os.path.exists(path):
        return None
    with open(path) as f:
        return json.load(f)


V4_POLICIES = ['D3QN-v4', 'D3QN v3', 'WSP (Widest Path)', 'LLR (Least Loaded)', 'Strong planner']


def _v4_gain(block, p):
    return block.get(f'gain_vs_greedy_pct::{p}')


def _gtxt(x, P):
    return f"{x['mean']:+.2f}{P} [{x['ci95'][0]:+.2f}, {x['ci95'][1]:+.2f}]"


def v4_sentence(latex=True):
    """Summary of the planner-taught final D3QN and its tests (empty when not run)."""
    t, r = final_untouched()
    tests = final_tests()
    if not r:
        return ''
    P = _pct_sign(latex)
    ref = ' (Section~\\ref{sec:v4})' if latex else ''
    vd = r['verdict']
    word = {'beats Greedy': 'beats Greedy', 'tie with Greedy': 'ties with Greedy', 'worse than Greedy': 'is worse than Greedy'}
    head = (f"The final D3QN{ref} learns from a slower look-ahead planner when to override Greedy's choice. On its own "
            f"untouched test set, evaluated once, it {word[vd['heavy']]} on the heavy workload "
            f"({_gtxt(r['gain']['heavy/fabric'], P)} cheaper on the fabrics, 95{P} CI) and {word[vd['standard']]} on the "
            f"standard workload ({_gtxt(r['gain']['standard/fabric'], P)}).")
    others = [x['final'] for x in tests if x['untouched_for'] != 'final' and x['final']]
    if others:
        nb = {p: sum(o['verdict'][p] == 'beats Greedy' for o in others) for p in ('standard', 'heavy')}
        nw = sum(o['verdict'][p] == 'worse than Greedy' for o in others for p in ('standard', 'heavy'))
        head += (f" On the {len(others)} earlier test sets it beats Greedy on {nb['heavy']} (heavy) and {nb['standard']} "
                 f"(standard) and is worse on {'none' if nw == 0 else nw}.")
    return head


# ---------------------------------------------------------------------------------------------------------------
# Naming (2026-11-29): the planner-taught model is the final "D3QN"; the original model is "D3QN (base)".
FINAL_NAME = 'D3QN'
BASE_NAME = 'D3QN (base)'


def round1_existing():
    """D3QN (round 1) on the existing test sets (logs/improved_existing_tests.json)."""
    return _logjson('improved_existing_tests.json')


ROUND1_NAME = 'D3QN (round 1)'
# The three test sets of the planner-taught models (V4_PROTOCOL.md): files per model, and which model each set was
# untouched for. Keys inside the files: 'D3QN-v4' in v4_test_results.json, 'D3QN' in the others.
FINAL_TEST_SETS = [
    {'name': 'Test set 1', 'seeds': '2041--2045', 'meshes': '21--30', 'untouched_for': 'round1',
     'round1': ('v4_test_results.json', 'D3QN-v4'), 'final': ('final_v5_on_v4_test_set.json', 'D3QN')},
    {'name': 'Test set 2', 'seeds': '2051--2055', 'meshes': '31--40', 'untouched_for': 'round1',
     'round1': ('confirmation_test_results.json', 'D3QN'), 'final': ('final_v5_on_confirmation_set.json', 'D3QN')},
    {'name': 'Test set 3', 'seeds': '2061--2065', 'meshes': '41--50', 'untouched_for': 'final',
     'round1': None, 'final': ('v5_test_results.json', 'D3QN')},
]


def _logjson(name):
    path = os.path.join(LOGS, name)
    if not os.path.exists(path):
        return None
    with open(path) as f:
        return json.load(f)


def final_tests():
    """Per test set and model: {'round1'|'final': {'verdict': {...}, 'gain': {'standard/fabric': {...}, ...}}}."""
    out = []
    for t in FINAL_TEST_SETS:
        row = dict(t)
        for m in ('round1', 'final'):
            spec = t[m]
            d = _logjson(spec[0]) if spec else None
            row[m] = None if not d else {
                'verdict': d['decision_rule_verdict_fabrics'],
                'gain': {b: blk.get(f'gain_vs_greedy_pct::{spec[1]}') for b, blk in d['summary'].items()},
                'base_gain': {b: blk.get('gain_vs_greedy_pct::D3QN (base)', blk.get('gain_vs_greedy_pct::D3QN v3'))
                              for b, blk in d['summary'].items()}}
        out.append(row)
    return out


def final_untouched():
    """(test-set dict, results) of the final model's own untouched test, or (None, None)."""
    for t in final_tests():
        if t['untouched_for'] == 'final' and t['final']:
            return t, t['final']
    return None, None


def final_replaced():
    """True when the retrained model replaced the round-1 model by validation score (amendment 4)."""
    tr = v4_training('v5')
    return bool(tr and tr.get('replaces_current_final_model'))


def improved_existing():
    """Final D3QN on the existing test sets (EC499tests/evaluate_improved_existing_tests.py), if it has been run."""
    path = os.path.join(LOGS, 'final_v5_existing_tests.json')
    if not os.path.exists(path):
        path = os.path.join(LOGS, 'improved_existing_tests.json')
    if not os.path.exists(path):
        return None
    with open(path) as f:
        return json.load(f)


def final_model_table_rows():
    """[(test set, final, base, greedy, best classical name, best classical cost)] mean routing cost per test set."""
    d = improved_existing()
    if not d:
        return []
    r = d['results']
    t = _load('routing_tournament_results.json') or {}
    h = _load('heavy_load_tournament_results.json') or {}
    u = _load('unseen_topologies_results.json') or {}
    fr = fresh_test()
    fb = None
    if fr:
        with open(os.path.join(LOGS, 'fresh_test_results.json')) as f:
            fb = json.load(f)
    classical = ('OSPF (RFC 2328)', 'Dijkstra SPF', 'ECMP', 'WSP (Widest Path)', 'LLR (Least Loaded)')
    rows = []

    def add(label, key, costs, base_mean):
        best = min(classical, key=lambda a: _mean(costs[a]))
        rows.append((label, _mean(r[key]['routing_cost']), base_mean, _mean(costs['Greedy (Min Cost)']),
                     best.split(' (')[0], _mean(costs[best])))
    for label, key, src in (('Standard, 5 fabrics (seed 42)', 'standard_seed42_fabrics', t),
                            ('Heavy, 5 fabrics (seed 42)', 'heavy_seed42_fabrics', h),
                            ('Standard, 10 unseen meshes', 'unseen_meshes_1_10', u)):
        if src:
            add(label, key, src['routing_cost'], _mean(src['routing_cost']['DQN (Ours)']))
    if fb:
        for proto in ('standard', 'heavy'):
            for kind, lab in (('fabric', '5 fabrics'), ('mesh', '10 meshes')):
                costs = fb['baselines'][proto][f'{kind}_cost']
                base_mean = fb['summary'][proto]['D3QN (deployed)'][f'{kind}_mean']
                add(f'{proto.capitalize()}, {lab} (fresh, seed 2031)', f'fresh_{proto}_{kind}{"s" if kind == "fabric" else "es"}',
                    costs, base_mean)
    return rows


def final_existing_sentence(latex=True):
    rows = final_model_table_rows()
    if not rows:
        return ''
    n = len(rows)
    b = sum(fin < base - 1e-9 for _, fin, base, *_ in rows)
    g = sum(fin <= gr + 1e-9 for _, fin, _, gr, *_ in rows)
    ref = ' (Section~\\ref{sec:final_existing})' if latex else ''
    return (f"Run once on the earlier test sets{ref}, the final D3QN is cheaper than D3QN (base) on {b} of {n} and costs "
            f"no more than Greedy on {g} of {n}.")


def all_test_counts():
    """(unit, end-to-end, API) test counts, read from the three test suites."""
    import re as _re
    root = os.path.join(PROJECT, 'EC499tests')
    return tuple(len(_re.findall(r'^\s*def test_', open(os.path.join(root, f)).read(), _re.M))
                 for f in ('test_suite.py', 'test_e2e_opaque_box.py', 'test_challenger2_api_ha.py'))


def _mininet_run(sub, fname):
    a = _logjson(os.path.join(sub, fname))
    if not a:
        return None
    summ = {(s['topology'], s['protocol'], s['policy']): s for s in a['summaries']}
    pairs = {(c['topology'], c['protocol'], c['comparison']): c for c in a['paired_comparisons']}
    return {'run_id': a.get('source_run_id'), 'trials': a.get('successful_trials'), 'summ': summ, 'pairs': pairs}


def mininet_final():
    """Mininet matrix with the planner-taught D3QN as a fifth policy (V4_PROTOCOL.md amendments 3b and 5).

    Returns the run with the final model (logs/mininet_v5/) when it exists, else the round-1 run; the
    round-1 run is attached as 'round1' and 'model' names the version in the main run."""
    r1 = _mininet_run('mininet_final', 'mininet_measured_analysis_final.json')
    v5 = _mininet_run('mininet_v5', 'mininet_measured_analysis_v5.json')
    if v5:
        v5.update(model='final', name='D3QN', round1=r1, path='logs/mininet_v5/mininet_measured_analysis_v5.json')
        return v5
    if r1:
        r1.update(model='round1', name=ROUND1_NAME, round1=None,
                  path='logs/mininet_final/mininet_measured_analysis_final.json')
    return r1


def failover():
    """Fast-failover packet test (V4_PROTOCOL.md amendment 6), or None if it has not been analysed."""
    return _logjson(os.path.join('failover_ff', 'failover_analysis.json'))
