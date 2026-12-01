#!/usr/bin/env python3
"""
Build the defense deck in the dashboard's visual style, from the saved results:

  EC499slides/EC499_Final_Defense_Presentation.pptx   native PowerPoint, editable, on-click animations
  EC499slides/index.html                              the same deck in a browser (click / arrow keys)
  EC499slides/EC499_Defense_Slides.pdf                printed from index.html (every element visible)
  EC499slides/rendered/slide_NN.png                   preview images

Naming: "D3QN" is the final, planner-taught model; "D3QN (base)" is the original model.
Fonts: Inter and JetBrains Mono (open licence, in assets/fonts; install them on the presenting computer
for an exact match, otherwise PowerPoint substitutes a similar font).

Usage: python EC499slides/build_deck.py
"""
import json
import math
import shutil
import subprocess
import sys
from pathlib import Path

SLIDES_DIR = Path(__file__).resolve().parent
PROJECT_DIR = SLIDES_DIR.parent
sys.path.insert(0, str(SLIDES_DIR))
for sub in ('', 'controller', 'agent', 'topology', 'EC499tests'):
    p = str(PROJECT_DIR / sub)
    if p not in sys.path:
        sys.path.insert(0, p)

import visuals as V  # noqa: E402  (loads results_data and the saved results)
import deck_engine as E  # noqa: E402
from deck_engine import (AMBER, BG, CARD, CYAN, DIM, EMERALD, INK, INK2, LINE, MUTED, ROSE, SURFACE,  # noqa: E402
                         VIOLET, VIOLET_BG, Slide, card, image, line, oval, pill, poly, rect, text)

rd = V.rd
ASSETS = SLIDES_DIR / 'assets'
RENDER_DIR = SLIDES_DIR / 'rendered'
PPTX = SLIDES_DIR / 'EC499_Final_Defense_Presentation.pptx'
PDF = SLIDES_DIR / 'EC499_Defense_Slides.pdf'
INDEX = SLIDES_DIR / 'index.html'

TITLE = 'Reinforcement Learning for Adaptive Traffic Engineering in Software-Defined Networks'
AUTHOR, AUTHOR_ID, SUPERVISOR = 'Maher Abdulnasir Alqadhi', '2210249576', 'Dr. Suad El-Geder'

# Dashboard algorithm colours (controller/static/index.html ALGO_COLORS)
# Same colours as the dashboard: department cyan for D3QN, muted colours for the baselines
C = {'D3QN': '#1A8AA0', 'D3QN (base)': '#9ADDE9', 'Greedy': '#4D4D4D', 'WSP': '#C98A2B', 'LLR': '#9C6FB0',
     'OSPF': '#8C939B', 'ECMP': '#5E9A6B', 'Dijkstra': '#B9534A', 'SPF': '#B9534A', 'Planner': '#2F6E8E'}
GOOD, BAD, UNCLEAR = '#2E8B57', '#C0392B', '#D5DADF'

SECTIONS = [('01', 'Problem and approach'), ('02', 'Method and training'), ('03', 'Results'),
            ('04', 'Beating Greedy'), ('05', 'System and conclusion')]


# ----------------------------------------------------------------------------------------------
# Layout helpers
# ----------------------------------------------------------------------------------------------

def est_lines(s, w, size):
    cpl = max(8, int(w / (size * 0.53)))
    return sum(max(1, math.ceil(len(part) / cpl)) for part in str(s).replace('**', '').split('\n'))


def est_h(s, w, size, lh=1.3):
    return est_lines(s, w, size) * size * lh


class Deck:
    def __init__(self):
        self.slides = []

    def new(self, section, kicker, title, notes, source=''):
        s = Slide(notes=notes, title=title)
        s.section, s.source = section, source
        s.add(_chrome(section), text(96, 112, 1500, 30, kicker, size=20, color=VIOLET, bold=True, mono=True,
                                     spacing=3, upper=True))
        s.add(text(96, 150, 1728, 130, title, size=46, bold=True, line_h=1.15))
        self.slides.append(s)
        return s


def _chrome(section):
    """Plain header: university crest, department line, thin cyan rule; section name on the right."""
    out = [image(48, 17, 66, 44, 'assets/uot_logo.png'), image(124, 16, 46, 46, 'assets/ce_mark.png'),
           text(186, 17, 1000, 44, 'EC499 Graduation Project · Department of Computer Engineering, University of Tripoli',
                size=18, color=DIM, valign='m'),
           rect(0, 76, 1920, 3, fill=CYAN)]
    if section:
        out.append(text(1200, 17, 672, 44, section, size=18, color=INK2, bold=True, align='r', valign='m'))
    return out


def footer(s, n, total):
    s.add(rect(96, 1022, 1728, 1.5, fill=LINE),
          text(96, 1034, 1300, 28, s.source, size=15, color=MUTED, mono=True),
          text(1224, 1034, 600, 28, f'{AUTHOR} · {n} / {total}', size=15, color=MUTED, mono=True, align='r'))


def legend(x, y, label, color, g=1, delay=0, size=21, w=260):
    return [rect(x, y + size * 0.3, size * 0.9, size * 0.9, fill=color, radius=3, g=g, delay=delay),
            text(x + size * 1.5, y, w - size * 1.5, size * 1.5, label, size=size, g=g, delay=delay, valign='m')]


def bullets(x, y, w, items, g=1, size=28, gap=22, stagger=150, color=INK):
    out, yy = [], y
    for k, it in enumerate(items):
        h = est_h(it, w - 34, size, 1.32)
        out += [rect(x, yy + size * 0.42, 12, 12, fill=VIOLET, radius=3, g=g, delay=k * stagger),
                text(x + 32, yy, w - 32, h, it, size=size, color=color, g=g, delay=k * stagger, line_h=1.32)]
        yy += h + gap
    return out, yy


def kpi(x, y, w, h, value, label, color=INK, g=1, delay=0, vsize=56):
    return card(x, y, w, h, g=g, delay=delay) + [
        text(x + 26, y + 18, w - 52, vsize * 1.15, value, size=vsize, bold=True, mono=True, color=color, g=g, delay=delay),
        text(x + 26, y + 26 + vsize * 1.15, w - 52, h - vsize * 1.15 - 34, label, size=19, color=DIM, g=g, delay=delay,
             line_h=1.3)]


def hbar_chart(x, y, w, rows, g=1, row_h=58, label_w=210, fmt='{:.2f}', vmax=None, stagger=110, size=22):
    vmax = vmax or max(r[1] for r in rows) * 1.08
    bw = w - label_w - 110
    out = []
    for k, (lab, v, col, strong) in enumerate(rows):
        yy = y + k * row_h
        out += [text(x, yy, label_w - 18, row_h * 0.7, lab, size=size, bold=strong, align='r', valign='m',
                     color=INK if strong else INK2, g=g, delay=k * stagger),
                rect(x + label_w, yy + row_h * 0.12, bw, row_h * 0.46, fill=CARD, radius=6, g=g, delay=k * stagger),
                rect(x + label_w, yy + row_h * 0.12, max(4, bw * v / vmax), row_h * 0.46, fill=col, radius=6, g=g,
                     anim='wipe', delay=k * stagger),
                text(x + label_w + bw * v / vmax + 12, yy, 120, row_h * 0.7, fmt.format(v), size=size - 1, mono=True,
                     bold=strong, valign='m', g=g, delay=k * stagger + 300)]
    return out


def gain_chart(x, y, w, rows, g=1, row_h=64, label_w=250, zero_label='Greedy', stagger=140):
    """rows: (label, mean, lo, hi, colour); positive = cheaper than the reference."""
    lo_all = min(min(r[2], r[1], 0) for r in rows)
    hi_all = max(max(r[3], r[1], 0) for r in rows)
    span = (hi_all - lo_all) or 1
    lo_all -= 0.06 * span
    hi_all += 0.28 * span
    pw = w - label_w

    def X(v):
        return x + label_w + pw * (v - lo_all) / (hi_all - lo_all)
    h = row_h * len(rows)
    out = [line(X(0), y - 8, X(0), y + h + 4, color=INK2, width=2, dash=True, g=g),
           text(X(0) - 80, y + h + 8, 160, 26, zero_label, size=17, color=DIM, mono=True, align='c', g=g)]
    for k, (lab, m, lo, hi, col) in enumerate(rows):
        yy = y + k * row_h
        xa, xb = sorted((X(0), X(m)))
        d = k * stagger
        out += [text(x, yy, label_w - 18, row_h * 0.8, lab, size=21, bold=True, align='r', valign='m', g=g, delay=d),
                rect(xa, yy + row_h * 0.18, max(4, xb - xa), row_h * 0.46, fill=col, radius=5, g=g, delay=d,
                     anim='wipe'),
                line(X(lo), yy + row_h * 0.41, X(hi), yy + row_h * 0.41, color=INK, width=2, g=g, delay=d + 250),
                line(X(lo), yy + row_h * 0.25, X(lo), yy + row_h * 0.57, color=INK, width=2, g=g, delay=d + 250),
                line(X(hi), yy + row_h * 0.25, X(hi), yy + row_h * 0.57, color=INK, width=2, g=g, delay=d + 250),
                (text(max(X(hi), X(m)) + 10, yy, 140, row_h * 0.8, f'{m:+.1f}%', size=20, bold=True, mono=True,
                      valign='m', g=g, delay=d + 300) if m >= 0 else
                 (text(min(X(lo), X(m)) - 130, yy, 120, row_h * 0.8, f'{m:+.1f}%', size=20, bold=True, mono=True,
                       valign='m', align='r', g=g, delay=d + 300) if min(X(lo), X(m)) - 130 > x + label_w else
                  text(X(0) + 12, yy, 120, row_h * 0.8, f'{m:+.1f}%', size=20, bold=True, mono=True, valign='m',
                       g=g, delay=d + 300)))]
    return out


