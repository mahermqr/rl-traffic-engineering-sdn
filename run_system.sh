#!/usr/bin/env bash
# ==============================================================================
# Adaptive SDN Traffic Engineering & Multi-Agent Reinforcement Learning Launcher
# Usage: ./run_system.sh [tree|fattree|abilene|nsfnet|spineleaf|business|random] [extra mininet_topo.py options]
#   Topology may also be set with SDN_DEFAULT_TOPOLOGY; SDN_TOPO_SEED seeds the random mesh (default 1); SDN_BUSINESS_SCALE sizes business (default 1).
#   With passwordless sudo it runs live (Ryu + Mininet); otherwise the simulation driver feeds the dashboard.
#   MININET_PYTHON: interpreter that has Mininet (default /usr/bin/python3).
# ==============================================================================

set -e

BASE_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

# Configuration with environment variable overrides
DASHBOARD_PORT="${SDN_REST_PORT:-8080}"
DASHBOARD_HOST="${SDN_REST_HOST:-127.0.0.1}"
CONTROLLER_PORT="${SDN_CONTROLLER_PORT:-6633}"
TOPOLOGY_NAME="${SDN_DEFAULT_TOPOLOGY:-tree}"
TOPO_SEED="${SDN_TOPO_SEED:-1}"
MININET_PYTHON="${MININET_PYTHON:-/usr/bin/python3}"
TOPOLOGIES="tree fattree abilene nsfnet spineleaf business random"
if [ $# -gt 0 ] && [[ " $TOPOLOGIES " == *" $1 "* ]]; then
    TOPOLOGY_NAME="$1"; shift
fi
if [[ " $TOPOLOGIES " != *" $TOPOLOGY_NAME "* ]]; then
    echo "Unknown topology '$TOPOLOGY_NAME'. Choose one of: $TOPOLOGIES" >&2
    exit 2
fi
if ss -ltn 2>/dev/null | grep -qE ":(${CONTROLLER_PORT}|${DASHBOARD_PORT}) "; then
    echo "Port ${CONTROLLER_PORT} or ${DASHBOARD_PORT} is in use: stop the running system first." >&2
    exit 2
fi

echo "======================================================================"
echo " Starting Adaptive SDN Traffic Engineering Platform (EC499)"
echo " Ryu OpenFlow 1.3 Controller + Deep Q-Network (DQN) Routing Engine"
echo " Web Dashboard: http://localhost:${DASHBOARD_PORT}"
echo " Controller Port: ${CONTROLLER_PORT} | Default Topology: ${TOPOLOGY_NAME}"
echo "======================================================================"

# Dynamic Environment Detection (zero hardcoded paths)
if [ -n "$PYTHON_EXEC" ] && [ -x "$PYTHON_EXEC" ]; then
    echo "[1/3] Using configured PYTHON_EXEC ($PYTHON_EXEC)..."
    RYU_EXEC="${RYU_EXEC:-$(dirname "$PYTHON_EXEC")/ryu-manager}"
elif [ -n "$VIRTUAL_ENV" ] && [ -x "$VIRTUAL_ENV/bin/python" ]; then
    echo "[1/3] Using active virtual environment ($VIRTUAL_ENV)..."
    PYTHON_EXEC="$VIRTUAL_ENV/bin/python"
    RYU_EXEC="$VIRTUAL_ENV/bin/ryu-manager"
elif [ -n "$VENV_PATH" ] && [ -d "$VENV_PATH" ]; then
    echo "[1/3] Activating virtual environment ($VENV_PATH)..."
    PYTHON_EXEC="$VENV_PATH/bin/python"
    RYU_EXEC="$VENV_PATH/bin/ryu-manager"
elif [ -d "$BASE_DIR/venv" ]; then
    echo "[1/3] Activating local virtual environment ($BASE_DIR/venv)..."
    PYTHON_EXEC="$BASE_DIR/venv/bin/python"
    RYU_EXEC="$BASE_DIR/venv/bin/ryu-manager"
elif [ -d "$BASE_DIR/.venv" ]; then
    echo "[1/3] Activating local virtual environment ($BASE_DIR/.venv)..."
    PYTHON_EXEC="$BASE_DIR/.venv/bin/python"
    RYU_EXEC="$BASE_DIR/.venv/bin/ryu-manager"
elif [ -d "$HOME/ec499_env" ]; then
    echo "[1/3] Activating user virtual environment ($HOME/ec499_env)..."
    PYTHON_EXEC="$HOME/ec499_env/bin/python"
    RYU_EXEC="$HOME/ec499_env/bin/ryu-manager"
elif [ -d "$HOME/.venv" ]; then
    echo "[1/3] Activating user virtual environment ($HOME/.venv)..."
    PYTHON_EXEC="$HOME/.venv/bin/python"
    RYU_EXEC="$HOME/.venv/bin/ryu-manager"
else
    echo "[1/3] Using system PATH for python and ryu-manager..."
    PYTHON_EXEC="$(command -v python3 || echo python)"
    RYU_EXEC="$(command -v ryu-manager || echo ryu-manager)"
fi

if ! "$PYTHON_EXEC" -c 'import sys; raise SystemExit(0 if sys.version_info >= (3, 9) else 1)'; then
    echo "Error: the live Ryu 4.34 controller requires Python 3.9+."
    echo "Selected interpreter: $PYTHON_EXEC ($("$PYTHON_EXEC" --version 2>&1))"
    exit 2
fi

# Clean up stale mininet and ovs ports if sudo is available
if sudo -n true 2>/dev/null && "$MININET_PYTHON" -c 'import mininet' 2>/dev/null; then
    echo "[2/3] Cleaning stale Mininet and OpenFlow state..."
    sudo mn -c 2>/dev/null || true
    RUNTIME_MODE="live"
else
    echo "[2/3] Skipping Mininet (needs passwordless sudo and Mininet in $MININET_PYTHON): simulation mode."
    RUNTIME_MODE="simulation"
fi

mkdir -p "$BASE_DIR/logs"

# LLDP cannot discover link bandwidth/delay: hand the controller the emulated
# link parameters of the selected Mininet topology (default --core-bw/--core-delay).
if [ "$RUNTIME_MODE" = "live" ]; then
    LINK_SPEC_FILE="$BASE_DIR/logs/link_specs_${TOPOLOGY_NAME}.json"
    MININET_TOPO_ARGS=(--topo "$TOPOLOGY_NAME")
    if [ "$TOPOLOGY_NAME" != tree ] && [ "$TOPOLOGY_NAME" != fattree ]; then
        # Library topologies are built with networkx (in the controller env) and emulated from a JSON spec.
        TOPO_SPEC_FILE="$BASE_DIR/logs/topology_spec_${TOPOLOGY_NAME}.json"
        PYTHONPATH="$BASE_DIR/topology" "$PYTHON_EXEC" - "$TOPOLOGY_NAME" "$TOPO_SPEC_FILE" "$TOPO_SEED" <<'PY'
import json, sys
from topology_library import export_topology_spec
json.dump(export_topology_spec(sys.argv[1], seed=int(sys.argv[3])), open(sys.argv[2], 'w'), indent=1)
PY
        MININET_TOPO_ARGS+=(--topo-spec "$TOPO_SPEC_FILE")
    fi
    if PYTHONPATH="$BASE_DIR/controller:$BASE_DIR/topology" "$MININET_PYTHON" - "$TOPOLOGY_NAME" "$LINK_SPEC_FILE" "${TOPO_SPEC_FILE:-}" <<'PY'
import json, sys
from mininet_topo import make_topology
from link_specs import mininet_link_specs
topo = make_topology(sys.argv[1], spec_file=sys.argv[3] or None)
json.dump(mininet_link_specs(topo), open(sys.argv[2], 'w'), indent=2)
PY
    then
        export SDN_LINK_SPEC_FILE="$LINK_SPEC_FILE"
        echo "       Link parameters for '$TOPOLOGY_NAME' written to $LINK_SPEC_FILE"
    else
        echo "       Warning: could not derive link parameters; the controller will assume default capacity/delay."
    fi
fi

echo "[3/3] Starting Ryu OpenFlow 1.3 Controller in background..."
cd "$BASE_DIR/controller"
# Launched through the compat shim: plain ryu-manager 4.34 crashes on Eventlet > 0.30 (ALREADY_HANDLED).
PYTHONPATH="$BASE_DIR:$BASE_DIR/agent:$BASE_DIR/controller" SDN_RUNTIME_MODE="$RUNTIME_MODE" SDN_REST_PORT="$DASHBOARD_PORT" SDN_REST_HOST="$DASHBOARD_HOST" \
  SDN_DEFAULT_TOPOLOGY="$TOPOLOGY_NAME" "$PYTHON_EXEC" "$BASE_DIR/scripts/ryu_manager_compat.py" main_controller.py \
  --observe-links --ofp-tcp-listen-port "$CONTROLLER_PORT" > "$BASE_DIR/logs/ryu_controller.log" 2>&1 &
RYU_PID=$!
echo "Ryu Controller started (PID: $RYU_PID). Waiting for it to listen on port $CONTROLLER_PORT..."
for _ in $(seq 40); do
    ss -ltn 2>/dev/null | grep -q ":$CONTROLLER_PORT " && break
    if ! kill -0 "$RYU_PID" 2>/dev/null; then
        echo "Error: the controller exited during startup. Last lines of logs/ryu_controller.log:" >&2
        tail -5 "$BASE_DIR/logs/ryu_controller.log" >&2
        exit 1
    fi
    sleep 0.5
done

# Trap exit to kill Ryu upon script termination
cleanup() {
    echo -e "\nShutting down controller and network..."
    kill $RYU_PID 2>/dev/null || true
    if [ "$RUNTIME_MODE" = "live" ]; then
        sudo -n mn -c >/dev/null 2>&1 || true
    fi
    rm -f "${LINK_SPEC_FILE:-}" "${TOPO_SPEC_FILE:-}"
    echo "Done."
}
trap cleanup EXIT INT TERM

echo ""
echo "======================================================================"
echo " Web Dashboard is live at: http://localhost:${DASHBOARD_PORT}"
echo "======================================================================"

if [ "$RUNTIME_MODE" = "live" ]; then
    echo "Starting Mininet Unified Topology & Traffic Simulator (Root Mode)..."
    cd "$BASE_DIR/topology"
    sudo "$MININET_PYTHON" mininet_topo.py "${MININET_TOPO_ARGS[@]}" --controller-port "$CONTROLLER_PORT" "$@"
else
    echo "Interactive sudo requires authentication for Mininet."
    echo "Starting Autonomous SDN Simulation Driver & Web Telemetry Stream..."
    cd "$BASE_DIR"
    SDN_DEFAULT_TOPOLOGY="$TOPOLOGY_NAME" "$PYTHON_EXEC" simulate_live_traffic.py --mode auto --interval 4.0 --controller-url "http://localhost:${DASHBOARD_PORT}" "$@"
fi
