#!/usr/bin/env python3
"""
Backup slides for the defense deck: the enterprise network and how far the prototype scales (added 2026-12-18).

The deck itself was produced from HTML that is not part of the repository, so its 29 slides are kept unchanged and
these slides are appended after "Thank you" as backup material (no existing page numbers change). The slides copy
the deck's layout: header logos (cropped from the deck), colours, Inter / JetBrains Mono, eyebrow, title, footer.

Inputs : logs/all_topologies_tournament.json, logs/business_live_scale.json
Output : EC499slides/EC499_Defense_Slides.pdf (first 29 pages of the current deck + the backup slides)
Needs  : matplotlib, Pillow, pypdf, poppler-utils (pdftoppm) and the Inter and JetBrains Mono .ttf
         files (Inter-Regular/SemiBold/Bold.ttf, JetBrainsMono-Regular.ttf) in --fonts.
Usage  : python EC499slides/make_backup_slides.py --fonts DIR
"""
import argparse
import glob
import json
import os
import shutil
import subprocess
import tempfile

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib import font_manager
from matplotlib.patches import FancyBboxPatch, Rectangle
from PIL import Image

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DECK = os.path.join(BASE, 'EC499slides', 'EC499_Defense_Slides.pdf')
MAIN_PAGES = 29
W, H = 1440, 810                     # deck page size in points
INK, GREY, LIGHT, TEAL, RULE = '#1f2328', '#5f6670', '#8a9099', '#1a8aa0', '#58c7dc'
FOOT, GREEN, NOTE_BG, NOTE_EDGE, BOX_EDGE = '#dce1e6', '#dff1e6', '#fdf8ec', '#ecdcae', '#e3e7eb'
FIN, GR, OS = 'D3QN final (v5)', 'Greedy (Min Cost)', 'OSPF (RFC 2328)'


def fonts(d):
    f = {}
    for key, name in (('reg', 'Inter-Regular.ttf'), ('semi', 'Inter-SemiBold.ttf'), ('bold', 'Inter-Bold.ttf'),
                      ('mono', 'JetBrainsMono-Regular.ttf')):
        path = os.path.join(d, name)
        if not os.path.exists(path):
            raise SystemExit(f"missing font {path}")
        f[key] = font_manager.FontProperties(fname=path)
    return f


class Slide:
    """One page in deck coordinates: x right, y down, in points."""

    def __init__(self, F, logos, section, eyebrow, title, source, label):
        self.F = F
        self.fig = plt.figure(figsize=(W / 72, H / 72), dpi=72)
        self.ax = self.fig.add_axes([0, 0, 1, 1])
        self.ax.set_xlim(0, W)
        self.ax.set_ylim(H, 0)
        self.ax.axis('off')
        self.ax.imshow(logos, extent=(47, 47 + logos.width / 2, 9.5 + logos.height / 2, 9.5), zorder=3)
        self.text(139, 28, 'EC499 Graduation Project · Department of Computer Engineering, University of Tripoli',
                  13, GREY, va='center')
        self.text(1403, 28, section, 13, INK, 'bold', ha='right', va='center')
        self.ax.add_patch(Rectangle((0, 56.5), W, 2, color=RULE, lw=0))
        self.text(71, 93, eyebrow, 15, TEAL, 'bold', va='center')
        self.text(71, 116, title, 32, INK, 'bold', va='top', linespacing=1.2)
        self.ax.plot([71, 1368], [767, 767], color=FOOT, lw=1)
        self.text(71, 781, 'Source: ' + source, 11, LIGHT, va='center')
        self.text(1368, 781, f'Maher Abdulnasir Alqadhi · {label}', 11, LIGHT, ha='right', va='center')

    def text(self, x, y, s, size, color=INK, weight='reg', **kw):
        kw.setdefault('va', 'baseline')
        self.ax.text(x, y, s, fontproperties=self.F[weight], fontsize=size, color=color, **kw)

    def box(self, x, y, w, h, fc='white', ec=BOX_EDGE, r=6):
        self.ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle=f'round,pad=0,rounding_size={r}',
                                         fc=fc, ec=ec, lw=1.2))

    def stat(self, x, y, w, h, big, small):
        self.box(x, y, w, h)
        self.text(x + 22, y + 46, big, 30, TEAL, 'mono')
        self.text(x + 22, y + 74, small, 12, GREY, va='top', wrap=True, linespacing=1.35)

    def table(self, x0, y0, cols, rows, highlight, row_h=50, head='mono', x1=1368):
        """cols: [(label, x_right_or_left, align)], rows: [[cell, ...]], highlight(r, c) -> bool."""
        for lab, x, al in cols:
            self.text(x, y0, lab, 11, GREY, 'semi', ha=al, va='center')
        self.ax.plot([x0, x1], [y0 + 18, y0 + 18], color=BOX_EDGE, lw=1.5)
        for r, row in enumerate(rows):
            yc = y0 + 18 + row_h * (r + 0.5) + 4
            for c, ((lab, x, al), val) in enumerate(zip(cols, row)):
                if highlight(r, c):
                    cw = 150
                    self.ax.add_patch(FancyBboxPatch((x - cw + 8, yc - 20), cw, 40,
                                                     boxstyle='round,pad=0,rounding_size=4', fc=GREEN, ec='none'))
                self.text(x, yc, val, 18 if c else 17, INK, 'reg' if c == 0 else head, ha=al, va='center')
        return y0 + 18 + row_h * len(rows)

    def save(self, path):
        self.fig.savefig(path, format='pdf')
        plt.close(self.fig)


