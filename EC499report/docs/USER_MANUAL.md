# EC499 SDN Routing Controller: User Manual
Reinforcement Learning for Adaptive Traffic Engineering in Software-Defined Networks (EC499)

## Contents
1. [What the system is](#1-what-the-system-is)
2. [Starting it](#2-starting-it)
3. [The dashboard](#3-the-dashboard)
4. [Common tasks](#4-common-tasks)
5. [REST API](#5-rest-api)
6. [Tests](#6-tests)
7. [Troubleshooting](#7-troubleshooting)
8. [Implementation notes](#8-implementation-notes)

Naming: **D3QN** is the final, planner-taught model (`models/dqn_router_v5.pth`); **D3QN (round 1)** is its first
version (`models/dqn_router_v4.pth`); **D3QN (base)** is the original model (`models/dqn_router.pth`). `./run_live.sh`
routes with the final D3QN; a controller started any other way uses D3QN (base) unless `SDN_ROUTING_POLICY=d3qn_final` is set; the
dashboard's route predictor and tournament also offer D3QN when its model file is present.

## 1. What the system is

A software-defined networking prototype that chooses the route of each new flow with a trained Dueling Double
Deep Q-Network (D3QN).

| Part | File | Role |
|---|---|---|
| Ryu OpenFlow 1.3 controller | `controller/main_controller.py` | switch handshakes, flow rules (`OFPFlowMod`), packet-ins, port and flow statistics |
| Network state manager | `controller/state_manager.py` | topology graph, link capacities and load, delay, jitter, M/M/1/K loss model |
| Routing agent | `agent/dqn_router.py`, `agent/v4_policy.py` | scores up to 4 candidate paths from a 22-number state (per path: load, load with the flow placed, log delay, hops, routing cost after placement; plus peak network load and demand) |
| Web dashboard | `controller/web_dashboard.py`, `controller/static/index.html` | live view, route predictor, policy tournament, saved results, fault and controller tests |

## 2. Starting it

Requirements: Linux (tested on Ubuntu 26.04) and two Python environments, because Ryu 4.34 does not run on Python 3.12 or
later; Mininet and Open vSwitch for live mode.

```bash
python3 -m venv .venv && .venv/bin/python -m pip install -r requirements.txt
python3.10 -m venv .venv-controller && .venv-controller/bin/python -m pip install -r requirements.txt
```

**Simulation** (software model, no Ryu or Mininet):

```bash
.venv/bin/python controller/web_dashboard.py --port 8080 --topo tree
```

**Live mode with Mininet** (Ryu, software switches and real traffic; asks for your password):

```bash
./run_live.sh            # or: ./run_live.sh fattree | abilene | nsfnet | spineleaf | business | random
                         # business size: SDN_BUSINESS_SCALE=s gives 6 + 14s switches (live tested up to 342)
```

In live mode the dashboard's buttons act on Mininet: Apply flow starts an iperf flow, Cut Link takes the link down, Heavy
traffic loads the network, Reset restores it. Type `exit` at the `mininet>` prompt to stop.

`./run_system.sh` is an older launcher. It looks for `ryu-manager` in the active or main environment, so it works only if that
environment has a Python version Ryu supports. Without passwordless `sudo` it starts a traffic simulator instead of Mininet.

| Variable | Default | Meaning |
|---|---|---|
| `SDN_REST_PORT` | `8080` | dashboard and REST API port |
| `SDN_REST_HOST` | `127.0.0.1` | address the dashboard binds to |
| `SDN_CONTROLLER_PORT` | `6633` | OpenFlow listening port |
| `SDN_DEFAULT_TOPOLOGY` | `tree` | first topology (`tree`, `fattree`, `abilene`, `nsfnet`, `spineleaf`, `business`, `random`) |
| `SDN_V4_MODEL_PATH` | `models/dqn_router_v5.pth` | final D3QN model used by the dashboard and the `d3qn_final` policy |
| `SDN_ROUTING_POLICY` | `d3qn` (`d3qn_final` in `run_live.sh`) | controller policy: `d3qn` (base), `d3qn_final`, `greedy`, `llr`, `spf` |

Example: `SDN_REST_PORT=9090 ./run_live.sh fattree`

## 3. The dashboard

Open `http://localhost:8080`. From top to bottom:

* **Header**: connection status, topology, model, exploration rate, OpenFlow and controller-pool status; buttons for
  light/dark theme, pausing the automatic traffic, model details, plots, the user guide and settings.
* **Status cards**: throughput and active flows, bottleneck load, mean latency/jitter/loss, OpenFlow message rate.
* **Scenarios**: congest the core links, cut a link, stop the primary controller, run the tournament, reset.
* **Topology**: link load by colour (blue < 35 %, amber 35–70 %, red > 70 %); click two switches to pick a source
  and destination; zoom with + / − or the mouse wheel. Below it: link-fault controls and the active-flow table.
* **Route predictor**: the path D3QN chooses for a chosen source, destination and demand, why it chose it, the
  candidate paths with the Q-values of the D3QN (base) network, and the paths OSPF and Greedy would take.
* **Policy tournament**: runs the same flow stream through the ticked policies and compares them.
* **Saved benchmark results**: the tables from `run_benchmarks.py`, the final model's own one-shot test and its verdicts on all three test sets.
* **Settings** (dialog): topology and link parameters, link faults, reward weights and learning settings, OpenFlow
  timers, traffic generation.

## 4. Common tasks

**Predict a route.** In the route predictor choose a source, destination and demand, then *Predict Route*. The
chosen path is drawn on the topology; the table lists all candidates. *Apply flow* adds the flow to the network.

**Compare policies.** In *Policy tournament* tick the policies (D3QN, D3QN (base), OSPF, ECMP, WSP, LLR, Greedy,
Dijkstra), choose a topology, traffic pattern and number of flows, then *Run tournament*. The verdict and charts
compare cost, delay, jitter, loss and fairness; *Copy Report* / *Export JSON* save the result. The tournament uses
the same code as `run_routing_tournament`, so it reproduces the benchmark numbers.

**Test faults.** *Cut Link*, *Degrade link* (10 % capacity) or *Traffic burst* change the network; new flows are
then routed with the changed link state. *Restore Links* and *Reset* return to normal.

**Controller pool (simulation mode only).** In the controller-pool dialog stop the simulated primary or a standby and restart
it. The saved time comes from `./run_ha_test.sh`: it starts three copies of the dashboard's REST server (not Ryu controllers),
stops the active one and measures when a client request succeeds on the next (22 ms in the saved run). OpenFlow reconnection and
packet loss were not measured. In live mode one Ryu controller runs.

## 5. REST API

| Method | Endpoint | Purpose |
|---|---|---|
| GET | `/api/health` | controller health, topology, switch/link/flow counts |
| GET | `/api/telemetry?topo=tree` | topology, statistics, model information and flows in one response |
| GET | `/api/topology`, `/api/stats`, `/api/flows`, `/api/control_overhead`, `/api/rl_metrics` | individual views |
| GET | `/api/model_predict?src=4&dst=7&demand=25` | route decision: `chosen_path`, `chosen_by`, `candidate_paths`, `comparison` (OSPF, Greedy, final-model reasoning) |
| GET | `/api/model_inspect` | network architecture and checkpoint |
| GET | `/api/versus?topo=fattree&protocol=dqn,v4,ospf,greedy&pattern=jam&flows=15` | policy tournament |
| GET | `/api/benchmarks` | saved benchmark results |
| GET | `/api/ha/status` | controller-pool status |
| POST | `/api/simulate/link_fail?u=1&v=2`, `link_degrade`, `link_restore`, `inject_burst`, `core_jamming`, `reset` | faults and reset |
| POST | `/api/simulate/apply_flow` (JSON `{src, dst, demand, duration}`) | add a flow |
| POST | `/api/ha/fail`, `/api/ha/recover` | stop / restart a controller |
| GET/POST | `/api/network_settings` | read / change settings |

## 6. Tests

```bash
./run_tests.sh                                   # 76 unit and integration tests
cd EC499tests && ../.venv/bin/python test_e2e_opaque_box.py  # 54 end-to-end tests
cd EC499tests && ../.venv/bin/python test_challenger2_api_ha.py  # 16 API and controller-pool tests
./run_ha_test.sh                                 # HTTP retry over three REST servers
./reproduce_all.sh                               # tests, then README tables and thesis
```

## 7. Troubleshooting

* **Port 8080 is in use.** Start on another port (`SDN_REST_PORT=8090 ./run_live.sh`) or stop the old process
  (`fuser -k 8080/tcp`).
* **Simulator or Mininet?** `./run_live.sh` runs Mininet with Open vSwitch. The header badge says whether the dashboard is live
  or a simulation.
* **Back to the starting state.** Press *Reset* in the dashboard or `POST /api/simulate/reset`.
* **Figures for the report.** Saved plots are in `logs/plots/` (for example `routing_cdfs_latency_jitter.png`,
  `traffic_load_scaling_curves.png`, `pareto_weight_sensitivity.png`).
* **The dashboard looks old after an update.** Restart it and hard-refresh the browser (Ctrl+Shift+R).

## 8. Implementation notes

**Shadow reservations.** Port statistics arrive every few seconds, so several flows arriving between two polls
would all see the old, low load. When a flow is routed, the controller therefore adds a temporary reservation on its
links that decays with a half-life of 1.5 s, and the state uses the measured load plus this reservation.

**Flow rules.** Every routed flow gets rules matching its source and destination IP. Flows below 5 Mbps get a
60 s idle timeout (priority 10), flows of 5 Mbps or more a 180 s idle timeout (priority 20), all with a 120 s hard
timeout by default (`SDN_FLOW_IDLE_TIMEOUT_MICE`, `SDN_FLOW_IDLE_TIMEOUT_ELEPHANT`, `SDN_FLOW_HARD_TIMEOUT`).

**Queue model.** Delay and loss of a link come from an M/M/1/K queue with K = 256 packets, a service time equal to the link's
base delay, and a waiting time capped at 1 s.

**Reward-weight sensitivity.** `python EC499tests/ablate_reward_weights.py` places flows greedily under six weight
profiles (a trade-off chart, not a ranking). The retraining sweep used in the thesis is
`cd EC499tests && ./run_experiment_suite_parallel.sh 3 5`
(`EC499report/report_artifacts/data/reward_sensitivity_retraining_results.json`).
