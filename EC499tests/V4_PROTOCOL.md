# v4 study protocol: can an improved D3QN beat Greedy (Min Cost)?

Written 2026-11-27, before any v4 idea was implemented or trained. Nothing below may be changed after
the first v4 training run, except by adding a dated, disclosed amendment at the end.

## Why v4
The v3 study (deployed model: gamma 0, seed 2) matches the Greedy (Min Cost) rule but does not beat it.
A foresight analysis (`evaluate_foresight_headroom.py`) shows a clairvoyant rollout of Greedy is 5.3 %
(standard) and 8.2 % (heavy) cheaper than Greedy, so the problem has headroom, but no realisable planner
tested captured it. v4 tries improved learning methods (chosen after a literature review, see
`reference/reports/`) to capture part of that headroom.

## Data (fixed now)
- Development and model selection: ONLY the existing validation set (workload seed 7, mesh seeds
  1001-1005) and training data (topology seeds >= 100000). Additional development workloads, if needed:
  workload seeds 3001-3010 on the five fabrics (never used before, never reported as test results).
- Workload seeds 42-46 and 2031 and mesh seeds 1-20 were used as test data in v1-v3 and are NOT used
  for any v4 decision.
- New untouched v4 test set: workload seed 2041 on the five fabrics, unseen mesh seeds 21-30, both the
  standard (150 flows, 3-7 Mbps) and the heavy protocol (40 flows, 15-60 Mbps), plus workload seeds
  2041-2045 on the five fabrics for paired statistics. Evaluated ONCE, after the v4 model is frozen.
- The v3 deployed model and all v3 results stay as they are; v4 is reported as an additional study.

## Decision rule (fixed now)
1. Every v4 candidate method is trained with seeds 1-5 (same training budget as v3 unless the method
   needs a different budget, which is then stated).
2. The v4 deployed model is the single run with the best validation score (same score as v3).
3. On the v4 test set the deployed v4 model is compared with Greedy and with the v3 deployed model:
   paired per-instance relative cost difference, percentile bootstrap 95 % CI (10,000 resamples,
   seed 2026), over the 25 fabric instances (seeds 2041-2045 x 5 fabrics) and separately over the 10
   meshes.
4. "Beats Greedy" is claimed only if the 95 % CI of (Greedy cost - v4 cost) / Greedy cost excludes zero
   on the fabric instances. Anything else is reported as a tie or a loss.
5. The result is reported whatever it is.

## Amendments
1. (2026-11-27, before any v4 model was trained.) Method chosen after the literature review
   (`reference/reports/DRL routing beating greedy baselines.md`) and a development check on workload seeds
   3001-3003 (`dev_strong_rollout_check.py`, development data only): a variance-reduced sampled-future rollout
   of Greedy beats Greedy on development data, so v4 learns from it.
   - Teacher data: `v4_generate_planner_data.py` - five fabrics x workload seeds 5001-5008 and 40 random meshes
     (topology seeds 200000+, workload seeds 5101+), standard and heavy protocols; 24 shared futures,
     horizon 75 flows. Training data only.
   - Model ("D3QN-v4"): the v3 dueling network architecture, input = 22-feature state + one-hot of Greedy's
     candidate (26), output = predicted advantage of each candidate over Greedy's choice (symmetric log
     transform of the planner's estimate). Supervised regression = Monte-Carlo policy evaluation of Greedy
     followed by one policy-improvement step (approximate policy iteration).
   - Action: Greedy's path unless max_a [pred(a) - pred(greedy)] > tau; tau grid {0, 0.25, 0.5, 1.0} fixed now.
   - Training seeds 1-5; the deployed v4 model is the (seed, tau) with the best validation score (same score
     as v3). Greedy and the v3 model are scored on the same validation set for reference.
   - On the v4 test set the strong planner is also run, as a reference only (not used for any decision).
2. (2026-11-27, before any v4 model was trained.) Compute budget: the teacher-data generator ran ~4.5 h on
   3 CPU workers and was stopped at a pre-announced cutoff (60 instances or 2.5 h after the check-in,
   whichever first). 61 of the 160 planned instances finished (heavy: 18 fabric + 17 mesh; standard:
   14 fabric + 12 mesh). Jobs ran in a fixed shuffled order (random.Random(0)), so the finished set is a
   random subset, not a selection. v4 is trained on exactly these 61 files; nothing about the validation
   or test sets was looked at before this cutoff.
