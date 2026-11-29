#!/usr/bin/env python3
"""
Shared data and SVG graphics for the defense deck (index.html / PDF / PPTX) and the A1 poster.

Every number is read from the saved result files through
EC499report/report_builder/results_data.py, the module the thesis uses, so the deck,
the poster and the thesis cannot disagree. Charts are plain inline SVG: they scale
without blurring, print cleanly and can be animated with CSS classes
(.grow / .growy for bars, .draw for lines, .pop for points; --i sets the stagger).
"""

import csv
import html
import sys
from pathlib import Path

SLIDES_DIR = Path(__file__).resolve().parent
PROJECT_DIR = SLIDES_DIR.parent
ASSETS_DIR = SLIDES_DIR / "assets"
sys.path.insert(0, str(PROJECT_DIR / "EC499report" / "report_builder"))

import results_data as rd  # noqa: E402

DQN = 'DQN (Ours)'
NAME = {'OSPF (RFC 2328)': 'OSPF', 'Dijkstra SPF': 'Dijkstra', 'ECMP': 'ECMP',
        'WSP (Widest Path)': 'WSP', 'LLR (Least Loaded)': 'LLR', 'Greedy (Min Cost)': 'Greedy', DQN: 'D3QN'}
# Dashboard palette (controller/static/index.html ALGO_COLORS): D3QN violet, D3QN (base) light violet
COLOR = {'D3QN': '#7C3AED', 'D3QN (base)': '#A78BFA', 'WSP': '#10B981', 'LLR': '#EC4899', 'OSPF': '#F59E0B',
         'Dijkstra': '#EF4444', 'ECMP': '#3B82F6', 'SPF': '#EF4444', 'Greedy': '#475569', 'GREEDY': '#475569',
         'Planner': '#0284C7'}
INK, MUTED, GRID, GOOD, BAD, NEUTRAL = '#0F172A', '#64748B', '#E2E8F0', '#15803D', '#B91C1C', '#94A3B8'
FABRIC = {'Hierarchical Tree (7 Nodes)': 'Tree', 'Fat-Tree Clos Fabric (20 Nodes)': 'Fat-Tree',
          'Abilene US Backbone (12 Nodes)': 'Abilene', 'NSFNET Continental Mesh (14 Nodes)': 'NSFNET',
          'Spine-Leaf Fabric (12 Nodes)': 'Spine-Leaf'}

TEXT = 'font-family="inherit"'


def esc(s):
    return html.escape(str(s), quote=True)


def _mean(xs):
    return sum(xs) / len(xs)


# --------------------------------------------------------------------------------------------
# Data
# --------------------------------------------------------------------------------------------

def _training_curve(run_dir, window=50):
    path = PROJECT_DIR / run_dir / 'training_metrics.csv'
    if not path.exists():
        return []
    with open(path) as fh:
        rewards = [float(r['reward']) for r in csv.DictReader(fh)]
    out = []
    for i in range(len(rewards)):
        w = rewards[max(0, i - window + 1):i + 1]
        out.append(sum(w) / len(w))
    return out


