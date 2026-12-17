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
6. (2026-12-09, before any trial.) Packet-level test of the OpenFlow fast-failover groups, which were switched off
   in every earlier trial and are reported in the thesis as "implemented, not evaluated". This tests a controller
   feature, not a routing model; no model, test set or earlier result is touched.
   - Code reading before the design: the fast-failover (FF) group is installed only on the ingress switch and
     watches that switch's own egress port, so it can only protect the first link of a path; the backup path's
     downstream rules are ordinary "mice" rules with a 15 s idle timeout; the controller has no handler for link
     removal, so with FF off nothing reroutes a flow after a link cut. The select (WCMP) group is never called by
     the live controller (`install_wcmp_multipath` has no caller), so it cannot be tested at packet level without
     new code; the thesis will say so instead of testing it.
   - Design (`EC499tests/failover_group_experiment.py`, output `logs/failover_ff/`): Mininet Fat-Tree (k = 4, the
     emulated link sizes loaded as in amendment 5), deployed configuration (`SDN_ROUTING_POLICY=d3qn_final`,
     measured-rate re-routing on), no background traffic, one flow h1 -> h16; as in the earlier runs, a
     2 s unscored TCP warm-up from h1 to h16 installs the path before the measured transfer. Factors: FF on / off
     (`SDN_ENABLE_FAST_FAILOVER`) x cut location (A: the first link of the flow's path out of the ingress switch,
     the one the FF group watches; B: the next link, from the first aggregation switch towards the core) x protocol
     (UDP at 20 Mbps; TCP unlimited) x 10 replicates = 80 trials, random order, seed 2071. The cut link is found at
     run time from the installed OpenFlow state (ingress flow entry, FF group bucket 0, next switch's flow entry)
     and taken down with `configLinkStatus(..., 'down')` 8 s into a 20 s transfer. Secondary condition (10 more
     trials, same random order): FF on, cut A, UDP, cut 25 s into a 35 s transfer, to test whether protection
     survives the 15 s idle timeout of the unused backup rules.
   - Measurements: receiver-side iperf reports every 0.1 s. Interruption = total time after the cut in 0.1 s
     intervals with received rate below 50 % of the reference (UDP: 20 Mbps; TCP: the flow's mean rate in the 5 s
     before the cut). Recovered = mean rate in the last 5 s at least 90 % (UDP) / 50 % (TCP) of the reference.
     Also recorded: UDP datagram loss, the FF group and buckets found, and OVS dumps before and after the cut.
   - Expectations written now: (E1) FF on + cut A recovers in at least 9 of 10 UDP trials with interruption
     of at most 1 s; (E2) FF off + cut A does not recover; (E3) cut B does not recover with FF on or off. A trial in
     which no FF group is found when FF is on is counted as not protected. The run is done once and reported
     whatever it shows; the controller is not changed before the run is reported.
   - Smoke test (before the run): up to 3 trials with `--limit 3` (`logs/failover_ff/smoke_*`) check only that the
     runner finds the path, cuts the link and parses the receiver output. They are not analysed or reported; any
     runner bug they reveal is fixed and listed here before the full run.
     Smoke test 1 (`smoke_20261209T125247Z`): path finding and the cut worked; the UDP client never started because
     the UDP options were placed between `-c` and the destination address. Fixed; smoke test repeated.
     Smoke test 2 (`smoke_20261209T125640Z`): all three trials ran and parsed correctly. Full run started (2026-12-09).
   Result (2026-12-09): run `logs/failover_ff/failover_20261209T130036Z_seed2071`, 90 of 90 trials completed, analysis
   `logs/failover_ff/failover_analysis.json`. (E1) met: with FF on, a cut of the first link left the UDP flow
   uninterrupted at 0.1 s resolution in 10 of 10 trials, and also in 10 of 10 late cuts (25 s), so the 15 s idle
   timeout of the backup rules did not remove the protection. Not pre-registered as an expectation: with FF on and
   cut A, TCP recovered in only 5 of 10 trials (each within 0.4 s); in all 5 failures, and in none of the
   successes, the reverse path chosen for h16 -> h1 used the cut link, so the acknowledgements were lost - the
   group protects only the forward direction at the ingress switch. (E2) not met: 1 of 20 FF-off cut-A trials
   recovered (TCP, after 3.6 s). (E3) not met: 8 of 40 cut-B trials recovered. Reading the controller logs and the
   OVS dumps after the run: every one of these 9 recoveries followed a measured-rate re-optimisation of the flow
   (Section "Measured-Rate Re-Optimisation"), not any failure handling. In 3 trials (interruption at most 0.7 s)
   the flow was moved in the 1.5 s between reading the path and the cut; in 6 it was moved after the cut, when its
   measured rate fell, to a candidate that happened to avoid the dead link, and in 3 of these it was later moved
   back onto it, because the controller still treats the link as up. Reported as is; the controller was not changed.
7. (2026-12-14, before any trial listed here.) Load guard of the final D3QN, and a corrected explanation.
   - Correction: the thesis and amendment 5 explained the loss on the Mininet Tree by link capacities "unlike the
     training topologies". That is wrong. The Tree with the same 100/50/30 Mbps links and delays is one of the five
     training fabrics. What was never trained is the LOAD: all training, validation and test workloads of the queue
     model start with half of the core at 90 %, so in all 15,200 planner-labelled training states the busiest link
     is at least 90 % full. Mininet starts with an idle network. Offline, the model keeps the good path over the core
     when the core is at 90 % and wrongly avoids it when the network is idle.
   - This was found after the results of amendment 5 were known, while looking at a wrong decision on the live
     dashboard. The change below is therefore post hoc.
   - Change (decision rule only, the network weights and tau are unchanged): the model may override Greedy only if
     every feature of the state (existing candidates and the two global features) is inside the minimum-maximum range
     of the training states; otherwise Greedy's path is taken. The range comes from the training data alone
     (`models/dqn_router_v5_range.json`, `EC499tests/make_training_range.py`).
   - Development check (seeds 3001-3005, five fabrics, never test data; `EC499tests/dev_load_support_check.py`,
     `logs/v4_dev/load_support_check.json`): gain over Greedy of the unguarded / guarded model when the core starts
     at 0 %: standard -6.0 / +1.7 %, heavy -3.9 / -1.0 % (interval includes zero); at 90 %: identical (+1.7 %, +2.3 %).
     A simpler rule on the network peak alone gave the same result within the intervals; the stricter one was chosen.
     The validation score is unchanged. Because every queue-model test starts at 90 %, where the guard changed no
     decision on development and validation data, the queue-model test results are kept and not rerun.
   - Packet trials: the matrix of amendment 5 (2 topologies x TCP/UDP x 10 replicates, random order, same rates and
     durations) with three policies: Greedy, the final D3QN with the guard, and the final D3QN without it. 120 trials,
     new seed 2081, output `logs/mininet_guard/`.
   - Expectations written now: (G1) with the guard the Tree loss disappears: for TCP and UDP the paired throughput
     difference to Greedy is not significantly below zero; (G2) without the guard the loss repeats; (G3) on the
     Fat-Tree the guarded model is not significantly worse than Greedy. No gain over Greedy is expected, because the
     guard mostly follows it on a lightly loaded network. Run once and reported whatever it shows.
   Outcome (2026-12-14): the run was stopped at the author's request after 12 of 120 trials (`logs/mininet_trials/mininet_20261214T033404Z_seed2081`), before any
   result was looked at. The partial run is not analysed or reported. The load guard is therefore tested only on
   development and validation data in the queue model, not with packets.
8. (2026-12-14.) Controller and dashboard changes for live mode, after all reported packet trials. No model changed.
   - The controller now reacts to a switch port going down: it removes the link from the topology and re-routes the
     running flows that used it (`SDN_HANDLE_LINK_DOWN`, default on). The results of amendment 6 describe the
     controller without this handler; its runner switches the handler off so that the experiment can be repeated. The
     new handler was only checked by hand on the live Tree, not measured in trials.
   - Telemetry fault fixed: when a switch held two rules for one flow (the active one and an older or backup rule of
     lower priority), their counters were mixed and the measured rate could freeze at an old value. Only the
     higher-priority rule is read now. Earlier packet trials ran with the old behaviour; whether it changed any
     re-routing decision in them was not checked.
   - A flow's path is now decided only at the sender's switch. Before, a switch in the middle of the path whose rule had
     not arrived yet made its own decision for the same flow and re-routed it separately later. The earlier packet
     trials ran with the old behaviour; its effect on them was not measured.
   - Dashboard buttons act on Mininet through `topology/mininet_control.py` (localhost only, fixed operations).
   - Correction to amendment 7 (2026-12-14): the idle start is the most likely explanation of the Mininet Tree loss, not a
     proven one. In `logs/v4_dev/load_support_check.json` the unguarded model started on an idle Tree is still 4.7 %
     cheaper than Greedy on standard traffic in the queue model. The sentence there about the "good path" at 90 % core
     load described one decision and is not evidence for the cause.
