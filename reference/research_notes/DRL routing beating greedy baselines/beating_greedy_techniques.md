# RL Techniques for Beating a Strong Greedy/Heuristic Teacher in Online Combinatorial Decisions (Online Per-Flow Routing Focus)

Scope note: about 16 search/fetch calls. Where a fetched page did not contain numbers (HuRL, Zhao 2021 BPP, PCT), that is stated. Claims about papers I did not open this session (Johannink 2019, AWAC, MuZero) are in Inferences or Gaps and labelled, not presented as cited findings.

User context assumed throughout: D3QN with gamma=0 (deployed) ties a greedy "min post-placement cost" rule. gamma=0.9 agents do worse. A clairvoyant rollout of greedy (it knows the true future arrivals) beats greedy by 5-8%. Sampled-future rollouts (4 samples x 40 flows, drawn from either the training or the true distribution) do not beat greedy. Arrivals are i.i.d.

---

## Q1. Residual RL, heuristic-guided RL (HuRL), and baseline-relative rewards (Kool rollout baseline, POMO)

### Takeaway
These methods differ in what the network has to learn. A residual or baseline-relative setup only learns the correction to greedy, so it starts at the heuristic's level, and the learning target is the (small) advantage over greedy rather than the full cost. Published evidence that they beat strong baselines comes mainly from robotics (RPL) and offline-generated TSP/VRP (Kool, POMO). None of it is online stochastic routing.

