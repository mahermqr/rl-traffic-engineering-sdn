#!/usr/bin/env python3
"""
Build the examination handout and the defense guide (EC499).

Outputs (EC499report/docs/):
    mahermqr.tex / mahermqr.pdf  4-page committee handout (LaTeX, compiled with tectonic)
    mahermqr.md / mahermqr.docx  the same handout as Markdown and Word
    DEFENSE_GUIDE.md             talking points per slide, key numbers, Q&A, demo commands

All content comes from EC499slides/deck_content.py and EC499report/report_builder/results_data.py,
so the handout, the slides, the thesis and the README use the same saved results.

Usage: python EC499report/build_defense_docs.py
"""

import re
import shutil
import subprocess
import sys
from pathlib import Path

REPORT_DIR = Path(__file__).resolve().parent
PROJECT_DIR = REPORT_DIR.parent
DOCS_DIR = REPORT_DIR / "docs"
sys.path.insert(0, str(PROJECT_DIR / "EC499slides"))
sys.path.insert(0, str(REPORT_DIR / "report_builder"))

import results_data as rd  # noqa: E402
from deck_content import DQN, SHORT, build_slides_data, final_model_bullets  # noqa: E402

TITLE = "Reinforcement Learning for Adaptive Traffic Engineering in Software-Defined Networks"
AUTHOR = "Maher Abdulnasir Alqadhi (ID 2210249576)"
SUPERVISOR = "Dr. Suad El-Geder"
INSTITUTION = "Department of Computer Engineering, Faculty of Engineering, University of Tripoli — Spring 2026"
ORDER = rd.ORDER
NAMING = "Naming: D3QN = final planner-taught model; D3QN (base) = original model. Unless a section says otherwise, results are for D3QN (base)."

# ----------------------------------------------------------------------------- data


def results_rows():
    """Mean metrics per algorithm: fabrics (cost, delay, loss, bottleneck, Jain) and unseen-mesh cost."""
    t, u = rd.TOURNAMENT, rd.UNSEEN
    mean = lambda xs: sum(xs) / len(xs)  # noqa: E731
    rows = []
    for a in ORDER:
        if a not in t['routing_cost']:
            continue
        rows.append([SHORT[a], f"{mean(t['routing_cost'][a]):.2f}", f"{mean(t['latency_ms'][a]):.1f}",
                     f"{mean(t['packet_loss_pct'][a]):.2f}", f"{mean(t['bottleneck_util'][a]):.1f}",
                     f"{mean(t['jains_fairness'][a]):.3f}", f"{mean(u['routing_cost'][a]):.3f}"])
    fin = rd.improved_existing()
    if fin:
        f, fu = fin['results']['standard_seed42_fabrics'], fin['results']['unseen_meshes_1_10']['routing_cost']
        rows.append(['D3QN', f"{mean(f['routing_cost']):.2f}", f"{mean(f['latency_ms']):.1f}",
                     f"{mean(f['packet_loss_pct']):.2f}", f"{mean(f['bottleneck_util']):.1f}",
                     f"{mean(f['jains_fairness']):.3f}", f"{mean(fu):.3f}"])
    return ["Algorithm", "Cost", "Delay (ms)", "Loss (%)", "Bottleneck (%)", "Jain", "Unseen cost"], rows


