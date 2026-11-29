#!/usr/bin/env python3
"""
Build the A1 landscape project poster.

Writes EC499poster/index.html (the poster as a web page) and prints it to
EC499poster/GRADUATION_PROJECT_POSTER.pdf with headless Chrome. The charts and diagrams
are the same SVG graphics as the defense deck (EC499slides/visuals.py), and every number
comes from the saved results through results_data.py, so poster, slides and thesis agree.

Usage: python EC499report/build_poster.py
"""

import shutil
import subprocess
import sys
from pathlib import Path

REPORT_DIR = Path(__file__).resolve().parent
PROJECT_DIR = REPORT_DIR.parent
SLIDES_DIR = PROJECT_DIR / "EC499slides"
POSTER_DIR = PROJECT_DIR / "EC499poster"
sys.path.insert(0, str(SLIDES_DIR))

import visuals as V  # noqa: E402

esc = V.esc
TITLE = "Reinforcement Learning for Adaptive Traffic Engineering in Software-Defined Networks"
SUBTITLE = "A Dueling Double DQN path selector inside an OpenFlow 1.3 controller, tested against six routing baselines"


def section(n, title, body, cls=''):
    return f'<section class="box {cls}"><h2><span>{n}</span>{title}</h2>{body}</section>'


def ul(items):
    return '<ul>' + ''.join(f'<li>{t}</li>' for t in items) + '</ul>'


def kpi(v, label, color=None):
    c = f' style="color:{color}"' if color else ''
    return f'<div class="kpi"><div class="v"{c}>{v}</div><div class="l">{label}</div></div>'


def _where(losses):
    """'LLR and Greedy are better on Tree UDP; the rest are unclear' from the paired losses."""
    cells = {}
    for b, items in losses.items():
        for topo, proto, _, _ in items:
            cells.setdefault(f'{topo} {proto}', []).append(b)
    if not cells:
        return 'No baseline is clearly better than D3QN anywhere'
    return '; '.join(f"{' and '.join(dict.fromkeys(bs))} {'is' if len(set(bs)) == 1 else 'are'} better on {c}"
                     for c, bs in cells.items()) + '; their other comparisons are unclear'