def load():
    """Everything the deck and poster show, as plain numbers."""
    K = rd.key_numbers()
    t = rd.TOURNAMENT
    algos = [a for a in t['routing_cost']]
    fabrics = [FABRIC.get(x, rd._short(x)) for x in t['topologies']]
    cost = {NAME[a]: t['routing_cost'][a] for a in algos}
    best = [min(cost[a][i] for a in cost) for i in range(len(fabrics))]
    ratio = {a: [cost[a][i] / best[i] for i in range(len(fabrics))] for a in cost}
    winner = [min(cost, key=lambda a: cost[a][i]) for i in range(len(fabrics))]

    U = rd.UNSEEN
    ucost = {NAME[a]: U['routing_cost'][a] for a in U['routing_cost']}
    umesh = [x.replace('Random mesh seed ', 'Mesh ').replace(' (N=', ' · ').replace(')', ' nodes')
             for x in U['topologies']]

    ms = rd.MULTISEED
    bt = ms['baselines_test']
    runs = [{'gamma': r['gamma'], 'seed': r['seed'], 'cost': r['test']['routing_cost'],
             'unseen': r['test']['unseen_routing_cost']} for r in ms['runs']]
    fab_best_base = min(b['routing_cost'] for a, b in bt.items() if a in rd.CLASSICAL)
    uns_best_base = min(b['unseen_routing_cost'] for a, b in bt.items() if a in rd.CLASSICAL)
    greedy_ref = bt.get(rd.GREEDY)

    hv = rd.heavy_load()
    heavy = None
    if hv:
        heavy = {'means': {NAME[a]: v for a, v in hv['means'].items()}, 'wins': hv['wins'], 'n': hv['n'],
                 'best_base': NAME[hv['best_base']], 'ratios': {NAME[a]: v for a, v in hv['ratios'].items()},
                 'flows': hv['flows'], 'demand': hv['demand']}

    ref = rd.baseline_reference() or {}
    msab = rd.multiseed_ablation()
    ablation = None
    if msab:
        vs = msab['variant_summaries']
        e = msab['three_way_bootstrap_paired_effects'].get('full_d3qn_vs_plain_dqn', {}).get('routing_cost', {})
        ablation = {'full': vs['full_d3qn']['routing_cost']['inter_seed_mean'],
                    'plain': vs['plain_dqn']['routing_cost']['inter_seed_mean'],
                    'ci': (e.get('ci95_low'), e.get('ci95_high')), 'seeds': len(msab['metadata']['training_seeds'])}
    ho = rd.held_out() or {}
    held = None
    if 'routing_cost' in ho:
        pb = ho['routing_cost'].get('paired_bootstrap', {})
        held = {'held': ho['routing_cost']['held_out_mean'], 'with': ho['routing_cost']['in_curriculum_mean'],
                'ci': (pb.get('ci95_low'), pb.get('ci95_high'))}
    sweep = rd.multiseed_sweep()
    sweep_rng = None
    if sweep:
        vals = [v['routing_cost']['mean'] for v in sweep.values()]
        sweep_rng = (min(vals), max(vals), len(vals))
    oracle = rd.oracle() or {}
    gaps = {}
    for a in ('WSP (Widest Path)', 'LLR (Least Loaded)', 'Greedy (Min Cost)', 'D3QN (Ours)'):
        g = [e['algorithm_comparisons'][a]['optimality_gap_pct'] for e in oracle.values() if a in e['algorithm_comparisons']]
        if g:
            gaps[a.split(' ')[0]] = (min(g), max(g))

    mnp = rd.mininet_phrases()
    mn = rd.mininet()
    mininet = None
    if mn:
        a = mn['analysis']
        cells = {}
        for r in a['summaries']:
            cells.setdefault((r['topology'], r['protocol']), {})[r['policy']] = {
                'thr': r['throughput_mbps']['mean'], 'loss': (r.get('loss_pct') or {}).get('mean')}
        verdicts = []
        for c in a['paired_comparisons']:
            base = rd.MN_NAME.get(c['comparison'].split('_vs_')[1], c['comparison'].split('_vs_')[1].upper())
            for metric in ('throughput_mbps', 'loss_pct'):
                e = c.get(metric) or {}
                ci = e.get('bootstrap_95_ci')
                if e.get('mean_improvement') is None or not ci:
                    continue
                v = 'd3qn' if ci[0] > 0 else 'base' if ci[1] < 0 else 'unclear'
                verdicts.append({'base': base, 'topo': c['topology'], 'proto': c['protocol'], 'metric': metric,
                                 'diff': e['mean_improvement'], 'verdict': v})
        mininet = {'cells': cells, 'verdicts': verdicts, 'counts': mnp['counts'], 'n': mnp['n'],
                   'current': mnp['current'], 'run_id': mn['environment'].get('run_id', '')}

    ha = None
    try:
        import json
        with open(PROJECT_DIR / 'logs' / 'ha_controller_failover_results.json') as fh:
            ph = json.load(fh).get('phases', {})
        ha = (ph.get('phase3_failover_1', {}).get('failover_latency_ms'),
              ph.get('phase4_failover_2', {}).get('failover_latency_ms'))
    except (OSError, ValueError):
        pass

    dec = t['decision_time_ms'][DQN]
    return {
        'K': K, 'fabrics': fabrics, 'cost': cost, 'ratio': ratio, 'winner': winner,
        'means': {NAME[a]: _mean(t['routing_cost'][a]) for a in algos},
        'ucost': ucost, 'umesh': umesh, 'runs': runs, 'fab_best_base': fab_best_base,
        'uns_best_base': uns_best_base, 'greedy_ref': greedy_ref, 'fresh': rd.fresh_test(), 'heavy': heavy, 'ablation': ablation, 'held': held,
        'sweep': sweep_rng, 'gaps': gaps, 'wsp_ref': ref.get('WSP (Widest Path)'), 'mininet': mininet,
        'ha': ha, 'decision_ms': _mean(dec), 'tests': rd.test_count(),
        'curve': _training_curve(ms['deployed']['run_dir']) if ms.get('deployed') else [],
    }


# --------------------------------------------------------------------------------------------
# Charts
# --------------------------------------------------------------------------------------------

def _svg(w, h, body, label):
    return (f'<svg class="chart" viewBox="0 0 {w} {h}" role="img" aria-label="{esc(label)}" '
            f'xmlns="http://www.w3.org/2000/svg">{body}</svg>')


def hbars(rows, label, fmt='{:.2f}', w=900, row_h=62, label_w=150, vmax=None, note_w=120):
    """rows: (name, value, color, highlight). Longest bar = vmax (default: largest value)."""
    vmax = vmax or max(v for _, v, _, _ in rows)
    plot_w = w - label_w - note_w
    h = row_h * len(rows) + 10
    out = []
    for i, (name, v, color, hl) in enumerate(rows):
        y = 5 + i * row_h
        bw = max(3, plot_w * v / vmax)
        weight = '700' if hl else '500'
        out.append(f'<text x="{label_w - 16}" y="{y + row_h * 0.62}" text-anchor="end" font-size="26" '
                   f'font-weight="{weight}" fill="{INK}" {TEXT}>{esc(name)}</text>')
        out.append(f'<rect class="grow" style="--i:{i}" x="{label_w}" y="{y + row_h * 0.16}" width="{bw:.1f}" '
                   f'height="{row_h * 0.68:.1f}" rx="6" fill="{color}"/>')
        out.append(f'<text class="pop" style="--i:{i + 3}" x="{label_w + bw + 12:.1f}" y="{y + row_h * 0.62}" '
                   f'font-size="26" font-weight="{weight}" fill="{INK}" {TEXT}>{esc(fmt.format(v))}</text>')
    return _svg(w, h, ''.join(out), label)


