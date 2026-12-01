#!/usr/bin/env python3
"""
Packages the complete, authoritative EC499 graduation submission bundle for:
Maher Abdulnasir Alqadhi (Student ID: 2210249576)
Supervisor: Dr. Suad El-Geder
Department of Computer Engineering, University of Tripoli.

Creates a structured, timestamped, self-contained submission archive containing:
- Master thesis PDF & LaTeX sources
- 30-slide PowerPoint deck & standalone interactive HTML slides
- Defense quick-reference cheat sheet & live demo runbook
- All 15 publication-grade experimental plots & environment captures
- Official Mininet validation logs and benchmark matrices
- Trained PyTorch D3QN model weights
- Carrier-grade source code, tests, and web dashboard
- Cryptographic SHA256 checksums manifest
"""

import os
import sys
import shutil
import zipfile
import hashlib
from pathlib import Path
from datetime import datetime

_curr = Path(__file__).resolve().parent
PROJECT_ROOT = _curr if (_curr / "agent").exists() else _curr.parent
REPORT_DIR = _curr
TESTS_DIR = PROJECT_ROOT / "EC499tests"

BASE_DIR = PROJECT_ROOT
DOCS_DIR = REPORT_DIR / "docs"
LOGS_DIR = PROJECT_ROOT / "logs"
PLOTS_DIR = LOGS_DIR / "plots"
MODELS_DIR = PROJECT_ROOT / "models"
CONTROLLER_DIR = PROJECT_ROOT / "controller"
AGENT_DIR = PROJECT_ROOT / "agent"
TOPOLOGY_DIR = PROJECT_ROOT / "topology"

BUNDLE_NAME = "Maher_Alqadhi_2210249576_EC499_Final_Graduation_Submission"
DIST_DIR = PROJECT_ROOT / "dist"
BUNDLE_ROOT = DIST_DIR / BUNDLE_NAME
ZIP_OUTPUT = DIST_DIR / f"{BUNDLE_NAME}.zip"

def compute_sha256(filepath):
    hasher = hashlib.sha256()
    with open(filepath, "rb") as f:
        while chunk := f.read(65536):
            hasher.update(chunk)
    return hasher.hexdigest()