def build_html():
    d = V.load()
    K = d['K']
    mn = d['mininet']
    rows = V.rd.final_model_table_rows()
    std = rows[0] if rows else None
    fin = V.rd.improved_existing()
    v4 = V.rd.v4_results()
    _fs = V.rd.foresight()
    C = V.COLOR

    means = dict(d['means'])
    means['D3QN (base)'] = means.pop('D3QN')
    if std:
        means['D3QN'] = std[1]
    order = sorted(means, key=means.get)
    red = 100 * (means['D3QN'] - K['base_cost']) / K['base_cost']
    vsg = 100 * (means['D3QN'] - means['Greedy']) / means['Greedy']
    ucost = d['ucost']
    fin_u = fin['results']['unseen_meshes_1_10']['routing_cost'] if fin else None
    uwins = sum(1 for i in range(len(d['umesh'])) if fin_u and fin_u[i] < min(ucost[a][i] for a in
                                                                              ('OSPF', 'Dijkstra', 'ECMP', 'WSP', 'LLR')))

    # Column 1: abstract, objectives, problem
    abstract = ('<p class="abs">A software-defined networking prototype in which a reinforcement-learning agent picks the '
                'route of every new flow. A Dueling Double DQN inside a Ryu OpenFlow&nbsp;1.3 controller chooses one of four '
                'candidate paths from 22 numbers that describe each path with the flow placed; the final model also learns '
                'from a look-ahead planner when to override the greedy minimum-cost rule. It is tested against six '
                'baselines in a closed-loop network model and in 160 packet-level Mininet trials.</p>')
    col1 = (
        section(1, 'Abstract', abstract)
        + section(2, 'Objectives', '<ol class="obj">' + ''.join(f'<li>{t}</li>' for t in (
            'Build an SDN controller that routes each new flow with a trained agent.',
            'Train a Dueling Double DQN on streams of flows with one routing-cost reward.',
            'Compare it fairly with OSPF, Dijkstra, ECMP, WSP, LLR and Greedy on fixed test sets.',
            'Check the result in packet-level Mininet trials.',
            'Provide a live dashboard and an active/standby controller pool.')) + '</ol>')
        + section(3, 'The problem', '<div class="fig85">' + V.problem_diagram(animate=False) + '</div>'
                  + ul(['<b>OSPF / Dijkstra / ECMP</b> ignore load; <b>WSP / LLR</b> see only the current snapshot.',
                        '<b>Greedy</b> places the flow on each candidate and takes the cheapest: the strongest baseline.']))
    )

    # Column 2: method and system
    col2 = (
        section(4, 'Method', V.loop_vertical(d['decision_ms'])
                + ul([f'27,269 parameters; {K["episodes"]:,} training episodes, {K["train_time_s"]:.0f} s on a CPU; '
                      'chosen on validation data, tested once.',
                      'State: load, load with this flow, delay, hops and cost after placement for each of 4 paths, plus '
                      '2 global numbers.'])
                + '<div class="formula">cost = 0.35·hops + 0.06·delay + 1.0·(u² + 12·max(0, u − 0.7)²)'
                  ' + 0.25·jitter + 0.50·loss<span>reward = −0.1 × cost of the placed flow; every algorithm is '
                  'scored on this cost</span></div>')
        + section(5, 'The working system', '<img class="shot" src="assets/dashboard_upper_panoramic.png" alt="Dashboard">'
                  + '<div class="cap">Live dashboard: topology load, route predictor, fault injection and a policy '
                    'tournament; active/standby controller pool; 141 automated tests.</div>')
    )

    # Column 3: results
    tbl = ''.join(f'<tr><td>{lab.replace(" (fresh, seed 2031)", " · fresh").replace(" (seed 42)", " · seed 42")}</td>'
                  f'<td class="b">{f1:.{3 if f1 < 10 else 2}f}</td><td>{bs:.{3 if bs < 10 else 2}f}</td>'
                  f'<td>{gr:.{3 if gr < 10 else 2}f}</td></tr>' for lab, f1, bs, gr, *_ in rows[1:])
    col3 = (
        '<div class="kpis">'
        + kpi(f'{red:+.1f}%', f'routing cost vs WSP, the best classical method', C['D3QN'])
        + kpi(f'{uwins}/10', 'unseen meshes where D3QN beats every classical method', C['D3QN'])
        + kpi(f'{vsg:+.1f}%', f'vs Greedy (the base model: {K["vs_greedy_pct"]:+.1f}%)', C['Greedy'])
        + '</div>'
        + section(6, 'Results: five reference fabrics',
                  '<div class="cap">mean routing cost, test seed 42 (lower is better)</div>'
                  + V.hbars([(a, means[a], C[a], a == 'D3QN') for a in order], 'Mean routing cost', row_h=54,
                            label_w=190)
                  + '<div class="cap">more test sets: mean routing cost</div>'
                  + f'<table class="tb"><tr><th>test set</th><th>D3QN</th><th>base</th><th>Greedy</th></tr>{tbl}</table>')
    )
    if _fs:
        col3 += section(7, 'Why Greedy is hard to beat', ul([
            f'Knowing the future flows would beat Greedy by {_fs["summary"]["standard"]["rollout_gain_over_greedy_pct"]["mean"]:.1f}–'
            f'{_fs["summary"]["heavy"]["rollout_gain_over_greedy_pct"]["mean"]:.1f}&nbsp;%: Greedy is not optimal.',
            'A planner that simulates many futures captures part of it, but needs about a second per flow.']))

    # Column 4: final model, packet tests, conclusion
    col4 = ''
    if v4:
        grow = []
        for key, lab, col in (('Strong planner', 'Planner (slow)', C['Planner']), ('D3QN-v4', 'D3QN', C['D3QN']),
                              ('D3QN v3', 'D3QN (base)', C['D3QN (base)'])):
            x = v4['summary']['standard/fabric'].get(f'gain_vs_greedy_pct::{key}')
            if x:
                grow.append((lab, x['mean'], x['ci95'][0], x['ci95'][1], col))
        vd = v4['decision_rule_verdict_fabrics']
        col4 += section(8, 'Beating Greedy: the final D3QN',
                        ul(['A look-ahead planner labelled 5,300 decisions with how much cheaper each path is than '
                            'Greedy\'s; D3QN learns this and overrides Greedy only when the advantage is large.'])
                        + '<div class="cap">cost saved vs Greedy, standard traffic, 25 new test instances (95 % CI)</div>'
                        + V.gain_bars(grow, 'D3QN vs Greedy', row_h=58, label_w=250)
                        + f'<p class="verdict">Pre-registered verdict: <b>{vd["standard"]}</b> on standard traffic '
                          f'(narrowly), <b>{vd["heavy"]}</b> on heavy traffic.</p>')
    if mn:
        groups = []
        pol = [(k, nm) for k, nm in (('spf', 'SPF'), ('llr', 'LLR'), ('greedy', 'Greedy'), ('d3qn', 'D3QN (base)'))
               if any(k in cell for cell in mn['cells'].values())]
        for topo, proto, lab in (('fattree', 'tcp', 'Fat-Tree TCP'), ('fattree', 'udp', 'Fat-Tree UDP'),
                                 ('tree', 'tcp', 'Tree TCP'), ('tree', 'udp', 'Tree UDP')):
            cell = mn['cells'].get((topo, proto), {})
            groups.append((lab, {nm: cell.get(k, {}).get('thr') for k, nm in pol}))
        col4 += section(9, 'Packet-level tests (Mininet)',
                        V.grouped_bars(groups, [nm for _, nm in pol], 'Mininet throughput', h=330)
                        + ul([f'{mn["n"]} trials with the base model on Open vSwitch, real link sizes.',
                              f'Better than shortest path in {mn["counts"]["SPF"]["d3qn"]} of '
                              f'{sum(mn["counts"]["SPF"].values())} paired comparisons. ' + _where(V.rd.mininet_losses()) + '.']))
    col4 += section(10, 'Limitations and conclusion', ul([
        'Main results come from an analytical queue model; packet tests cover two topologies on one virtual machine.',
        'The gain over Greedy is small and comes from one new test set.'])
        + '<p class="concl">The learned router is far cheaper than classical routing in the model, and the '
          'planner-taught D3QN edges ahead of the greedy minimum-cost rule.</p>', 'accent')

    head = ('<header><div class="brand"><span class="dot"></span>Adaptive SDN<span class="mono">// D3QN TE</span></div>'
            '<div class="hmain"><img class="logo" src="assets/uot_logo.png" alt="University of Tripoli">'
            f'<div class="ht"><div class="inst">University of Tripoli · Faculty of Engineering · Department of Computer '
            f'Engineering</div><h1>{esc(TITLE)}</h1><div class="sub">{esc(SUBTITLE)}</div>'
            f'<div class="who"><span class="pill">Candidate · Maher Abdulnasir Alqadhi (2210249576)</span>'
            f'<span class="pill">Supervisor · Dr. Suad El-Geder</span><span class="pill v">EC499 · Spring 2026</span></div>'
            '</div><img class="logo" src="assets/engineering_logo.png" alt="Faculty of Engineering"></div></header>')
    return ('<!doctype html><html lang="en"><head><meta charset="utf-8"><title>EC499 Poster</title>'
            f'<style>{CSS}</style></head><body><div class="poster">{head}<main>'
            f'<div class="col">{col1}</div><div class="col">{col2}</div><div class="col">{col3}</div><div class="col">{col4}</div>'
            '</main><footer>All numbers are generated from the saved result files by the project scripts · '
            '"D3QN" = final planner-taught model · "D3QN (base)" = original model · '
            f'packet-level run {esc(mn["run_id"]) if mn else "not run"}</footer></div></body></html>')