def gain_bars(rows, label, w=900, row_h=64, label_w=300, unit='%'):
    """Signed horizontal bars around zero with 95 % interval whiskers.
    rows: (name, mean, lo, hi, color). Positive = better than the reference."""
    lo_all = min(min(r[2], r[1]) for r in rows + [('', 0, 0, 0, '')])
    hi_all = max(max(r[3], r[1]) for r in rows + [('', 0, 0, 0, '')])
    span = (hi_all - lo_all) or 1.0
    lo_all -= 0.08 * span
    hi_all += 0.22 * span
    plot_w = w - label_w - 20
    h = row_h * len(rows) + 50

    def X(v):
        return label_w + plot_w * (v - lo_all) / (hi_all - lo_all)
    x0 = X(0.0)
    out = [f'<line x1="{x0:.1f}" x2="{x0:.1f}" y1="0" y2="{h - 40}" stroke="{INK}" stroke-width="2" stroke-dasharray="6 6"/>',
           f'<text x="{x0:.1f}" y="{h - 10}" text-anchor="middle" font-size="22" fill="{MUTED}" {TEXT}>Greedy</text>']
    for i, (name, m, lo, hi, color) in enumerate(rows):
        y = 5 + i * row_h
        xa, xb = sorted((x0, X(m)))
        out.append(f'<text x="{label_w - 16}" y="{y + row_h * 0.6}" text-anchor="end" font-size="24" '
                   f'font-weight="600" fill="{INK}" {TEXT}>{esc(name)}</text>')
        out.append(f'<rect class="grow" style="--i:{i}" x="{xa:.1f}" y="{y + row_h * 0.2}" width="{max(3, xb - xa):.1f}" '
                   f'height="{row_h * 0.6:.1f}" rx="5" fill="{color}"/>')
        yc = y + row_h * 0.5
        out.append(f'<line x1="{X(lo):.1f}" x2="{X(hi):.1f}" y1="{yc:.1f}" y2="{yc:.1f}" stroke="{INK}" stroke-width="2.5"/>'
                   f'<line x1="{X(lo):.1f}" x2="{X(lo):.1f}" y1="{yc - 10:.1f}" y2="{yc + 10:.1f}" stroke="{INK}" stroke-width="2.5"/>'
                   f'<line x1="{X(hi):.1f}" x2="{X(hi):.1f}" y1="{yc - 10:.1f}" y2="{yc + 10:.1f}" stroke="{INK}" stroke-width="2.5"/>')
        out.append(f'<text class="pop" style="--i:{i + 3}" x="{X(max(hi, m, 0)) + 12:.1f}" y="{y + row_h * 0.6}" '
                   f'font-size="24" font-weight="700" fill="{INK}" {TEXT}>{m:+.1f}{unit}</text>')
    return _svg(w, h, ''.join(out), label)


def ratio_dots(fabrics, series, label, clip=1.8, w=960, row_h=86):
    """Cost relative to the cheapest algorithm per fabric (1.00 = cheapest). Values above clip are pinned."""
    left, right, top = 200, 70, 70
    pw = w - left - right
    h = top + row_h * len(fabrics) + 50
    x = lambda r: left + pw * (min(r, clip) - 1.0) / (clip - 1.0)  # noqa: E731
    out = []
    # legend
    lx = left
    for name in series:
        out.append(f'<circle cx="{lx + 10}" cy="24" r="11" fill="{COLOR[name]}"/>'
                   f'<text x="{lx + 28}" y="33" font-size="24" fill="{INK}" {TEXT}>{name}</text>')
        lx += 40 + 16 * len(name) + 28
    for t in (1.0, 1.2, 1.4, 1.6, 1.8):
        if t <= clip:
            out.append(f'<line x1="{x(t):.1f}" x2="{x(t):.1f}" y1="{top - 8}" y2="{top + row_h * len(fabrics)}" '
                       f'stroke="{GRID}" stroke-width="2"/>'
                       f'<text x="{x(t):.1f}" y="{top + row_h * len(fabrics) + 34}" text-anchor="middle" '
                       f'font-size="22" fill="{MUTED}" {TEXT}>{"cheapest" if t == 1.0 else f"{t:.1f}×"}</text>')
    k = 0
    for i, fab in enumerate(fabrics):
        cy = top + row_h * i + row_h / 2
        out.append(f'<text x="{left - 24}" y="{cy + 9}" text-anchor="end" font-size="26" font-weight="600" '
                   f'fill="{INK}" {TEXT}>{esc(fab)}</text>')
        out.append(f'<line x1="{left}" x2="{left + pw}" y1="{cy}" y2="{cy}" stroke="{GRID}" stroke-width="2" '
                   f'stroke-dasharray="2 6"/>')
        # draw D3QN last so it sits on top
        for j, name in enumerate(sorted(series, key=lambda n: n == 'D3QN')):
            r = series[name][i]
            off = (list(series).index(name) - (len(series) - 1) / 2) * 9
            cx = x(r)
            rr = 15 if name == 'D3QN' else 12
            out.append(f'<circle class="pop" style="--i:{k}" cx="{cx:.1f}" cy="{cy + off:.1f}" r="{rr}" '
                       f'fill="{COLOR[name]}" stroke="white" stroke-width="3"/>')
            if r > clip:
                out.append(f'<text class="pop" style="--i:{k}" x="{cx + 20:.1f}" y="{cy + off + 8:.1f}" '
                           f'font-size="20" fill="{COLOR[name]}" font-weight="700" {TEXT}>{r:.0f}×</text>')
            k += 1
    return _svg(w, h, ''.join(out), label)


