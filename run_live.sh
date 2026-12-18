#!/usr/bin/env bash
# Start the live system: Ryu controller + dashboard (http://localhost:8080) + Mininet. Type "exit" at mininet> to stop.
# Usage: ./run_live.sh [tree|fattree|abilene|nsfnet|spineleaf|business|random] [extra mininet_topo.py options]
# Environment: SDN_ROUTING_POLICY (default d3qn_final), SDN_REST_PORT, SDN_OFP_PORT (default 6633), SDN_TOPO_SEED (random mesh seed, default 1),
#              SDN_BUSINESS_SCALE (business size: 6 + 14*scale switches, default 1), CONTROLLER_PYTHON (default .venv-controller/bin/python, else .venv/bin/python), MININET_PYTHON
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")"
TOPO="${1:-tree}"; PORT="${SDN_REST_PORT:-8080}"; OFP="${SDN_OFP_PORT:-6633}"
SEED="${SDN_TOPO_SEED:-1}"; TOPOS="tree fattree abilene nsfnet spineleaf business random"
CTL_PY="${CONTROLLER_PYTHON:-}"
if [[ -z "$CTL_PY" ]]; then
  CTL_PY=.venv-controller/bin/python; [[ -x "$CTL_PY" ]] || CTL_PY=.venv/bin/python
fi
MN_PY="${MININET_PYTHON:-/usr/bin/python3}"
[[ " $TOPOS " == *" $TOPO "* ]] || { echo "Usage: $0 [${TOPOS// /|}]" >&2; exit 2; }
"$CTL_PY" -c 'import ryu, eventlet' 2>/dev/null || { echo "Ryu is missing from $CTL_PY (see README: .venv-controller)." >&2; exit 2; }
"$MN_PY" -c 'import mininet' 2>/dev/null || { echo "Mininet is missing from $MN_PY (sudo apt install mininet)." >&2; exit 2; }
for p in "$OFP" "$PORT"; do
  if ss -ltn | grep -q ":$p "; then echo "Port $p is in use: stop the running system first." >&2; exit 2; fi
done
echo "Mininet needs administrator rights."; sudo -v
sudo mn -c >/dev/null 2>&1 || true
mkdir -p logs; SPEC="logs/link_specs_$TOPO.json"     # LLDP cannot discover link speeds, so the controller gets them here
TOPO_SPEC="logs/topology_spec_$TOPO.json"            # library topologies: built by networkx here, emulated by Mininet
PYTHONPATH=topology "$CTL_PY" - "$TOPO" "$TOPO_SPEC" "$SEED" <<'PY'
import json, sys
from topology_library import export_topology_spec
if sys.argv[1] not in ('tree', 'fattree'):
    json.dump(export_topology_spec(sys.argv[1], seed=int(sys.argv[3])), open(sys.argv[2], 'w'), indent=1)
PY
TOPO_ARGS=(--topo "$TOPO"); [[ -f "$TOPO_SPEC" && "$TOPO" != tree && "$TOPO" != fattree ]] && TOPO_ARGS+=(--topo-spec "$TOPO_SPEC")
PYTHONPATH=controller:topology "$MN_PY" - "$TOPO" "$SPEC" "$TOPO_SPEC" <<'PY'
import json, sys
from mininet_topo import make_topology
from link_specs import mininet_link_specs
topo = make_topology(sys.argv[1], spec_file=None if sys.argv[1] in ('tree', 'fattree') else sys.argv[3])
json.dump(mininet_link_specs(topo), open(sys.argv[2], 'w'))
PY
SDN_RUNTIME_MODE=live SDN_ROUTING_POLICY="${SDN_ROUTING_POLICY:-d3qn_final}" SDN_LINK_SPEC_FILE="$SPEC" SDN_REST_PORT="$PORT" \
  SDN_DEFAULT_TOPOLOGY="$TOPO" PYTHONPATH=.:agent:controller "$CTL_PY" scripts/ryu_manager_compat.py controller/main_controller.py \
  --observe-links --ofp-tcp-listen-port "$OFP" > logs/ryu_controller.log 2>&1 &
RYU=$!
trap 'kill $RYU 2>/dev/null || true; sudo -n mn -c >/dev/null 2>&1 || true; rm -f "$SPEC" "$TOPO_SPEC"' EXIT
for _ in $(seq 40); do ss -ltn | grep -q ":$OFP " && break; kill -0 $RYU 2>/dev/null || { tail -5 logs/ryu_controller.log; exit 1; }; sleep 0.5; done
echo "Dashboard: http://localhost:$PORT   (controller log: logs/ryu_controller.log)"
sudo "$MN_PY" topology/mininet_topo.py "${TOPO_ARGS[@]}" --controller-port "$OFP" "${@:2}"
