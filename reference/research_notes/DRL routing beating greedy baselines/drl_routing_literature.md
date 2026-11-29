# DRL routing / traffic engineering vs strong (heuristic, greedy, LP/MILP) baselines

Scope note: Compiled 2026-11-27 from about 20 searches and fetches. Numbers come from primary papers where I could fetch them. Each claim marks whether it comes from a secondary summary or from prior knowledge I did not verify in this session.

## Q1. Which DRL routing/TE papers beat a strong load-aware / greedy / min-cost / optimal baseline, by how much, and under what conditions?

### Takeaway
Against a strong baseline (an LP optimum, DEFO/SRLS constraint-programming optimizers, oblivious routing, or a well-tuned demand-prediction+LP pipeline), published DRL TE almost never wins on solution quality. At best it **ties or comes within a few percent**, and the headline win is usually **speed** (orders of magnitude faster than an LP or CP solver), robustness to bursts, or distributed operation. Large quality "wins" are reported mainly against weak baselines: OSPF/shortest path, random path choice, or an older DRL agent. The quality wins that hold up come from settings with **temporally correlated, recurring traffic matrices**, or settings where the baseline is handicapped by time limits or by latency (sub-second bursts).

### Cited Findings

**Valadarsky et al., "Learning to Route" (HotNets 2017).** This is a deep RL intradomain TE paper.
- Setting: the agent maps the last k=10 demand matrices (DMs) to per-edge weights, which are turned into "softmin" destination-based splitting ratios. The reward is max-link-utilization (MLU) on the *next* DM. Training uses TRPO with a 3-layer fully-connected network on a 12-node, 32-edge network. The optimum is computed with the CPLEX LP. — [Valadarsky et al. arXiv 1708.03074](https://arxiv.org/abs/1708.03074)
- Baselines: Prev (softmin optimized for the last DM), Avg_k (optimized for the last k DMs), and **optimal oblivious routing**. — [same](https://arxiv.org/abs/1708.03074)
- Result: "Interestingly, oblivious routing outperforms the other two baselines. Observe that softmin-routing gets very close to oblivious routing's performance for gravity DM sequences (and could perhaps outperform it with more training), and significantly outperforms oblivious routing for bimodal DM sequences." On gravity traffic, then, **RL did not beat the strongest (oblivious) baseline**. It won only on bimodal (elephant/mice) DMs. — [same](https://arxiv.org/abs/1708.03074)
- Condition: the paper assumes "the existence of some regularity in the DMs." Supervised DM prediction "might be ineffective if the traffic conditions do not exhibit very high regularity". All 3 predictor architectures "failed to approximate the next DM for randomly generated DMs (... no temporal correlations between DMs)". — [same](https://arxiv.org/abs/1708.03074)

**Perry et al., DOTE (NSDI 2023, Best Paper). This is not RL. It uses direct stochastic optimization with a DNN.** It matters because it includes an RL baseline.
- Baselines: an omniscient oracle LP; demand-prediction+optimize (linear, ridge, and RF regression, DNN, AR predictors, with linear regression best); demand-oblivious TE (Applegate–Cohen); COPE; SMORE; and **RL-based TE (Valadarsky et al.) with a network of the same size**. — [DOTE arXiv/ar5iv 2303.00735](https://ar5iv.labs.arxiv.org/html/2303.00735); [USENIX page](https://www.usenix.org/conference/nsdi23/presentation/perry)
- Result: DOTE's MLU is "nearly as good as the omniscient oracle's." It is up to about 25% better than the compared schemes at the median and about 170% better at p99. On noisy GEANT it is about 2–3.8% from the oracle. — [ar5iv](https://ar5iv.labs.arxiv.org/html/2303.00735)
- **The RL baseline had "very poor TE quality, even on Abilene".** The authors attribute this to "the infamous training complexity of RL": higher sample complexity, sensitivity to noise, and brittle optimization. — [ar5iv](https://ar5iv.labs.arxiv.org/html/2303.00735)
- Condition: inter-DC traffic shows diurnal and hourly patterns and is less variable. Customer-facing demands can exceed 100× their average, so linear prediction often misses them badly. — [ar5iv](https://ar5iv.labs.arxiv.org/html/2303.00735)

**Xu et al., Teal (SIGCOMM 2023).** It combines a GNN, multi-agent RL (the paper uses COMA-style MARL; COMA detail from prior knowledge), and an ADMM fine-tuning step.
- Versus other TE *acceleration* schemes (NCFlow, POP, LP-top etc.): Teal satisfies **6–32% more demand with 197–625× speedup** on a WAN with more than 1,700 nodes. It achieves near-optimal flow allocation and is orders of magnitude faster than the production LP engine. Traffic is 20 days of Microsoft WAN TMs. — [Teal arXiv 2210.13763v4](https://arxiv.org/html/2210.13763v4); [Microsoft Research](https://www.microsoft.com/en-us/research/publication/teal/)
- The earlier arXiv v2 claimed "up to 29% more demand, up to 109×". — [arXiv v2](https://arxiv.org/abs/2210.13763v2)
- Interpretation: the win over the LP is in *time-constrained* settings. When the LP is allowed to finish, Teal is "near-optimal", not better. The "more demand" margin is against acceleration heuristics or a time-budgeted LP, not against the unconstrained optimum. — [Teal](https://arxiv.org/html/2210.13763v4)

**Gui et al., RedTE (SIGCOMM 2024).** This is distributed multi-agent DRL TE on routers.
- Result: a control loop under 100 ms, **37.4% lower MLU and 78.9% lower average queue length**, on real routers deployed on a WAN spanning 6 city datacenters. It targets *sub-second traffic bursts*. — [researchr record / abstract](https://researchr.org/publication/GuiWLCGMW24); [ACM DOI](https://unpaywall.org/10.1145%2F3651890.3672231)
- The abstract does not name which baseline the 37.4% is against. Its stated advantage is latency: centralized TE cannot react within sub-second bursts. The GitHub README states "some codes ... are lost", so reproducibility is limited. — [RedTE GitHub](https://ithub.global.ssl.fastly.net/NASP-THU/RedTE)

**Liu et al., FIGRET (SIGCOMM 2024). This is not RL. It is learned direct optimization with a fine-grained robustness loss.**
- Versus DOTE: 41–53.9% fewer significant congestion events from bursts on high-dynamics topologies, and "at least as well as DOTE" on stable topologies. Versus Google Jupiter's TE: 9–34% lower average MLU and 35×–1800× faster. — [FIGRET arXiv 2405.04932](https://arxiv.org/html/2405.04932v1)

**Bernárdez et al., "Is Machine Learning Ready for Traffic Engineering Optimization?" (ICNP 2021).** This is MARL+GNN that sets OSPF link weights.
- Versus default OSPF (inverse-capacity): about 17–42% lower MinMaxLoad. Versus **DEFO (constraint programming)**: "near" DEFO on NSFNet uniform traffic, about 11% better on GEANT2 uniform, "comparable" on gravity traffic, and **within 2% on the unseen GBN topology**. — [ar5iv 2109.01445](https://ar5iv.labs.arxiv.org/html/2109.01445); [ICNP PDF](https://icnp21.cs.ucr.edu/papers/icnp21camera-paper25.pdf)
- Run time: about 0.1–0.2 s on small networks and 19.2 s on 1,000 nodes. DEFO takes about 3 minutes, a figure cited from DEFO's own paper, not measured. Training took about 24 hours on a single CPU. — [ar5iv](https://ar5iv.labs.arxiv.org/html/2109.01445)
- Authors' caveat: "AI-based methods still lack the versatility of traditional TE optimizers to face very different scenarios." — [ar5iv](https://ar5iv.labs.arxiv.org/html/2109.01445)

**Bernárdez et al., MAGNNETO (IEEE TCCN 2023).**
- Versus **SRLS, DEFO, and TabuIGPWO** on more than 75 topologies (up to 153 nodes and 354 links): "comparable performance" to state-of-the-art TE optimizers, and up to 3 orders of magnitude faster in 100+ node networks (sub-second versus minutes). — [MAGNNETO arXiv 2303.18157](https://ar5iv.labs.arxiv.org/html/2303.18157)
- That is a tie on quality and a win on speed.

**Zhang et al., CFR-RL (IEEE JSAC 2020).** RL selects the critical flows to reroute, and an LP routes them.
- Versus rule-based Top-K and Top-K Critical: up to 12.2% better. By topology: Abilene about 7.4%, EBONE 12.2%, **Sprintlink 1.3%, Tiscali 3.5%**. It reroutes 11.4–14.7% less traffic and is "near-optimal" while rerouting 10–21.3% of traffic. — [CFR-RL arXiv 2004.11986](https://arxiv.org/abs/2004.11986)
- An LP still does the routing, so RL only chooses *which* flows. The gains shrink to 1–3.5% on larger topologies. — [same](https://arxiv.org/abs/2004.11986)

**Xu et al., DRL-TE "Experience-driven Networking" (INFOCOM 2018).** It uses a DDPG variant to set splitting ratios over candidate paths, simulated in ns-3.
- It reports lower end-to-end delay and higher utility than "several widely-used baseline methods" and vanilla DDPG, with only "better or comparable throughput." — [arXiv 1801.05757](https://arxiv.org/pdf/1801.05757)
- A secondary summary lists the baselines as shortest path, load balancing, NUM (convex optimization), and DDPG, with delay and utility wins on 3 topologies and throughput gains "not clear." I could not verify the per-baseline numbers. — [Almasan paper summaries 2018](https://paulalmasan.github.io/Papers-in-short/2018)

**Almasan et al., "Deep RL meets GNNs: exploring a routing optimization use case" (arXiv 1910.07421; Computer Communications 2022).** This is the closest to the user's setting.
- Setting: per-demand online routing in an SDN/OTN. The **action is a choice among the k=4 shortest paths** (DQN plus a GNN Q-function). Demands are not splittable, not reroutable, and persist until the episode ends. The state is link available capacity and betweenness. The reward is the bandwidth allocated, and the episode ends at the first blocked demand. — [arXiv 1910.07421v3](https://arxiv.org/html/1910.07421v3)
- **Baselines are weak:** the state-of-the-art DRL agent of Suárez-Varela et al. (a multilayer perceptron, MLP), "LB" (a **uniform random** choice among the 4 paths), and a "Theoretical Fluid" reference (splitting across the 4 paths in proportion to available capacity, which cannot be realized). **There is no greedy least-loaded or min-cost baseline in the paper.** — [same](https://arxiv.org/html/1910.07421v3)
- Results: +6.6% bandwidth versus the MLP DRL agent on NSFNet, and +3% on Geant2 when both are trained there. On unseen Geant2 (trained on NSFNet) it is more than 45% better than the MLP DRL agent in 80% of runs. Across 232 real topologies (trained on Geant2) it averages +4.78% relative to Fluid. Per topology the results range from about −27% to +27%, and it drops about 15% at 100 nodes. — [same](https://arxiv.org/html/1910.07421v3)
- The big generalization win is against another DRL agent with a fixed-size MLP input, not against a heuristic. Its stated reason is that the GNN is invariant to topology and permutation. — [same](https://arxiv.org/html/1910.07421v3)

### Inferences
- A consistent pattern runs through Teal, MAGNNETO, Bernárdez 2021, and DOTE/FIGRET (DOTE and FIGRET are not RL). When the strongest baseline is an exact or near-exact optimizer, learned TE reaches **parity (within about 0–5%)**. The advantage is run time, scalability, or reaction latency, not better decisions.
- DRL quality "wins" of 10–40% almost always compare against OSPF/inverse-capacity weights, ECMP, random path choice, or another neural network.
- Quality wins over a fair optimizer appear only when the optimizer is (a) time-limited (Teal versus acceleration heuristics), (b) too slow for the timescale (RedTE with sub-second bursts), or (c) handed a *wrong* input. Prediction+LP loses to learned schemes when demand prediction fails, as with DOTE on bursty customer-facing traffic.
- The conditions that favor learning are temporally correlated or recurring TMs (Valadarsky), diurnal patterns (DOTE), and bimodal elephant/mice mixes. On i.i.d. random DMs there is nothing to exploit beyond the current state.

### Gaps
- The exact per-baseline numbers for DRL-TE (INFOCOM 2018) were not retrieved.
- The baseline named for RedTE's 37.4% MLU reduction was not retrieved.
- Teal's quality gap to the *unconstrained* LP optimum on each topology was not retrieved.
- Geng et al. (MARL distributed TE, ICNP 2020, "MATE") was not examined in detail. A PDF exists at [MATE ICNP 2020](https://www2.seas.gwu.edu/~tlan/papers/MATE_ICNP_2020.pdf).
- HARP (SIGCOMM 2024, transferable neural WAN TE) and newer 2025–2026 learned-TE work (e.g. Geminet, NSDI '26, which lists DOTE, FIGRET, and Teal as ML-TE baselines — [NSDI'26 PDF](https://www.usenix.org/system/files/nsdi26-liu-ximeng.pdf)) were not examined.
- **Boyan & Littman Q-routing (NIPS 1994)** was not fetched. From prior knowledge only (unverified here): it beat static shortest-path routing under high load, where shortest path congests bottlenecks, and was worse or slower to converge at low load and after load changes. Verify before citing.
- **Stampa et al. 2017 (arXiv 1709.07080)**: the abstract says only "very promising performance" and gives no baseline or numbers. From prior knowledge (unverified): the benchmark was a large set of *randomly generated* routing configurations, which is a weak baseline. — [arXiv 1709.07080](https://arxiv.org/abs/1709.07080)

## Q2. Critical re-evaluations and unfair baselines: where do DRL routing gains vanish or come from information asymmetry?

### Takeaway
I found no dedicated replication study that re-runs DRL *network* routing papers against good greedy baselines. There is strong indirect evidence, though. DOTE found the published RL TE scheme performed "very poorly" against the oracle. Learning to Route's own RL agent did not beat oblivious routing on gravity traffic. A HotNets 2024 adversarial analysis found inputs that push learned TE (DOTE) to **6× the optimal MLU**. In the neighbouring field of neural combinatorial routing (VRP/TSP), a 2026 survey re-benchmarked solvers and found many lose to nearest-neighbour or insertion heuristics under fair, zero-shot evaluation. Its authors explicitly blame weak or disadvantaged baselines.

### Cited Findings
- DOTE (NSDI 2023): Valadarsky-style RL TE had "very poor TE quality, even on Abilene," which the authors attribute to RL's training complexity. — [ar5iv 2303.00735](https://ar5iv.labs.arxiv.org/html/2303.00735)
- Namyar et al., "End-to-End Performance Analysis of Learning-enabled Systems" (HotNets 2024): a gradient-based search found inputs where DOTE's MLU is **6× optimal** (3.47× for the DOTE-curr variant). That compares with the original claim of being within 1.05× of optimal on test data. The authors conclude "using DOTE in production can cause unnecessary congestion, delays, and packet drops under certain demands." — [HotNets'24 PDF](https://conferences.sigcomm.org/hotnets/2024/papers/hotnets24-138.pdf)
- Learning to Route (2017): oblivious routing, which uses no history at all, beat the history-based optimizers, and the RL agent only got "very close" to it on gravity DMs. — [arXiv 1708.03074](https://arxiv.org/abs/1708.03074)
- Almasan et al. (DRL+GNN, k=4 paths): the baselines were a random path ("LB"), an MLP DRL agent, and a fluid bound, with **no load-aware greedy baseline**. — [arXiv 1910.07421v3](https://arxiv.org/html/1910.07421v3)
- Bernárdez 2021 / MAGNNETO: the large gains (17–42%) are versus default OSPF. Versus DEFO, SRLS, and TabuIGPWO the result is "comparable" or within 2%. — [ar5iv 2109.01445](https://ar5iv.labs.arxiv.org/html/2109.01445); [MAGNNETO](https://ar5iv.labs.arxiv.org/html/2303.18157)
- Neural routing solvers (combinatorial VRP, an adjacent field): "many NRSs are outperformed by simple construction-based heuristics such as nearest neighbor and random insertion." Comparisons in prior work were made "under settings that disadvantage heuristics or against relatively weak heuristic baselines." — [Survey on Neural Routing Solvers, arXiv 2602.21761](https://arxiv.org/html/2602.21761v1)
- Information asymmetry, example: in DOTE, prediction+LP loses because it must *predict* the next TM, while the learned model maps history straight to the configuration. Under link failures DOTE still beat prediction-based TE even when that baseline knew which links failed, because prediction error dominated. — [ar5iv 2303.00735](https://ar5iv.labs.arxiv.org/html/2303.00735)
- Information asymmetry, example: in Valadarsky, the Prev and Avg baselines optimize for past DMs, not the current one. The RL agent is also judged on the *next* DM, so neither side has an oracle. When the LP optimum on the true DM is the reference, everything is ≥1. — [arXiv 1708.03074](https://arxiv.org/abs/1708.03074)

### Inferences
- The typical unfair setup is a DRL agent that observes **live link loads or available capacity** compared against **OSPF, shortest path, ECMP, or random**, all of which ignore load. Any load-aware greedy that sees the same state (least-loaded path, min-max-utilization, min post-placement cost) closes most of that gap. Few papers include such a baseline, and in the ones that include a strong optimizer the gap collapses to about 0–5%.
- A second kind of unfairness is giving the optimizer a time budget (Teal) or stale inputs (prediction+LP). These are legitimate operational constraints, but the resulting win reflects them, not better decisions.

### Gaps
- I found no published replication paper titled along the lines of "DRL routing reality check" that re-runs SDN per-flow DRL papers against a least-loaded greedy. My searches for such negative results returned only papers claiming wins. — [search result examples: RL-Routing claims gains over least-loaded per a secondary source](https://www.researchgate.net/publication/343751726_RL-Routing_An_SDN_Routing_Algorithm_Based_on_Deep_Reinforcement_Learning)
- MetaOpt (NSDI 2024, Namyar et al.) finds adversarial gaps for *heuristics* such as Demand Pinning and POP. It was not fetched here.

## Q3. Per-flow online path selection with random flow arrivals (the user's setting: D3QN, 4 candidate paths, Poisson-like arrivals, finite lifetimes): any evidence DRL beats least-cost / min-max-utilization greedy?

### Takeaway
I found **no primary, peer-reviewed evidence** that DRL beats a well-specified load-aware greedy rule (least-loaded, min-max-utilization, or min marginal/post-placement cost) for per-flow online path selection with stochastic arrivals. The closest work (Almasan et al., DRL+GNN with k=4 paths) never ran such a baseline. The theory and the DOTE and Valadarsky evidence both point the same way. With i.i.d. arrivals and no exploitable temporal structure, the available gain over a myopic greedy rule comes only from anticipating *future* blocking or congestion: reserving capacity, or avoiding paths that will be needed by likely future demands. That gain is small unless the network is near saturation or the traffic has structure (recurring demands, heavy-tailed sizes, correlated arrivals). **So a tie with a greedy min-post-placement-cost rule is the expected result, not a failure.**

### Cited Findings
- In Almasan et al., the per-demand choice among 4 shortest paths is the same action space as the user's. The baselines were random-among-4 (LB) and an MLP DRL agent, and the reference was a fluid split proportional to available capacity. The DRL+GNN agent stayed *around* the fluid reference: a mean of +4.78% across 232 topologies, ranging from −27% to +27%. — [arXiv 1910.07421v3](https://arxiv.org/html/1910.07421v3)
- Learning was useless for predicting i.i.d. random DMs: "no temporal correlations between DMs in the sequence". — [Valadarsky et al.](https://arxiv.org/abs/1708.03074)
- In CFR-RL, even with an LP in the loop, the RL advantage over Top-K Critical heuristics shrank to 1.3–3.5% on the larger Sprintlink and Tiscali topologies. — [CFR-RL](https://arxiv.org/abs/2004.11986)
- Generic SDN DRL routing papers (e.g. RL-Routing, DSOQR, MDQ, DFRDRL) claim wins mostly over OSPF, shortest path, or ECMP. A secondary summary says RL-Routing beats least-loaded routing on throughput and latency. I could not verify that from the primary text. — [RL-Routing (ResearchGate)](https://www.researchgate.net/publication/343751726_RL-Routing_An_SDN_Routing_Algorithm_Based_on_Deep_Reinforcement_Learning); [DSOQR](https://onlinelibrary.wiley.com/doi/10.1155/2022/4457645); [MDQ](https://www.sciencedirect.com/science/article/abs/pii/S1084804524002595)

### Inferences
- For the user's setup (flows every 0.4 s lasting 15–30 s, so about 40–75 concurrent flows, with M/M/1/K cost), a greedy rule that minimizes post-placement cost is effectively a one-step lookahead on the true objective. DRL can only beat it by learning the value of *future* states, for example leaving headroom on bottleneck links for later arrivals. That value is largest at high utilization or blocking, under heterogeneous flow sizes, or with predictable source-destination patterns. Experiments where DRL could plausibly beat greedy:
  - Near-saturation load.
  - Skewed or recurring source-destination demand.
  - A reward that counts blocking or long-horizon cost.
  - Rerouting existing flows as an action.
- The literature's honest framing: learned TE reaches parity with strong optimizers and wins on speed, scale, or distributed reaction time. The user's tie with greedy matches Bernárdez 2021, MAGNNETO, and Teal reaching parity with optimizers.

### Gaps
- No data-center DRL routing paper with a head-to-head against ECMP, CONGA, or Hedera was found. The searches only surfaced the CONGA-versus-ECMP baseline numbers (about 5× better FCT) and RL congestion control work (Iroko), not RL path selection. — [CONGA](https://people.csail.mit.edu/alizadeh/papers/conga-sigcomm14.pdf)
- The Kuo et al. DRL-versus-ECMP data-center work named in the brief was not located.
- No published per-flow DRL paper with an M/M/1/K or queueing-cost objective and a min-marginal-cost greedy baseline was found.