def dumbbell(labels, a, b, a_name, b_name, label, w=960, row_h=54):
    """Per-row pair a (ours) vs b (baseline); row tinted by which is lower."""
    left, right, top = 230, 40, 64
    lo, hi = min(a + b), max(a + b)
    pad = (hi - lo) * 0.08
    lo, hi = lo - pad, hi + pad
    pw = w - left - right
    h = top + row_h * len(labels) + 50
    x = lambda v: left + pw * (v - lo) / (hi - lo)  # noqa: E731
    out = [f'<circle cx="{left + 10}" cy="24" r="11" fill="{COLOR[a_name]}"/>'
           f'<text x="{left + 28}" y="33" font-size="24" fill="{INK}" {TEXT}>{a_name}</text>'
           f'<circle cx="{left + 150}" cy="24" r="11" fill="white" stroke="{COLOR[b_name]}" stroke-width="4"/>'
           f'<text x="{left + 168}" y="33" font-size="24" fill="{INK}" {TEXT}>{b_name} (best baseline)</text>']
    step = 0.5 if hi - lo > 1.5 else 0.25
    t = round(lo / step) * step
    while t <= hi:
        if t >= lo:
            out.append(f'<line x1="{x(t):.1f}" x2="{x(t):.1f}" y1="{top - 6}" y2="{top + row_h * len(labels)}" '
                       f'stroke="{GRID}" stroke-width="2"/><text x="{x(t):.1f}" y="{top + row_h * len(labels) + 34}" '
                       f'text-anchor="middle" font-size="22" fill="{MUTED}" {TEXT}>{t:.1f}</text>')
        t += step
    for i, lab in enumerate(labels):
        cy = top + row_h * i + row_h / 2
        win = a[i] < b[i]
        out.append(f'<text x="{left - 20}" y="{cy + 8}" text-anchor="end" font-size="22" '
                   f'fill="{INK if win else MUTED}" {TEXT}>{esc(lab)}</text>')
        out.append(f'<line class="pop" style="--i:{i}" x1="{x(a[i]):.1f}" x2="{x(b[i]):.1f}" y1="{cy}" y2="{cy}" '
                   f'stroke="{GOOD if win else BAD}" stroke-width="6" stroke-linecap="round" opacity="0.45"/>')
        out.append(f'<circle class="pop" style="--i:{i}" cx="{x(b[i]):.1f}" cy="{cy}" r="11" fill="white" '
                   f'stroke="{COLOR[b_name]}" stroke-width="4"/>')
        out.append(f'<circle class="pop" style="--i:{i}" cx="{x(a[i]):.1f}" cy="{cy}" r="12" fill="{COLOR[a_name]}"/>')
    return _svg(w, h, ''.join(out), label)


def strip(runs, refs, label, w=960, h=330):
    """Test cost of each trained model; refs = [(name, value, color)] vertical reference lines."""
    left, right = 40, 40
    vals = [r['cost'] for r in runs] + [v for _, v, _ in refs]
    lo, hi = min(vals) - 1.5, max(vals) + 1.5
    pw = w - left - right
    x = lambda v: left + pw * (v - lo) / (hi - lo)  # noqa: E731
    out = []
    t = int(lo) + 1
    while t < hi:
        if t % 2 == 0:
            out.append(f'<line x1="{x(t):.1f}" x2="{x(t):.1f}" y1="60" y2="250" stroke="{GRID}" stroke-width="2"/>'
                       f'<text x="{x(t):.1f}" y="285" text-anchor="middle" font-size="22" fill="{MUTED}" {TEXT}>{t}</text>')
        t += 1
    out.append(f'<text x="{w / 2}" y="322" text-anchor="middle" font-size="22" fill="{MUTED}" {TEXT}>'
               f'mean routing cost on the five fabrics (test seed 42; lower is better)</text>')
    for name, v, color in refs:
        out.append(f'<line x1="{x(v):.1f}" x2="{x(v):.1f}" y1="44" y2="250" stroke="{color}" stroke-width="4" '
                   f'stroke-dasharray="10 8"/><text x="{x(v):.1f}" y="32" text-anchor="middle" font-size="24" '
                   f'font-weight="700" fill="{color}" {TEXT}>{esc(name)} {v:.2f}</text>')
    for i, r in enumerate(sorted(runs, key=lambda r: (r['gamma'], r['seed']))):
        cy = 110 if r['gamma'] == 0 else 200
        fill = COLOR['D3QN'] if r['gamma'] == 0 else 'white'
        out.append(f'<circle class="pop" style="--i:{i}" cx="{x(r["cost"]):.1f}" cy="{cy}" r="14" fill="{fill}" '
                   f'stroke="{COLOR["D3QN"]}" stroke-width="4"/>')
    out.append(f'<text x="{left}" y="80" font-size="22" font-weight="600" fill="{INK}" {TEXT}>γ = 0 (5 seeds)</text>'
               f'<text x="{left}" y="170" font-size="22" font-weight="600" fill="{INK}" {TEXT}>γ = 0.9 (5 seeds)</text>')
    return _svg(w, h, ''.join(out), label)


