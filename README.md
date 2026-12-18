# Reinforcement Learning for Adaptive Traffic Engineering in Software-Defined Networks (EC499)

**Course**: EC499 — Graduation Project in Computer Engineering
**Institution**: Department of Computer Engineering, Faculty of Engineering, University of Tripoli
**Student**: Maher Abdulnasir Alqadhi (ID: 2210249576, `ma.alqadhi@uot.edu.ly`)
**Supervisor**: Dr. Suad El-Geder
**Term**: Spring 2026

---

## Overview

Shortest-path routing (OSPF, Dijkstra SPF) keeps sending traffic over the same links regardless of load, so
core links saturate while alternatives sit idle. Load-aware heuristics (widest path, least-loaded) help, but
they only look at the current snapshot and ignore the size of the flow being routed.

This project routes each new flow with a **Dueling Double Deep Q-Network (D3QN)** with **Prioritized
Experience Replay**, running inside a **Ryu OpenFlow 1.3 controller**. For every flow the agent chooses one of
`K = 4` loop-free candidate paths using a 22-feature description of those paths, including how loaded each
path *would be* once this flow is added and what the routing cost would then be. It is trained on streams of flow arrivals in a closed-loop network
simulator and evaluated against six classical, load-aware and greedy baselines.

---

## Fulfilment of the approved proposal

| Proposal item | Specification | Where it is implemented / evidenced |
|---|---|---|
| Objective 1 | DQN agent for dynamic routing decisions | `agent/dqn_router.py` (dueling + double DQN, LayerNorm), `agent/prioritized_replay.py` |
| Objective 2 | Integrate the agent with Ryu and Mininet | `controller/main_controller.py`, `controller/routing_module.py`, `topology/mininet_topo.py` |
| Objective 3 | Reduce latency and jitter vs standard protocols | Tournament and unseen-topology results below; jitter is a heuristic estimate in `controller/state_manager.py`, not a measurement |
| Objective 4 | Increase throughput by balancing link utilisation | Projected-utilisation state features + congestion barrier in `controller/reward.py` |
| Objective 5 | Evaluate packet loss and control overhead | M/M/1/K loss model (`controller/queue_model.py`), OpenFlow message accounting in `StateManager` |
| Procedure 4 | Train on synthetic traffic | Randomised flow streams and congestion scenarios in `EC499tests/benchmark_evaluation.py` |
| Procedure 5 | Benchmark against OSPF and greedy baselines | `EC499tests/benchmark_routing_algorithms.py` (OSPF, Dijkstra SPF, ECMP, WSP, LLR, Greedy minimum cost) |
| Procedure 6 | Report and source code | `EC499report/`, `logs/`, automated tests in `EC499tests/test_suite.py` |

---

## Method in brief

| Component | What it does | Code |
|---|---|---|
| Candidate paths | Up to 4 loop-free paths per pair: shortest, 2nd shortest, least overlap with the shortest, load-aware Dijkstra | `controller/state_manager.py` |
| State (22 features) | Per candidate: current bottleneck utilisation, projected utilisation with this flow's demand (exposes link capacity), log-scaled delay, hop count, log-scaled routing cost after placement; plus peak network utilisation and flow demand | `StateManager.get_routing_state` |
| Policy | Dueling Q-network with LayerNorm (27,269 parameters); invalid actions masked when fewer than 4 paths exist | `agent/dqn_router.py` |
| Reward | One shared definition: weighted hops, delay, jitter, loss, plus a quadratic congestion barrier above 70 % utilisation, measured **after** the flow is placed | `controller/reward.py` |
| Learning | Double DQN with masked bootstrap targets, Polyak target updates, SumTree PER (float64) | `agent/dqn_router.py`, `agent/prioritized_replay.py` |
| Training | Sequential closed-loop MDP: an episode is a stream of 40 flow arrivals; flows hold bandwidth for their lifetime, so each decision changes what later flows see. Demands are log-uniform on 1.5–20 Mbps, or with probability 0.25 on 20–80 Mbps (heavy flows) | `EC499tests/benchmark_evaluation.py`, `config.py` |
| Model selection | Checkpoint (and deployed run) chosen by a **validation** score: mean cost ratio to the best load-aware heuristic on the 5 fabrics plus 5 validation meshes, under both the standard (3–7 Mbps) and the heavy-flow (15–60 Mbps) workload (workload seed 7, mesh seeds 1001–1005). All reported numbers use the **test** workload (seed 42) and unseen meshes (seeds 1–10), never used for selection | `EC499tests/benchmark_evaluation.py`, `EC499tests/train_multiseed.py` |

| Measured-rate re-routing | A flow is routed on its first packet with the default demand; once flow statistics report its real rate, the same policy (D3QN, Greedy, LLR or SPF alike) re-decides with that rate and the flow's own load removed from its path, and the flow moves only if the policy prefers another path (2 s hold, ≥ max(2 Mbps, 25 %) change, ≤ 3 moves) | `RoutingModule.reoptimize_flows` |