### Cited Findings
- **Residual Policy Learning (RPL), Silver, Allen, Tenenbaum, Kaelbling 2018.**
  - Mechanism: the policy is the initial controller plus a learned residual, pi(s) = pi_0(s) + f_theta(s). The gradient does not depend on pi_0, so the base controller can be non-differentiable.
  - Evidence: on MuJoCo manipulation tasks with partial observability, sensor noise, model misspecification and controller miscalibration, RPL "consistently and substantially improves on the initial controllers". It also solves long-horizon, sparse-reward tasks where RL alone fails.
  - Sources: [arXiv 1812.06298](https://arxiv.org/html/1812.06298), [project page](https://k-r-allen.github.io/residual-policy-learning).
  - Secondary sources describe a critic "burn-in" before actor updates, to avoid degrading a strong initial policy. I did not verify this in the paper.
- **HuRL, Cheng, Kolobov, Swaminathan, NeurIPS 2021.**
  - Mechanism: a heuristic value estimate h (from domain knowledge or offline data) reduces the original MDP to a shorter-horizon reshaped subproblem. A mixing coefficient lambda trades off reliance on h against reliance on collected experience.
  - Theory: the authors frame this as horizon-based regularization with an explicit bias-variance decomposition. They define an "improvable heuristic" as one that lets the agent extrapolate beyond its prior knowledge, and they show good heuristics can be built with pessimistic offline RL.
  - Experiments: MuJoCo and Procgen, reported as accelerating several state-of-the-art algorithms. The abstract gives no numbers.
  - Sources: [arXiv 2106.02757](https://arxiv.org/abs/2106.02757), [NeurIPS PDF](https://proceedings.nips.cc/paper_files/paper/2021/file/70d31b87bd021441e5e6bf23eb84a306-Paper.pdf), [code](https://github.com/microsoft/hurl).
- **Kool et al. 2019, Attention Model.**
  - Mechanism: the REINFORCE baseline b(s) is the cost of a deterministic greedy rollout of the best model so far. The baseline is frozen within an epoch and replaced only if a one-sided paired t-test (alpha = 5%) on 10,000 instances shows improvement.
  - TSP20 final gaps: AM with rollout baseline 0.34%, versus 0.95% with an exponential baseline and 0.96% with a critic baseline. Pointer Network: 2.46% (rollout) vs 2.94% / 3.00%.
  - TSP100 results:

    | Method | Gap to best known |
    |---|---|
    | AM greedy | 4.53% |
    | AM sampling (1280 samples) | 2.26% |
    | Farthest insertion | 7.59% |
    | OR-Tools | 2.90% |

  - Cost: the rollout baseline is about 20% slower per epoch than the exponential baseline.
  - Source: [arXiv 1803.08475](https://ar5iv.labs.arxiv.org/html/1803.08475).
- **POMO, Kwon et al. 2020.**
  - Mechanism: a shared baseline, the mean over N parallel rollouts of the same instance (started from different nodes), replaces the greedy-rollout baseline.
  - Training alone moved the TSP100 gap from 3.51% to 1.07%. The final gap is 0.46% without augmentation and 0.14% with x8 augmentation.
  - Source: [arXiv 2010.16011](https://arxiv.org/pdf/2010.16011).

### Inferences
- **Reward = cost_greedy - cost_policy** is a control variate. It removes the variance that the random future adds to both terms, but only if both are evaluated on the same sampled future (common random numbers). If greedy and the policy are evaluated on different traffic draws, the variance comes back. In the user's setting this means:
  1. Fork the simulator state.
  2. Run greedy and the candidate policy on the identical future flow sequence.
  3. Use the difference as the reward or advantage.

  This is what Kool's paired t-test and POMO's shared baseline do implicitly: the comparison is made on the same instance.
- **Residual Q-learning for routing.** Parameterize Q(s,a) = -c_greedy(s,a) + R_theta(s,a), where c_greedy is the immediate post-placement cost greedy uses. Initialize R_theta near 0, regularize it (L2 or clipping), and optionally gate it so it only re-ranks greedy's top-k paths. The agent then starts exactly at greedy and can only deviate when the learned correction exceeds the noise. This structurally prevents the "gamma=0.9 is worse than greedy" regression.
- **HuRL with h = V_greedy** (a learned or Monte-Carlo-estimated value of continuing with greedy) is the principled version of "gamma > 0 but anchored". With lambda small, the agent solves an almost-myopic problem whose terminal value is greedy's continuation value. That is one-step rollout with a learned value function (see Q3).
- **Why these can beat the heuristic:** they let the policy deviate from greedy in states where greedy's long-run cost is predictably worse. They do not need to discover the whole policy from scratch.
- **Failure modes:**
  - The residual learns noise when the true advantage is smaller than the estimator's noise. This is likely in the user's case (see Q5).
  - Overfitting to the training traffic distribution.
  - A non-anchored critic degrades performance at the start.
  - The baseline-relative reward has zero expectation if greedy is already near-optimal among non-anticipative policies.

### Gaps
- Johannink et al. 2019 ("Residual Reinforcement Learning for Robot Control", arXiv 1812.03201) was not fetched this session. From prior knowledge it is real-robot block insertion with a hand-designed controller plus an RL residual. Numbers were not verified.
- I found no residual or HuRL application to online network routing or admission control.
- The HuRL fetch did not give numeric results; the full paper is needed.

---

## Q2. Imitation followed by RL fine-tuning (DQfD, AWAC, BC+PPO): does fine-tuning beat the demonstrator?

### Takeaway
Fine-tuning from demonstrations sometimes beats the demonstrator. DQfD beat the best demonstration on only about a third of Atari games, and the main benefit is faster early learning. Since the user's agent already matches greedy, imitation buys almost nothing. Its only role would be as a warm start or anchor for a subsequent improvement method.

### Cited Findings
- **DQfD (Hester et al., AAAI 2018).**
  - Mechanism: TD updates combined with a supervised large-margin loss on the demonstrator's actions.
  - Results: beats pure imitation in mean score on 39 of 42 Atari games, and beats the best demonstration on 14 of 42. Prioritized dueling double DQN needs about 83M steps to catch up to DQfD's early performance. Figures differ slightly between arXiv versions (82M; 11 vs 17 state-of-the-art games).
  - Sources: [AAAI](https://ojs.aaai.org/index.php/AAAI/article/view/11757), [arXiv 1704.03732](https://arxiv.org/abs/1704.03732).
- **ORL benchmark (Balaji et al. 2019, Amazon).** This is a case where plain PPO (no imitation) met but did not beat strong heuristics on some distributions. Online bin packing, bin size 100, 1,000 items, reward = -waste, 100 episodes:

  | Policy | Perfect Pack | Bounded Waste | Linear Waste |
  |---|---|---|---|
  | RL (trained on that distribution) | -49.0 | -53.9 | -880 |
  | Best Fit | -52.0 | -51.4 | -1314 |
  | Sum of Squares | -56.5 | -56.6 | -2091 |

  - Read: RL is roughly on par on Perfect Pack and Bounded Waste, and about 33% less waste than Best Fit on Linear Waste.
  - Caveats: the policy trained on Linear Waste transfers badly to the other distributions (-258.6 on Perfect Pack). At bin size 9, RL was far worse than the baselines. The authors saw overfitting at late checkpoints.
  - Source: [arXiv 1911.10641](https://ar5iv.labs.arxiv.org/html/1911.10641).

### Inferences
- Pure behavioural cloning of greedy converges to greedy. RL fine-tuning beats the demonstrator only when two conditions hold:
  1. The RL signal can identify states where deviating has positive expected long-run advantage.
  2. The constraint to the demonstrator is loose enough to allow deviation.

  DQfD's 14/42 suggests that is the exception, not the rule.
- In the user's case, the gamma=0 D3QN tying greedy already shows the network can represent greedy. The bottleneck is a learning signal for long-run advantage, which imitation does not provide.
- AWAC (Nair et al. 2020, arXiv 2006.09359; not fetched this session) is advantage-weighted regression with online fine-tuning. Prior knowledge: it was designed for offline-to-online transfer in robotics, not to beat a demonstrator in combinatorial settings.
- The ORL pattern mirrors the user's result. On distributions where the greedy heuristic is near-optimal (Perfect Pack and Bounded Waste are cases where BF/SS have bounded or sublinear waste), RL ties it. On a distribution with exploitable structure (Linear Waste), RL wins big.

### Gaps
- I did not retrieve AWAC or BC+PPO results with numbers showing they beat a demonstrator in combinatorial or online OR problems.

---

## Q3. Rollout / approximate policy iteration on a base heuristic, MCTS / AlphaZero-style planning, model-based RL (MuZero)

### Takeaway
Bertsekas rollout comes with a theoretical guarantee of never doing worse than the base heuristic, and in practice often improves it substantially. But the guarantee assumes the base policy's Q-values are estimated accurately. With Monte-Carlo sampling noise, rollout picks actions whose estimated advantage is noise. That is the most plausible explanation for the user's 4-sample/40-flow failure. The clairvoyant 5-8% is an upper bound that includes the value of perfect information, which no non-anticipative policy can capture.

### Cited Findings
- **Cost improvement guarantee.** The rollout policy satisfies J_rollout <= J_base at every state and stage, provided the base policy is sequentially consistent (or sequentially improving). The property extends from deterministic to stochastic problems. Sources: [Bertsekas RL Topics 2024, Lecture 8](https://web.mit.edu/dimitrib/www/RLTopics_2024_Lect8.pdf), [Rollout, Policy Iteration and Distributed RL / RL course book](https://www.mit.edu/~dimitrib/RLCOURSECOMPLETE%202ndEDITION.pdf).
- **Practical effect.** Bertsekas's survey describes rollout as typically giving "significant and often dramatic improvement" over the base heuristic in discrete optimization. Source: [Rollouts Survey](https://www.mit.edu/~dimitrib/Rollouts_Survey.pdf).
- **Constrained variant.** It yields a feasible solution no worse than a feasible base heuristic, under a "sequential improvement" assumption. The paper notes this does not straightforwardly extend to stochastic or minimax problems. Source: [Rollout Constrained](https://www.mit.edu/~dimitrib/Rollout_Constrained.pdf).
- **Multiagent rollout.** It keeps cost improvement while cutting per-stage computation from exponential to O(nm). Source: [arXiv 1910.00120](https://arxiv.org/pdf/1910.00120).
- **Ranked Reward (Laterre et al., InstaDeep, NeurIPS 2018 DRL workshop).**
  - Mechanism: AlphaZero-style MCTS with a policy/value network. The reward is the agent's rank against its own recent performance (a self-play-like relative reward).
  - Evidence: on 2D and 3D bin packing it outperforms plain MCTS, the "Lego" heuristic, and the same RL without ranked reward. Margins were not available in the abstract.
  - Source: [arXiv 1807.01672](https://ar5iv.arxiv.org/html/1807.01672).

### Inferences
- **Decompose the clairvoyant result:** clairvoyant gain (5-8%) = value of information about the specific future + value of stochastic lookahead (what is achievable in expectation). The sampled rollout's null result implies either:
  - (a) the achievable stochastic-lookahead gain is small (perhaps under 1%), or
  - (b) the sampled-rollout estimator is too noisy or too short to detect it.

  Separating (a) from (b) is the single most informative experiment.
- **Why 4 samples x 40 flows is likely too weak.** The argmin over K candidate paths of noisy Q estimates has a downward-biased minimum (the "winner's curse", the same mechanism as DQN max-overestimation). It deviates from greedy whenever noise favours a non-greedy action. Fixes:
  1. Common random numbers: every candidate action is evaluated on the same 4 (or more) future traces. This removes most between-action variance and is often worth more than 10x the samples.
  2. Deviate only when the paired advantage over greedy's action is statistically significant (a Kool-style paired t-test per decision, or a margin threshold). This keeps the cost-improvement guarantee approximately.
  3. Restrict candidates to greedy's top-k.
  4. Use a longer horizon plus a terminal value (greedy's learned V). Forty flows may be shorter than the resource holding/departure timescale, so the consequence of a placement is truncated.
- **Approximate policy iteration with a learned base value** is the scalable version of rollout:
  1. Run greedy, and fit V_greedy (or Q_greedy) by on-policy TD or Monte Carlo evaluation. This is policy evaluation, with no max operator, so it avoids the overestimation that hurts gamma=0.9 DQN.
  2. Act by argmin_a [c(s,a) + gamma * E V_greedy(s')].
  3. Optionally iterate.

  This is exactly HuRL with h = V_greedy and a small effective horizon. It is cheap at inference: one network call per candidate.
- **MCTS / AlphaZero / MuZero.** With i.i.d. arrivals the environment model is known (the simulator). MuZero's learned model adds nothing except compute savings, and MCTS chance nodes over arrivals have the same sample-noise problem as the failed rollout, only more expensive. The Ranked Reward bin-packing evidence is for episodic, offline-instance packing, not steady-state online arrivals. MuZero (arXiv 1911.08265) was not fetched this session.

### Gaps
- I did not find published rollout-of-greedy results specifically for online routing or call admission with numbers.
- Marbach, Mihatsch, Tsitsiklis (call admission control and routing via neuro-dynamic programming, vs OSPF-style heuristics on a 62-link network) is the closest classic reference, but the PDF fetch returned 404, so I have no numbers. Index listing: [search result mirror](https://www.mit.edu/people/jnt/Papers/J077-00-mar-cac.pdf).

---

## Q4. n-step / TD(lambda), distributional RL, longer-horizon value learning; why gamma>0 DQN underperforms gamma=0 in near-myopic problems

### Takeaway
A lower discount is a regularizer. It provably and empirically helps when data is limited or the model and value are inaccurate. So gamma=0.9 doing worse than gamma=0 is expected: the bias and variance of bootstrapped, max-based targets cost more than the small long-horizon signal is worth. n-step returns, TD(lambda) and distributional heads reduce some of this error. They do not create a gain if the long-horizon advantage is small. Anchoring (residual, HuRL, baseline-relative reward) is the more targeted fix.

### Cited Findings
- **Jiang et al. 2015/2016 (IJCAI, "Dependence of Effective Planning Horizon on Model Accuracy").** Planning with a shorter horizon or lower discount often gives policies that beat those planned with the true discount, even when evaluated under the true discount. A lower gamma restricts the policy class and limits overfitting, and the benefit grows as the data set shrinks. Source: [IJCAI 2016](https://ijcai.org/proceedings/2016/626). I got this via secondary summaries, not the full text.
- **Amit, Meir, Ciosek (ICML 2020).** For several TD methods, a reduced discount is explicitly equivalent to adding a regularization term. Discount regularization helps most when data is limited, the data distribution is highly uniform, and the mixing rate is low. Source: [arXiv 2007.02040](https://arxiv.org/abs/2007.02040).
- **Rathnam et al. (JMLR 2024).** Discount regularization can have unintended effects. They propose a state-action-specific regularization parameter instead. Source: [JMLR](https://jmlr.org/papers/volume25/24-0087/24-0087.pdf).

### Inferences
- **Mechanisms behind gamma=0.9 underperforming in the user's case:**
  1. With gamma=0.9 the target sums about 10 future flow costs, most of which are driven by future random arrivals unrelated to the current action. The action-dependent part is a small signal buried in large variance.
  2. The max over next-state actions in DQN targets (even with double DQN) adds overestimation bias that can re-rank actions.
  3. Function-approximation error on the large future-cost term swamps the immediate-cost differences greedy exploits.
  4. With gamma=0 the target is just the immediate cost, which is essentially greedy's score, hence the tie.
- **Fixes, ordered by expected value:**
  1. Learn the advantage relative to greedy, not the absolute return. Target = (cost_greedy_continuation - cost_after_action) on common random numbers, or a residual Q around c_greedy. This removes the shared exogenous variance.
  2. Do policy evaluation of greedy (SARSA/TD(lambda) on greedy trajectories, no max), then one-step improvement. This is stable and has monotone-improvement logic.
  3. Pick an intermediate gamma (0.3-0.7) or an effective horizon matched to the mean flow holding time, chosen on validation. Treat gamma as a regularization hyperparameter, per Amit et al.
  4. n-step returns or TD(lambda) with moderate lambda trade bootstrap bias against Monte Carlo variance.
  5. Distributional heads (C51/QR-DQN) are mostly a representation and optimization aid. Little evidence suggests they fix a tiny-advantage regime.
- Average-reward (differential) formulations are a natural fit for a stationary i.i.d.-arrival online system and avoid the arbitrary gamma. I did not research this here.

### Gaps
- I found no paper that directly reports "gamma=0 DQN ties or beats gamma>0 DQN" in an online routing or packing problem. The explanation above rests on general theory.

---

## Q5. Evidence from related online combinatorial problems (bin packing, scheduling, ride-hailing, routing/admission): where did RL beat greedy, and by how much?

### Takeaway
RL's large wins over heuristics come where the heuristic is weak or the problem has exploitable structure:
- Decima: at least 21% lower job completion time (JCT) than hand-tuned heuristics, up to 2x under high load.
- ORL Linear-Waste bin packing: about 33% less waste than Best Fit.
- Online VRP vs a myopic MIP: 15-50% higher reward.

Against strong heuristics on benign distributions, RL ties (ORL Perfect Pack / Bounded Waste). Deployed marketplace gains over strong production systems are low single digits (1.3-2.0% income in A/B tests).

### Cited Findings
- **Decima (Mao et al., SIGCOMM 2019): Spark DAG scheduling with graph neural network + RL.**
  - At least 21% lower average job completion time than existing heuristics on a 25-node Spark cluster (TPC-H mixes).
  - Up to 2x better under high load.
  - 32-43% better than Graphene-like schemes for multi-resource scheduling.
  - Slides claim 28% lower JCT than the best heuristic with continuous arrivals; slides are a weaker source.
  - Sources: [arXiv 1810.01963](https://arxiv.org/abs/1810.01963), [project](https://web.mit.edu/decima), [slides](https://web.mit.edu/decima/content/sigcomm-19-slides.pdf).
- **ORL online bin packing.** Roughly ties Best Fit and Sum of Squares on Perfect Pack and Bounded Waste, about 33% less waste than Best Fit on Linear Waste, worse at bin size 9 (numbers in Q2).
- **ORL online VRP.** APE-X DQN beat a re-solved myopic MIP on every instance: for example 838 vs 596 reward (5x5 grid, 5 orders, 2 pickups) and 374 vs 246 (8x8, 3 pickups). PPO did not beat the baseline after one day of training. Source: [ORL](https://ar5iv.labs.arxiv.org/html/1911.10641).
- **Online 3D bin packing.**
  - Zhao et al. AAAI 2021 (constrained DRL) "significantly outperforms" state-of-the-art methods and reaches human-level packing in a user study ([arXiv 2006.14978](https://arxiv.org/abs/2006.14978)).
  - The follow-up with stacking-tree stability reports about 10% higher space utilization than a baseline with conservative hand-designed feasibility ([arXiv 2108.13680](https://arxiv.org/abs/2108.13680v3)).
  - PCT (Zhao, Yu, Xu, ICLR 2022) claims to outperform all existing online 3D-BPP methods ([mlanthology](https://mlanthology.org/iclr/2022/zhao2022iclr-learning)).
  - I did not obtain the utilization tables against Best Fit / extreme-point heuristics.
- **Ride-hailing.** A deployed RL dispatcher (2022) reported A/B income gains of 1.977% (City I) and 1.255% (City II), and about 5.3% improvement after full deployment in one city ([arXiv 2202.05118](https://arxiv.org/pdf/2202.05118)). DiDi's CVNet ([arXiv 2106.04493](https://arxiv.org/abs/2106.04493)) and mean-field MARL ([arXiv 1901.11454](https://arxiv.org/pdf/1901.11454)) report beating baselines, but I did not get GMV percentages. The often-quoted 0.5-5% GMV figure for Xu et al. KDD 2018 could not be verified ([bib](https://bibtex.github.io/KDD-2018-XuLGZLNLBY.html)).
- **Network routing.** An optical-network DQN gave "some performance improvement" over shortest-path routing (search snippet, [NSF PAR](https://par.nsf.gov/servlets/purl/10343827)). I found no well-documented negative results; the literature skews toward reporting wins.

### Inferences
- **The ride-hailing win has the same structure the user needs.** RL beats greedy matching there by learning a state value of where resources end up (driver location value), then doing greedy matching on immediate reward plus gamma times the value of the next state. That is exactly approximate policy iteration on top of greedy. The routing analogue: value residual link capacity by a learned V(network state), and route on immediate cost + gamma * V(post-placement state).
- **Classic loss-network theory suggests where a non-myopic gain could live.** With i.i.d. arrivals, the known non-greedy improvements are trunk/capacity reservation (refuse or detour small flows on bottleneck links to keep capacity for future large or long flows) and avoiding long detours that consume multiple links. This is prior knowledge (Key, Kelly, Ott/Krishnan's "separable routing"), not fetched this session. The point: gains come from not consuming scarce capacity when cheaper alternatives exist, which a state-value correction can learn.
- **Magnitude prior:** against a strong, well-tuned greedy rule under i.i.d. traffic, an honest gain of 1-3% is a realistic target. A 5-8% gain should not be expected from a non-anticipative policy, given the sampled rollout's null result.

### Gaps
- I found no published RL-vs-greedy numbers for online per-flow routing with i.i.d. arrivals under a strong greedy baseline. The closest classic work (Marbach-Mihatsch-Tsitsiklis CAC) could not be fetched.
- No PCT or Zhao-2021 utilization tables were retrieved.

---

## Q6. Applicability ranking for the user's setting (synthesis)

### Takeaway
The most honest next steps:
1. Decide whether any non-anticipative gain exists, using a stronger, variance-reduced sampled rollout.
2. If it does, distil it with policy evaluation of greedy plus one-step improvement (approximate policy iteration / HuRL with h = V_greedy) or a residual Q anchored on greedy's cost.

Imitation fine-tuning, distributional RL and MuZero-style planning are unlikely to give an honest gain here.

### Cited Findings
- The rollout cost-improvement guarantee assumes exact base-policy evaluation ([Bertsekas 2024 Lecture 8](https://web.mit.edu/dimitrib/www/RLTopics_2024_Lect8.pdf)).
- Paired comparison against a greedy-rollout baseline on the same instance is what made Kool's rollout baseline beat critic and exponential baselines (TSP20 0.34% vs about 0.95%) ([Kool 2019](https://ar5iv.labs.arxiv.org/html/1803.08475)). A shared same-instance baseline cut the TSP100 gap from 3.51% to 1.07% ([POMO](https://arxiv.org/pdf/2010.16011)).
- A lower discount is a regularizer that helps under limited data ([Amit 2020](https://arxiv.org/abs/2007.02040)).
- RL ties strong heuristics on benign distributions and wins on structured ones ([ORL](https://ar5iv.labs.arxiv.org/html/1911.10641)).

### Inferences
Ranking, most likely to give an honest gain first:

1. **Diagnostic first: stronger sampled rollout with common random numbers.**
   - Setup: N = 16-64 future traces shared across all candidate paths, horizon of at least the mean flow lifetime x arrival rate (likely more than 40 flows), deviate only on a significant paired advantage, candidates limited to greedy's top-k.
   - Interpretation: if this still ties greedy, the achievable gain is probably under about 1%, and no RL method will honestly beat greedy. That is a legitimate, reportable finding: greedy is near-optimal among non-anticipative policies under i.i.d. arrivals, and the 5-8% clairvoyant gap is value of information. If it wins, it gives an upper target and a teacher for distillation.
   - Complexity: low.
   - Failure mode: compute cost at inference, which distillation solves.
2. **Approximate policy iteration: learn V_greedy or Q_greedy by on-policy TD or Monte Carlo evaluation, then act argmin c + gamma*V.**
   - Equivalent to HuRL with h = V_greedy. It avoids max-overestimation, and V is a smooth, learnable function of link utilizations.
   - Complexity: low-medium.
   - Failure modes: V errors larger than the true advantage (use an advantage threshold or gating), distribution shift once the policy deviates (iterate one or two rounds).
3. **Residual / anchored D3QN.**
   - Q = -c_greedy + R_theta, R_theta small and regularized, trained on a baseline-relative reward computed on common random numbers (cost_greedy_continuation - cost_policy_continuation over H flows).
   - Complexity: medium. Reuses the existing D3QN.
   - Failure mode: learns noise. Mitigate with validation on held-out seeds and paired statistical tests.
4. **Policy gradient with a greedy-rollout / shared baseline (Kool/POMO-style), episodic over windows of H flows.**
   - Complexity: medium.
   - Failure mode: high variance in non-episodic online settings; needs windowing.
5. **Intermediate gamma / n-step / TD(lambda) tuned as a regularizer.** Cheap, but expected only to recover the gamma=0 result, not exceed it, unless combined with 2 or 3.
6. **Distillation of a successful rollout (from item 1) into a network (DAgger-style).** Only useful if item 1 wins.
7. **Low value here:**
   - DQfD / AWAC / BC+PPO: the agent already matches greedy.
   - Distributional RL: no evidence it helps in tiny-advantage regimes.
   - MCTS / MuZero: the model is already known; chance-node noise is the same problem the sampled rollout hit, at higher cost.

**Evaluation hygiene for an "honest" claim:**
- Report the gain over greedy as a paired difference on identical arrival seeds, with confidence intervals.
- Use separate train and test seeds, and test under the true distribution.
- Present clairvoyant rollout as an information upper bound, not an achievable target.

### Gaps
- No published direct analogue (online per-flow routing, i.i.d. arrivals, strong greedy) was found to calibrate the expected gain. The 1-3% prior is an inference from marketplace A/B results and the ORL ties.