def main():
    print(f"[*] Starting graduation submission packaging for {BUNDLE_NAME}...")

    # Clean existing dist
    if BUNDLE_ROOT.exists():
        shutil.rmtree(BUNDLE_ROOT)
    BUNDLE_ROOT.mkdir(parents=True, exist_ok=True)

    # 1. 01_Thesis_Document
    dir_thesis = BUNDLE_ROOT / "01_Thesis_Document"
    dir_thesis.mkdir(parents=True, exist_ok=True)
    for name in ("Project_Report_EC499_Final.pdf", "Project_Report_EC499_Final.tex"):
        if (REPORT_DIR / name).exists():
            shutil.copy2(REPORT_DIR / name, dir_thesis / name)
    if (REPORT_DIR / "report_artifacts" / "references.bib").exists():
        shutil.copy2(REPORT_DIR / "report_artifacts" / "references.bib", dir_thesis / "references.bib")
    print("  [+] Staged 01_Thesis_Document (PDF and LaTeX source)")

    # 2. 02_Examination_Handout
    dir_handout = BUNDLE_ROOT / "02_Examination_Handout"
    dir_handout.mkdir(parents=True, exist_ok=True)
    for handout_name in ["mahermqr.pdf", "mahermqr.docx", "mahermqr.md", "mahermqr.tex"]:
        for h_dir in [DOCS_DIR]:
            if (h_dir / handout_name).exists():
                shutil.copy2(h_dir / handout_name, dir_handout / handout_name)
                break
    print("  [+] Staged 02_Examination_Handout (PDF, DOCX, MD, TeX)")

    # 3. 03_Defense_Presentation
    dir_defense = BUNDLE_ROOT / "03_Defense_Presentation"
    dir_defense.mkdir(parents=True, exist_ok=True)
    slides_dir = PROJECT_ROOT / "EC499slides"
    if (slides_dir / "EC499_Defense_Slides.pdf").exists():
        shutil.copy2(slides_dir / "EC499_Defense_Slides.pdf", dir_defense / "EC499_Defense_Slides.pdf")
    if (slides_dir / "EC499_Final_Defense_Presentation.pptx").exists():
        shutil.copy2(slides_dir / "EC499_Final_Defense_Presentation.pptx", dir_defense / "EC499_Final_Defense_Presentation.pptx")
    if (slides_dir / "index.html").exists():
        shutil.copy2(slides_dir / "index.html", dir_defense / "index.html")
        page = (slides_dir / "index.html").read_text()
        used = set(__import__("re").findall(r'(?:src="|url\(")assets/([^")]+)', page))
        (dir_defense / "assets" / "fonts").mkdir(parents=True, exist_ok=True)
        for name in used:
            if (slides_dir / "assets" / name).exists():
                shutil.copy2(slides_dir / "assets" / name, dir_defense / "assets" / name)
        for f in (slides_dir / "assets" / "fonts").glob("*"):  # Inter + JetBrains Mono (OFL), also for the PPTX
            shutil.copy2(f, dir_defense / "assets" / "fonts" / f.name)
    if (DOCS_DIR / "DEFENSE_GUIDE.md").exists():
        shutil.copy2(DOCS_DIR / "DEFENSE_GUIDE.md", dir_defense / "DEFENSE_GUIDE.md")
    print("  [+] Staged 03_Defense_Presentation (Vector PDF, PPTX Deck, Interactive HTML, Viva Guide)")

    # 4. 04_Source_Code
    dir_code = BUNDLE_ROOT / "04_Source_Code"
    dir_code.mkdir(parents=True, exist_ok=True)
    if CONTROLLER_DIR.exists():
        shutil.copytree(CONTROLLER_DIR, dir_code / "controller", ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
    if AGENT_DIR.exists():
        shutil.copytree(AGENT_DIR, dir_code / "agent", ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
    if TOPOLOGY_DIR.exists():
        shutil.copytree(TOPOLOGY_DIR, dir_code / "topology", ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
    report_builder_src = REPORT_DIR / "report_builder"
    if report_builder_src.exists():
        shutil.copytree(report_builder_src, dir_code / "report_builder", ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
    # Slide, poster and handout builders (the deliverables in 03/07/02 are generated by these).
    (dir_code / "EC499slides").mkdir(parents=True, exist_ok=True)
    for f in list((PROJECT_ROOT / "EC499slides").glob("*.py")) + [PROJECT_ROOT / "EC499slides" / "README.md"]:
        if f.exists():
            shutil.copy2(f, dir_code / "EC499slides" / f.name)
    (dir_code / "EC499report").mkdir(parents=True, exist_ok=True)
    for f in REPORT_DIR.glob("*.py"):
        shutil.copy2(f, dir_code / "EC499report" / f.name)
    scripts_dir = BASE_DIR / "scripts"
    if scripts_dir.exists():
        shutil.copytree(scripts_dir, dir_code / "scripts", ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
    for script in [
        "config.py", "test_suite.py", "benchmark_evaluation.py",
        "benchmark_routing_algorithms.py", "stress_test_load_balancer.py",
        "stress_test_blind_topologies.py", "evaluate_random_blind_topology.py",
        "simulate_live_traffic.py", "audit_dqn_agent_deep.py",
        "ablate_reward_weights.py", "generate_detailed_plots.py",
        "experiment_phase1_suite.py", "experiment_phase2_packet_validation.py",
        "generate_phase1_figures.py", "reproduce_mininet_packet_experiment.py",
        "analyze_mininet_measured_trials.py",
        "reproduce_all.sh", "run_tests.sh", "run_benchmarks.sh", "run_benchmarks.py",
        "run_system.sh", "run_ha_test.sh", "run_random_blind_test.sh",
        "test_ha_controller_failover.py", "test_dashboard_100_runs.py",
        "requirements.txt", "pyproject.toml", "README.md", "LICENSE", "CITATION.cff",
    ]:
        p = PROJECT_ROOT / script
        if not p.exists():
            p = REPORT_DIR / script
        if not p.exists():
            p = TESTS_DIR / script
        if p.exists():
            shutil.copy2(p, dir_code / script)
    # Every evaluation script, protocol and runner in EC499tests (v3/v4 studies, foresight, fresh test).
    if TESTS_DIR.exists():
        dir_tests = dir_code / "EC499tests"
        dir_tests.mkdir(parents=True, exist_ok=True)
        for pattern in ("*.py", "*.md", "*.sh"):
            for f in TESTS_DIR.glob(pattern):
                shutil.copy2(f, dir_tests / f.name)
    print("  [+] Staged 04_Source_Code (Controller, Agent, Topology, Report Builder, Tests, Tools)")

    # 5. 05_Trained_Models
    dir_models = BUNDLE_ROOT / "05_Trained_Models"
    dir_models.mkdir(parents=True, exist_ok=True)
    if (MODELS_DIR / "dqn_router.pth").exists():
        shutil.copy2(MODELS_DIR / "dqn_router.pth", dir_models / "dqn_router.pth")
    if MODELS_DIR.exists():
        for mf in MODELS_DIR.glob("*.pth"):
            shutil.copy2(mf, dir_models / mf.name)
    print("  [+] Staged 05_Trained_Models (PyTorch Neural Weights)")

    # 6. 06_Test_Reports
    dir_reports = BUNDLE_ROOT / "06_Test_Reports"
    dir_reports.mkdir(parents=True, exist_ok=True)
    matrix_dir = LOGS_DIR / "mininet_matrix"
    if matrix_dir.exists():
        shutil.copytree(matrix_dir, dir_reports / "mininet_matrix", ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
    # Raw directory of the packet-level run that the thesis reports (run id recorded in the trials summary).
    trials_json = REPORT_DIR / "report_artifacts" / "data" / "mininet_measured_trials.json"
    if trials_json.exists():
        import json
        run_id = json.loads(trials_json.read_text()).get("environment", {}).get("run_id")
        run_dir = LOGS_DIR / "mininet_trials" / str(run_id)
        if run_id and run_dir.is_dir():
            shutil.copytree(run_dir, dir_reports / "mininet_trials" / run_id, dirs_exist_ok=True)
    for log_name in ["training_metrics.csv", "evaluation_results.json", "routing_tournament_results.json", "pareto_sensitivity_ablation.json"]:
        p = LOGS_DIR / log_name
        if p.exists():
            shutil.copy2(p, dir_reports / log_name)
    # D3QN-v4 study: one-shot test results, training/selection log and the development planner check.
    for rel in ["v4_test_results.json", "improved_existing_tests.json", "v4_dev/v4_training.json", "v4_dev/strong_rollout_check.json",
                "foresight_headroom_results.json", "fresh_test_results.json",
                # amendments 3-4: confirmation test, retrained (final) model, its post-hoc runs, Mininet with round 1
                "confirmation_test_results.json", "v5_test_results.json", "v4_dev/v5_training.json",
                "final_v5_existing_tests.json", "final_v5_on_v4_test_set.json", "final_v5_on_confirmation_set.json",
                "mininet_final/mininet_measured_analysis_final.json", "mininet_final/mininet_measured_trials_final.json",
                "mininet_v5/mininet_measured_analysis_v5.json", "mininet_v5/mininet_measured_trials_v5.json"]:
        p = LOGS_DIR / rel
        if p.exists():
            shutil.copy2(p, dir_reports / p.name)
    artifacts_data_dir = REPORT_DIR / "report_artifacts" / "data"
    if artifacts_data_dir.exists():
        for data_file in artifacts_data_dir.glob("*.json"):
            shutil.copy2(data_file, dir_reports / data_file.name)
    dir_plots = dir_reports / "figures"
    dir_plots.mkdir(parents=True, exist_ok=True)
    for plot_file in PLOTS_DIR.glob("*.png"):
        shutil.copy2(plot_file, dir_plots / plot_file.name)
    if (DOCS_DIR / "figures").exists():
        for fig_file in (DOCS_DIR / "figures").glob("*.png"):
            shutil.copy2(fig_file, dir_plots / fig_file.name)
    artifacts_fig_dir = REPORT_DIR / "report_artifacts" / "figures"
    if artifacts_fig_dir.exists():
        for fig_file in artifacts_fig_dir.glob("*.png"):
            shutil.copy2(fig_file, dir_plots / fig_file.name)
    root_fig_dir = PROJECT_ROOT.parent / "figures"
    if root_fig_dir.exists():
        for fig_file in root_fig_dir.glob("*.png"):
            if not (dir_plots / fig_file.name).exists():
                shutil.copy2(fig_file, dir_plots / fig_file.name)
    demo_src = BASE_DIR.parent / "demo2026"
    if demo_src.exists():
        shutil.copytree(demo_src, dir_reports / "demo2026", ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
    print("  [+] Staged 06_Test_Reports (CSV Matrices, JSON Benchmarks, Figures, Demo Suite)")

    # 7. 07_Academic_Poster
    dir_poster = BUNDLE_ROOT / "07_Academic_Poster"
    dir_poster.mkdir(parents=True, exist_ok=True)
    poster_src_dir = PROJECT_ROOT / "EC499poster"
    if (poster_src_dir / "GRADUATION_PROJECT_POSTER.pdf").exists():
        shutil.copy2(poster_src_dir / "GRADUATION_PROJECT_POSTER.pdf", dir_poster / "GRADUATION_PROJECT_POSTER.pdf")
    elif (PROJECT_ROOT.parent / "GRADUATION_PROJECT_POSTER.pdf").exists():
        shutil.copy2(PROJECT_ROOT.parent / "GRADUATION_PROJECT_POSTER.pdf", dir_poster / "GRADUATION_PROJECT_POSTER.pdf")
    if (poster_src_dir / "index.html").exists():
        shutil.copy2(poster_src_dir / "index.html", dir_poster / "index.html")
    if (poster_src_dir / "assets").is_dir():
        shutil.copytree(poster_src_dir / "assets", dir_poster / "assets", dirs_exist_ok=True)
    print("  [+] Staged 07_Academic_Poster (A1 PDF and the same poster as a web page)")

    # 8. Generate README_GRADUATION_SUBMISSION.md
    readme_path = BUNDLE_ROOT / "README_GRADUATION_SUBMISSION.md"
    sys.path.insert(0, str(REPORT_DIR))
    sys.path.insert(0, str(PROJECT_ROOT / "EC499slides"))
    from build_defense_docs import results_rows
    from deck_content import build_slides_data
    summary_md = "\n".join("- " + b.lstrip("0123456789. ") for b in build_slides_data()[0]["bullets"])
    head, rows = results_rows()
    results_md = ("| " + " | ".join(head) + " |\n|" + "---|" * len(head) + "\n"
                  + "\n".join("| " + " | ".join(r) + " |" for r in rows)
                  + "\n\nFabric columns: mean over the five reference fabrics (test workload seed 42). "
                  "Unseen cost: mean over ten random meshes never used in training or model selection.")
    readme_content = f"""# EC499 Final Graduation Project Submission Dossier

**University of Tripoli &bull; Faculty of Engineering &bull; Department of Computer Engineering**  
**Project Title:** *Reinforcement Learning for Adaptive Traffic Engineering in an SDN Network*  
**Degree Candidate:** Maher Abdulnasir Alqadhi (Student ID: `2210249576`)  
**Project Supervisor:** Dr. Suad El-Geder  
**Submission Date:** Spring 2026  

---

## 1. Project Summary
{summary_md}

---

## 2. Directory Layout & Manifest

```text
Maher_Alqadhi_2210249576_EC499_Final_Graduation_Submission/
├── README_GRADUATION_SUBMISSION.md        <- This authoritative dossier
├── CHECKSUMS_SHA256.txt                   <- Cryptographic SHA256 integrity hashes
│
├── 01_Thesis_Document/
│   ├── Project_Report_EC499_Final.pdf     <- Thesis PDF
│   ├── Project_Report_EC499_Final.tex     <- LaTeX source generated by EC499report/report_builder
│   └── references.bib                     <- Bibliography
│
├── 02_Examination_Handout/
│   ├── mahermqr.pdf                       <- 4-Page Examination Defense Handout PDF
│   ├── mahermqr.docx                      <- Editable Word Handout
│   ├── mahermqr.md                        <- Markdown Handout
│   └── mahermqr.tex                       <- LaTeX Source for Handout
│
├── 03_Defense_Presentation/
│   ├── EC499_Defense_Slides.pdf           <- Presentation Slides PDF
│   ├── EC499_Final_Defense_Presentation.pptx <- PowerPoint Presentation Deck
│   ├── index.html + assets/               <- HTML deck (same content as the PPTX)
│   └── DEFENSE_GUIDE.md                   <- Talking points, key numbers, Q&A, demo commands
│
├── 04_Source_Code/                        <- Carrier-Grade Python 3.10+ Codebase
│   ├── controller/                        <- Ryu SDN controller, state manager, web dashboard
│   ├── agent/                             <- D3QN model and replay buffer
│   ├── topology/                          <- Network graphs and Mininet fabrics
│   ├── report_builder/                    <- Automated LaTeX report generation pipeline
│   ├── config.py                          <- Centralized runtime configuration
│   ├── benchmark_routing_algorithms.py    <- 6-Protocol Tournament Benchmark Runner
│   ├── stress_test_blind_topologies.py    <- Static stress scenarios (in-distribution)
│   ├── ablate_reward_weights.py           <- Pareto Sensitivity Ablation Suite
│   ├── audit_dqn_agent_deep.py            <- Deep Mathematical & Policy Audit Suite
│   ├── run_tests.sh                       <- 42-Test Automated Unit & Integration Suite
│   └── requirements.txt                   <- Python Dependencies Manifest
│
├── 05_Trained_Models/
│   └── dqn_router.pth                     <- Optimized PyTorch Neural Network Weights
│
├── 06_Test_Reports/                       <- Validation Records, Benchmarks & Figures
│   ├── mininet_matrix/                    <- Official Mininet Emulation Matrix
│   ├── training_metrics.csv               <- D3QN Training Convergence Log
│   ├── evaluation_results.json            <- Multi-topology evaluation records
│   ├── routing_tournament_results.json    <- 6-protocol tournament benchmark records
│   ├── pareto_sensitivity_ablation.json   <- Pareto weight sensitivity ablation records
│   ├── figures/                           <- High-Resolution Publication Plots & UI Captures
│   └── demo2026/                          <- Interactive Demo Suite & Scenarios
│
└── 07_Academic_Poster/                    <- Official Academic Defense Poster (A1 Landscape)
    ├── GRADUATION_PROJECT_POSTER.pdf      <- High-Resolution Vector PDF Poster
    └── index.html + assets/               <- the poster as a web page (generated by EC499report/build_poster.py)
```

---

## 3. Quickstart & Verification Instructions

### A. Running the Automated Test Suite
```bash
cd 04_Source_Code
bash run_tests.sh
```
*Expected Result:* all tests complete with `OK`.

### B. Launching the Interactive Web Dashboard
```bash
cd 04_Source_Code
python3 controller/web_dashboard.py
```
Open **Google Chrome** to `http://localhost:8080`.

### C. Viewing Presentation Slides
- Open `03_Defense_Presentation/index.html` in a browser (arrow keys to move, `F` for full screen, `N` for speaker notes).
- Open `03_Defense_Presentation/EC499_Final_Defense_Presentation.pptx` in Microsoft PowerPoint.

---

## 4. Results (generated from the saved benchmark files)

{results_md}

---

*Compiled and certified for graduation defense examination, Faculty of Engineering, University of Tripoli.*
"""
    with open(readme_path, "w", encoding="utf-8") as f:
        f.write(readme_content)
    print("  [+] Generated README_GRADUATION_SUBMISSION.md")

    # 8. Generate CHECKSUMS_SHA256.txt
    checksums_path = BUNDLE_ROOT / "CHECKSUMS_SHA256.txt"
    lines = []
    for p in sorted(BUNDLE_ROOT.rglob("*")):
        if p.is_file() and p.name != "CHECKSUMS_SHA256.txt":
            rel = p.relative_to(BUNDLE_ROOT)
            sha = compute_sha256(p)
            lines.append(f"{sha}  {rel}")
    with open(checksums_path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    print(f"  [+] Generated CHECKSUMS_SHA256.txt ({len(lines)} files checksummed)")

    # 9. Compress to a single ZIP archive in dist/
    print(f"[*] Compressing bundle into: {ZIP_OUTPUT}...")
    with zipfile.ZipFile(ZIP_OUTPUT, "w", zipfile.ZIP_DEFLATED) as zipf:
        for p in sorted(BUNDLE_ROOT.rglob("*")):
            if p.is_file():
                zipf.write(p, p.relative_to(DIST_DIR))
    shutil.rmtree(BUNDLE_ROOT)
    print(f"[+] Graduation submission ZIP: {ZIP_OUTPUT} ({ZIP_OUTPUT.stat().st_size / (1024 * 1024):.2f} MB)")


if __name__ == "__main__":
    main()