The same `routing_reward` is used by the offline trainer and by the live controller's online learner, and the
same closed-loop protocol is used by the benchmark, the training validation, the experiment suite and the
dashboard's tournament.

---

## Results

All numbers below are produced by `./run_benchmarks.sh` and `EC499tests/train_multiseed.py` and are stored in
`logs/`. They come from the closed-loop **software model** (analytical M/M/1/K queues): each algorithm routes
the identical seeded stream of 150 flows per topology on its own copy of the network, half of the core nodes
start at 90 % utilisation, flows arrive every 0.4 s and hold their bandwidth for 15–30 s. Per-flow metrics are
measured after the flow is placed (its own load included). "Cost" is the composite objective of
`controller/reward.py`, applied identically to every algorithm.

**Naming.** **D3QN** is the final model: the same dueling network trained to learn, from a look-ahead planner, when
to override the Greedy minimum-cost choice (`agent/v4_policy.py`, `models/dqn_router_v5.pth`; the study is called
"v4" in file names, and the final model is its retrained version "v5"). **D3QN (round 1)** is the first version
(`models/dqn_router_v4.pth`, trained on 61 of the 160 teacher instances), which the final model replaced on validation
score (`EC499tests/V4_PROTOCOL.md`, amendment 4). **D3QN (base)** is the original model (`models/dqn_router.pth`).
Sections 1–5 below report the base model; the final model's results follow them. The frozen final model was also run
once on the earlier test sets (`EC499tests/evaluate_improved_existing_tests.py --model models/dqn_router_v5.pth`,
`logs/final_v5_existing_tests.json`; the runner first reproduces the saved base-model results exactly). These sets
had been looked at during the base-model study, so this is an additional check, not an untouched test. Mean routing cost:

| Test set | D3QN | D3QN (base) | Greedy | Best classical |
|---|---|---|---|---|
| Standard, 5 fabrics (seed 42) | **23.54** | 25.25 | 24.14 | 32.41 (WSP) |
| Heavy, 5 fabrics (seed 42) | **125.59** | 129.35 | 127.35 | 164.52 (WSP) |
| Standard, 10 unseen meshes | **2.389** | 2.467 | 2.389 | 2.668 (WSP) |
| Standard, 5 fabrics (fresh, seed 2031) | **19.73** | 20.93 | 21.94 | 27.57 (WSP) |
| Standard, 10 meshes (fresh, seed 2031) | **2.002** | 2.088 | 2.002 | 2.373 (WSP) |
| Heavy, 5 fabrics (fresh, seed 2031) | **136.20** | 140.64 | 142.12 | 170.44 (WSP) |
| Heavy, 10 meshes (fresh, seed 2031) | 36.86 | **36.80** | 36.91 | 48.22 (WSP) |

The final D3QN is cheaper than D3QN (base) on 6 of 7 and costs no more than Greedy on 5 of 7: it is
cheaper than Greedy on all 4 fabric sets and within 0.14 % of it on the mesh sets. The live controller
uses D3QN (base) by default (`SDN_ROUTING_POLICY=d3qn_final` selects the final model); the dashboard's route predictor
and tournament use the final D3QN when its model file is present.

<!-- RESULTS:START -->
### 1. Reference fabrics (test workload, seed 42)

Mean over the five reference topologies (Tree, Fat-Tree, NSFNet, Spine-Leaf, Abilene); best value per column in bold.

| Algorithm | Cost ↓ | Bottleneck util % ↓ | Latency ms ↓ | Jitter ms ↓ | Loss % ↓ | Jain's fairness ↑ |
|---|---:|---:|---:|---:|---:|---:|
| OSPF | 55.22 | 104.6 | 587.75 | 12.19 | 22.252 | 0.884 |
| Dijkstra SPF | 59.42 | 111.8 | 611.60 | 12.28 | 23.471 | 0.868 |
| ECMP | 39.70 | 84.4 | 456.07 | 9.47 | 10.367 | 0.806 |
| WSP | 32.41 | 71.1 | 386.64 | 7.47 | 8.295 | 0.906 |
| LLR | 36.98 | 72.5 | 444.90 | 7.63 | 9.669 | **0.908** |
| Greedy | **24.14** | **68.9** | **279.08** | **7.37** | **5.506** | 0.903 |
| **D3QN (base)** | 25.25 | 70.2 | 289.47 | 7.39 | 5.907 | 0.895 |

Routing cost per topology (D3QN lowest on **0/5**):

| Topology | OSPF | Dijkstra SPF | ECMP | WSP | LLR | Greedy | D3QN (base) | Winner |
|---|---:|---:|---:|---:|---:|---:|---:|---|
| Hierarchical Tree (7 Nodes) | **86.82** | 107.78 | 103.35 | 125.83 | 145.80 | 89.62 | 93.84 | OSPF |
| Fat-Tree Clos Fabric (20 Nodes) | 59.40 | 59.40 | 18.72 | **2.69** | 2.69 | 2.70 | 2.69 | WSP |
| Abilene US Backbone (12 Nodes) | 24.80 | 27.98 | 25.45 | 22.47 | 24.69 | **17.07** | 18.36 | Greedy |
| NSFNET Continental Mesh (14 Nodes) | 50.33 | 47.21 | 36.68 | **9.87** | 10.58 | 10.12 | 10.15 | WSP |
| Spine-Leaf Fabric (12 Nodes) | 54.73 | 54.73 | 14.30 | 1.17 | **1.17** | 1.17 | 1.22 | LLR |
| *Mean ratio to per-topology best* | 15.308 | 15.331 | 5.123 | 1.153 | 1.239 | **1.012** | 1.045 | Greedy |