def line_chart(ys, label, w=900, h=380, ylabel='reward (50-episode mean)'):
    left, right, top, bottom = 90, 30, 20, 60
    lo, hi = min(ys), max(ys)
    pad = (hi - lo) * 0.08
    lo, hi = lo - pad, hi + pad
    pw, ph = w - left - right, h - top - bottom
    n = len(ys)
    pts = ' '.join(f'{left + pw * i / (n - 1):.1f},{top + ph * (1 - (v - lo) / (hi - lo)):.1f}'
                   for i, v in enumerate(ys) if i % 2 == 0 or i == n - 1)
    out = []
    import math
    raw = (hi - lo) / 4
    mag = 10 ** math.floor(math.log10(raw))
    step = next(m * mag for m in (1, 2, 2.5, 5, 10) if m * mag >= raw)
    v = math.ceil(lo / step) * step
    while v <= hi:
        y = top + ph * (1 - (v - lo) / (hi - lo))
        out.append(f'<line x1="{left}" x2="{w - right}" y1="{y:.1f}" y2="{y:.1f}" stroke="{GRID}" stroke-width="2"/>'
                   f'<text x="{left - 12}" y="{y + 8:.1f}" text-anchor="end" font-size="20" fill="{MUTED}" {TEXT}>{v:.0f}</text>')
        v += step
    for e in (0, 250, 500, 750, 1000):
        if e <= n:
            xx = left + pw * min(e, n - 1) / (n - 1)
            out.append(f'<text x="{xx:.1f}" y="{h - 26}" text-anchor="middle" font-size="20" fill="{MUTED}" {TEXT}>{e}</text>')
    out.append(f'<text x="{left + pw / 2}" y="{h - 2}" text-anchor="middle" font-size="20" fill="{MUTED}" {TEXT}>episode · {esc(ylabel)}</text>')
    out.append(f'<polyline class="draw" pathLength="1" points="{pts}" fill="none" stroke="{COLOR["D3QN"]}" '
               f'stroke-width="5" stroke-linejoin="round"/>')
    return _svg(w, h, ''.join(out), label)


def grouped_bars(groups, policies, label, w=960, h=470, ymax=None, unit='Mbps'):
    """groups: [(group label, {policy: value})]; vertical bars."""
    left, right, top, bottom = 70, 20, 60, 70
    ymax = ymax or max(v for _, g in groups for v in g.values()) * 1.12
    pw, ph = w - left - right, h - top - bottom
    gw = pw / len(groups)
    bw = gw * 0.72 / len(policies)
    out = []
    lx = left
    for p in policies:
        out.append(f'<rect x="{lx}" y="10" width="24" height="24" rx="5" fill="{COLOR[p]}"/>'
                   f'<text x="{lx + 34}" y="31" font-size="24" fill="{INK}" {TEXT}>{p}</text>')
        lx += 34 + 16 * len(p) + 40
    for k in range(0, int(ymax) + 1, 10):
        y = top + ph * (1 - k / ymax)
        out.append(f'<line x1="{left}" x2="{w - right}" y1="{y:.1f}" y2="{y:.1f}" stroke="{GRID}" stroke-width="2"/>'
                   f'<text x="{left - 10}" y="{y + 7:.1f}" text-anchor="end" font-size="20" fill="{MUTED}" {TEXT}>{k}</text>')
    i = 0
    crowded = bw < 60
    for gi, (glabel, vals) in enumerate(groups):
        gx = left + gw * gi + gw * 0.14
        for pi, p in enumerate(policies):
            v = vals.get(p)
            if v is None:
                continue
            bh = ph * v / ymax
            bx = gx + bw * pi
            out.append(f'<rect class="growy" style="--i:{i}" x="{bx:.1f}" y="{top + ph - bh:.1f}" width="{bw - 6:.1f}" '
                       f'height="{bh:.1f}" rx="5" fill="{COLOR[p]}"/>'
                       f'<text class="pop" style="--i:{i + 4}" x="{bx + (bw - 6) / 2:.1f}" '
                       f'y="{top + ph - bh - 10 - (22 if crowded and pi % 2 else 0):.1f}" '
                       f'text-anchor="middle" font-size="{17 if crowded else 20}" font-weight="600" fill="{INK}" {TEXT}>{v:.1f}</text>')
            i += 1
        out.append(f'<text x="{left + gw * gi + gw / 2:.1f}" y="{h - 28}" text-anchor="middle" font-size="24" '
                   f'font-weight="600" fill="{INK}" {TEXT}>{esc(glabel)}</text>')
    out.append(f'<text x="{left + pw / 2}" y="{h - 2}" text-anchor="middle" font-size="20" fill="{MUTED}" {TEXT}>'
               f'mean throughput of the measured flow ({unit}, 10 replicates)</text>')
    return _svg(w, h, ''.join(out), label)


