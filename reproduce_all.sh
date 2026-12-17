#!/usr/bin/env bash
# Run the tests, then rebuild README tables, thesis, slides, handout and poster from the saved results.
# --rerun also reruns the benchmarks first; --test-only stops after the tests.
set -euo pipefail

PROJECT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SCRIPT_DIR="$PROJECT_DIR"
source "$PROJECT_DIR/scripts/resolve_python.sh"
MODE="${1:-}"

case "$MODE" in
  ""|--test-only|--rerun) ;;
  *) echo "Usage: $0 [--test-only|--rerun]" >&2; exit 2 ;;
esac

"$PROJECT_DIR/run_tests.sh"
if [[ "$MODE" == "--rerun" ]]; then
  "$PROJECT_DIR/run_benchmarks.sh" --seed 42
fi
if [[ "$MODE" != "--test-only" ]]; then
  "$PYTHON_BIN" "$PROJECT_DIR/scripts/update_readme_results.py"
  "$PYTHON_BIN" "$PROJECT_DIR/EC499report/report_builder/build_report.py"
  # Poster (first: the closing slide shows it), slides and defence documents. Their builders are not in the public repository.
  for builder in EC499report/build_poster.py EC499slides/build_slides.py EC499report/build_defense_docs.py; do
    if [[ -f "$PROJECT_DIR/$builder" ]]; then "$PYTHON_BIN" "$PROJECT_DIR/$builder"; else echo "Skipped (not in this repository): $builder"; fi
  done
fi

echo "Reproducibility workflow completed. Packet-level Mininet trials are opt-in:"
echo "  cd $PROJECT_DIR/EC499tests && sudo ./run_mininet_experiment.sh --matrix --replicates 10 --seed 2031 && ./run_mininet_analysis.sh"