### 2. Unseen random meshes (never seen in training or selection)

Mean over 10 random meshes (topology seeds 1–10, 10–20 switches, workload seed 42).

| Algorithm | Cost ↓ | Bottleneck util % ↓ | Latency ms ↓ | Jitter ms ↓ | Loss % ↓ | Jain's fairness ↑ |
|---|---:|---:|---:|---:|---:|---:|
| OSPF | 14.51 | 44.7 | 197.10 | 3.58 | 1.092 | 0.727 |
| Dijkstra SPF | 16.91 | 48.7 | 226.16 | 4.45 | 1.631 | 0.727 |
| ECMP | 11.27 | 45.2 | 145.05 | 3.81 | 0.831 | 0.745 |
| WSP | 2.67 | **34.8** | 20.83 | **1.70** | **0.000** | 0.913 |
| LLR | 2.83 | 35.3 | 22.25 | 1.79 | **0.000** | **0.916** |
| Greedy | **2.39** | 36.3 | **17.76** | 1.71 | **0.000** | 0.899 |
| **D3QN (base)** | 2.47 | 36.9 | 18.27 | 1.87 | **0.000** | 0.893 |

Routing cost per mesh (D3QN lowest on **0/10**):

| Topology | OSPF | Dijkstra SPF | ECMP | WSP | LLR | Greedy | D3QN (base) | Winner |
|---|---:|---:|---:|---:|---:|---:|---:|---|
| Random mesh seed 1 (N=17) | 10.15 | 11.84 | 7.20 | 2.75 | 2.82 | **2.32** | 2.44 | Greedy |
| Random mesh seed 2 (N=13) | 9.23 | 9.23 | 5.53 | 2.30 | 2.55 | **1.97** | 2.04 | Greedy |
| Random mesh seed 3 (N=20) | 9.59 | 8.10 | 6.69 | 2.67 | 2.84 | **2.36** | 2.46 | Greedy |
| Random mesh seed 4 (N=16) | 19.92 | 23.74 | 17.94 | 3.84 | 4.01 | **3.76** | 3.85 | Greedy |
| Random mesh seed 5 (N=12) | 2.25 | 2.21 | 2.30 | 2.19 | 2.34 | **1.88** | 1.94 | Greedy |
| Random mesh seed 6 (N=19) | 12.95 | 15.59 | 8.55 | 2.29 | 2.41 | **1.96** | 2.04 | Greedy |
| Random mesh seed 7 (N=15) | 35.53 | 33.59 | 19.61 | 2.63 | 2.74 | **2.38** | 2.39 | Greedy |
| Random mesh seed 8 (N=11) | 13.79 | 31.47 | 20.24 | 2.32 | 2.45 | **2.05** | 2.13 | Greedy |
| Random mesh seed 9 (N=18) | 19.11 | 22.99 | 17.11 | 3.08 | 3.32 | **2.93** | 3.03 | Greedy |
| Random mesh seed 10 (N=14) | 12.56 | 10.31 | 7.56 | 2.61 | 2.84 | **2.27** | 2.34 | Greedy |
| *Mean ratio to per-topology best* | 5.993 | 7.050 | 4.636 | 1.127 | 1.198 | **1.000** | 1.033 | Greedy |

### 3. Seed robustness (10 independently trained models)

| Configuration | n | Fabric cost (mean ± sd) | Unseen-mesh cost (mean ± sd) | Runs beating best classical method (fabric / unseen) |
|---|---:|---:|---:|---:|
| D3QN, γ = 0 | 5 | 24.97 ± 0.71 | 2.458 ± 0.025 | 5/5 / 5/5 |
| D3QN, γ = 0.9 | 5 | 26.53 ± 2.70 | 2.651 ± 0.121 | 5/5 / 4/5 |
| OSPF | – | 55.22 | 14.508 | – |
| Dijkstra SPF | – | 59.42 | 16.909 | – |
| ECMP | – | 39.70 | 11.272 | – |
| WSP | – | 32.41 | 2.668 | – |
| LLR | – | 36.98 | 2.832 | – |
| Greedy | – | 24.14 | 2.389 | – |

The deployed checkpoint (`models/dqn_router.pth`) is run γ = 0, seed 2, chosen by validation score 0.8574 (lower than 1 means cheaper than the best load-aware heuristic on the validation instances). Test results played no part in choosing it.

### 4. Fresh test set (fixed before the final training, evaluated once)

Workload seed 2031, unseen meshes 11–20; mean routing cost, lower is better.