3. (2026-11-30, written before any of the runs below.) Confirmation and retraining.
   a. Confirmation test of the frozen final D3QN (`models/dqn_router_v4.pth`, seed 2, tau 1, unchanged): a second
      untouched test set, workload seeds 2051-2055 on the five fabrics and random meshes 31-40 (workload seed 2051),
      standard and heavy protocol. Policies: final D3QN, D3QN (base), Greedy, WSP, LLR (no planner). Same
      statistics and decision rule as above (fabric 95 % CI of the gain over Greedy must exclude zero). Run once
      by `EC499tests/evaluate_confirmation_test.py` (output `logs/confirmation_test_results.json`); the result is
      reported whatever it is, next to the first test, and does not replace it.
   b. Packet-level trials with the final D3QN: the same Mininet matrix and analysis as the 160-trial base run
      (2 topologies x TCP/UDP x policies x 10 replicates, random order, seed 2031), with the final D3QN added as a
      policy. Reported next to the base run.
   c. Retraining: the teacher-data generator is resumed with unchanged settings until all 160 planned instances
      exist; then `v4_train.py` is rerun unchanged (seeds 1-5, tau grid {0, 0.25, 0.5, 1}, selection on validation
      only) and saved separately (`models/v5/`, `models/dqn_router_v5.pth`). The retrained model is tested once on
      a third untouched set, workload seeds 2061-2065 on the fabrics and meshes 41-50 (workload seed 2061), both
      protocols, with the same decision rule. Whether it replaces the current final D3QN is decided by the
      validation score only, before its test is run.
4. (2026-11-30, after the amendment-3 runs, before any evaluation listed in this amendment.) Outcome and reporting.
   - Replacement (3c): the retrained model (`models/dqn_router_v5.pth`, seed 2, tau 0.5) has validation score
     0.848 against 0.856 for the current final D3QN (`models/dqn_router_v4.pth`; lower is better), so by the rule
     fixed in 3c it replaces it and becomes the final D3QN. This was decided from `logs/v4_dev/v5_training.json`
     before its test was read. The earlier model is kept and reported as "D3QN, 61-instance model".
   - The Mininet run of 3b used the 61-instance model (it ran before the retrained model existed); 199 of 200
     trials succeeded. Its result is reported for that model; the retrained model was run later under amendment 5.
   - Additional evaluation, reporting only: the retrained model is run once on the earlier test sets (the
     amendment-1 test set, the 3a confirmation set and the seven earlier test sets of the base model) so it can be
     compared with the other models on the same instances. These sets were already looked at, so this is not an
     untouched test; nothing about any model is changed after it. Outputs `logs/final_v5_on_v4_test_set.json`,
     `logs/final_v5_on_confirmation_set.json`, `logs/final_v5_existing_tests.json`.
5. (2026-12-01, before the run.) Packet-level trials with the final D3QN (`models/dqn_router_v5.pth`, selected by
   `agent/v4_policy.default_model_path()`): the same Mininet matrix and analysis as 3b (2 topologies x TCP/UDP x
   SPF, LLR, Greedy, D3QN (base), final D3QN x 10 replicates, random order, seed 2031), output
   `logs/mininet_v5/`. Run once and reported whatever it shows, next to the base and round-1 runs; nothing about
   any model is changed afterwards.
   Outcome (2026-12-01): the run was stopped at the author's request after 36 of 200 trials
   (`logs/mininet_trials/mininet_20261130T222724Z_seed2031`), before any result was looked at. The partial run is
   not analysed or reported; the final D3QN remains untested in Mininet.
   Restart (2026-12-01, before any result was looked at): at the author's request the amendment-5 run is started
   again from the beginning with the unchanged design and seed; this complete run is the one reported. The stopped
   partial run stays unanalysed.
   Result (2026-12-01): run `mininet_20261130T230648Z_seed2031`, 200 of 200 trials, analysis
   `logs/mininet_v5/mininet_measured_analysis_v5.json`. Final D3QN against Greedy, paired throughput difference
   (95 % bootstrap CI): Tree TCP -14.9 [-16.7, -13.1] Mbps, Tree UDP -15.5 [-18.5, -12.2] Mbps (UDP loss +22.6
   points); Fat-Tree TCP +0.7 [+0.3, +1.2] Mbps, Fat-Tree UDP +0.6 [-0.1, +1.3] Mbps. The Tree loss repeats the
   round-1 result and the offline first-decision check (advantage 3.1 > tau = 0.5 for the 30 Mbps bypass path).
   Reported as is; no model was changed.