def sections():
    """Handout sections (title, bullet list), grouped so each group fits one page."""
    s = {x['title']: x for x in build_slides_data()}

    def pick(title):
        return s[title]['bullets']

    return [
        [("Summary", pick("Summary: What Was Built and What It Achieves")),
         ("Problem", pick("Problem: Load-Blind Routing Wastes Capacity")),
         ("State (22 features)", pick("State: 22 Features (5 per Candidate Path + 2 Global)")),
         ("Reward", pick("Reward: One Composite Routing Cost"))],
        [("Learning", pick("Learning: Dueling Double DQN with Prioritized Replay")),
         ("Evaluation protocol", pick("Evaluation Protocol")),
         ("Results on the five reference fabrics", pick("Results on the Five Reference Fabrics")),
         ("Unseen random meshes", pick("Generalisation: Ten Unseen Random Meshes"))],
        [("Robustness across training seeds", pick("Robustness Across Training Seeds")),
         ("Ablation and held-out topologies", pick("Ablation and Held-Out Topologies")),
         ("Reward sensitivity and MILP reference", pick("Reward Sensitivity and the MILP Reference")),
         ("The final D3QN (planner-taught)", final_model_bullets())],
        [("Packet-level Mininet trials", next(v['bullets'] for k, v in s.items() if k.startswith("Packet-Level Mininet"))),
         ("Controller availability and dashboard", pick("Controller Availability and Dashboard")),
         ("Limitations", pick("Limitations")),
         ("Conclusion", pick("Conclusion and Future Work"))],
    ]


# ----------------------------------------------------------------------------- LaTeX

_TEX_MAP = {
    '\\': r'\textbackslash{}', '&': r'\&', '%': r'\%', '$': r'\$', '#': r'\#', '_': r'\_', '{': r'\{', '}': r'\}',
    '~': r'\textasciitilde{}', '^': r'\textasciicircum{}',
    'γ': r'$\gamma$', 'θ': r'$\theta$', '×': r'$\times$', '±': r'$\pm$', '²': r'$^2$', '≥': r'$\geq$', '≤': r'$\leq$',
    '→': r'$\rightarrow$', '−': r'$-$', '·': r'$\cdot$', '…': r'\dots{}', '∈': r'$\in$', '•': '', '—': '---', '–': '--',
}


def tex(text):
    return ''.join(_TEX_MAP.get(c, c) for c in text)


def _tex_bullets(items):
    out = []
    for b in items:
        b = b.strip()
        if not b:
            continue
        b = re.sub(r'^[•]\s*', '', b)
        out.append(r'\item ' + tex(b).replace('\n', r'\newline '))
    return '\\begin{itemize}[leftmargin=1.2em,itemsep=1pt,topsep=2pt]\n' + '\n'.join(out) + '\n\\end{itemize}\n'


def build_tex():
    head, rows = results_rows()
    table = ('\\begin{center}\\small\\begin{tabular}{l' + 'r' * (len(head) - 1) + '}\\toprule\n'
             + ' & '.join(r'\textbf{' + tex(h) + '}' for h in head) + r' \\ \midrule' + '\n'
             + '\n'.join(' & '.join((r'\textbf{' + tex(c) + '}') if r[0] == 'D3QN' else tex(c) for c in r) + r' \\'
                         for r in rows)
             + '\n\\bottomrule\\end{tabular}\\end{center}\n'
             '{\\footnotesize Fabric columns: mean over Tree, Fat-Tree, Abilene, NSFNET and Spine-Leaf (test workload '
             'seed 42, 150 flows each, half the core jammed at 90\\%). Unseen cost: mean over 10 random meshes never '
             'used in training or model selection. Lower is better except Jain.}\n')
    figs = {2: 'proposal_benchmarks_all_metrics.png', 3: 'unseen_topologies_routing_cost.png'}
    pages = []
    for p_idx, group in enumerate(sections()):
        body = ''
        for title, items in group:
            body += f'\\section*{{{tex(title)}}}\n' + _tex_bullets(items)
            if p_idx == 1 and title.startswith('Results on the five'):
                body += table
        if p_idx in figs:
            body += ('\\begin{center}\\includegraphics[width=0.72\\linewidth,height=0.22\\textheight,keepaspectratio]{'
                     + figs[p_idx] + '}\\end{center}\n')
        pages.append(body)
    return r"""\documentclass[10pt,a4paper]{article}
\usepackage[margin=1.5cm]{geometry}
\usepackage{graphicx,booktabs,enumitem,xcolor}
\usepackage[hidelinks]{hyperref}
\graphicspath{{../../logs/plots/}{../report_artifacts/figures/}}
\definecolor{uotblue}{RGB}{15,52,96}
\setlength{\parindent}{0pt}
\pagestyle{plain}
\usepackage{titlesec}
\titlespacing*{\section}{0pt}{6pt}{2pt}
\titleformat{\section}{\normalsize\bfseries\color{uotblue}}{}{0pt}{}
\begin{document}
{\centering{\large\bfseries\color{uotblue} """ + tex(TITLE) + r"""}\\[2pt]
{\small Examination committee handout --- """ + tex(AUTHOR) + r""" --- Supervisor: """ + tex(SUPERVISOR) + r"""}\\
{\footnotesize """ + tex(INSTITUTION) + r"""}\\[2pt]
{\footnotesize\itshape """ + tex(NAMING) + r"""}\par}
\vspace{4pt}\hrule\vspace{2pt}
""" + '\n\\clearpage\n'.join(pages) + r"""
\vfill{\footnotesize All numbers are read from the saved result files (logs/*.json) by EC499report/build\_defense\_docs.py;
the thesis, slides and README use the same files.}
\end{document}
"""