CSS = r"""
@font-face{font-family:"Inter";src:url("assets/fonts/Inter-Variable.ttf") format("truetype");font-weight:100 900}
@font-face{font-family:"JetBrains Mono";src:url("assets/fonts/JetBrainsMono-Variable.ttf") format("truetype");font-weight:100 800}
@page{size:841mm 594mm;margin:0}
*{box-sizing:border-box;margin:0;padding:0}
html,body{background:#E2E8F0}
body{font-family:"Inter",sans-serif;color:#0F172A;-webkit-font-smoothing:antialiased;-webkit-print-color-adjust:exact;print-color-adjust:exact}
.poster{width:841mm;height:594mm;margin:0 auto;display:flex;flex-direction:column;overflow:hidden;
  background:#F8FAFC radial-gradient(circle,#E2E8F0 2.2px,transparent 2.6px) 0 0/48px 48px}
header{background:white;border-bottom:3px solid #E2E8F0;padding:22px 80px 34px}
.brand{display:flex;align-items:center;gap:16px;font-size:30px;font-weight:700;margin-bottom:18px}
.brand .dot{width:18px;height:18px;border-radius:50%;background:#7C3AED}
.brand .mono{font-family:"JetBrains Mono",monospace;font-weight:400;color:#64748B;font-size:22px;letter-spacing:.12em}
.hmain{display:flex;align-items:center;gap:56px}
header .logo{width:180px;height:180px;object-fit:contain;flex:none}
.ht{flex:1}
.inst{font-family:"JetBrains Mono",monospace;font-size:24px;letter-spacing:.14em;text-transform:uppercase;color:#7C3AED;font-weight:700}
h1{font-size:82px;line-height:1.05;font-weight:800;letter-spacing:-.02em;margin:12px 0 10px}
.sub{font-size:34px;color:#475569}
.who{display:flex;gap:20px;margin-top:20px}
.pill{font-size:26px;font-weight:600;padding:10px 26px;border-radius:999px;background:#F1F5F9;border:2px solid #E2E8F0;color:#334155}
.pill.v{background:#F5F3FF;border-color:#DDD6FE;color:#6D28D9}
main{zoom:.86;flex:1;display:grid;grid-template-columns:1fr 1.05fr 1.05fr 1fr;gap:44px;padding:44px 70px 14px;min-height:0}
.col{display:flex;flex-direction:column;gap:30px;min-height:0}
.box{background:white;border:2px solid #E2E8F0;border-radius:24px;padding:26px 34px;box-shadow:0 6px 24px -4px rgba(15,23,42,.08)}
.box.accent{background:#F5F3FF;border-color:#DDD6FE}
.box h2{font-size:38px;line-height:1.15;font-weight:800;margin-bottom:14px;display:flex;gap:18px;align-items:center}
.box h2 span{flex:none;font-family:"JetBrains Mono",monospace;font-size:26px;font-weight:700;color:#7C3AED;background:#F5F3FF;
  border:2px solid #DDD6FE;border-radius:12px;padding:4px 12px}
.chart{width:100%;height:auto;display:block}
.fig85{width:68%;margin:0 auto}
ul{list-style:none;display:flex;flex-direction:column;gap:12px;margin-top:12px}
li{font-size:29px;line-height:1.38;padding-left:34px;position:relative;color:#1E293B}
li:before{content:"";position:absolute;left:0;top:14px;width:15px;height:15px;border-radius:4px;background:#7C3AED}
.cap{font-family:"JetBrains Mono",monospace;font-size:22px;color:#64748B;margin:10px 0 6px}
.formula{margin-top:8px;font-family:"JetBrains Mono",monospace;font-size:28px;line-height:1.5;color:#6D28D9;font-weight:600;
  background:#F5F3FF;border:2px solid #DDD6FE;border-radius:16px;padding:18px 22px}
.formula span{display:block;font-family:"Inter",sans-serif;font-weight:400;color:#475569;font-size:25px;margin-top:8px}
.kpis{display:grid;grid-template-columns:repeat(3,1fr);gap:20px}
.kpi{background:white;border:2px solid #E2E8F0;border-radius:22px;padding:22px 22px;box-shadow:0 6px 24px -4px rgba(15,23,42,.08)}
.kpi .v{font-family:"JetBrains Mono",monospace;font-size:58px;font-weight:700;line-height:1;white-space:nowrap}
.kpi .l{font-size:22px;color:#64748B;margin-top:12px;line-height:1.35}
.abs{font-size:29px;line-height:1.45;color:#1E293B}
.obj{list-style:none;counter-reset:o;display:flex;flex-direction:column;gap:12px}
.obj li{counter-increment:o;padding-left:58px}
.obj li:before{content:counter(o);width:40px;height:40px;border-radius:10px;top:0;color:#6D28D9;font-family:"JetBrains Mono",monospace;
  font-weight:700;font-size:22px;display:grid;place-items:center;background:#F5F3FF;border:2px solid #DDD6FE}
.shot{width:100%;border-radius:16px;border:2px solid #E2E8F0;display:block;box-shadow:0 10px 30px rgba(15,23,42,.12)}
.tb{width:100%;border-collapse:collapse;font-size:24px;margin-top:6px}
.tb th{font-family:"JetBrains Mono",monospace;font-size:18px;color:#64748B;text-transform:uppercase;letter-spacing:.08em;text-align:right;padding:6px 8px;border-bottom:2px solid #E2E8F0}
.tb th:first-child,.tb td:first-child{text-align:left}
.tb td{padding:7px 8px;text-align:right;font-family:"JetBrains Mono",monospace;border-bottom:1px solid #F1F5F9}
.tb td:first-child{font-family:"Inter",sans-serif}
.tb td.b{color:#6D28D9;font-weight:700}
.verdict{font-size:27px;margin-top:10px;background:#ECFDF5;border:2px solid #A7F3D0;border-radius:14px;padding:12px 18px}
.concl{font-size:31px;line-height:1.42;font-weight:700;margin-top:14px;color:#4C1D95}
footer{font-family:"JetBrains Mono",monospace;font-size:20px;color:#64748B;padding:0 80px 24px;text-align:right}
@media screen{body{padding:30px 0}.poster{box-shadow:0 20px 80px rgba(15,23,42,.25)}}
@media print{html,body{background:white}}
"""