def verdict_grid(verdicts, label, w=960, h=None):
    """Rows: one per baseline (SPF, LLR, Greedy). Columns: the six paired measurements.
    Cells coloured by the 95 % CI verdict."""
    bases = [b for b in ('SPF', 'LLR', 'Greedy') if any(d['base'] == b for d in verdicts)]
    h = h or 84 + 108 * len(bases)
    cols = [('fattree', 'tcp', 'throughput_mbps', 'Fat-Tree TCP', 'throughput'),
            ('fattree', 'udp', 'throughput_mbps', 'Fat-Tree UDP', 'throughput'),
            ('fattree', 'udp', 'loss_pct', 'Fat-Tree UDP', 'loss'),
            ('tree', 'tcp', 'throughput_mbps', 'Tree TCP', 'throughput'),
            ('tree', 'udp', 'throughput_mbps', 'Tree UDP', 'throughput'),
            ('tree', 'udp', 'loss_pct', 'Tree UDP', 'loss')]
    left, top = 150, 74
    cw = (w - left) / len(cols)
    rh = (h - top - 10) / max(1, len(bases))
    out = []
    for j, (_, _, _, a, b) in enumerate(cols):
        cx = left + cw * j + cw / 2
        out.append(f'<text x="{cx:.1f}" y="30" text-anchor="middle" font-size="20" font-weight="600" fill="{INK}" {TEXT}>{a}</text>'
                   f'<text x="{cx:.1f}" y="56" text-anchor="middle" font-size="20" fill="{MUTED}" {TEXT}>{b}</text>')
    k = 0
    for i, base in enumerate(bases):
        y = top + rh * i
        out.append(f'<text x="{left - 16}" y="{y + rh / 2 + 9:.1f}" text-anchor="end" font-size="24" font-weight="700" '
                   f'fill="{INK}" {TEXT}>vs {base}</text>')
        for j, (topo, proto, metric, _, _) in enumerate(cols):
            v = next((d for d in verdicts if d['base'] == base and d['topo'] == topo and d['proto'] == proto
                      and d['metric'] == metric), None)
            if not v:
                continue
            fill = {'d3qn': GOOD, 'base': BAD, 'unclear': '#CBD5E1'}[v['verdict']]
            word = {'d3qn': 'D3QN', 'base': base, 'unclear': 'unclear'}[v['verdict']]
            unit = 'Mb/s' if metric == 'throughput_mbps' else 'pts'
            fg = 'white' if v['verdict'] != 'unclear' else INK
            out.append(f'<g class="pop" style="--i:{k}"><rect x="{left + cw * j + 5:.1f}" y="{y + 5:.1f}" width="{cw - 10:.1f}" '
                       f'height="{rh - 10:.1f}" rx="10" fill="{fill}"/>'
                       f'<text x="{left + cw * j + cw / 2:.1f}" y="{y + rh / 2 - 4:.1f}" text-anchor="middle" font-size="22" '
                       f'font-weight="700" fill="{fg}" {TEXT}>{word}</text>'
                       f'<text x="{left + cw * j + cw / 2:.1f}" y="{y + rh / 2 + 24:.1f}" text-anchor="middle" font-size="18" '
                       f'fill="{fg}" {TEXT}>{v["diff"]:+.1f} {unit}</text></g>')
            k += 1
    return _svg(w, h, ''.join(out), label)


# --------------------------------------------------------------------------------------------
# Diagrams
# --------------------------------------------------------------------------------------------

def problem_diagram(w=900, h=500, animate=True):
    """Shortest path (2 hops) carries every flow while a 3-hop detour stays idle."""
    nodes = {'S': (90, 200), 'A': (450, 200), 'D': (810, 200), 'B': (250, 390), 'C': (650, 390)}
    out = []

    def edge(p, q, color, width):
        (x1, y1), (x2, y2) = nodes[p], nodes[q]
        out.append(f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" stroke="{color}" '
                   f'stroke-width="{width}" stroke-linecap="round"/>')
    edge('S', 'B', '#CBD5E1', 10)
    edge('B', 'C', '#CBD5E1', 10)
    edge('C', 'D', '#CBD5E1', 10)
    edge('S', 'A', BAD, 22)
    edge('A', 'D', BAD, 22)
    for k in range(3):  # flows moving along the shortest path (static dots for print)
        if animate:
            out.append(f'<circle r="9" fill="white" stroke="{BAD}" stroke-width="4">'
                       f'<animateMotion dur="2.4s" begin="{k * 0.8}s" repeatCount="indefinite" '
                       f'path="M90,200 L810,200"/></circle>')
        else:
            out.append(f'<circle cx="{270 + k * 180}" cy="200" r="9" fill="white" stroke="{BAD}" stroke-width="4"/>')
    for n, (x, y) in nodes.items():
        out.append(f'<circle cx="{x}" cy="{y}" r="34" fill="white" stroke="{INK}" stroke-width="4"/>'
                   f'<text x="{x}" y="{y + 10}" text-anchor="middle" font-size="28" font-weight="700" fill="{INK}" {TEXT}>{n}</text>')
    out.append(f'<text x="450" y="120" text-anchor="middle" font-size="27" font-weight="700" fill="{BAD}" {TEXT}>'
               'shortest path (2 hops): every flow, 95 % utilised</text>'
               f'<text x="450" y="470" text-anchor="middle" font-size="27" fill="{MUTED}" {TEXT}>'
               'detour (3 hops): almost idle</text>'
               f'<text x="90" y="268" text-anchor="middle" font-size="22" fill="{MUTED}" {TEXT}>source</text>'
               f'<text x="810" y="268" text-anchor="middle" font-size="22" fill="{MUTED}" {TEXT}>destination</text>')
    return _svg(w, h, ''.join(out), 'Shortest-path routing sends all flows over one path while a detour stays idle')