def compile_tex(tex_path):
    tectonic = shutil.which('tectonic') or str(Path.home() / '.local' / 'bin' / 'tectonic')
    res = subprocess.run([tectonic, str(tex_path)], cwd=DOCS_DIR, capture_output=True, text=True)
    if res.returncode != 0:
        raise RuntimeError(f"tectonic failed:\n{res.stderr[-2000:]}")


# ----------------------------------------------------------------------------- Markdown / Word

def build_md():
    head, rows = results_rows()
    out = [f"# {TITLE}", "", f"**Examination committee handout** — {AUTHOR} — Supervisor: {SUPERVISOR}  ",
           INSTITUTION, "", f"*{NAMING}*", ""]
    for p_idx, group in enumerate(sections()):
        for title, items in group:
            out += [f"## {title}", ""] + [f"- {re.sub(r'^[•]\s*', '', b.strip())}".replace('\n', ' ')
                                          for b in items if b.strip()] + [""]
            if p_idx == 1 and title.startswith('Results on the five'):
                out += ["| " + " | ".join(head) + " |", "|" + "---|" * len(head)]
                out += ["| " + " | ".join(r) + " |" for r in rows] + [""]
    out += ["_All numbers are read from the saved result files by `EC499report/build_defense_docs.py`._", ""]
    return '\n'.join(out)


def build_docx(path):
    import docx
    from docx.shared import Pt
    d = docx.Document()
    d.styles['Normal'].font.size = Pt(10)
    d.add_heading(TITLE, level=1)
    d.add_paragraph(f"Examination committee handout — {AUTHOR} — Supervisor: {SUPERVISOR}\n{INSTITUTION}\n{NAMING}")
    head, rows = results_rows()
    for p_idx, group in enumerate(sections()):
        for title, items in group:
            d.add_heading(title, level=2)
            for b in items:
                if b.strip():
                    d.add_paragraph(re.sub(r'^[•]\s*', '', b.strip()), style='List Bullet')
            if p_idx == 1 and title.startswith('Results on the five'):
                tbl = d.add_table(rows=1, cols=len(head))
                tbl.style = 'Light Grid Accent 1'
                for c, h in zip(tbl.rows[0].cells, head):
                    c.text = h
                for r in rows:
                    for c, v in zip(tbl.add_row().cells, r):
                        c.text = v
    d.save(path)


# ----------------------------------------------------------------------------- defense guide

