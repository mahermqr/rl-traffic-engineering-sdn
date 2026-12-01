# Reinforcement Learning for Adaptive Traffic Engineering in Software-Defined Networks

**Examination committee handout** — Maher Abdulnasir Alqadhi (ID 2210249576) — Supervisor: Dr. Suad El-Geder  
Department of Computer Engineering, Faculty of Engineering, University of Tripoli — Spring 2026

*Naming: D3QN = final planner-taught model; D3QN (base) = original model. Unless a section says otherwise, results are for D3QN (base).*

## Summary

- 1. A Dueling Double DQN path selector (27,269 parameters) inside a Ryu OpenFlow 1.3 controller; one routing decision takes about 0.45 ms on a CPU.
- 2. Trained as a sequential closed-loop MDP: 1,000 episodes of 40 flow arrivals (40,000 decisions), one shared reward for training, controller and benchmarks.
- 3. D3QN (base), the first model: lower mean routing cost than the five classical methods on the reference fabrics (25.25 vs 32.41 for WSP) and on 9 of 10 unseen meshes; 4.6 % above a greedy minimum-cost rule (24.14) on the original test set and 4.6 % below it on the fresh one, so level with it rather than better.
- 4. D3QN, the final model, learns from a slower look-ahead planner when to override the greedy rule: 23.54 on the reference fabrics (Greedy 24.14, WSP 32.41); on its own untouched test set it is 4.15 % cheaper than Greedy on heavy traffic (95 % CI 2.02 to 6.25) and level on standard traffic (+0.96 %, CI -1.07 to 2.94).
- 5. Web dashboard, active/standby controller pool, and automated tests (141 tests: 71 unit, 54 end-to-end, 16 API).
- 6. All results are produced by scripts and stored in logs/; the thesis and these slides read them directly.

## Problem

- OSPF / Dijkstra send every flow between two switches over the same shortest path, whatever its load.
- ECMP splits only across equal-cost paths and can hash several large flows onto one link.
- Widest-path (WSP) and least-loaded (LLR) routing look at the current snapshot only and ignore the size of the flow being routed.
- Goal: choose, per flow, the path that keeps a combined cost of hops, delay, jitter, loss and congestion lowest over a stream of arriving flows.

## State (22 features)

- For each candidate path:
- 1. current bottleneck utilisation
- 2. projected bottleneck utilisation with this flow's demand added (exposes link capacity)
- 3. log-scaled end-to-end delay
- 4. hop count
- 5. routing cost after placing the flow (the same cost the reward uses)
- Global: peak network utilisation and the flow's demand.
- The size of the state does not depend on the number of switches, so one model runs on every topology.
- The projected-utilisation feature is what lets the agent avoid thin links that look idle.

## Reward

- cost = w_H·hops + w_D·delay + w_C·(u² + 12·max(0, u − θ)²) + w_J·jitter + w_L·loss
- reward = −0.1 × cost, measured after the flow is placed (its own load counts)
- Defaults: w_H = 0.35, w_D = 0.06, w_C = 1.0, w_J = 0.25, w_L = 0.50, θ = 0.70
- The quadratic barrier makes near-saturated paths expensive without a hard cut-off.
- The same function scores every algorithm in every benchmark, so comparisons use one objective.

## Learning

- Dueling Q-network with LayerNorm (27,269 parameters); Double-DQN targets with invalid next actions masked; Polyak target updates; SumTree prioritized replay (float64).
- Episode = stream of 40 flows; each placed flow holds bandwidth for its lifetime, so earlier decisions change what later flows see.
- Training mixes the five fabrics and random meshes, with nominal, core-jam and hotspot scenarios.
- Checkpoint chosen by a validation score (5 fabrics + 5 validation meshes, workload seed 7); deployed run: γ = 0, seed 2.
- Training time: 294 s on a CPU.

## Evaluation protocol