def loop_diagram(decision_ms, w=1740, h=400):
    steps = [('Network', 'flows arrive; switches\ncount bytes per port'),
             ('Measure', 'OpenFlow 1.3 port and\nflow statistics'),
             ('Describe', 'K = 4 candidate paths\n→ 22-number state'),
             ('Decide', f'D3QN scores each path\n{decision_ms:.2f} ms per decision'),
             ('Install', 'RoutingModule writes\nOpenFlow rules')]
    bw, bh, gap, top = 300, 210, 56, 40
    out = []
    for i, (title, body) in enumerate(steps):
        x = 10 + i * (bw + gap)
        hl = title == 'Decide'
        out.append(f'<g class="pop" style="--i:{i * 2}"><rect x="{x}" y="{top}" width="{bw}" height="{bh}" rx="20" '
                   f'fill="{"#F5F3FF" if hl else "white"}" stroke="{COLOR["D3QN"] if hl else "#CBD5E1"}" stroke-width="4"/>'
                   f'<text x="{x + bw / 2}" y="{top + 62}" text-anchor="middle" font-size="32" font-weight="800" '
                   f'fill="{COLOR["D3QN"] if hl else INK}" {TEXT}>{esc(title)}</text>')
        for j, line in enumerate(body.split('\n')):
            out.append(f'<text x="{x + bw / 2}" y="{top + 116 + j * 34}" text-anchor="middle" font-size="23" '
                       f'fill="{MUTED}" {TEXT}>{esc(line)}</text>')
        out.append('</g>')
        if i < len(steps) - 1:
            ax = x + bw + 8
            out.append(f'<path class="pop" style="--i:{i * 2 + 1}" d="M{ax},{top + bh / 2} l{gap - 22},0" '
                       f'stroke="{INK}" stroke-width="5" marker-end="url(#arr)"/>')
    x_last = 10 + (len(steps) - 1) * (bw + gap) + bw / 2
    x_first = 10 + bw / 2
    out.append(f'<path class="draw" pathLength="1" d="M{x_last},{top + bh} v70 H{x_first} v-62" fill="none" '
               f'stroke="{COLOR["D3QN"]}" stroke-width="5" stroke-dasharray="1" marker-end="url(#arrb)"/>'
               f'<text x="{(x_first + x_last) / 2}" y="{top + bh + 60}" text-anchor="middle" font-size="24" '
               f'fill="{COLOR["D3QN"]}" font-weight="600" {TEXT}>the placed flow changes the load the next decision sees</text>')
    defs = (f'<defs><marker id="arr" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="5" markerHeight="5" orient="auto">'
            f'<path d="M0,0 L10,5 L0,10 z" fill="{INK}"/></marker>'
            f'<marker id="arrb" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="5" markerHeight="5" orient="auto">'
            f'<path d="M0,0 L10,5 L0,10 z" fill="{COLOR["D3QN"]}"/></marker></defs>')
    return _svg(w, h, defs + ''.join(out), 'Closed control loop: measure, describe, decide, install')


def state_diagram(w=900, h=520):
    feats = ['bottleneck\nutilisation', 'projected util.\n+ this flow', 'end-to-end\ndelay (log)', 'hop\ncount']
    left, top, cw, ch, gx, gy = 150, 60, 170, 74, 12, 14
    out = []
    for j, f in enumerate(feats):
        for k, line in enumerate(f.split('\n')):
            out.append(f'<text x="{left + j * (cw + gx) + cw / 2}" y="{top - 30 + k * 22}" text-anchor="middle" '
                       f'font-size="19" font-weight="600" fill="{MUTED}" {TEXT}>{line}</text>')
    i = 0
    for r in range(4):
        y = top + 16 + r * (ch + gy)
        out.append(f'<text x="{left - 18}" y="{y + ch / 2 + 9}" text-anchor="end" font-size="24" font-weight="700" '
                   f'fill="{INK}" {TEXT}>path {r + 1}</text>')
        for j in range(4):
            hl = j == 1
            out.append(f'<rect class="pop" style="--i:{i}" x="{left + j * (cw + gx)}" y="{y}" width="{cw}" height="{ch}" rx="12" '
                       f'fill="{"#DDD6FE" if hl else "#F5F3FF"}" stroke="{COLOR["D3QN"] if hl else "#DDD6FE"}" stroke-width="3"/>'
                       f'<text class="pop" style="--i:{i}" x="{left + j * (cw + gx) + cw / 2}" y="{y + ch / 2 + 9}" text-anchor="middle" '
                       f'font-size="26" font-style="italic" fill="{COLOR["D3QN"]}" {TEXT}>{["u", "û", "d", "h"][j]}<tspan font-size="18" dy="6">{r + 1}</tspan></text>')
            i += 1
    y = top + 16 + 4 * (ch + gy) + 14
    out.append(f'<text x="{left - 18}" y="{y + ch / 2 + 9}" text-anchor="end" font-size="24" font-weight="700" fill="{INK}" {TEXT}>global</text>')
    for j, g in enumerate(['peak network\nutilisation', 'demand of\nthis flow']):
        x = left + j * 2 * (cw + gx)
        out.append(f'<rect class="pop" style="--i:{i + j}" x="{x}" y="{y}" width="{2 * cw + gx}" height="{ch}" rx="12" '
                   f'fill="#FEF3C7" stroke="#F59E0B" stroke-width="3"/>')
        for k, line in enumerate(g.split('\n')):
            out.append(f'<text x="{x + cw + gx / 2}" y="{y + 32 + k * 26}" text-anchor="middle" font-size="21" '
                       f'fill="{INK}" {TEXT}>{line}</text>')
    return _svg(w, h, ''.join(out), '18 state features: four per candidate path plus two global')


