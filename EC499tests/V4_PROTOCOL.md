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
