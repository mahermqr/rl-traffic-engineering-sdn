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
  "$PYTHON_BIN" "$PROJECT_DIR/EC499report/build_poster.py"   # before the slides: the closing slide shows the poster
  "$PYTHON_BIN" "$PROJECT_DIR/EC499slides/build_slides.py"   # animated PPTX + HTML deck + PDF (build_deck.py)
  "$PYTHON_BIN" "$PROJECT_DIR/EC499report/build_defense_docs.py"
fi

echo "Reproducibility workflow completed. Packet-level Mininet trials are opt-in:"
echo "  cd $PROJECT_DIR/EC499tests && sudo ./run_mininet_experiment.sh --matrix --replicates 10 --seed 2031 && ./run_mininet_analysis.sh"
