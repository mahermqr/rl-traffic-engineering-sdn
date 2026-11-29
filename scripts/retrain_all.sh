#!/usr/bin/env bash
# Retrain every model and regenerate every simulation result from scratch.
#
#   1. 10 deployable models (gamma 0 / 0.9 x seeds 1-5); the best *validation* run is deployed
#   2. benchmarks on the test workload (seed 42): tournament, heavy-flow tournament, stress,
#      blind topologies, unseen meshes
#   3. workload-seed robustness of the deployed model
#   4. experiment suite (baseline reference, ablation, model seeds, held-out, oracle, reward sweep)
#   5. multi-seed ablation and reward sweep (47 models)
#   6. fresh test set fixed before v3 training (workload seed 2031, mesh seeds 11-20)
#   7. figures
#
# Usage: scripts/retrain_all.sh [JOBS]      (default 3 parallel training jobs)
set -euo pipefail
PROJECT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
SCRIPT_DIR="$PROJECT_DIR"
source "$PROJECT_DIR/scripts/resolve_python.sh"
JOBS="${1:-3}"
export OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 EXPERIMENT_JOBS="$JOBS" PYTHONDONTWRITEBYTECODE=1
LOG="$PROJECT_DIR/logs"
mkdir -p "$LOG/experiment_suite"
step() { echo "[$(date +%H:%M:%S)] $*"; }

cd "$PROJECT_DIR/EC499tests"
step "1/8 training 10 deployable models"
"$PYTHON_BIN" train_multiseed.py --gammas 0 0.9 --seeds 1 2 3 4 5 --episodes 1000 --jobs "$JOBS" --deploy \
    > "$LOG/multiseed_run.log" 2>&1
tail -3 "$LOG/multiseed_run.log"

step "2/8 benchmarks (test workload seed 42)"
"$PYTHON_BIN" run_benchmarks.py --seed 42 > "$LOG/benchmarks_run.log" 2>&1

step "3/8 workload-seed robustness"
"$PYTHON_BIN" evaluate_multiseed.py > "$LOG/evaluate_multiseed_run.log" 2>&1

step "4/8 experiment suite"
./run_experiment_suite_parallel.sh "$JOBS"

step "5/8 multi-seed ablation and reward sweep"
"$PYTHON_BIN" run_multiseed_ablation_and_sweep.py > "$LOG/experiment_suite/multiseed_ablation_and_sweep.log" 2>&1

step "6/8 fresh test set (workload seed 2031, meshes 11-20)"
"$PYTHON_BIN" evaluate_fresh_test.py > "$LOG/fresh_test_run.log" 2>&1

step "7/8 foresight headroom over Greedy"
"$PYTHON_BIN" evaluate_foresight_headroom.py > "$LOG/foresight_headroom_run.log" 2>&1

step "8/8 figures"
(cd "$PROJECT_DIR/EC499report" && "$PYTHON_BIN" generate_phase1_figures.py && "$PYTHON_BIN" generate_detailed_plots.py) \
    > "$LOG/experiment_suite/figures_final.log" 2>&1
step "all results regenerated"