def table(x, y, cols, header, rows, g=1, row_h=56, size=22, stagger=90, bold_rows=(), hl_cells=(), first_bold=True):
    """cols: widths; rows: lists of strings; hl_cells: {(r, c)} highlighted (best)."""
    out = [text(x + sum(cols[:i]) + 14, y, cols[i] - 20, row_h * 0.8, h, size=15, color=DIM, bold=True, mono=True,
                spacing=1.5, upper=True, valign='m', align='l' if i == 0 else 'r', g=g) for i, h in enumerate(header)]
    out.append(rect(x, y + row_h * 0.85, sum(cols), 2, fill=LINE, g=g))
    for r, row in enumerate(rows):
        yy = y + row_h * (r + 1)
        d = (r + 1) * stagger
        if r in bold_rows:
            out.append(rect(x, yy + 3, sum(cols), row_h - 6, fill=VIOLET_BG, radius=10, g=g, delay=d))
        for c, val in enumerate(row):
            cx = x + sum(cols[:c])
            if (r, c) in hl_cells:
                out.append(rect(cx + 8, yy + 8, cols[c] - 10, row_h - 16, fill='#DFF1E6', radius=6, g=g, delay=d))
            out.append(text(cx + 14, yy, cols[c] - 28, row_h, val, size=size, mono=c > 0,
                            bold=(r in bold_rows) or (c == 0 and first_bold and False), align='l' if c == 0 else 'r',
                            valign='m', color=VIOLET if r in bold_rows else INK, g=g, delay=d))
    return out


def arrow(x1, y1, x2, y2, g=1, delay=0, color=MUTED):
    return line(x1, y1, x2, y2, color=color, width=3, arrow=True, g=g, delay=delay)


def flow_boxes(x, y, w, h, boxes, g=1, gap=46, hl=None, stagger=220, size=24):
    bw = (w - gap * (len(boxes) - 1)) / len(boxes)
    out = []
    for k, (head, sub) in enumerate(boxes):
        bx = x + k * (bw + gap)
        strong = hl == k
        out += card(bx, y, bw, h, g=g, delay=k * stagger, fill=VIOLET_BG if strong else SURFACE,
                    stroke=VIOLET if strong else LINE)
        out += [text(bx + 20, y + 18, bw - 40, 40, head, size=size, bold=True, color=VIOLET if strong else INK, g=g,
                     delay=k * stagger),
                text(bx + 20, y + 24 + size * 1.4, bw - 40, h - 40 - size * 1.4, sub, size=18, color=DIM, g=g,
                     delay=k * stagger, line_h=1.3)]
        if k < len(boxes) - 1:
            out.append(arrow(bx + bw + 6, y + h / 2, bx + bw + gap - 6, y + h / 2, g=g, delay=k * stagger + 150))
    return out


# ----------------------------------------------------------------------------------------------
# Data
# ----------------------------------------------------------------------------------------------

def data():
    d = V.load()
    fin = rd.improved_existing()
    d['final'] = fin['results'] if fin else None
    d['final_rows'] = rd.final_model_table_rows()
    d['v4'] = rd.v4_results()
    d['v4train'] = rd.v4_training()
    d['v4train1'] = rd.v4_training('v4')
    d['final_tests'] = rd.final_tests()
    d['mn_final'] = rd.mininet_final()
    d['foresight'] = rd.foresight()
    d['strong'] = rd.strong_planner_dev()
    return d


def walkthrough():
    """A real decision on a loaded NSFNET (test workload seed 42, after 20 flows)."""
    try:
        import config
        from benchmark_routing_algorithms import generate_flow_specs
        from dqn_router import DQNRoutingAgent
        from evaluate_foresight_headroom import _fresh_state, _place
        from policy_selector import select_dqn_path
        from topology_library import get_topology
        from v4_policy import V4Policy, default_model_path
    except Exception:
        return None
    g, meta = get_topology('nsfnet')
    sm = _fresh_state('nsfnet', g, meta)
    flows = generate_flow_specs(meta.get('edge_nodes', list(g.nodes())), len(g), seed=42, count=150)
    for i, f in enumerate(flows[:20]):
        c = sm.get_candidate_paths(f[0], f[1], k=4)
        if c:
            _place(sm, i, sm.greedy_min_cost_path(c, f[2]), f)
    src, dst, mbps, _ = flows[20]
    cands = [list(p) for p in sm.get_candidate_paths(src, dst, k=4)]
    agent = DQNRoutingAgent()
    agent.load(config.DEFAULT_MODEL_PATH)
    base = select_dqn_path(agent, sm, src, dst, candidate_paths=cands, demand_mbps=mbps, mode='pure')
    fin = V4Policy(default_model_path()).select(sm, src, dst, candidate_paths=cands, demand_mbps=mbps)
    greedy = sm.greedy_min_cost_path(cands, mbps)
    rows = [{'path': p, 'hops': len(p) - 1, 'cost': sm.post_placement_cost(p, mbps),
             'who': [n for n, f in (('OSPF', k == 0), ('Greedy', p == greedy), ('D3QN', p == fin['path']),
                                    ('D3QN (base)', p == base['path'])) if f]} for k, p in enumerate(cands)]
    return {'src': src, 'dst': dst, 'mbps': mbps, 'rows': rows}


# ----------------------------------------------------------------------------------------------
# Slides
# ----------------------------------------------------------------------------------------------