def _ablation_answer():
    d = rd.multiseed_ablation()
    e = d and d['three_way_bootstrap_paired_effects'].get('full_d3qn_vs_plain_dqn', {}).get('routing_cost')
    if not e:
        return ("With one training seed per variant it does not separate the dueling and PER components from plain "
                "DQN. The gain comes from the learned policy with capacity-aware features, not from those extras.")
    if e['ci95_low'] > 0:
        verdict = "the full model is significantly cheaper than plain DQN"
    elif e['ci95_high'] < 0:
        verdict = "plain DQN is significantly cheaper than the full model"
    else:
        verdict = "the full model and plain DQN are not significantly different"
    ref = rd.baseline_reference() or {}
    wsp = ref.get('WSP (Widest Path)')
    all_beat = wsp is not None and all(v['routing_cost']['inter_seed_mean'] < wsp
                                       for v in d['variant_summaries'].values())
    tail = (" Every variant is cheaper than WSP on average, so the gain comes mainly from learning with "
            "capacity-aware features." if all_beat else "")
    return (f"Repeated with {len(d['metadata']['training_seeds'])} training seeds per variant, {verdict} "
            f"(95 % interval of the cost difference [{e['ci95_low']:.2f}, {e['ci95_high']:.2f}])." + tail)


def build_guide():
    K = rd.key_numbers()
    base = SHORT[K['best_baseline']]
    _fr = rd.fresh_test()
    fg = _fr['workloads']['standard']['fabric']['vs_greedy_pct'] if _fr else None
    slides = build_slides_data()
    head, rows = results_rows()
    out = [
        "# EC499 Defense Guide", "",
        "Generated by `EC499report/build_defense_docs.py` from the saved results; regenerate it after any rerun.", "",
        "## Opening (about 60 seconds)", "",
        ("This project routes each new flow in a software-defined network with a Dueling Double DQN running in a Ryu "
         "OpenFlow 1.3 controller. For every flow it picks one of up to four candidate paths from 22 features, "
         "including how loaded each path would be, and what the routing cost would be, once the flow is added. It is "
         "trained on streams of flow arrivals and compared with OSPF, Dijkstra, ECMP, widest-path and least-loaded "
         f"routing, and with a greedy rule that picks the path of lowest routing cost. In the closed-loop model it has "
         f"a lower average routing cost than every classical method ({K['dqn_cost']:.2f} versus {K['base_cost']:.2f} "
         f"for {base}) and beats all of them on {K['unseen_classical_wins']} of {K['unseen_count']} unseen random "
         f"networks. Against the greedy rule ({K['greedy_cost']:.2f}) it is {K['vs_greedy_pct']:+.1f} % on the original "
         f"test set" + (f" and {fg:+.1f} % on a fresh test set fixed before the final training" if fg is not None else "")
         + ", so it is level with it rather than better. The main results are model-based."), "",
        "## Key numbers", "",
        "| " + " | ".join(head) + " |", "|" + "---|" * len(head),
    ] + ["| " + " | ".join(r) + " |" for r in rows] + ["", "## Slide-by-slide talking points", ""]
    # Talking points follow the deck that is actually presented (EC499slides/index.html, same order and numbering).
    import html as _html
    import build_deck as _deck
    for i, s in enumerate(_deck.build(_deck.data()), start=1):
        title = _html.unescape(re.sub(r'<[^>]+>', '', s.title))
        out += [f"**Slide {i} — {title}.** {s.notes}", ""]
    qa = [
        ("Did you evaluate on the data you trained on?",
         "Model selection uses workload seed 7 and five validation meshes (seeds 1001-1005). The main test uses "
         "workload seed 42 and ten unseen meshes (seeds 1-10), which were never used for training or selection, though "
         "they were looked at while earlier versions were revised; a fresh test set (seed 2031, meshes 11-20) was "
         "therefore fixed before the final training and evaluated once. The "
         "five reference fabrics are part of training; the held-out experiment trains a model that never sees them."),
        ("Why should I believe this is not one lucky seed?",
         f"Ten models were trained (five with gamma 0, five with gamma 0.9). Their spread is in the thesis table "
         "and on the robustness slide; the deployed model was chosen by validation score only."),
        ("Greedy is as good as your model. Why use reinforcement learning at all?",
         f"It is a fair point, and the thesis says so. Greedy computes the very cost the agent is trained on for "
         f"every candidate and takes the cheapest; with gamma 0 the best possible policy is exactly Greedy, so the "
         f"network can at most copy it. From the reward alone it gets within a few percent of it: "
         f"{K['vs_greedy_pct']:+.1f} % on the original test set" + (f", {fg:+.1f} % on the fresh one. " if fg is not None else ". ") +
         "What the project shows is that the learning pipeline works and beats classical routing; it does not show "
         "a consistent gain over one-step optimisation. That would need information Greedy cannot use, such as demand "
         "forecasts or flow durations, which is the main item of future work."),
        ("Your model loses on some topologies. Why use it?",
         "No single classical method is best on every fabric: OSPF wins on the tree, WSP or LLR elsewhere. D3QN is "
         "close to the best on each, so its mean is lower than any one classical method, but the best classical "
         "method for a given fabric is often cheaper. Greedy is about as good as D3QN."),
        ("Why did you change the protocol during the project?",
         "Three times, each disclosed and archived: validation meshes were added after a model selected on the "
         "fabrics alone generalised badly; heavy flows were added after packet tests used much larger flows; and the "
         "post-placement cost was added to the state after Greedy was found to beat the previous model. Because the "
         "original test set had been looked at by then, a fresh test set (workload seed 2031, meshes 11-20) was "
         "fixed before the last retraining and evaluated once."),
        ("What did the ablation prove?", _ablation_answer()),
        ("How far are you from optimal?",
         "For the agent's own objective the honest reference is Greedy, which is within a few percent either way. An exact "
         "MILP that minimises peak utilisation on static instances is closer to WSP and LLR than to D3QN, because "
         "D3QN optimises a composite cost (delay, loss, hops as well as load); it is a reference point for peak "
         "utilisation, not a bound on our objective."),
        ("Did you run it on a real data plane?",
         "The controller runs on Ryu with Open vSwitch in Mininet. " + rd.mininet_phrases()['summary']
         + ("" if rd.mininet_phrases()['current'] else " Those trials used the previous model and must be repeated "
            "with the current checkpoint; the thesis says so.")
         + ("" if rd.mininet_phrases()['link_specs'] else " " + rd.mininet_phrases()['link_note'])),
        ("Why DQN and not a GNN or actor-critic method?",
         "The action is a choice among at most four candidate paths, which suits a value-based method, and the "
         "fixed 22-feature state works on any topology without graph-specific layers. GNN-based routing is listed "
         "as future work."),
    ]
    out += ["## Likely questions and honest answers", ""]
    for q, a in qa:
        out += [f"**Q: {q}**  ", f"A: {a}", ""]
    out += ["## Live demo", "", "```bash",
            "cd EC499A",
            "~/ec499_env/bin/python3 controller/web_dashboard.py --port 8080   # open http://localhost:8080",
            "./run_tests.sh                                                     # test suite",
            "./run_benchmarks.sh --seed 42                                      # full benchmark (several minutes)",
            "```", "",
            "In the dashboard: pick s4 -> s7 at 5 Mbps in the route predictor, then run the tournament with "
            "'Core Jam 90% (benchmark protocol)' on Tree; with 150 flows it reproduces the thesis numbers.", ""]
    return '\n'.join(out)


def main():
    DOCS_DIR.mkdir(exist_ok=True)
    tex_path = DOCS_DIR / "mahermqr.tex"
    tex_path.write_text(build_tex(), encoding="utf-8")
    compile_tex(tex_path)
    (DOCS_DIR / "mahermqr.md").write_text(build_md(), encoding="utf-8")
    build_docx(DOCS_DIR / "mahermqr.docx")
    (DOCS_DIR / "DEFENSE_GUIDE.md").write_text(build_guide(), encoding="utf-8")
    try:
        import pypdf
        pages = len(pypdf.PdfReader(str(DOCS_DIR / "mahermqr.pdf")).pages)
        print(f"[✓] Handout: {DOCS_DIR / 'mahermqr.pdf'} ({pages} pages)")
    except ImportError:
        print(f"[✓] Handout: {DOCS_DIR / 'mahermqr.pdf'}")
    print(f"[✓] Defense guide: {DOCS_DIR / 'DEFENSE_GUIDE.md'}")


if __name__ == '__main__':
    main()