- Baselines: OSPF, Dijkstra SPF, ECMP, widest-shortest path (WSP), least-loaded routing (LLR), and Greedy: the candidate with the lowest routing cost after placement (D3QN's own objective, one flow at a time).
- Five reference fabrics: Tree, Fat-Tree, Abilene, NSFNET, Spine-Leaf; plus 10 unseen random meshes (10–20 switches) never used in training or selection.
- Half of the core is jammed at 90 %; 150 flows of 3–7 Mbps arrive every 0.4 s and hold bandwidth for 15–30 s; every algorithm routes the identical flow stream on its own network copy.
- Test workload seed 42; a fresh test set (seed 2031, meshes 11–20) was fixed before the final training. Delay and loss come from an analytical M/M/1/K queue model.

## Results on the five reference fabrics

- Routing cost: 25.25 vs 32.41 (OSPF 55.22).
- Mean delay: 289.5 ms vs 386.6 ms (OSPF 587.8 ms).
- Mean loss: 5.91 % vs 8.29 % (OSPF 22.25 %).
- Bottleneck utilisation 70.2 % vs 71.1 %; Jain fairness 0.895 vs 0.906.
- Greedy: cost 24.14, delay 279.1 ms, loss 5.51 %; D3QN is 4.6 % more expensive.
- Cheapest algorithm per fabric: Tree (OSPF cheaper by 8.1%); Fat-Tree (WSP cheaper by 0.1%); Abilene (Greedy cheaper by 7.6%); NSFNET (WSP cheaper by 2.8%); Spine-Leaf (LLR cheaper by 4.1%).
- Normalised score (1.000 = cheapest on every fabric): D3QN 1.045, Greedy 1.012, WSP 1.153.

| Algorithm | Cost | Delay (ms) | Loss (%) | Bottleneck (%) | Jain | Unseen cost |
|---|---|---|---|---|---|---|
| OSPF | 55.22 | 587.8 | 22.25 | 104.6 | 0.884 | 14.508 |
| Dijkstra SPF | 59.42 | 611.6 | 23.47 | 111.8 | 0.868 | 16.909 |
| ECMP | 39.70 | 456.1 | 10.37 | 84.4 | 0.806 | 11.272 |
| WSP | 32.41 | 386.6 | 8.29 | 71.1 | 0.906 | 2.668 |
| LLR | 36.98 | 444.9 | 9.67 | 72.5 | 0.908 | 2.832 |
| Greedy | 24.14 | 279.1 | 5.51 | 68.9 | 0.903 | 2.389 |
| D3QN (base) | 25.25 | 289.5 | 5.91 | 70.2 | 0.895 | 2.467 |
| D3QN | 23.54 | 273.9 | 5.25 | 68.2 | 0.903 | 2.389 |

## Unseen random meshes

- D3QN is cheaper than every classical method on 9 of 10 meshes; Greedy is cheapest on 10.
- Mean cost 2.467 vs 2.668 for WSP and 2.389 for Greedy.
- Normalised score 1.033 (1.000 = cheapest on every mesh).
- The meshes come from the same random-graph family as part of the training data: this shows generalisation to unseen instances, not to arbitrary network classes.
- Fresh test set: On a fresh test set fixed before the final models were trained (workload seed 2031, ten new random meshes), the deployed model's cost is 24.1% lower than the best classical method on the fabrics and 12.0% lower than it on the meshes, and 4.6% lower than Greedy on the fabrics and 4.3% higher than it on the meshes (5 of 5 and 0 of 5 trained models with the deployed discount factor are cheaper than Greedy there). With heavy flows it is 1.0% lower than Greedy on the fabrics and about the same as it on the meshes. Because the sign of the fabric difference from Greedy changes between the two test sets, the evidence is that D3QN and Greedy are close, not that either one is consistently cheaper.

## Robustness across training seeds

- γ = 0: fabric cost 24.97 ± 0.71, unseen 2.458.
- γ = 0.9: fabric cost 26.53 ± 2.70, unseen 2.651.
- 10 of 10 models beat the best classical method on the fabrics; 9 of 10 on the unseen meshes; 2 of 10 beat Greedy on the fabrics.
- Selection history (disclosed): validation meshes, heavy flows and, last, the post-placement-cost feature were added after earlier studies; each earlier study is archived.

## Ablation and held-out topologies

- Ablation cost (5 workload seeds × 5 fabrics): plain DQN 24.58, double DQN 24.39, dueling DDQN 28.29, full D3QN 24.83; WSP 31.98.
- Repeated with 5 training seeds per variant: full D3QN 25.55 ± 0.65, plain DQN 27.94 ± 2.95; 95 % interval of the difference [-0.30, 9.40]: no significant difference.
- Held-out model (never saw the fabrics): cost 26.88 vs 23.55 when trained with them; WSP 31.98 on average, but WSP is cheaper on 3 of 5 fabrics (the mean is driven by the high-cost Tree fabric).

## Reward sensitivity and MILP reference

- Retraining over θ ∈ {0.6, 0.7, 0.8} × w_C ∈ {0.5, 1, 2} (3 training seeds per setting): mean cost 24.91–27.00, all below WSP (31.98); the defaults were not re-tuned on these results.
- Exact MILP (HiGHS) minimising peak utilisation on static 20-flow instances: D3QN is 32–139 % above that optimum, WSP 16–18 %, LLR 14–24 %.
- The MILP optimises a different objective (peak utilisation only), so it is a reference point, not a bound on D3QN's composite cost.

## The final D3QN (planner-taught)

- A look-ahead planner labelled 15,200 decisions on training topologies with how much cheaper each path is than Greedy's in the long run; the same dueling network learned this and takes Greedy's path unless another path's predicted advantage exceeds a threshold chosen on validation data. A first version trained on 61 instances (round 1) was replaced by this one on validation score, before its test.
- Own untouched test (test set 3, run once): heavy traffic +4.15 % (+2.02 to +6.25), beats Greedy; standard traffic +0.96 % (-1.07 to +2.94), tie with Greedy.
- Test sets 1 and 2 (round 1's untouched tests; final model run afterwards): final D3QN heavy +1.89 % / +3.10 %, standard +0.91 % / +1.53 % (beats Greedy in 3 of 4, never worse); round 1 standard +0.58 % / +0.49 % (both beat Greedy), heavy level.
- Mininet (200 trials, final model): on the Tree, -14.9 Mbps (TCP) and -15.5 Mbps (UDP) against Greedy; its corrections do not transfer to the Tree's 30 Mbps bypass links (the round-1 model did the same).
- Run once on the earlier test sets, the final D3QN is cheaper than D3QN (base) on 6 of 7 and costs no more than Greedy on 5 of 7.

## Packet-level Mininet trials

- 2 topologies × 2 protocols × 4 policies (D3QN, LLR, SPF, GREEDY) × 10 replicates on Open vSwitch, randomized order; paired by replicate with bootstrap 95 % intervals.
- In 160 packet-level Mininet trials with the deployed model, paired throughput and UDP-loss comparisons give: against SPF: D3QN better in 5, SPF better in 0, no clear difference in 1; against LLR: D3QN better in 0, LLR better in 2, no clear difference in 4; against Greedy: D3QN better in 0, Greedy better in 2, no clear difference in 4.
- TCP retransmissions are not instrumented; ICMP echo loss is a reachability diagnostic, not TCP loss.
- Measured with the deployed checkpoint (model hash recorded by the run).

## Controller availability and dashboard

- Three controller endpoints (primary + 2 standbys); clients fail over to the next healthy one.
- Measured client recovery: 22.2 ms after the primary crash, 38.5 ms after a second crash.
- The pool does not replicate controller state and the tests do not measure OpenFlow reconnection or packet continuity.
- Dashboard: live topology, explainable route predictor (Q-values, per-path cost), fault injection, and a tournament that reproduces the official benchmark exactly.

## Limitations

- Main results come from an analytical queue model, not hardware or packet-level measurement.
- Packet-level trials cover two topologies on one virtual machine; LLR is better on Tree; Greedy is better on Tree.
- At most four candidate paths per flow; the agent cannot choose a path outside that set.
- No consistent gain over Greedy, which computes the same cost directly (+4.6 % on the original test set, -4.6 % on the fresh one); the learned policy approximates one-step cost minimisation rather than improving on it.
- Against classical routing the advantage is only on average: no single classical method is best everywhere, but the best one for a given fabric is often cheaper than D3QN.
- The ablation shows the dueling and PER components are not what drives the result.
- The controller pool is not a replicated, consistent control plane.

## Conclusion

- A learned per-flow path selector beats the five classical methods on average in the closed-loop model (25.25 vs 32.41) and on 9/10 unseen meshes, and is level with the Greedy minimum-cost rule (+4.6 % on the original test set, -4.6 % on the fresh one).
- Next steps: study the packet-level conditions where a simpler policy is as good or better, give the agent information Greedy cannot use (demand forecasts, flow durations), add more candidate paths, and test on hardware or larger-scale emulation.
- Thanks to Dr. Suad El-Geder and the Department of Computer Engineering, University of Tripoli.
- Live demo: dashboard at http://127.0.0.1:8080.

_All numbers are read from the saved result files by `EC499report/build_defense_docs.py`._