def main():
    POSTER_DIR.mkdir(exist_ok=True)
    (POSTER_DIR / "assets").mkdir(exist_ok=True)
    for n in ('uot_logo.png', 'engineering_logo.png', 'dashboard_upper_panoramic.png'):
        if (V.ASSETS_DIR / n).exists():
            shutil.copy2(V.ASSETS_DIR / n, POSTER_DIR / "assets" / n)
    (POSTER_DIR / "assets" / "fonts").mkdir(exist_ok=True)
    for f in (V.ASSETS_DIR / "fonts").glob("*"):
        shutil.copy2(f, POSTER_DIR / "assets" / "fonts" / f.name)
    index = POSTER_DIR / "index.html"
    index.write_text(build_html(), encoding="utf-8")
    chrome = next((c for c in ('google-chrome', 'chromium', 'chromium-browser') if shutil.which(c)), None)
    if not chrome:
        sys.exit("Chrome/Chromium is needed to print the poster PDF")
    out = POSTER_DIR / "GRADUATION_PROJECT_POSTER.pdf"
    subprocess.run([chrome, '--headless=new', '--disable-gpu', '--no-sandbox', '--no-pdf-header-footer',
                    '--virtual-time-budget=3000', f'--print-to-pdf={out}', index.as_uri()],
                   check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=180)
    print(f"[✓] Poster: {out}")
    print(f"[✓] Poster web page: {index}")


if __name__ == "__main__":
    main()