def cost_slide(F, logos, T, label):
    R = T['results']
    keys = [k for k in R['standard'] if k.startswith('business')]
    allpol = lambda p, k: R[p][k]['routing_cost']
    rows, cells = [], []
    for k in keys:
        row = [f"{R['standard'][k]['switches']} switches"]
        cell = [None]
        for p in ('standard', 'heavy'):
            c = allpol(p, k)
            for alg in (FIN, GR, OS):
                row.append(f"{c[alg]:.2f}")
                cell.append(c[alg] <= min(c.values()) * 1.005)
        rows.append(row)
        cells.append(cell)
    vs_ospf = [100 * (allpol(p, k)[OS] - allpol(p, k)[FIN]) / allpol(p, k)[OS] for p in ('standard', 'heavy') for k in keys]
    ex = {p: [100 * (allpol(p, k)[FIN] - allpol(p, k)[GR]) / allpol(p, k)[GR] for k in keys] for p in ('standard', 'heavy')}
    s = Slide(F, logos, 'Backup · Enterprise network', f"Backup · enterprise network, {R['standard'][keys[0]]['switches']}–{R['standard'][keys[-1]]['switches']} switches",
              f"On a company network D3QN costs {min(vs_ospf):.0f}–{max(vs_ospf):.0f} % less than OSPF,\n"
              "but Greedy is cheaper at every size",
              'logs/all_topologies_tournament.json · EC499tests/evaluate_all_topologies.py', label)
    s.text(71, 222, 'HQ campus · data centre · WAN edge · branches with a small private line and a large internet VPN · '
                    'never used in training', 13, GREY, va='center')
    s.text(560, 262, 'Standard traffic', 12, TEAL, 'bold', ha='center', va='center')
    s.text(1080, 262, 'Heavy traffic', 12, TEAL, 'bold', ha='center', va='center')
    cols = [('network', 82, 'left'), ('D3QN', 430, 'right'), ('Greedy', 580, 'right'), ('OSPF', 730, 'right'),
            ('D3QN', 950, 'right'), ('Greedy', 1100, 'right'), ('OSPF', 1250, 'right')]
    yend = s.table(71, 292, cols, rows, lambda r, c: bool(cells[r][c]), row_h=48)
    s.text(71, yend + 26, 'Routing cost, test seed 42 · green = within 0.5 % of the cheapest of all eight policies',
           13, GREY, 'mono', va='center')
    s.box(71, yend + 50, 1297, 50, fc=NOTE_BG, ec=NOTE_EDGE)
    s.text(91, yend + 75,
           f"Gap to Greedy: standard {ex['standard'][0]:+.1f} % at 20 switches, up to {max(ex['standard']):+.1f} %; heavy "
           f"{ex['heavy'][0]:+.1f} %, up to {max(ex['heavy']):+.1f} %. Trained on networks of at most 20 nodes; on larger "
           "ones plain Greedy is the better choice.", 13, INK, va='center')
    return s