def mini_bars(items, label, ref=None, w=380, row_h=58, vmax=None, vmin=0.0, fmt='{:.2f}', unit=''):
    """Small bar/range chart for analysis cards. items: (name, lo, hi, color); lo == hi draws a bar from vmin."""
    left, right, top = 128, 92, 14
    vmax = vmax or max(max(i[2] for i in items), ref[1] if ref else 0) * 1.05
    pw = w - left - right
    h = top + row_h * len(items) + (34 if ref else 10)
    x = lambda v: left + pw * (v - vmin) / (vmax - vmin)  # noqa: E731
    out = []
    for k, (name, lo, hi, color) in enumerate(items):
        y = top + k * row_h
        x0 = left if lo == hi else x(lo)
        val = fmt.format(hi) if lo == hi else f'{fmt.format(lo)}–{fmt.format(hi)}'
        out.append(f'<text x="{left - 12}" y="{y + row_h * 0.6}" text-anchor="end" font-size="21" fill="{INK}" {TEXT}>{esc(name)}</text>'
                   f'<rect class="grow" style="--i:{k}" x="{x0:.1f}" y="{y + row_h * 0.18}" width="{max(5, x(hi) - x0):.1f}" '
                   f'height="{row_h * 0.62}" rx="5" fill="{color}"/>'
                   f'<text class="pop" style="--i:{k + 2}" x="{x(hi) + 8:.1f}" y="{y + row_h * 0.6}" font-size="19" '
                   f'font-weight="700" fill="{INK}" {TEXT}>{esc(val + unit)}</text>')
    if ref:
        out.insert(0, f'<line x1="{x(ref[1]):.1f}" x2="{x(ref[1]):.1f}" y1="{top - 6}" y2="{top + row_h * len(items) + 4}" '
                   f'stroke="{COLOR["WSP"]}" stroke-width="3" stroke-dasharray="7 6"/>'
                   f'<text x="{x(ref[1]):.1f}" y="{h - 4}" text-anchor="middle" font-size="19" font-weight="700" '
                   f'fill="{COLOR["WSP"]}" {TEXT}>{esc(ref[0])}</text>')
    return _svg(w, h, ''.join(out), label)


def loop_vertical(decision_ms, w=900, h=570):
    """Vertical control loop for narrow layouts (poster)."""
    steps = [('Measure', 'OpenFlow 1.3 port and flow statistics'),
             ('Describe', 'K = 4 candidate paths → 22-number state'),
             ('Decide', f'D3QN scores each path · {decision_ms:.2f} ms'),
             ('Install', 'RoutingModule writes OpenFlow rules')]
    bx, bw, bh, gap, top = 40, 720, 108, 36, 12
    out = []
    for i, (title, body) in enumerate(steps):
        y = top + i * (bh + gap)
        hl = title == 'Decide'
        out.append(f'<rect x="{bx}" y="{y}" width="{bw}" height="{bh}" rx="18" fill="{"#F5F3FF" if hl else "white"}" '
                   f'stroke="{COLOR["D3QN"] if hl else "#CBD5E1"}" stroke-width="4"/>'
                   f'<text x="{bx + 30}" y="{y + 48}" font-size="36" font-weight="800" fill="{COLOR["D3QN"] if hl else INK}" {TEXT}>'
                   f'{i + 1}. {esc(title)}</text>'
                   f'<text x="{bx + 30}" y="{y + 90}" font-size="28" fill="{MUTED}" {TEXT}>{esc(body)}</text>')
        if i < len(steps) - 1:
            out.append(f'<path d="M{bx + bw / 2},{y + bh + 6} v{gap - 16}" stroke="{INK}" stroke-width="5" marker-end="url(#va)"/>')
    yb = top + 3 * (bh + gap) + bh / 2
    out.append(f'<path d="M{bx + bw},{yb} h70 V{top + bh / 2} h-62" fill="none" stroke="{COLOR["D3QN"]}" stroke-width="5" '
               f'marker-end="url(#vb)"/>'
               f'<text x="{bx + bw + 96}" y="{(top + yb) / 2}" font-size="26" font-weight="700" fill="{COLOR["D3QN"]}" '
               f'text-anchor="middle" transform="rotate(90 {bx + bw + 96} {(top + yb) / 2})" {TEXT}>next flow sees the new load</text>')
    defs = (f'<defs><marker id="va" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="5" markerHeight="5" orient="auto">'
            f'<path d="M0,0 L10,5 L0,10 z" fill="{INK}"/></marker><marker id="vb" viewBox="0 0 10 10" refX="8" refY="5" '
            f'markerWidth="5" markerHeight="5" orient="auto"><path d="M0,0 L10,5 L0,10 z" fill="{COLOR["D3QN"]}"/></marker></defs>')
    return _svg(w, h, defs + ''.join(out), 'Control loop: measure, describe, decide, install')
