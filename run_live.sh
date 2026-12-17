#!/usr/bin/env bash
# Start the live system: Ryu controller + dashboard (http://localhost:8080) + Mininet. Type "exit" at mininet> to stop.
# Usage: ./run_live.sh [tree|fattree]      Environment: SDN_ROUTING_POLICY (default d3qn_final), SDN_REST_PORT
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")"
TOPO="${1:-tree}"; PORT="${SDN_REST_PORT:-8080}"; OFP=6633
CTL_PY=.venv-controller/bin/python; MN_PY="${MININET_PYTHON:-/usr/bin/python3}"
[[ "$TOPO" == tree || "$TOPO" == fattree ]] || { echo "Usage: $0 [tree|fattree]" >&2; exit 2; }
"$CTL_PY" -c 'import ryu, eventlet' 2>/dev/null || { echo "Ryu is missing from .venv-controller." >&2; exit 2; }
"$MN_PY" -c 'import mininet' 2>/dev/null || { echo "Mininet is missing from $MN_PY (sudo apt install mininet)." >&2; exit 2; }
for p in "$OFP" "$PORT"; do
  if ss -ltn | grep -q ":$p "; then echo "Port $p is in use: stop the running system first." >&2; exit 2; fi
done
echo "Mininet needs administrator rights."; sudo -v
sudo mn -c >/dev/null 2>&1 || true
mkdir -p logs; SPEC="logs/link_specs_$TOPO.json"     # LLDP cannot discover link speeds, so the controller gets them here
PYTHONPATH=controller:topology "$MN_PY" - "$TOPO" "$SPEC" <<'PY'
import json, sys
from mininet_topo import FatTreeTopology, TreeTopology
from link_specs import mininet_link_specs
json.dump(mininet_link_specs(FatTreeTopology() if sys.argv[1] == 'fattree' else TreeTopology()), open(sys.argv[2], 'w'))
PY
SDN_RUNTIME_MODE=live SDN_ROUTING_POLICY="${SDN_ROUTING_POLICY:-d3qn_final}" SDN_LINK_SPEC_FILE="$SPEC" SDN_REST_PORT="$PORT" \
  SDN_DEFAULT_TOPOLOGY="$TOPO" PYTHONPATH=.:agent:controller "$CTL_PY" scripts/ryu_manager_compat.py controller/main_controller.py \
  --observe-links --ofp-tcp-listen-port "$OFP" > logs/ryu_controller.log 2>&1 &
RYU=$!
trap 'kill $RYU 2>/dev/null || true; sudo -n mn -c >/dev/null 2>&1 || true; rm -f "$SPEC"' EXIT
for _ in $(seq 40); do ss -ltn | grep -q ":$OFP " && break; kill -0 $RYU 2>/dev/null || { tail -5 logs/ryu_controller.log; exit 1; }; sleep 0.5; done
echo "Dashboard: http://localhost:$PORT   (controller log: logs/ryu_controller.log)"
sudo "$MN_PY" topology/mininet_topo.py --topo "$TOPO" --controller-port "$OFP" "${@:2}"