def live_slide(F, logos, L, label):
    runs = L['runs']
    good = [r for r in runs if r['outcome'] == 'ok']
    bad = [r for r in runs if r['outcome'] != 'ok']
    top = good[-1]
    title = (f"Live, the controller runs the company network up to {top['switches']} switches;\n"
             f"at {bad[0]['switches']} it stops serving the switches" if bad else
             f"Live, the controller runs the company network up to {top['switches']} switches")
    s = Slide(F, logos, 'Backup · Live scale', 'Backup · Ryu + Open vSwitch + Mininet, final D3QN', title,
              'logs/business_live_scale.json · ./run_live.sh business (SDN_BUSINESS_SCALE)', label)
    rows = []
    for r in runs:
        rows.append([str(r['switches']), str(r['links']), f"{r['startup_s']} s" if r['startup_s'] else '—',
                     f"{r['discovered_links']}/{r['links']}",
                     f"{r['ping_received']}/{r['ping_sent']}" if r['ping_sent'] else '0 received'])
    cols = [('switches', 82, 'left'), ('links', 260, 'right'), ('start-up', 420, 'right'),
            ('links found', 610, 'right'), ('pings', 800, 'right')]
    ok_rows = [r['outcome'] == 'ok' for r in runs]
    yend = s.table(71, 236, cols, rows, lambda r, c: c in (3, 4) and ok_rows[r], row_h=50, x1=820)
    m = L['machine']
    s.text(71, yend + 26, f"One machine: {m['cpus']} cores, {m['ram_gb']:.0f} GB · green = every link found / every ping answered",
           13, GREY, 'mono', va='center')
    s.stat(880, 236, 488, 112, f"{top['switches']} / {top['links']}",
           f"switches / links: all discovered, every sampled\nping answered; controller ≈ {top['controller_rss_mb']} MB")
    if bad:
        b = bad[0]
        s.stat(880, 362, 488, 112, f"{b['discovered_links']} / {b['links']}",
               f"links found at {b['switches']} switches; no host could\nreach another")
        s.box(880, 488, 488, 118, fc=NOTE_BG, ec=NOTE_EDGE)
        s.text(900, 506, "Why: the Ryu event loop stopped answering the\nswitches (Open vSwitch inactivity probe), while\n"
                         "using only about a fifth of one core. A longer\nprobe stopped the reconnect storm but not the stall.",
               13, INK, va='top', linespacing=1.4)
    return s


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--fonts', required=True, help='directory with the Inter and JetBrains Mono .ttf files')
    a = ap.parse_args()
    F = fonts(a.fonts)
    T = json.load(open(os.path.join(BASE, 'logs', 'all_topologies_tournament.json')))
    L = json.load(open(os.path.join(BASE, 'logs', 'business_live_scale.json')))
    tmp = tempfile.mkdtemp()
    try:
        subprocess.run(['pdftoppm', '-r', '144', '-png', '-f', '13', '-l', '13', DECK, os.path.join(tmp, 'ref')],
                       check=True, capture_output=True)
        ref = Image.open(glob.glob(os.path.join(tmp, 'ref*.png'))[0]).convert('RGB')
        logos = ref.crop((94, 19, 258, 96))                     # header logos at 2x, as in the deck
        backups = []
        for i, make in enumerate((lambda lab: cost_slide(F, logos, T, lab), lambda lab: live_slide(F, logos, L, lab)), 1):
            p = os.path.join(tmp, f'backup-{i}.pdf')
            make(f'Backup {i}').save(p)
            backups.append(p)
        # pypdf keeps the deck's shared fonts once (poppler's pdfunite copied them per page: 2.4 MB -> 45 MB)
        from pypdf import PdfReader, PdfWriter
        writer = PdfWriter()
        writer.append(PdfReader(DECK), pages=(0, MAIN_PAGES))
        for b in backups:
            writer.append(PdfReader(b))
        writer.compress_identical_objects(remove_duplicates=True, remove_unreferenced=True)
        out = os.path.join(tmp, 'deck.pdf')
        writer.write(out)
        shutil.copyfile(out, DECK)
        print(f"wrote {DECK}: {MAIN_PAGES} deck slides + {len(backups)} backup slides, "
              f"{os.path.getsize(DECK) / 1e6:.1f} MB")
    finally:
        shutil.rmtree(tmp)


if __name__ == '__main__':
    main()