def build(d):
    K = d['K']
    D = Deck()
    fr = d['final_rows']
    std = fr[0] if fr else None

    # 1 · title ---------------------------------------------------------------------------------
    s = Slide(notes='Introduce yourself, the supervisor and the idea: a learned per-flow path selector inside a real SDN '
                    'controller, compared fairly with the strongest baseline.', title='Title')
    s.section, s.source = '', ''
    s.add(_chrome(''))
    s.add(image(96, 126, 144, 96, 'assets/uot_logo.png'), image(256, 114, 91, 120, 'assets/ce_logo.png'),
          text(372, 138, 700, 80, 'University of Tripoli\nFaculty of Engineering · Department of Computer Engineering',
               size=20, color=DIM, line_h=1.45))
    s.add(text(96, 290, 980, 30, 'Graduation project · EC499 · Spring 2026', size=20, color=VIOLET, bold=True, mono=True,
               spacing=3, upper=True))
    s.add(text(96, 336, 940, 320, 'Reinforcement Learning for Adaptive Traffic Engineering in Software-Defined Networks',
               size=62, bold=True, line_h=1.1))
    s.add(text(96, 668, 900, 90, 'A Dueling Double DQN that picks the route of every new flow inside an OpenFlow 1.3 '
                                 'controller, tested against six routing baselines.', size=26, color=INK2, line_h=1.4))
    for x, cw, (h, v) in zip((96, 476, 776), (360, 280, 280), (('Candidate', f'{AUTHOR}\n{AUTHOR_ID}'),
                                                              ('Supervisor', SUPERVISOR),
                                                              ('Defense', 'EC499 · Spring 2026'))):
        s.add(card(x, 820, cw, 130), text(x + 24, 840, cw - 40, 26, h, size=16, color=VIOLET, bold=True, mono=True,
                                          spacing=2, upper=True),
              text(x + 24, 874, cw - 40, 70, v, size=21, bold=True, line_h=1.3))
    s.add(rect(1090, 250, 760, 470, fill=SURFACE, stroke=LINE, stroke_w=1.5, radius=18, shadow=True, g=1),
          image(1106, 266, 728, 404, 'assets/dashboard_upper_panoramic.png', g=1, radius=10),
          text(1106, 680, 728, 30, 'The live dashboard of the controller', size=18, color=DIM, mono=True, g=1, align='c'))
    D.slides.append(s)

    # 2 · outline --------------------------------------------------------------------------------
    s = D.new('', 'Outline', 'From a routing problem to a tested controller',
              'Five parts: the problem, the method, the results, how the final model beats the strongest baseline, '
              'and the working system.')
    for k, (n, t) in enumerate(SECTIONS):
        x, y = 96 + (k % 3) * 580, 330 + (k // 3) * 230
        s.add(card(x, y, 550, 190, g=1, delay=k * 160),
              text(x + 34, y + 30, 200, 80, n, size=64, bold=True, mono=True, color=VIOLET, g=1, delay=k * 160),
              text(x + 34, y + 120, 480, 50, t, size=30, bold=True, g=1, delay=k * 160))

    def divider(k, line2):
        n, t = SECTIONS[k]
        s = Slide(notes=f'Part {n}: {t}.', title=t)
        s.section, s.source = f'{n} · {t}', ''
        s.add(_chrome(f'{n} · {t}'),
              rect(96, 300, 12, 420, fill=VIOLET, radius=6, g=0),
              text(150, 290, 900, 260, n, size=240, bold=True, mono=True, color='#CDEEF4', line_h=1.0),
              text(150, 560, 1500, 110, t, size=84, bold=True, line_h=1.1),
              text(152, 680, 1500, 40, f'Part {n} of 05 · {line2}', size=26, color=DIM, mono=True))
        D.slides.append(s)

    # 3 · part 1 --------------------------------------------------------------------------------
    divider(0, 'why shortest-path routing is not enough')

    s = D.new('01 · Problem and approach', 'Motivation', 'Shortest-path routing sends every flow down the same links, '
              'however full they are',
              'Start from the failure everyone knows: shortest path ignores load. The real competitors are the '
              'load-aware heuristics and above all Greedy, which optimises the agent\'s own cost directly.')
    # network diagram
    nodes = {'S': (170, 470), 'A': (450, 470), 'D': (730, 470), 'B': (300, 700), 'C': (600, 700)}
    for a, b, hot in (('S', 'A', 1), ('A', 'D', 1), ('S', 'B', 0), ('B', 'C', 0), ('C', 'D', 0)):
        (x1, y1), (x2, y2) = nodes[a], nodes[b]
        s.add(line(x1, y1, x2, y2, color=ROSE if hot else '#CBD5E1', width=10 if hot else 5, g=1))
    for n, (x, y) in nodes.items():
        s.add(oval(x - 34, y - 34, 68, 68, fill=SURFACE, stroke=INK, stroke_w=3, g=1),
              text(x - 34, y - 34, 68, 68, n, size=26, bold=True, align='c', valign='m', g=1))
    s.add(text(120, 380, 680, 30, 'shortest path (2 hops): every flow, 95 % utilised', size=20, color=ROSE, bold=True,
               align='c', g=1),
          text(200, 760, 500, 30, 'detour (3 hops): almost idle', size=20, color=DIM, align='c', g=1))
    b, _ = bullets(920, 330, 900, ['**OSPF / Dijkstra** keep one path per switch pair and never look at load.',
                                   '**ECMP** spreads only over equal-cost paths.',
                                   '**WSP / LLR** look at load, but not at the size of the flow being placed.',
                                   '**Greedy** places the flow on each candidate and takes the cheapest: the '
                                   'strongest baseline.'], g=2, size=27)
    s.add(b)
    s.add(card(920, 850, 900, 120, g=3, fill=VIOLET_BG, stroke='#CDEEF4', accent=VIOLET),
          text(956, 868, 840, 90, '**Goal:** for every new flow, pick the path that keeps hops, delay, jitter, loss and '
                                  'congestion low over a whole stream of flows.', size=24, g=3, line_h=1.35))

    s = D.new('01 · Problem and approach', 'Approach', 'A learned agent chooses one of four candidate paths for each '
              'new flow, inside a real SDN controller',
              'Walk the loop left to right. Each placed flow holds bandwidth, so the next decision sees a different '
              'network.')
    s.add(flow_boxes(96, 330, 1728, 190, [('Network', 'flows arrive; switches count bytes per port'),
                                          ('Measure', 'OpenFlow 1.3 port and flow statistics'),
                                          ('Describe', '4 candidate paths → 22-number state'),
                                          ('Decide', f'D3QN scores each path · {d["decision_ms"]:.2f} ms'),
                                          ('Install', 'routing module writes OpenFlow rules')], g=1, hl=3))
    s.add(line(1640, 540, 1640, 590, color=VIOLET, width=3, g=1, delay=1000),
          line(1640, 590, 260, 590, color=VIOLET, width=3, g=1, delay=1000),
          line(260, 590, 260, 536, color=VIOLET, width=3, arrow=True, g=1, delay=1000),
          text(560, 596, 800, 30, 'the placed flow changes the load the next decision sees', size=19, color=VIOLET,
               bold=True, align='c', g=1, delay=1000))
    for k, (v, l) in enumerate((('27,269', 'parameters in the dueling Q-network'),
                                (f'{d["decision_ms"]:.2f} ms', 'per routing decision on a CPU'),
                                ('Ryu · OF 1.3', 'controller; Mininet + Open vSwitch for packet tests'))):
        s.add(kpi(96 + k * 590, 700, 548, 220, v, l, color=VIOLET if k == 0 else INK, g=2, delay=k * 150))

    # 4 · part 2 --------------------------------------------------------------------------------
    divider(1, 'what the agent sees, how it is scored and trained')

    s = D.new('02 · Method and training', 'Method', 'The agent sees 22 numbers and is scored by one routing cost that '
              'every baseline shares',
              'Projected utilisation exposes thin links that look idle. The quadratic barrier above 70 % makes '
              'near-saturated paths expensive.')
    cols = ['load', 'load + flow', 'delay', 'hops', 'cost after']
    for c, h in enumerate(cols):
        s.add(text(250 + c * 128, 316, 120, 50, h, size=16, color=DIM, bold=True, mono=True, align='c', g=1))
    for r in range(4):
        s.add(text(96, 372 + r * 86, 140, 60, f'path {r + 1}', size=22, bold=True, valign='m', g=1, delay=r * 120))
        for c in range(5):
            hl = c in (1, 4)
            s.add(rect(250 + c * 128, 372 + r * 86, 116, 64, fill=VIOLET_BG if hl else SURFACE,
                       stroke=VIOLET if hl else LINE, stroke_w=1.5, radius=10, g=1, delay=r * 120))
    s.add(text(96, 726, 140, 60, 'global', size=22, bold=True, valign='m', g=1, delay=500),
          rect(250, 726, 244, 64, fill='#FBF3E2', stroke=AMBER, stroke_w=1.5, radius=10, g=1, delay=500),
          text(250, 726, 244, 64, 'peak network load', size=18, align='c', valign='m', g=1, delay=500),
          rect(506, 726, 244, 64, fill='#FBF3E2', stroke=AMBER, stroke_w=1.5, radius=10, g=1, delay=500),
          text(506, 726, 244, 64, 'demand of this flow', size=18, align='c', valign='m', g=1, delay=500),
          text(96, 820, 800, 40, '4 paths × 5 numbers + 2 global = **22 numbers**', size=24, g=1, delay=600))
    s.add(card(960, 316, 864, 300, g=2, accent=VIOLET),
          text(996, 338, 800, 30, 'routing cost of the placed flow', size=18, color=DIM, mono=True, g=2),
          text(996, 384, 800, 160, 'cost = 0.35·hops + 0.06·delay\n     + 1.0·(u² + 12·max(0, u − 0.7)²)\n'
                                   '     + 0.25·jitter + 0.50·loss', size=27, mono=True, bold=True, color=VIOLET, g=2,
               line_h=1.5),
          text(996, 556, 800, 40, 'reward = −0.1 × cost, measured after placing the flow', size=20, color=DIM, g=2))
    b, _ = bullets(960, 670, 864, ['**Load + flow** adds this flow to each path, which exposes thin links that look idle.',
                                   'The size of the state does not depend on the network, so **one model runs on every '
                                   'topology**.',
                                   'Every algorithm is judged on **this same cost**.'], g=3, size=24, gap=16)
    s.add(b)

    s = D.new('02 · Method and training', 'Training', 'Trained on streams of flows; chosen on validation data, never on '
              'the test set',
              'Dueling Double DQN with prioritised replay. The test workloads and unseen meshes were never used to pick '
              'the model.', 'Source: deployed run, training_metrics.csv')
    ys = d['curve']
    if ys:
        x0, y0, w, h = 150, 340, 820, 420
        lo, hi = min(ys), max(ys)
        pts = [(x0 + w * i / (len(ys) - 1), y0 + h - h * (v - lo) / (hi - lo or 1)) for i, v in enumerate(ys)]
        s.add(rect(x0, y0, w, h, fill=SURFACE, stroke=LINE, stroke_w=1.5, radius=10, g=1),
              poly(pts, color=VIOLET, width=4, g=1, anim='wipe', delay=200),
              text(x0, y0 + h + 12, w, 30, 'episode → (50-episode mean of the reward)', size=18, color=DIM, mono=True,
                   align='c', g=1),
              text(x0 - 60, y0 - 4, 50, 30, f'{hi:.0f}', size=16, color=DIM, mono=True, align='r', g=1),
              text(x0 - 80, y0 + h - 24, 70, 30, f'{lo:.0f}', size=16, color=DIM, mono=True, align='r', g=1))
    for k, (v, l) in enumerate(((f'{K["episodes"]:,}', f'episodes of {K["flows_per_episode"]} flows'),
                                (f'{K["decisions"]:,}', 'routing decisions'),
                                (f'{K["train_time_s"]:.0f} s', 'training time on one CPU'),
                                ('10', 'models trained (γ ∈ {0, 0.9} × 5 seeds)'))):
        s.add(kpi(1040 + (k % 2) * 400, 330 + (k // 2) * 200, 380, 180, v, l, color=VIOLET if k == 0 else INK, g=2,
                  delay=k * 120, vsize=50))
    s.add(flow_boxes(1040, 760, 780, 200, [('Validation', 'seed 7 · fabrics + 5 meshes'),
                                           ('Choose', 'lowest validation cost'),
                                           ('Test once', 'seed 42 · unseen meshes · fresh set')], g=3, hl=2, gap=30,
                     size=21))

    wt = walkthrough()
    if wt:
        s = D.new('02 · Method and training', 'Walkthrough',
                  f'One flow, step by step: s{wt["src"]} → s{wt["dst"]}, {wt["mbps"]:.1f} Mbps on a loaded NSFNET',
                  'A real decision on NSFNET after the first 20 test flows were placed. Hop count says take the top path; '
                  'the cost with the flow placed says avoid it.',
                  'Computed when the deck is built: test workload seed 42, NSFNET, flow 21')
        rows = [[' → '.join(f's{n}' for n in r['path']), str(r['hops']), f'{r["cost"]:.2f}', ' · '.join(r['who'])]
                for r in wt['rows']]
        pick = [i for i, r in enumerate(wt['rows']) if 'D3QN' in r['who']]
        s.add(table(96, 320, [620, 160, 360, 588], ['candidate path', 'hops', 'cost with flow placed', 'who picks it'],
                    rows, g=1, row_h=74, size=24, bold_rows=pick))
        o = wt['rows'][0]
        f_ = next(r for r in wt['rows'] if 'D3QN' in r['who'])
        b, _ = bullets(96, 760, 1728, [f'The shortest paths are already loaded: OSPF would pay **{o["cost"]:.1f}**.',
                                       f'D3QN takes a longer, idle path costing **{f_["cost"]:.2f}**'
                                       + (', the same one as Greedy.' if 'Greedy' in f_['who'] else '.'),
                                       'One forward pass of the network: under a millisecond.'], g=2, size=26, gap=12)
        s.add(b)

    # 5 · part 3 --------------------------------------------------------------------------------
    divider(2, 'fixed test sets, unseen networks, packet-level trials')

    s = D.new('03 · Results', 'Experiments', 'Eight policies route the same stream of flows on the same networks',
              'Every algorithm routes exactly the same flows on its own copy of the network, so the differences come '
              'from routing decisions only.')
    s.add(card(96, 320, 560, 560, g=1), text(130, 344, 500, 30, 'Policies', size=18, color=VIOLET, bold=True, mono=True,
                                              spacing=2, upper=True, g=1))
    for k, a in enumerate(['D3QN', 'D3QN (base)', 'Greedy', 'WSP', 'LLR', 'ECMP', 'OSPF', 'Dijkstra']):
        s.add(legend(130 + (k % 2) * 250, 396 + (k // 2) * 62, a, C[a], g=1, delay=k * 70, w=240))
    s.add(text(130, 680, 500, 180, 'Greedy places the flow on every candidate and takes the one with the lowest cost: '
                                   'the strongest baseline.', size=21, color=INK2, g=1, line_h=1.4))
    s.add(card(684, 320, 560, 560, g=2), text(718, 344, 500, 30, 'Networks', size=18, color=VIOLET, bold=True, mono=True,
                                               spacing=2, upper=True, g=2),
          text(718, 396, 500, 60, '5 reference fabrics', size=32, bold=True, g=2),
          text(718, 450, 500, 80, 'Tree · Fat-Tree · Abilene · NSFNET · Spine-Leaf', size=21, color=INK2, g=2),
          text(718, 560, 500, 60, '20 unseen random meshes', size=32, bold=True, g=2),
          text(718, 614, 500, 120, '10–20 switches each; never used for training or for choosing a model', size=21,
               color=INK2, g=2, line_h=1.4))
    s.add(card(1272, 320, 552, 560, g=3), text(1306, 344, 500, 30, 'Workload', size=18, color=VIOLET, bold=True,
                                                mono=True, spacing=2, upper=True, g=3),
          text(1306, 396, 490, 60, '150 flows of 3–7 Mbps', size=32, bold=True, g=3),
          text(1306, 450, 490, 90, 'one every 0.4 s, each held 15–30 s; heavy variant: 40 flows of 15–60 Mbps', size=21,
               color=INK2, g=3, line_h=1.4),
          text(1306, 590, 490, 60, 'Queue model', size=32, bold=True, g=3),
          text(1306, 644, 490, 120, 'delay and loss from M/M/1/K queues; packet-level Mininet tests come later', size=21,
               color=INK2, g=3, line_h=1.4))

    # headline
    base_means = dict(d['means'])
    base_means['D3QN (base)'] = base_means.pop('D3QN')
    if std:
        base_means['D3QN'] = std[1]
    order = sorted(base_means, key=base_means.get)
    red = 100 * (base_means['D3QN'] - K['base_cost']) / K['base_cost']
    vsg = 100 * (base_means['D3QN'] - base_means['Greedy']) / base_means['Greedy']
    s = D.new('03 · Results', 'Results · 5 fabrics', f'D3QN is {abs(red):.0f} % cheaper than the best classical method '
              + (f'and {abs(vsg):.1f} % cheaper than Greedy' if vsg < -0.5 else f'and level with Greedy ({vsg:+.1f} %)'),
              'Both halves: much cheaper than classical routing, and cheaper than Greedy, which optimises the same cost '
              'directly, on this test set. The base model was 4.6 % dearer than Greedy; the final model closes that gap. '
              'On its own untouched test set the standard-traffic gain is not significant (later slide).',
              'Source: logs/routing_tournament_results.json · logs/final_v5_existing_tests.json (test seed 42)')
    s.add(text(96, 300, 900, 30, 'mean routing cost, test seed 42 (lower is better)', size=19, color=DIM, mono=True, g=1))
    s.add(hbar_chart(96, 344, 1020, [(a, base_means[a], C[a], a == 'D3QN') for a in order], g=1, row_h=74))
    for k, (v, l, col) in enumerate(((f'{red:+.1f} %', f'vs WSP, the best classical method ({base_means["D3QN"]:.2f} vs '
                                                       f'{K["base_cost"]:.2f})', VIOLET),
                                     (f'{vsg:+.1f} %', f'vs Greedy ({base_means["Greedy"]:.2f})', INK2),
                                     (f'{K["vs_greedy_pct"]:+.1f} %', 'the base model vs Greedy', C['D3QN (base)']))):
        s.add(kpi(1200, 330 + k * 222, 624, 196, v, l, color=col, g=2, delay=k * 150))

    # per-fabric table
    fabs = d['fabrics']
    tcost = rd.TOURNAMENT['routing_cost']
    fin_std = d['final']['standard_seed42_fabrics']['routing_cost'] if d['final'] else None
    cols_ = [('D3QN', fin_std), ('D3QN (base)', tcost['DQN (Ours)']), ('Greedy', tcost['Greedy (Min Cost)']),
             ('WSP', tcost['WSP (Widest Path)']), ('LLR', tcost['LLR (Least Loaded)']), ('OSPF', tcost['OSPF (RFC 2328)'])]
    cols_ = [c for c in cols_ if c[1]]
    rows, hl = [], set()
    for i, f in enumerate(fabs):
        vals = [c[1][i] for c in cols_]
        best = min(vals)
        rows.append([f] + [f'{v:.2f}' for v in vals])
        hl |= {(i, j + 1) for j, v in enumerate(vals) if v <= best * 1.005}
    s = D.new('03 · Results', 'Results · per fabric', 'Each classical method fails badly somewhere; D3QN and Greedy '
              'stay close to the best everywhere',
              'Green cells are within 0.5 % of the cheapest on that fabric. On the Tree, OSPF happens to be cheapest; '
              'WSP and LLR fail there.', 'Source: logs/routing_tournament_results.json · logs/final_v5_existing_tests.json')
    s.add(table(96, 320, [300] + [238] * len(cols_), ['fabric'] + [c[0] for c in cols_], rows, g=1, row_h=88, size=25,
                hl_cells=hl, stagger=130))
    s.add(text(96, 880, 1700, 80, 'Routing cost per fabric, test seed 42 · green = within 0.5 % of the cheapest', size=20,
               color=DIM, mono=True, g=1, delay=900))

    # unseen meshes
    ucost = d['ucost']
    fin_u = d['final']['unseen_meshes_1_10']['routing_cost'] if d['final'] else None
    classical = ('OSPF', 'Dijkstra', 'ECMP', 'WSP', 'LLR')
    wins = sum(1 for i in range(len(d['umesh'])) if fin_u and fin_u[i] < min(ucost[a][i] for a in classical))
    um = {a: sum(v) / len(v) for a, v in ucost.items() if a != 'D3QN'}
    um['D3QN (base)'] = sum(ucost['D3QN']) / len(ucost['D3QN'])
    if fin_u:
        um['D3QN'] = sum(fin_u) / len(fin_u)
    order = sorted(um, key=um.get)
    s = D.new('03 · Results', 'Results · generalisation', f'On 10 unseen random meshes, D3QN beats every classical '
              f'method on {wins} of 10',
              'The meshes come from the same random-graph family as part of the training data: this is generalisation to '
              'unseen instances, not to arbitrary network classes.',
              'Source: logs/unseen_topologies_results.json · logs/final_v5_existing_tests.json (topology seeds 1–10)')
    s.add(text(96, 300, 900, 30, 'mean routing cost over 10 unseen meshes', size=19, color=DIM, mono=True, g=1))
    s.add(hbar_chart(96, 344, 1020, [(a, um[a], C[a], a == 'D3QN') for a in order], g=1, row_h=74, fmt='{:.3f}'))
    s.add(kpi(1200, 330, 624, 200, f'{wins} / 10', 'meshes where D3QN beats every classical method', VIOLET, g=2),
          kpi(1200, 556, 624, 200, f'{um["D3QN"]:.3f}', f'D3QN mean cost · Greedy {um["Greedy"]:.3f} · '
                                                        f'base {um["D3QN (base)"]:.3f}', INK, g=2, delay=150))
    s.add(card(1200, 782, 624, 170, g=3, fill='#FBF6EC', stroke='#E8D3A9', accent=AMBER),
          text(1230, 800, 570, 140, 'Same random-graph family as part of the training data: unseen **instances**, not '
                                    'arbitrary network types.', size=21, g=3, line_h=1.4))

    # heavy + fresh
    _more = fr[1:] if fr else []
    _nb = sum(f < b - 1e-9 for _, f, b, *_ in _more)
    _worst = max((100 * (f - g) / g for _, f, _, g, *_ in _more), default=0)
    s = D.new('03 · Results', 'Results · more test sets', f'Heavy flows and a fresh test set: D3QN is cheaper than the '
              f'base model on {_nb} of {len(_more)} and never more than {max(_worst, 0.05):.1f} % above Greedy',
              'The fresh test set was fixed in writing before the base model was trained; the final model was run on '
              'it once afterwards. Highlighted = D3QN cheapest or tied with Greedy.',
              'Source: logs/heavy_load_tournament_results.json · logs/fresh_test_results.json · logs/final_v5_existing_tests.json')
    rows = [[lab.replace(' (fresh, seed 2031)', ' · fresh').replace(' (seed 42)', ' · seed 42'),
             f'{fin:.3f}' if fin < 10 else f'{fin:.2f}', f'{base:.3f}' if base < 10 else f'{base:.2f}',
             f'{gr:.3f}' if gr < 10 else f'{gr:.2f}', f'{bc:.2f} ({bn})'] for lab, fin, base, gr, bn, bc in fr[1:]]
    hl = {(i, 1) for i, r in enumerate(fr[1:]) if r[1] <= min(r[2], r[3]) + 1e-9}
    s.add(table(96, 320, [620, 250, 280, 250, 328], ['test set', 'D3QN', 'D3QN (base)', 'Greedy', 'best classical'],
                rows, g=1, row_h=78, size=24, hl_cells=hl, stagger=140))
    s.add(text(96, 920, 1728, 60, 'Mean routing cost (lower is better) · green = D3QN cheaper than both D3QN (base) and Greedy (mesh rows differ after the third decimal)',
               size=20, color=DIM, mono=True, g=1, delay=1000))

    # robustness
    runs = d['runs']
    s = D.new('03 · Results', 'Robustness', '10 of 10 independently trained base models beat the best classical '
              'method; γ = 0 is the better setting',
              'Five seeds for each discount factor. The deployed base model is γ = 0, seed 2; every model was trained '
              'once with no re-tuning on the test set.', 'Source: logs/multiseed_summary.json')
    lo, hi = 23.5, 33.0
    X = lambda v: 300 + 1300 * (v - lo) / (hi - lo)  # noqa: E731
    s.add(line(300, 640, 1600, 640, color=MUTED, width=2, g=1))
    for t in range(24, 34, 2):
        s.add(line(X(t), 632, X(t), 648, color=MUTED, width=2, g=1),
              text(X(t) - 40, 656, 80, 26, str(t), size=17, color=DIM, mono=True, align='c', g=1))
    s.add(text(300, 690, 1300, 30, 'mean routing cost on the five fabrics (test seed 42, lower is better)', size=18,
               color=DIM, mono=True, align='c', g=1))
    for ref, col, lab, ty, al in ((d['greedy_ref']['routing_cost'], C['Greedy'], 'Greedy', 340, 'l'),
                                  (K['base_cost'], C['WSP'], 'WSP', 340, 'c'),
                                  (std[1] if std else None, C['D3QN'], 'D3QN (final)', 376, 'r')):
        if ref:
            tx = X(ref) - 240 if al == 'r' else X(ref) - 4 if al == 'l' else X(ref) - 120
            s.add(line(X(ref), 410, X(ref), 640, color=col, width=3, dash=True, g=1),
                  text(tx, ty, 244, 30, f'{lab} {ref:.2f}', size=18, bold=True, color=col, align=al, g=1))
    for k, r in enumerate(sorted(runs, key=lambda r: (r['gamma'], r['seed']))):
        yy = 450 if r['gamma'] == 0 else 560
        s.add(oval(X(r['cost']) - 14, yy - 14, 28, 28, fill=C['D3QN (base)'] if r['gamma'] == 0 else SURFACE,
                   stroke=C['D3QN (base)'], stroke_w=3, g=2, delay=k * 90))
    s.add(text(96, 435, 190, 30, 'γ = 0', size=22, bold=True, align='r', g=2),
          text(96, 545, 190, 30, 'γ = 0.9', size=22, bold=True, align='r', g=2))
    beat = sum(r['cost'] < d['fab_best_base'] for r in runs)
    s.add(kpi(96, 780, 560, 180, f'{beat} / {len(runs)}', 'base models cheaper than WSP on the fabrics', VIOLET, g=3),
          kpi(684, 780, 560, 180, f'{sum(r["cost"] < d["greedy_ref"]["routing_cost"] for r in runs)} / {len(runs)}',
              'base models cheaper than Greedy', INK, g=3, delay=150))

    # analysis cards
    s = D.new('03 · Results', 'Analysis', 'What drives the result, and how far it is from an optimum',
              'The architecture extras do not matter here; the state design does. The MILP minimises peak utilisation '
              'only, so it is a reference point, not a bound on the composite cost.')
    ab, held, sweep, gaps = d['ablation'], d['held'], d['sweep'], d['gaps']
    cards_ = []
    if ab:
        cards_.append(('Ablation', 'No significant difference',
                       f'full D3QN {ab["full"]:.2f} vs plain DQN {ab["plain"]:.2f}; 95 % CI of the gap '
                       f'[{ab["ci"][0]:.2f}, {ab["ci"][1]:.2f}] over {ab["seeds"]} seeds.'))
    if held:
        cards_.append(('Held-out fabrics', 'No significant change',
                       f'trained without the five fabrics: {held["held"]:.2f} vs {held["with"]:.2f}; 95 % CI '
                       f'[{held["ci"][0]:.2f}, {held["ci"][1]:.2f}].'))
    if sweep:
        cards_.append(('Reward weights', 'Robust to the weights',
                       f'{sweep[2]} retrained settings: mean cost {sweep[0]:.2f}–{sweep[1]:.2f}, all below WSP.'))
    if 'D3QN' in gaps:
        cards_.append(('MILP reference', 'Higher peak load',
                       f'peak utilisation {gaps["D3QN"][0]:.0f}–{gaps["D3QN"][1]:.0f} % above the MILP optimum '
                       f'(WSP {gaps["WSP"][0]:.0f}–{gaps["WSP"][1]:.0f} %): it trades peak load for delay and loss.'))
    for k, (h, v, t) in enumerate(cards_):
        x = 96 + k * 440
        s.add(card(x, 320, 412, 600, g=1, delay=k * 160),
              text(x + 30, 346, 360, 30, h, size=17, color=VIOLET, bold=True, mono=True, spacing=2, upper=True, g=1,
                   delay=k * 160),
              text(x + 30, 396, 360, 130, v, size=32, bold=True, g=1, delay=k * 160, line_h=1.2),
              text(x + 30, 560, 360, 330, t, size=22, color=INK2, g=1, delay=k * 160, line_h=1.45))

    # Mininet
    mn = d['mininet']
    if mn:
        pol = [x for x in ('SPF', 'LLR', 'Greedy', 'D3QN') if any(x == rd.MN_NAME.get(p, p) for c in mn['cells'].values()
                                                                  for p in c)]
        groups = []
        for topo, proto, lab in (('fattree', 'tcp', 'Fat-Tree TCP'), ('fattree', 'udp', 'Fat-Tree UDP'),
                                 ('tree', 'tcp', 'Tree TCP'), ('tree', 'udp', 'Tree UDP')):
            cell = mn['cells'].get((topo, proto), {})
            groups.append((lab, {rd.MN_NAME.get(p, p): v['thr'] for p, v in cell.items()}))
        s = D.new('03 · Results', 'Emulation · Mininet', f'{mn["n"]} packet-level trials on Open vSwitch with real link '
                  'sizes',
                  'Same topologies and traffic, only the routing policy changes. These trials use the base model.',
                  f'Source: run {mn["run_id"]}')
        x0, y0, w, h = 150, 360, 1100, 520
        vmax = max(v for _, g_ in groups for v in g_.values() if v) * 1.1
        s.add(line(x0, y0 + h, x0 + w, y0 + h, color=MUTED, width=2, g=1))
        gw = w / len(groups)
        bw = (gw - 60) / len(pol)
        for gi, (lab, vals) in enumerate(groups):
            s.add(text(x0 + gi * gw, y0 + h + 14, gw, 30, lab, size=20, bold=True, align='c', g=1))
            for pi, p in enumerate(pol):
                v = vals.get(p)
                if v is None:
                    continue
                bh = h * v / vmax
                bx = x0 + gi * gw + 30 + pi * bw
                col = C['D3QN (base)'] if p == 'D3QN' else C[p]
                s.add(rect(bx + 4, y0 + h - bh, bw - 8, bh, fill=col, radius=4, g=1, anim='rise', delay=gi * 200 + pi * 60),
                      text(bx - 10, y0 + h - bh - 30, bw + 20, 26, f'{v:.1f}', size=16, mono=True, align='c', g=1,
                           delay=gi * 200 + pi * 60 + 300))
        for pi, p in enumerate(pol):
            s.add(legend(1320, 380 + pi * 56, 'D3QN (base)' if p == 'D3QN' else p,
                         C['D3QN (base)'] if p == 'D3QN' else C[p], g=1))
        b, _ = bullets(1320, 660, 500, ['mean throughput of the measured flow, Mbps, 10 replicates',
                                        '2 topologies × TCP/UDP × 4 policies × 10 runs, random order'], g=2, size=21)
        s.add(b)
        # verdict grid
        s = D.new('03 · Results', 'Emulation · Mininet', 'At packet level the base model beats shortest path, but '
                  'least-loaded routing and Greedy are better on Tree UDP',
                  'Read the grid row by row. Earlier controller bugs were fixed and disclosed; this run was not tuned '
                  'afterwards.', f'Source: run {mn["run_id"]} · mininet_measured_analysis.json')
        colsv = [('fattree', 'tcp', 'throughput_mbps', 'Fat-Tree TCP', 'throughput'),
                 ('fattree', 'udp', 'throughput_mbps', 'Fat-Tree UDP', 'throughput'),
                 ('fattree', 'udp', 'loss_pct', 'Fat-Tree UDP', 'loss'),
                 ('tree', 'tcp', 'throughput_mbps', 'Tree TCP', 'throughput'),
                 ('tree', 'udp', 'throughput_mbps', 'Tree UDP', 'throughput'),
                 ('tree', 'udp', 'loss_pct', 'Tree UDP', 'loss')]
        x0, y0, cw, rh = 330, 330, 240, 150
        for j, (_, _, _, a, b_) in enumerate(colsv):
            s.add(text(x0 + j * cw, y0, cw, 30, a, size=19, bold=True, align='c', g=1),
                  text(x0 + j * cw, y0 + 30, cw, 30, b_, size=17, color=DIM, mono=True, align='c', g=1))
        for i, base in enumerate(('SPF', 'LLR', 'Greedy')):
            yy = y0 + 80 + i * rh
            s.add(text(96, yy, 220, rh - 12, f'vs {base}', size=26, bold=True, align='r', valign='m', g=1 + i))
            for j, (topo, proto, metric, _, _) in enumerate(colsv):
                v = next((q for q in mn['verdicts'] if q['base'] == base and q['topo'] == topo and q['proto'] == proto
                          and q['metric'] == metric), None)
                if not v:
                    continue
                fill = {'d3qn': GOOD, 'base': BAD, 'unclear': UNCLEAR}[v['verdict']]
                word = {'d3qn': 'D3QN', 'base': base, 'unclear': 'unclear'}[v['verdict']]
                fg = '#FFFFFF' if v['verdict'] != 'unclear' else INK
                unit = 'Mb/s' if metric == 'throughput_mbps' else 'pts'
                s.add(rect(x0 + j * cw + 8, yy, cw - 16, rh - 16, fill=fill, radius=12, g=1 + i, delay=j * 90),
                      text(x0 + j * cw + 8, yy + 20, cw - 16, 40, word, size=24, bold=True, color=fg, align='c',
                           g=1 + i, delay=j * 90),
                      text(x0 + j * cw + 8, yy + 70, cw - 16, 36, f'{v["diff"]:+.1f} {unit}', size=19, color=fg,
                           mono=True, align='c', g=1 + i, delay=j * 90))
        s.add(text(96, 950, 1728, 40, 'paired 95 % bootstrap intervals; numbers are the base model\'s gain over the '
                                      'baseline (more throughput, less loss)', size=19, color=DIM, mono=True, g=1))

    # 6 · part 4 --------------------------------------------------------------------------------
    divider(3, 'how much planning ahead can gain, and a planner-taught D3QN')
    fs = d['foresight']
    if fs:
        s = D.new('04 · Beating Greedy', 'Analysis · foresight', 'Knowing the future flows would beat Greedy by '
                  f'{fs["summary"]["standard"]["rollout_gain_over_greedy_pct"]["mean"]:.1f}–'
                  f'{fs["summary"]["heavy"]["rollout_gain_over_greedy_pct"]["mean"]:.1f} %: Greedy is not optimal',
                  'For every flow: try each path, finish the episode with Greedy, keep the cheapest. With the real future '
                  'this is a bound; with imagined futures it is a planner. The strong planner ran on development seeds.',
                  'Source: logs/foresight_headroom_results.json · logs/v4_dev/strong_rollout_check.json')
        for pi, (w_, wname) in enumerate((('standard', 'Standard workload'), ('heavy', 'Heavy workload'))):
            x = fs['summary'][w_]
            dq = x['d3qn_minus_greedy_pct']
            rows = [('Perfect foresight', *(x['rollout_gain_over_greedy_pct'][k] for k in ('mean', 'ci95_low', 'ci95_high')), GOOD)]
            if d['strong'] and w_ in d['strong']['summary']:
                x2 = d['strong']['summary'][w_]
                rows.append(('Strong planner', x2['mean_gain_pct'], x2['ci95'][0], x2['ci95'][1], C['Planner']))
            rows += [('Planner, test traffic', *(x['test_model_planner_gain_over_greedy_pct'][k] for k in ('mean', 'ci95_low', 'ci95_high')), C['ECMP']),
                     ('Planner, training', *(x['planner_gain_over_greedy_pct'][k] for k in ('mean', 'ci95_low', 'ci95_high')), BAD),
                     ('D3QN (base)', -dq['mean'], -dq['ci95_high'], -dq['ci95_low'], C['D3QN (base)'])]
            xx = 96 + pi * 880
            s.add(text(xx, 310, 820, 30, wname, size=22, bold=True, g=1 + pi))
            s.add(gain_chart(xx, 360, 840, rows, g=1 + pi, row_h=82, label_w=280))
        s.add(card(96, 860, 1728, 110, g=3, fill='#FBF6EC', stroke='#E8D3A9', accent=AMBER),
              text(130, 878, 1660, 80, 'A planner that simulates 32 possible futures per decision does beat Greedy on '
                                       'standard traffic, but needs a few seconds per flow: far too slow for a '
                                       'controller that receives a flow every 0.4 s.', size=22, g=3, line_h=1.4))

    v4, tr = d['v4'], d['v4train']
    own = None
    if v4:
        s = D.new('04 · Beating Greedy', 'The final model', 'D3QN learns the planner\'s corrections, so it plans ahead in '
                  'one forward pass',
                  'Approximate policy iteration: Monte-Carlo evaluation of Greedy by the planner, then one improvement '
                  'step learned by the network. It keeps Greedy\'s choice unless the predicted advantage is large.',
                  f'Source: EC499tests/V4_PROTOCOL.md · logs/v4_dev/{"v5" if rd.final_replaced() else "v4"}_training.json')
        n_dec = tr['data']['decisions'] if tr else 5300
        n_inst = tr['data']['instances'] if tr else 61
        tau = (tr or {}).get('selected', {}).get('tau', v4['v4_model']['tau'])
        s.add(flow_boxes(96, 340, 1728, 230, [('Look-ahead planner', '24 imagined futures per decision on training '
                                                                     'topologies'),
                                              (f'{n_dec:,} labels', 'how much cheaper each path is than Greedy\'s, '
                                                                    'in the long run'),
                                              ('Advantage network', 'same dueling network; input = 22 numbers + '
                                                                    'Greedy\'s choice'),
                                              ('D3QN decision', f'take Greedy\'s path unless another path\'s predicted '
                                                                f'advantage > τ = {tau:g}')],
                         g=1, hl=3, size=23))
        sel = tr['selected'] if tr else {}
        refs = tr['references'] if tr else {}
        for k, (v, l, col) in enumerate(((f'{n_dec:,}', f'planner-labelled decisions ({n_inst} training instances)', VIOLET),
                                         (f'{sel.get("validation_score", 0):.4f}',
                                          f'validation score (Greedy {refs.get("Greedy (Min Cost)", {}).get("validation_score", 0):.4f})',
                                          INK),
                                         ('< 1 ms', 'per decision (median 0.5 ms); the planner needs a few seconds', INK))):
            s.add(kpi(96 + k * 590, 640, 548, 200, v, l, color=col, g=2, delay=k * 150))
        r1 = d['v4train1'] or {}
        s.add(text(96, 880, 1728, 80, 'Method, threshold grid and test sets were written down before training; the model '
                                      'was chosen on validation data only. '
                                      + (f'A first version trained on {r1["data"]["instances"]} instances (round 1) was '
                                         'replaced by this one on validation score, before its test.' if rd.final_replaced() and r1 else ''),
                   size=22, color=DIM, g=3, line_h=1.4))

        ft = d['final_tests']
        own = next((t for t in ft if t['untouched_for'] == 'final' and t['final']), None)
        if own:
            vd = own['final']['verdict']
            word = {'beats Greedy': 'beats Greedy', 'tie with Greedy': 'ties', 'worse than Greedy': 'is worse'}
            s = D.new('04 · Beating Greedy', 'The final model · three test sets',
                      f'On its own untouched test set D3QN {word[vd["heavy"]]} under heavy traffic '
                      f'({own["final"]["gain"]["heavy/fabric"]["mean"]:+.1f} %) and {word[vd["standard"]]} under standard traffic',
                      'Test set 3 was fixed before the retraining and run once. Sets 1 and 2 had been the round-1 model\'s '
                      'untouched tests; the final model was run on them once afterwards, for reporting only. "Beats '
                      'Greedy" needs the 95 % interval on the fabrics to exclude zero.',
                      'Source: logs/v5_test_results.json · logs/final_v5_on_*.json · logs/v4_test_results.json · '
                      'logs/confirmation_test_results.json')
            for pi, w_ in enumerate(('standard', 'heavy')):
                rows = []
                for t in sorted(ft, key=lambda t: t['untouched_for'] != 'final'):
                    tag = t['name'].replace('Test set ', 'Set ')
                    for m, lab, col in (('final', 'D3QN', C['D3QN']), ('round1', 'Round 1', C['D3QN (base)'])):
                        if t[m] and t[m]['gain'].get(f'{w_}/fabric'):
                            x = t[m]['gain'][f'{w_}/fabric']
                            star = ' *' if t['untouched_for'] == ('final' if m == 'final' else 'round1') else ''
                            rows.append((f'{tag} · {lab}{star}', x['mean'], x['ci95'][0], x['ci95'][1], col))
                xx = 96 + pi * 880
                s.add(text(xx, 310, 820, 30, f'{w_.capitalize()} traffic · 25 fabric instances per set', size=22, bold=True,
                           g=1 + pi))
                s.add(gain_chart(xx, 360, 840, rows, g=1 + pi, row_h=78, label_w=270))
                ok = vd[w_] == 'beats Greedy'
                s.add(pill(xx + 270, 820, ('own test: ' + vd[w_]), color=GOOD if ok else INK2, size=21, solid=ok,
                           g=1 + pi, delay=900))
            s.add(text(96, 900, 1728, 70, '* untouched test of that model. Bars: mean cost saved versus Greedy; whiskers: '
                                          '95 % bootstrap interval. Meshes: all intervals include zero (see the thesis).',
                       size=20, color=DIM, g=3))

        mf = d['mn_final']
        if mf:
            S = mf['summ']
            fin = mf['model'] == 'final'
            r1p = (mf.get('round1') or {}).get('pairs', {})
            r1t = r1p.get(('tree', 'tcp', 'd3qn_final_vs_greedy'), {}).get('throughput_mbps', {})
            s = D.new('04 · Beating Greedy', 'The final model · Mininet',
                      ('In Mininet the final model loses to Greedy on the Tree: its corrections do not transfer'
                       if fin else 'In Mininet the planner-taught model loses to Greedy on the Tree: its corrections do not transfer'),
                      ('Re-creating its first decision offline: on the empty Tree the final model predicts an advantage of '
                       '3.1 > τ = 0.5 for the short path over a 30 Mbps bypass link, and overrides Greedy. '
                       + (f'The round-1 model did the same ({r1t["mean_improvement"]:+.1f} Mbps TCP against Greedy).' if r1t else '')
                       if fin else
                       'This run used the round-1 model (it ran before the retraining). Re-creating its first decision '
                       'offline: on the empty Tree it predicts an advantage of 1.33 > τ = 1 for the short path over a 30 Mbps '
                       'bypass link. The final model predicts 3.1 for the same path, so it would very likely do the same.'),
                      f'Source: run {mf["run_id"]} · {mf["path"]} · '
                      'EC499tests/check_mininet_first_decision.py')
            pol = [('spf', 'SPF', C['Dijkstra']), ('llr', 'LLR', C['LLR']), ('greedy', 'Greedy', C['Greedy']),
                   ('d3qn', 'D3QN (base)', C['D3QN (base)']), ('d3qn_final', mf['name'], C['D3QN'])]
            for gi, (topo, proto, lab) in enumerate((('tree', 'tcp', 'Tree · TCP'), ('tree', 'udp', 'Tree · UDP'))):
                rows = [(pl, S[(topo, proto, k)]['throughput_mbps']['mean'], col, k in ('greedy', 'd3qn_final'))
                        for k, pl, col in pol
                        if (topo, proto, k) in S]
                xx = 96 + gi * 880
                s.add(text(xx, 310, 820, 30, f'{lab} · mean throughput, Mbps', size=22, bold=True, g=1 + gi))
                s.add(hbar_chart(xx, 370, 820, rows, g=1 + gi, row_h=78, label_w=230, fmt='{:.1f}', vmax=50))
            s.add(card(96, 820, 1728, 140, g=3, fill='#FBF6EC', stroke='#E8D3A9', accent=AMBER),
                  text(130, 840, 1660, 110, ('On the Fat-Tree the policies are within about 1 Mbps. The Tree\'s ' if fin
                                             else 'On the Fat-Tree all five policies are within 0.5 Mbps. The Tree\'s ')
                                            + 
                                            '100/50/30 Mbps tiers are unlike the training topologies, so the gain shown '
                                            'above holds only for the kinds of network D3QN was trained on.',
                       size=22, g=3, line_h=1.4))

    # 7 · part 5 --------------------------------------------------------------------------------
    divider(4, 'the working controller, the limits and the answer')
    ha = d['ha']
    try:
        e2e = json.loads((PROJECT_DIR / 'logs' / 'e2e_opaque_box_results.json').read_text())['passed_tests']
    except (OSError, ValueError, KeyError):
        e2e = None
    s = D.new('05 · System and conclusion', 'System', 'The controller ships with a live dashboard, a standby pool and '
              'an automated test suite',
              'Offer the live demo here. The controller pool is active/standby, not a replicated control plane.')
    s.add(rect(96, 320, 1060, 640, fill=SURFACE, stroke=LINE, stroke_w=1.5, radius=18, shadow=True, g=1),
          image(112, 336, 1028, 571, 'assets/dashboard_upper_panoramic.png', g=1, radius=10),
          text(112, 916, 1028, 30, 'Dashboard: live topology, route predictor, fault injection, policy tournament',
               size=18, color=DIM, mono=True, align='c', g=1))
    if ha and ha[0]:
        s.add(kpi(1200, 320, 624, 190, f'{ha[0]:.1f} ms', 'client recovery after the primary controller crashed', VIOLET,
                  g=2))
    from deck_content import _all_tests
    tests_txt = _all_tests()
    s.add(kpi(1200, 536, 624, 190, tests_txt.split(' ')[0] + ' tests', tests_txt.split(': ', 1)[1] + '; all passing',
              INK, g=2, delay=150))
    b, _ = bullets(1200, 760, 624, ['Standbys do not replicate controller state.',
                                    'OpenFlow reconnection was not measured.'], g=3, size=22, gap=10)
    s.add(b)

    s = D.new('05 · System and conclusion', 'Honest assessment', 'What these results do not show',
              'State the limitations before the committee does.')
    lims = [('Model, not hardware', 'The main results come from an analytical queue model.'),
            ('Packet tests are small', 'Two topologies on one virtual machine; least-loaded routing and Greedy are '
                                       'better on Tree UDP.'),
            ('Small gain over Greedy', 'D3QN beats Greedy by a few per cent under heavy traffic; under standard '
                                       'traffic it is level on its own test.'),
            ('Does not transfer', 'In Mininet the final model, like its first version, lost clearly to Greedy on '
                                  'the Tree, whose link tiers are unlike the training networks.'),
            ('Four candidate paths', 'The agent cannot choose a path outside the candidate set.'),
            ('No replicated control plane', 'The controller pool is active/standby only.')]
    for k, (h, t) in enumerate(lims):
        x, y = 96 + (k % 3) * 586, 320 + (k // 3) * 320
        s.add(card(x, y, 556, 290, g=1 + k // 3, delay=(k % 3) * 150, accent=AMBER),
              text(x + 34, y + 30, 490, 70, h, size=26, bold=True, g=1 + k // 3, delay=(k % 3) * 150, line_h=1.2),
              text(x + 34, y + 110, 490, 160, t, size=22, color=INK2, g=1 + k // 3, delay=(k % 3) * 150, line_h=1.45))

    s = D.new('05 · System and conclusion', 'Conclusion', 'Cheaper than classical routing, and a planner-taught D3QN '
              'that beats Greedy under heavy load',
              'Close with the result and the main caveat together.')
    concl = [('Model results', f'{std[1]:.2f}' if std else '',
              f'mean cost on the five fabrics, against {std[5]:.2f} for {std[4]}; cheaper than every classical method on '
              f'{wins} of 10 unseen meshes.' if std else ''),
             ('vs Greedy', (f'{own["final"]["gain"]["heavy/fabric"]["mean"]:+.1f} %' if own else ''),
              (f'cost saved under heavy traffic on its own test set (95 % CI {own["final"]["gain"]["heavy/fabric"]["ci95"][0]:.1f} '
               f'to {own["final"]["gain"]["heavy/fabric"]["ci95"][1]:.1f}); level under standard traffic.' if own else '')),
             ('Packet level', f'{mn["n"]} trials' if mn else '',
              'base model better than shortest path in 5 of 6 comparisons; not better than LLR or Greedy.'),
             ('Next steps', 'Transfer', 'teacher data from more varied networks, a Greedy fallback on unfamiliar links, hardware tests.')]
    for k, (h, big, t) in enumerate(concl):
        x = 96 + k * 440
        s.add(card(x, 320, 412, 560, g=1, delay=k * 180, accent=VIOLET if k < 2 else None),
              text(x + 32, 346, 350, 30, h, size=17, color=VIOLET, bold=True, mono=True, spacing=2, upper=True, g=1,
                   delay=k * 180),
              text(x + 32, 396, 350, 70, big, size=42, bold=True, mono=True, g=1, delay=k * 180),
              text(x + 32, 490, 350, 360, t, size=23, color=INK2, g=1, delay=k * 180, line_h=1.45))

    s = D.new('05 · System and conclusion', 'Thank you', 'Questions welcome',
              'Invite questions and offer the live dashboard.')
    if (ASSETS / 'poster_thumb.png').exists():
        s.add(rect(96, 300, 900, 650, fill=SURFACE, stroke=LINE, stroke_w=1.5, radius=18, shadow=True, g=1),
              image(116, 320, 860, 610, 'assets/poster_thumb.png', g=1, radius=8))
    s.add(text(1060, 420, 760, 120, 'Thank you', size=96, bold=True, color=VIOLET, g=2),
          text(1060, 560, 760, 100, f'Thanks to {SUPERVISOR} and the Department of Computer Engineering, University of '
                                    'Tripoli.', size=26, color=INK2, g=2, line_h=1.4),
          text(1060, 700, 760, 60, 'The live dashboard is ready for a demonstration.', size=24, color=DIM, mono=True,
               g=2))

    total = len(D.slides)
    for n, sl in enumerate(D.slides, start=1):
        if n > 1:
            footer(sl, n, total)
    return D.slides


# ----------------------------------------------------------------------------------------------
# Output
# ----------------------------------------------------------------------------------------------

def background():
    """Dashboard background: slate with a faint dot grid."""
    from PIL import Image, ImageDraw
    out = ASSETS / 'deck_bg.png'
    im = Image.new('RGB', (1920, 1080), BG)
    dr = ImageDraw.Draw(im)
    for x in range(0, 1920, 32):
        for y in range(92, 1080, 32):
            dr.ellipse((x - 1.4, y - 1.4, x + 1.4, y + 1.4), fill='#E2E8F0')
    im.save(out)
    return out


def poster_thumb():
    pdf = PROJECT_DIR / 'EC499poster' / 'GRADUATION_PROJECT_POSTER.pdf'
    if pdf.exists() and shutil.which('pdftoppm'):
        subprocess.run(['pdftoppm', '-r', '40', '-png', '-singlefile', str(pdf), str(ASSETS / 'poster_thumb')],
                       check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def _chrome_bin():
    return next((c for c in ('google-chrome', 'chromium', 'chromium-browser') if shutil.which(c)), None)


def export(slides):
    chrome = _chrome_bin()
    if not chrome:
        print('[!] Chrome not found: no PDF or preview images')
        return
    subprocess.run([chrome, '--headless=new', '--disable-gpu', '--no-sandbox', '--no-pdf-header-footer',
                    '--virtual-time-budget=4000', f'--print-to-pdf={PDF}', INDEX.as_uri() + '?static=1'],
                   check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=240)
    RENDER_DIR.mkdir(exist_ok=True)
    for old in RENDER_DIR.glob('slide_*.png'):
        old.unlink()
    for n in range(1, len(slides) + 1):
        subprocess.run([chrome, '--headless=new', '--disable-gpu', '--no-sandbox', '--hide-scrollbars',
                        '--window-size=1920,1080', '--force-device-scale-factor=1', '--virtual-time-budget=2500',
                        f'--screenshot={RENDER_DIR / f"slide_{n:02d}.png"}', INDEX.as_uri() + f'?static=1#{n}'],
                       check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=120)


def main():
    from deck_content import refresh_assets
    refresh_assets()
    poster_thumb()
    bg = background()
    slides = build(data())
    E.ASSET_BASE = SLIDES_DIR
    E.write_pptx(slides, PPTX)
    E.write_html(slides, INDEX, title=f'EC499 Defense — {TITLE}')
    export(slides)
    clicks = sum(max([e.g for e in s.elements] + [0]) for s in slides)
    print(f'[✓] {PPTX.name}: {len(slides)} slides, {clicks} animation steps (on click)')
    print(f'[✓] {INDEX.name}, {PDF.name}, rendered/slide_01..{len(slides):02d}.png')


if __name__ == '__main__':
    main()