| Algorithm | Standard: fabrics | Standard: meshes | Heavy: fabrics | Heavy: meshes |
|---|---:|---:|---:|---:|
| OSPF | 52.10 | 6.477 | 184.81 | 56.386 |
| Dijkstra SPF | 54.17 | 10.350 | 227.35 | 72.914 |
| ECMP | 34.95 | 6.150 | 193.67 | 63.345 |
| WSP | 27.57 | 2.372 | 170.44 | 48.219 |
| LLR | 33.66 | 2.501 | 184.81 | 51.196 |
| Greedy | 21.94 | **2.002** | 142.12 | 36.909 |
| **D3QN (deployed)** | **20.93** | 2.088 | **140.64** | **36.796** |

### 5. Packet-level Mininet trials

160 trials (run `mininet_20261127T065351Z_seed2031`, D3QN (base); 2 topologies × TCP/UDP × 4 policies × 10 replicates, random order, real emulated link capacities and delays, measured-rate re-routing on for every policy). Paired by replicate on throughput and UDP loss, 95 % bootstrap intervals:

* vs SPF: D3QN better in 5 of 6, SPF better in 0, unclear in 1
* vs LLR: D3QN better in 0 of 6, LLR better in 2, unclear in 4 (LLR wins on Tree)
* vs Greedy: D3QN better in 0 of 6, Greedy better in 2, unclear in 4 (Greedy wins on Tree)
<!-- RESULTS:END -->

**Fast-failover test (90 trials, `logs/failover_ff/`, protocol amendment 6).** On the Mininet Fat-Tree a link of a
running flow was cut with the OpenFlow fast-failover groups on or off. With the group on, a cut of the flow's first
link did not interrupt UDP in any of 20 trials, but TCP recovered in only 5 of 10, because the group protects only
the forward direction and the acknowledgements' return path is not protected. Without the group, or for any other
link, the tested controller had no link-failure handling and the flow normally stopped; the 9 of 60 that recovered did so
only because the rate-based re-optimiser happened to move them. The select (WCMP) group is not used by the live
controller. Run: `sudo env PYTHONPATH=/usr/lib/python3/dist-packages /usr/bin/python3
EC499tests/failover_group_experiment.py --controller-command .venv-controller/bin/python`, then
`python3 EC499tests/analyze_failover_experiment.py`.

**Honest caveats**

* **Greedy is as good as D3QN.** The strongest reference is *Greedy (Min Cost)*: it scores every candidate path
  with the same routing cost the agent is trained on, after placing the flow, and takes the cheapest. With the
  22-feature state (which includes that post-placement cost) and γ = 0, the best a one-step policy can do is copy
  it. On the original test set D3QN is 4.6 % above Greedy on the fabrics (25.25 vs 24.14) and Greedy is cheaper
  on every unseen mesh. On the fresh test set D3QN is 4.6 % below Greedy on the fabrics (mostly the Tree) and
  4.3 % above it on the meshes. The fair summary is that D3QN learned a close approximation of one-step cost
  minimisation and gives no consistent gain over computing that rule directly. The γ = 0.9 models, which could
  in principle plan ahead, were worse on average on validation and on both test sets.
* **Average, not everywhere.** D3QN is the cheapest algorithm on none of the five fabrics. It leads classical
  routing on the mean because no single classical method is good on all of them (OSPF is the cheapest of all
  algorithms on the Tree but poor elsewhere; WSP/LLR are near-best on Fat-Tree, NSFNET and Spine-Leaf but poor
  on the Tree).
* **How consistent is the lead?** Over 5 workload seeds × 5 fabrics (25 paired cases, two-way cluster
  bootstrap, `EC499tests/evaluate_multiseed.py`) the routing-cost difference to Greedy is −0.23 (95 % CI
  [−0.91, 0.34]; D3QN cheaper in 16 % of cases), i.e. not distinguishable, with Greedy usually ahead. Against WSP
  the mean gain is 7.70 but the interval reaches zero ([−0.03, 21.93]) and D3QN is cheaper in only 48 % of cases.
  The interval clearly favours D3QN only against OSPF, Dijkstra SPF, ECMP and (narrowly) LLR.
* **Why D3QN (base) does not beat Greedy** (`EC499tests/evaluate_foresight_headroom.py`, 25 fabric–seed instances per
  workload, 95 % bootstrap intervals). A *clairvoyant* rollout of Greedy, which knows the actual future flows, is
  5.3 % [3.5, 7.1] cheaper than Greedy on the standard workload and 8.2 % [6.5, 10.0] on the heavy one, so planning
  ahead does have value. But a planner that imagines the future from the agent's training traffic is 22.2 % dearer
  (standard) and 5.3 % dearer (heavy), and one that uses the correct test traffic distribution is 0.6 % and 2.5 %
  dearer, with intervals that include zero. (The test-distribution planner was added after a two-instance smoke
  test; horizon 40 and 4 samples were fixed before any run.) A *variance-reduced* planner (32 futures shared by all
  candidates, 75-flow horizon, deviates from Greedy only on a significant paired advantage;
  `EC499tests/dev_strong_rollout_check.py`, development seeds 3001–3003, not test data) is 4.1 % [1.8, 6.8]
  cheaper than Greedy on standard flows and 0.9 % [−0.9, 2.5] on heavy flows. So a realisable policy *can* beat
  Greedy with ordinary traffic, but it needs a few seconds of simulation per decision (2.7 s on average for the teacher planner on the project VM); it is the teacher for the
  v4 study (`EC499tests/V4_PROTOCOL.md`).
