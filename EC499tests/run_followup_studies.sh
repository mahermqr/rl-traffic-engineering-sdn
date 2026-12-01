#!/usr/bin/env bash
# Follow-up studies after the one-shot v4 test (V4_PROTOCOL.md, amendment 3b-3c). Run after the Mininet matrix
# with the final D3QN has finished (that step needs sudo and is started separately):
#   1. analyse the new Mininet run (all five policies)
#   2. resume the teacher-data generator until all 160 planned instances exist
#   3. retrain (seeds 1-5, tau grid, validation-only selection) into models/v5 and models/dqn_router_v5.pth
#   4. test the retrained model once on the third untouched set (seeds 2061-2065, meshes 41-50)
set -euo pipefail
cd "$(dirname "$0")"
PY=../.venv/bin/python

echo "[1/4] Mininet analysis (final D3QN run) $(date)"
"$PY" analyze_mininet_measured_trials.py \
    --input ../logs/mininet_final/mininet_measured_trials_final.json \
    --output ../logs/mininet_final/mininet_measured_analysis_final.json \
    --figure ../logs/plots/mininet_measured_trials_final.png

echo "[2/4] Teacher data: resuming until 160 instances $(date)"
"$PY" v4_generate_planner_data.py --workers 4 > ../logs/v4_dev/planner_data_run_resume.log 2>&1
echo "      instances: $(ls ../logs/v4_dev/planner_data/*.jsonl | wc -l)"

echo "[3/4] Retraining (tag v5) $(date)"
"$PY" v4_train.py --tag v5 > ../logs/v4_dev/v5_train.log 2>&1
tail -3 ../logs/v4_dev/v5_train.log

echo "[4/4] One-shot test of the retrained model $(date)"
"$PY" evaluate_confirmation_test.py --model ../models/dqn_router_v5.pth --first-seed 2061 --first-mesh 41 \
    --out ../logs/v5_test_results.json > ../logs/v5_test_run.log 2>&1
echo "done $(date)"
