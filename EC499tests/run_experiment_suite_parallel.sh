#!/usr/bin/env bash
# Run the experiment_phase1_suite experiments (each writes its own JSON file),
# training the models inside each experiment in JOBS parallel processes, then
# regenerate the figures.
#
# Usage: ./run_experiment_suite_parallel.sh [JOBS] [EXPERIMENT_NUMBER ...]
#   ./run_experiment_suite_parallel.sh 3            # all five experiments
#   ./run_experiment_suite_parallel.sh 3 1 2 3 5    # only the training experiments
# 0 = baselines on the same evaluation matrix. Experiment 4 (MILP oracle) scores the deployed
# checkpoint, so run it after deploying a model.
set -euo pipefail
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"
source "$SCRIPT_DIR/../scripts/resolve_python.sh"
JOBS="${1:-3}"
shift || true
SELECTED=("$@")
[ ${#SELECTED[@]} -eq 0 ] && SELECTED=(0 4 3 1 2 5)
LOG_DIR="$SCRIPT_DIR/../logs/experiment_suite"
mkdir -p "$LOG_DIR"
export OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 EXPERIMENT_JOBS="$JOBS"

declare -A NAMES=(
  [0]=run_baseline_reference
  [1]=run_experiment_1_ablation
  [2]=run_experiment_2_multiple_model_seeds
  [3]=run_experiment_3_held_out_topologies
  [4]=run_experiment_4_optimisation_oracle
  [5]=run_experiment_5_reward_sensitivity_retraining
)
for n in "${SELECTED[@]}"; do
  fn="${NAMES[$n]:?unknown experiment $n}"
  if "$PYTHON_BIN" -c "import experiment_phase1_suite as e; e.$fn()" > "$LOG_DIR/$fn.log" 2>&1; then
    echo "done $fn"
  else
    echo "FAILED $fn (see $LOG_DIR/$fn.log)"; exit 1
  fi
done
(cd "$SCRIPT_DIR/../EC499report" && "$PYTHON_BIN" generate_phase1_figures.py > "$LOG_DIR/figures.log" 2>&1) && echo "figures regenerated"
