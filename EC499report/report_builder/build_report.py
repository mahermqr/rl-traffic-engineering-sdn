#!/usr/bin/env python3
"""Build the EC499 thesis: assemble the LaTeX chapters and compile them with tectonic.

Output (one copy each):
    EC499report/Project_Report_EC499_Final.tex
    EC499report/Project_Report_EC499_Final.pdf
The PDF is also copied to ~/Downloads/Project_Report_EC499_Final.pdf for convenience
(skip with --no-copy).

Usage:  python EC499report/report_builder/build_report.py [--no-copy]
"""
import os
import shutil
import subprocess
import sys

BUILDER_DIR = os.path.dirname(os.path.abspath(__file__))
REPORT_DIR = os.path.dirname(BUILDER_DIR)  # EC499report/
sys.path.insert(0, BUILDER_DIR)

from p01_preamble import PREAMBLE_AND_FRONTMATTER
from p02_ch1_intro import CHAPTER_1_INTRO
from p03_ch2_background import CHAPTER_2_BACKGROUND
from p04_ch3_related import CHAPTER_3_RELATED
from p05_ch4_design_exp import CHAPTER_4_DESIGN_EXP
from p06_ch4_eval_results import CHAPTER_4_EVAL_RESULTS
from p07_ch5_conclusion import CHAPTER_5_CONCLUSION
from p08_ch6_future_work import CHAPTER_6_FUTURE_WORK
from p09_references_appendices import REFERENCES_AND_APPENDICES

TEX_PATH = os.path.join(REPORT_DIR, 'Project_Report_EC499_Final.tex')
PDF_PATH = os.path.join(REPORT_DIR, 'Project_Report_EC499_Final.pdf')
DOWNLOADS_COPY = os.path.expanduser('~/Downloads/Project_Report_EC499_Final.pdf')


def _tectonic():
    for cand in (shutil.which('tectonic'), os.path.expanduser('~/.local/bin/tectonic')):
        if cand and os.path.exists(cand):
            return cand
    sys.exit("tectonic not found; install it (https://tectonic-typesetting.github.io) or put it on PATH")


def main():
    full_tex = '\n'.join([
        PREAMBLE_AND_FRONTMATTER, CHAPTER_1_INTRO, CHAPTER_2_BACKGROUND, CHAPTER_3_RELATED,
        CHAPTER_4_DESIGN_EXP, CHAPTER_4_EVAL_RESULTS, CHAPTER_5_CONCLUSION, CHAPTER_6_FUTURE_WORK,
        REFERENCES_AND_APPENDICES,
    ])
    with open(TEX_PATH, 'w') as f:
        f.write(full_tex)
    print(f"Wrote {TEX_PATH} ({len(full_tex.splitlines())} lines)")

    res = subprocess.run([_tectonic(), TEX_PATH], cwd=REPORT_DIR, capture_output=True, text=True)
    if res.returncode != 0:
        print("COMPILE ERROR:")
        print("STDOUT:", res.stdout[-1500:])
        print("STDERR:", res.stderr[-1500:])
        sys.exit(1)
    print(f"SUCCESS: compiled {PDF_PATH}")
    if '--no-copy' not in sys.argv and os.path.isdir(os.path.dirname(DOWNLOADS_COPY)):
        shutil.copyfile(PDF_PATH, DOWNLOADS_COPY)
        print(f"Copied to {DOWNLOADS_COPY}")


if __name__ == '__main__':
    main()