* **The final D3QN: Greedy plus learned look-ahead corrections** (`agent/v4_policy.py`, `models/dqn_router_v5.pth`,
  `EC499tests/V4_PROTOCOL.md`). The strong planner (24 shared futures, 75-flow horizon) labelled decisions on the
  five fabrics and 40 random meshes (training-only seeds; imagined flows from the same distribution as the test traffic) with each candidate's long-run advantage over Greedy's choice. A dueling network
  (22 features + Greedy's choice) learned to predict it; the policy overrides Greedy only when the predicted advantage
  exceeds τ. Five seeds × τ ∈ {0, 0.25, 0.5, 1} are selected on validation only. Round 1 used 5,300 decisions
  (61 of 160 instances; seed 2, τ = 1, validation 0.8563). The final model used all
  15,200 decisions (160 instances; seed 2, τ = 0.5, validation 0.8480; Greedy 0.8622) and replaced
  round 1 on validation score before its test was run. Each test set is five new workload seeds on the five fabrics
  plus ten new meshes; "beats Greedy" needs the fabric 95 % interval to exclude zero. Cost advantage over Greedy
  on the fabrics:

  | Test set | Model | Standard | Heavy |
  |---|---|---|---|
  | Test set 1 (2041–2045, meshes 21–30) | D3QN | +0.91 % [-0.91, +2.78] tie with Greedy | +1.89 % [+0.05, +3.81] beats Greedy |
  | Test set 1 (2041–2045, meshes 21–30) | round 1 (untouched) | +0.58 % [+0.04, +1.38] beats Greedy | +0.87 % [-0.64, +2.31] tie with Greedy |
  | Test set 2 (2051–2055, meshes 31–40) | D3QN | +1.53 % [+0.46, +2.65] beats Greedy | +3.10 % [+1.40, +4.80] beats Greedy |
  | Test set 2 (2051–2055, meshes 31–40) | round 1 (untouched) | +0.49 % [+0.12, +0.97] beats Greedy | +0.98 % [-1.12, +3.02] tie with Greedy |
  | Test set 3 (2061–2065, meshes 41–50) | D3QN (untouched) | +0.96 % [-1.07, +2.94] tie with Greedy | +4.15 % [+2.02, +6.25] beats Greedy |

  On its own untouched test the final D3QN beats Greedy on heavy flows and ties on standard flows; across the three
  sets it is never significantly worse. On the meshes all intervals include zero. On test set 1 the strong planner
  itself gets +2.2 % (standard) and +2.7 % (heavy). Logs: `logs/v5_test_results.json`, `logs/final_v5_on_v4_test_set.json`,
  `logs/final_v5_on_confirmation_set.json`, `logs/v4_test_results.json`, `logs/confirmation_test_results.json`.
* **Mininet with the final model** (run `mininet_20261130T230648Z_seed2031`, 200 of 200 trials, `logs/mininet_v5/`).
  On the Tree the final D3QN gets 30.6 Mbps (TCP) and 33.2 Mbps (UDP, 50 % loss) against Greedy's 45.5 and 48.6
  (paired −14.9 [−16.7, −13.1] and −15.5 [−18.5, −12.2] Mbps). On the empty network it overrides Greedy for the
  short path over a 30 Mbps bypass link (predicted advantage 3.1 > τ = 0.5; `EC499tests/check_mininet_first_decision.py`).
  On the Fat-Tree it is slightly better than Greedy for TCP (+0.7 [+0.3, +1.2] Mbps) and level for UDP.
  The earlier round-1 run (`mininet_20261129T235822Z_seed2031`, 199 trials, `logs/mininet_final/`) showed the same
  Tree loss (35.7 / 29.8 Mbps against 45.8 / 48.6). The likely cause is the load, not the topology: the Tree was in the
  training data, but every training workload started congested while Mininet starts idle. In all these runs the background
  stream covered only about 4 of the 15 measured seconds (1 s or less on the Fat-Tree).
* Heavy-flow test (40 flows of 15–60 Mbps per fabric, test seed 42, `logs/heavy_load_tournament_results.json`):
  D3QN 129.35, Greedy 127.35, WSP 164.52 (best classical). D3QN is cheapest on 1 of the 5 fabrics
  (Spine-Leaf); OSPF is cheapest on the Tree, Greedy on Fat-Tree and Abilene, and ECMP on NSFNET.
* These are model-based results, not hardware measurements. In the 160-trial Mininet run with the deployed
  checkpoint (`logs/mininet_trials/mininet_20261127T065351Z_seed2031`; real emulated link capacities and delays;
  measured-rate re-routing on for every policy), paired throughput/UDP-loss comparisons give: against hop-count
  SPF, D3QN better in 5 of 6 (1 unclear); against least-loaded LLR and against Greedy, D3QN is better in none,
  4 of 6 are unclear and both are better on Tree UDP (D3QN −6.6 / −7.8 Mbps throughput and +8.3 / +10.1 points
  loss). The simulator advantage over LLR does **not** carry over to packet level, and Greedy is again at least
  as good as D3QN.
* The five reference fabrics are part of the training distribution; generalisation is measured separately on
  unseen random meshes.
* **Test-set reuse.** The original test set (workload seed 42, meshes 1–10) was looked at while the earlier
  studies were revised, so it is reported but labelled as previously used. Before any v3 model was trained a
  fresh test set was fixed (workload seed 2031, meshes 11–20, Mininet seed 2031;
  `archive/v2_no_cost_feature/V3_PROTOCOL.md`) and evaluated once (`EC499tests/evaluate_fresh_test.py`).
* **Selection history (all earlier studies are archived, every model was retrained each time):**
  1. A first study selected models on the five fabrics only and deployed a model that did worse than WSP on
     unseen meshes. Validation meshes (disjoint from the test meshes) were added to the selection score
     (`archive/study_fabric_only_validation/`).
  2. A second study trained on 1.5–20 Mbps flows only; in packet-level tests (65 Mbps UDP flows) it lost to
     least-loaded routing in 4 of 6 paired comparisons. Heavy training/validation flows and measured-rate
     re-routing were added (`archive/v1_light_demand_results/`).
  3. The v2 study (18-feature state) never compared against Greedy. When Greedy was added it scored 0.862 on
     validation against 0.898 for the best v2 model. v3 added the post-placement cost feature and the Greedy
     baseline and retrained everything with the same protocol (`archive/v2_no_cost_feature/`, which also holds
     the v2 thesis, slides, poster and Mininet run `mininet_20261126T130335Z_seed2028`). This change was made
     after seeing v2 results and is disclosed as such; it was decided on validation data only.
* The packet-level controller was fixed twice after observing results, and each earlier run is archived:
  `mininet_20261126T051156Z_seed2026` (`archive/mininet_pre_telemetry_fix/`) timed flow rates by when the
  controller processed statistics replies, so a 65 Mbps flow was measured at up to 104 Mbps and re-routed
  repeatedly. `mininet_20261126T072745Z_seed2027` (`archive/mininet_pre_dedup_fix/`) treated packets arriving
  during rule installation as new flows and used a flow's first statistics sample as a rate. Rates are now
  timed by the switch-reported duration, the first sample is only a baseline, and repeat packets of a
  just-routed flow follow its existing path. The controller was next changed after all reported trials (load guard,
  link-down handler, two fixes; `EC499tests/V4_PROTOCOL.md`, amendments 7 and 8).

### 6. Enterprise network and scale (added after the study)

`business` (`build_business_topology`) is a company network: an HQ campus with dual-homed access switches, a data
centre (2 spines, racks), a WAN edge, and WAN regions whose branch offices each have a small low-delay private line
and a large slower internet VPN. `SDN_BUSINESS_SCALE=s` gives 6 + 14s switches. It was never used in training or
model selection.

**Routing cost** (`EC499tests/evaluate_all_topologies.py` → `logs/all_topologies_tournament.json`; official
tournament code, seed 42; the runner first reproduces the saved base-model results exactly):

| Topology | Switches | D3QN std | Greedy std | OSPF std | D3QN heavy | Greedy heavy | OSPF heavy |
|---|---|---|---|---|---|---|---|
| tree | 7 | 85.99 | 89.62 | 86.82 | 281.17 | 276.94 | 269.10 |
| fattree | 20 | 2.696 | 2.696 | 59.40 | 65.41 | 69.65 | 201.96 |
| abilene | 12 | 17.71 | 17.07 | 24.80 | 150.26 | 148.18 | 167.18 |
| nsfnet | 14 | 10.12 | 10.12 | 50.33 | 100.53 | 110.31 | 109.96 |
| spineleaf | 12 | 1.168 | 1.168 | 54.73 | 30.59 | 31.66 | 139.21 |
| random | 20 | 2.513 | 2.513 | 9.035 | 64.29 | 64.36 | 81.05 |
| business-1 | 20 | 24.46 | 24.27 | 57.05 | 125.30 | 123.40 | 232.69 |
| business-2 | 34 | 16.27 | 16.03 | 42.90 | 94.55 | 86.36 | 144.48 |
| business-4 | 62 | 15.64 | 15.21 | 43.82 | 70.04 | 68.49 | 108.00 |
| business-8 | 118 | 11.90 | 11.66 | 37.17 | 70.16 | 67.30 | 102.88 |
| business-16 | 230 | 12.10 | 11.35 | 32.82 | 73.45 | 66.50 | 96.50 |
| business-32 | 454 | 14.60 | 13.95 | 35.44 | 75.62 | 66.34 | 90.77 |

Across the 24 topology/workload pairs the final D3QN beats OSPF in 23 and is no worse than Greedy in 9. On the
business network it is 17–68 % cheaper than OSPF, but its excess over Greedy grows with size (standard 0.8 % → 4.7 %,
heavy 1.5 % → 14.0 % from 20 to 454 switches): the model was trained on networks of at most 20 nodes, and on much
larger ones the plain Greedy rule is better.

**Live Ryu + Mininet scaling** (`logs/business_live_scale.json`; 4 CPU cores, 15 GB RAM):

| Switches | Links | Start-up | Links found | Pings received |
|---|---|---|---|---|
| 34 | 62 | 83 s | 62/62 | 380/380 |
| 62 | 117 | 164 s | 117/117 | 182/182 |
| 118 | 225 | 318 s | 225/225 | 182/182 |
| 230 | 441 | 893 s | 441/441 | 156/156 |
| 342 | 657 | 1585 s | 657/657 | 132/132 |
| 454 | 873 | 2689 s | 423/873 | 0/156 |

Works up to 342 switches. At 454 the Ryu event loop stops answering the switches (Open vSwitch inactivity-probe disconnects), link discovery stalls and no host can reach another, in two attempts; `logs/business_live_scale.json` has the details.

---

## Project structure

```
.
├── agent/                       D3QN agent and SumTree prioritized replay
├── controller/
│   ├── main_controller.py       Ryu OpenFlow 1.3 application
│   ├── routing_module.py        Per-flow routing, flow installation, online learning
│   ├── state_manager.py         Topology, telemetry, candidate paths, 22-feature state
│   ├── reward.py                The single routing cost / reward definition
│   ├── policy_selector.py       Shared D3QN path selection (pure / safety modes)
│   ├── traditional_routing.py   OSPF, Dijkstra SPF, ECMP, WSP, LLR + path metrics
│   ├── queue_model.py           M/M/1/K delay and loss model
│   ├── ha_controller_pool.py    Controller endpoint list with client HTTP retry
│   ├── web_dashboard.py         REST API + dashboard server
│   └── static/index.html        Dashboard UI
├── topology/                    Reference fabrics, random meshes, enterprise network, Mininet topologies, traffic generator
├── models/dqn_router.pth        Deployed checkpoint
├── logs/                        Benchmark JSON, training runs, figures (logs/plots/)
├── EC499tests/                  Trainer, benchmarks, experiment suites, test suites
├── EC499report/                 Final corrected thesis (vy.pdf/.tex), earlier version
│                                (Project_Report_EC499_Final.tex), its builder (report_builder/),
│                                figures and data (report_artifacts/), user manual (docs/)
├── archive/ (not on GitHub)     Earlier studies (fabric-only selection, v1 light demand, v2 without the cost
│                                feature) and earlier Mininet analyses, kept for the disclosures in the report
├── EC499poster/                 A1 poster (PDF)
├── .venv/, .venv-controller/    Python environments (main/Mininet runner and Ryu controller)
├── EC499slides/                 Defense slides (PDF; backup slides 1–2 from make_backup_slides.py)
├── scripts/                     Helper scripts (interpreter discovery, retraining, README tables)
├── config.py                    Central configuration (env vars / config.json / defaults)
└── run_*.sh, reproduce_all.sh   Launchers
```

---

## Quick start

Use Python 3.9–3.11 for the live Ryu controller (Ryu 4.34 does not support Python 3.12+). Training,
benchmarks and the dashboard also run on newer Python versions.

```bash
git clone https://github.com/mahermqr/rl-traffic-engineering-sdn.git
cd rl-traffic-engineering-sdn
sudo apt install mininet openvswitch-switch iperf   # only for the live system
python3 -m venv .venv && source .venv/bin/activate
python -m pip install -r requirements.txt
python3.10 -m venv .venv-controller && .venv-controller/bin/python -m pip install -r requirements.txt   # Ryu
```

| Task | Command |
|---|---|
| Unit and integration tests | `./run_tests.sh` |
| Full benchmark (tournament, stress scenarios, unseen topologies) | `./run_benchmarks.sh --seed 42` |
| Train one model | `cd EC499tests && python benchmark_evaluation.py --episodes 1000 --seed 1 --gamma 0` |
| Multi-seed study + deploy best-validation model | `cd EC499tests && python train_multiseed.py --deploy` |
| Unseen random topologies only | `cd EC499tests && python evaluate_unseen_topologies.py` |
| Every topology incl. the enterprise network at 20–454 switches (final and base D3QN) | `python EC499tests/evaluate_all_topologies.py` |
| Ablation / held-out / oracle experiment suite | `cd EC499tests && python experiment_phase1_suite.py` |
| Paired workload-seed statistics (routing cost and QoS, cluster bootstrap) | `cd EC499tests && python evaluate_multiseed.py` |
| Foresight headroom over Greedy (clairvoyant rollout and sampled-future planners, ~1 h) | `cd EC499tests && python evaluate_foresight_headroom.py` |
| Final D3QN: teacher data (strong planner, several hours; resumable) | `cd EC499tests && python v4_generate_planner_data.py` |
| Final D3QN: training + validation-only selection (~1 min; `--tag v5` for the retrained model) | `cd EC499tests && python v4_train.py` |
| Final D3QN: one-shot test (~45 min; refuses to run if `logs/v4_test_results.json` exists) | `cd EC499tests && python evaluate_v4_test.py` |
| Final D3QN on the earlier test sets (once; refuses to rerun) | `cd EC499tests && python evaluate_improved_existing_tests.py --model ../models/dqn_router_v5.pth --out ../logs/final_v5_existing_tests.json` |
| Confirmation / retrained-model tests (once each; amendment 3) | `cd EC499tests && python evaluate_confirmation_test.py` (see `run_followup_studies.sh`) |
| Dashboard only (simulation mode) | `python controller/web_dashboard.py --port 8080` → http://localhost:8080 |
| Live system: Ryu + Mininet + dashboard | `./run_live.sh <topology>`, topology one of `tree`, `fattree`, `abilene`, `nsfnet`, `spineleaf`, `business`, `random` (`SDN_BUSINESS_SCALE`, default 1; `SDN_TOPO_SEED`, default 1). Uses `.venv-controller` (Python 3.10), else `.venv`; needs the `openvswitch-switch` service running |
| Rebuild the final thesis (needs tectonic) | `python EC499report/report_builder/make_vy.py && cd EC499report && tectonic vy.tex` |
| Rebuild the earlier thesis version | `python EC499report/report_builder/build_report.py` |
| Retrain every model and regenerate every simulation result (hours) | `scripts/retrain_all.sh [JOBS]` |
| Tests + README tables + earlier thesis version in one go | `./reproduce_all.sh` (add `--rerun` to rerun the benchmarks first) |
| Packet-level Mininet trials (needs sudo, Mininet, OVS) | `cd EC499tests && sudo ./run_mininet_experiment.sh --matrix --replicates 10` |

### Dashboard

The dashboard shows live topology load, an explainable route predictor (the path the final D3QN chooses and why: Greedy's path unless the learned advantage of another path exceeds τ; the base network's Q-values; per-path cost with the flow placed; and the paths OSPF and Greedy would take), fault injection (link cut, degradation, controller
failover) and an on-demand head-to-head tournament of D3QN, D3QN (base) and all baselines including Greedy; the
tournament reproduces `run_routing_tournament` exactly (checked by the unit tests). The **Official Benchmark
Scoreboard** panel displays the saved results of the original and the fresh test set with D3QN and D3QN (base) side by side, highlighting the best
value per column, and the one-shot test of the final D3QN with its pre-registered verdict. The controller panel shows the HTTP retry times measured by
`./run_ha_test.sh` (three REST servers, not Ryu controllers). The header badge reads
`SIMULATION ONLINE` unless `SDN_RUNTIME_MODE=live`.

---

## Configuration

Precedence: CLI arguments > environment variables > optional `config.json` > defaults (`config.py`).

| Variable | Default | Meaning |
|:---|:---:|:---|
| `SDN_MODEL_PATH` | `models/dqn_router.pth` | Checkpoint to load |
| `RL_STATE_SIZE` | `22` | State dimension (`5K + 2`) |
| `RL_GAMMA` | `0.95` | Discount factor default (the study trains γ = 0 and γ = 0.9 explicitly) |
| `RL_LR` / `RL_BATCH_SIZE` / `RL_MEMORY_SIZE` | `0.001` / `32` / `5000` | Optimiser and replay settings |
| `RL_POLICY_MODE` | `pure` | `pure` learned policy, or labelled `safety` post-processing |
| `SDN_REST_HOST` / `SDN_REST_PORT` | `127.0.0.1` / `8080` | Dashboard address |
| `SDN_RUNTIME_MODE` | `simulation` | `live` when switches are connected |
| `SDN_API_TOKEN` | empty | Optional token for state-changing POST requests |
| `SDN_ENABLE_FLOW_REROUTE` | `true` | Re-decide flows once their measured rate is known (all policies) |
| `SDN_LINK_SPEC_FILE` | empty | JSON of real link capacities/delays for live mode (written automatically by the Mininet launchers) |
| `SDN_W_HOPS`, `SDN_W_DELAY`, `SDN_W_CONGESTION`, `SDN_W_JITTER`, `SDN_W_LOSS` | 0.35, 0.06, 1.0, 0.25, 0.50 | Reward / cost weights |

---

## Citation

```bibtex
@misc{alqadhi2026sdnrl,
  author = {Maher Abdulnasir Alqadhi and Suad El-Geder},
  title = {Reinforcement Learning for Adaptive Traffic Engineering in Software-Defined Networks},
  year = {2026},
  publisher = {Department of Computer Engineering, Faculty of Engineering, University of Tripoli},
  howpublished = {\url{https://github.com/mahermqr/rl-traffic-engineering-sdn}}
}
```

Licensed under the MIT License (see `LICENSE`).
