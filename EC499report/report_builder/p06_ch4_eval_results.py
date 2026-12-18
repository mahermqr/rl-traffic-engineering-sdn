# Chapter 4: The Proposed System (Part 2 - Testing & Evaluation, Results & Discussion)

CHAPTER_4_EVAL_RESULTS = r'''% ----------------------------------------------------------------------------
% 4.3 TESTING AND EVALUATION
% ----------------------------------------------------------------------------
\section{Testing and Evaluation}
\label{sec:testing}

\subsection{Key Performance Metrics}
The software-model study uses the following metrics. Packet-emulation measurements are defined separately in Section~\ref{sec:mininet_eval}:
\begin{enumerate}
    \item \textbf{Bottleneck Utilization:} The tournament reports the mean of sampled per-path bottleneck utilizations; peak network load is a different statistic (\lowerbetter).
    \item \textbf{End-to-End Latency ($D$):} Mean packet transit delay in milliseconds (\lowerbetter).
    \item \textbf{Modelled jitter ($J$):} a heuristic estimate in milliseconds computed from queueing delay and utilisation; it is not measured and is not a standard jitter metric such as RFC~3393 delay variation (\lowerbetter).
    \item \textbf{Packet Drop Rate ($P_{\text{loss}}$):} Percentage of transmitted packets dropped due to buffer overflow (\lowerbetter).
    \item \textbf{Jain's Fairness Index ($\mathcal{J}$):} In the tournament, applies the Jain formula to sampled path-bottleneck utilizations, rather than measured per-flow throughput \cite{jain1984quantitative} (where higher values indicate more balanced load distribution, $\higherbetter$):
    \begin{equation}
    \label{eq:jains_fairness_metric}
    \mathcal{J} = \frac{\left( \sum_{k=1}^K x_k \right)^2}{K \sum_{k=1}^K x_k^2}.
    \end{equation}
    \item \textbf{Composite Routing Cost ($C$):} Equation~(\ref{eq:reward_full}) evaluated for every routed flow after placement; the single objective on which all algorithms are compared (\lowerbetter).
    \item \textbf{Controller-endpoint recovery time:} milliseconds until a client REST request succeeds on the standby endpoint after the active one stops (\lowerbetter).
\end{enumerate}

\subsection{Test Procedures and Recorded Data}
The checks address three different aspects of the completed system. Functional tests exercise the software interfaces and data structures; the software-model comparisons examine routing decisions under controlled synthetic conditions; and Mininet runs real traffic through a software forwarding plane. Controller HTTP recovery is measured separately.

For each Mininet condition, the runner starts a fresh controller and network, launches the background stream, performs an unscored transport warm-up, records ping output, and runs the measured iperf transfer. The matrix uses Tree and Fat-Tree networks, SPF/LLR/D3QN policies, TCP/UDP, and ten repeats per condition. The default measured transfer lasts 15~s, UDP offered rate is 65~Mbps, background rate is 45~Mbps, and configured warm-up is 4~s. The timed background stream begins before warm-up and ping, so it does not necessarily cover the entire measured transfer. Functional tests, software-model comparisons, packet trials and the controller-endpoint test each save their raw outputs (JSON, CSV, ping text, Open vSwitch dumps and controller logs) under \code{logs/}.

The final packet run is identified as \code{@@MININET_RUN@@}. Its trial manifest, environment record, and raw outputs are retained with the delivery. Analysis files contain the condition summaries and confidence intervals used in the result tables. Appendix~\ref{app:manual} gives the commands for repeating the tests.

\subsection{Automated Test Suites}
The project has three automated test suites, @@N_ALLT@@ tests in total:
\begin{itemize}
    \item \code{EC499tests/test_suite.py}: @@NTESTS@@ unit and integration tests, run by \code{run_tests.sh} and before every rebuild by \code{reproduce_all.sh}. They cover the network and its target update, the dueling aggregation, the SumTree arithmetic, the endpoint pool, the REST API, link-failure handling in the software model, and the training formulation (terminal transitions, masking of non-existent next-state actions, the projected-utilisation feature, and seeded random-number use). Appendix~\ref{app:test_suite} lists them.
    \item \code{EC499tests/test_e2e_opaque_box.py}: @@N_E2E@@ end-to-end tests that drive the dashboard server through HTTP only, including malformed requests, endpoint failover and checks that the delivered files exist.
    \item \code{EC499tests/test_challenger2_api_ha.py}: @@N_API@@ tests of the REST API and the endpoint-pool state.
\end{itemize}
All three suites pass; two tests of the first suite build Mininet topologies and are skipped in a Python environment without Mininet. In this report ``the @@NTESTS@@ tests'' always means the first suite. The tests check functions, not routing quality, which is measured separately below.

\subsection{Checks Against the Project Objectives}
Table~\ref{tab:claim_evidence} links the implemented functions to the checks and results used to assess them.

\begin{table}[htbp]
\centering
\caption{Project Functions and Supporting Checks}
\label{tab:claim_evidence}
\scriptsize
\begin{tabularx}{\textwidth}{>{\raggedright\arraybackslash\bfseries}p{2.6cm} >{\raggedright\arraybackslash}X >{\raggedright\arraybackslash}p{4.2cm} >{\raggedright\arraybackslash}p{3.4cm}}
\toprule
\textbf{Engineering Claim} & \textbf{Verified Architectural Mechanism} & \textbf{Source File} & \textbf{Empirical Evidence} \\
\midrule
Lower Cost than Classical Routing & Learned path choice with projected-utilization and post-placement-cost state, shared reward & \code{agent/dqn_router.py}, \code{controller/reward.py} & Table~\ref{tab:tournament_results}: mean cost @@DQN_COST@@ vs @@BASE_COST@@ (best classical, @@BASE_NAME@@) and @@OSPF_COST@@ (OSPF) \\
Comparison with Greedy Minimum Cost & Same cost, chosen one flow at a time & \code{controller/state_manager.py} & @@GREEDY_CLAIM@@ \\
Latency and Loss Reduction & Congestion barrier and delay terms in the reward & \code{controller/reward.py} & Mean latency @@DQN_LAT@@~ms vs @@BASE_LAT@@~ms (@@BASE_NAME@@); loss @@DQN_LOSS@@\% vs @@BASE_LOSS@@\% \\
Robustness to Training Seed & Validation-based selection, 5 seeds per configuration & \code{EC499tests/train_multiseed.py} & Table~\ref{tab:multiseed}: @@MS_FAB_BEAT@@ of @@MS_N@@ trained models have lower fabric cost than the best classical method \\
Generalization to Unseen Graphs & Fixed-width path features & \code{EC499tests/evaluate_unseen_topologies.py} & Table~\ref{tab:unseen}: cheaper than every classical method on @@UNSEEN_CLS_WINS@@ of @@UNSEEN_N@@ unseen meshes; Greedy cheapest on @@UNSEEN_GREEDY_WINS@@ \\
Untouched Test Data & Fresh test set fixed before training & \code{EC499tests/evaluate_fresh_test.py} & Table~\ref{tab:fresh_test} \\
$O(\log N)$ Replay Scaling & Complete Binary SumTree Data Structure & \code{agent/prioritized_replay.py} & \code{test_sumtree_arithmetic}: PASS \\
Endpoint switch-over & Local change of the active endpoint & \code{controller/ha_controller_pool.py} & Measured local bookkeeping: \textbf{@@HA_PROMO@@ ms} \\
Client HTTP Recovery & Client retry on the standby endpoint & \code{controller/ha_controller_pool.py} & Measured HTTP recovery: \textbf{@@HA_RECOVERY@@ ms} \\
Automated Verification & Unit, integration, end-to-end and API tests & \code{EC499tests/} & @@NTESTS@@ + @@N_E2E@@ + @@N_API@@ = @@N_ALLT@@ tests pass (two Mininet-only tests are skipped where Mininet is not installed) \\
\bottomrule
\end{tabularx}
\end{table}

% ----------------------------------------------------------------------------
% 4.4 RESULTS AND DISCUSSION
% ----------------------------------------------------------------------------
\section{Results and Discussion}
\label{sec:results}

\paragraph{Naming.} Three versions of the routing agent are evaluated. \textbf{D3QN (base)} is the dueling double DQN described in Section~\ref{sec:design}; every part of this section except Sections~\ref{sec:mininet_final}, \ref{sec:v4} and~\ref{sec:final_existing} evaluates it, and there it is simply called D3QN. The final \textbf{D3QN} adds a learned correction taught by a look-ahead planner on top of the same network architecture (Section~\ref{sec:v4}); \textbf{D3QN (round 1)} is its first version, trained on part of the teacher data and replaced by the final model on validation score. Section~\ref{sec:final_existing} compares the final and base models on all the earlier test sets.

\subsection{Final Software-Model Routing Comparison}
Table~\ref{tab:tournament_results} gives the closed-loop tournament of Section~\ref{sec:benchmark_protocol} on the five reference fabrics for the deployed model ($\gamma=@@DEPLOYED_GAMMA@@$, selected on the validation workload). All seven algorithms route the identical flow sequence, and every value is computed after the flow is placed.

@@TOURNAMENT_TABLE@@


Key observations:
\begin{itemize}
    \item \textbf{Composite objective against classical routing.} Averaged over the five fabrics, D3QN has a lower routing cost than every classical method (@@DQN_COST@@ versus @@BASE_COST@@ for the strongest of them, @@BASE_NAME@@, and @@OSPF_COST@@ for OSPF). @@PER_FABRIC_TEXT@@ @@RATIO_TEXT@@
    \item \textbf{Against Greedy minimum cost.} @@GREEDY_SENTENCE@@ This is expected once the state contains the post-placement cost of every candidate (Section~\ref{sec:state_space}): with $\gamma=0$ the ideal policy is exactly Greedy, so the network can at best reproduce it, and in practice it makes some choices that Greedy would not. The learned policy is therefore best described as a fast learned approximation of one-step cost minimisation, not as an improvement on it.
    \item \textbf{Latency and loss.} Mean delay is @@DQN_LAT@@~ms versus @@BASE_LAT@@~ms (@@BASE_NAME@@) and @@OSPF_LAT@@~ms (OSPF); mean estimated loss is @@DQN_LOSS@@\% versus @@BASE_LOSS@@\% and @@OSPF_LOSS@@\%.
    \item @@SECONDARY_TEXT@@
    \item @@STATIC_TEXT@@
\end{itemize}

\paragraph{Tail delay.} In the tournament data the 99th-percentile per-flow delay is @@P99_DQN@@~ms for D3QN, @@P99_BASE@@~ms for @@BASE_NAME@@ and @@P99_OSPF@@~ms for OSPF (queue model, test workload only).

@@MININET_SECTION@@


\subsection{Model-Seed and Workload Checks}
\label{sec:multiseed_anova}
\paragraph{Training seeds and discount factor.} Five models were trained for each of $\gamma=0$ (myopic placement) and $\gamma=0.9$ (accounting for later flows), each with @@EPISODES@@ episodes of @@FLOWS@@ flows. Table~\ref{tab:multiseed} reports their test results. @@MULTISEED_TEXT@@ The deployed checkpoint is the run with the best \emph{validation} score ($\gamma=@@DEPLOYED_GAMMA@@$, seed @@DEPLOYED_SEED@@).

@@MULTISEED_TABLE@@

Figure~\ref{fig:training_convergence} shows the training curves of the deployed run.

\begin{figure}[htbp]
\centering
\includegraphics[width=0.80\textwidth]{dqn_te_training_convergence.png}
\caption{Training curves of the deployed run: episode return, Double-DQN loss, bottleneck utilization of the chosen path versus the shortest path, and delay/jitter/loss.}
\label{fig:training_convergence}
\end{figure}

\paragraph{Workload seeds.} @@WORKLOAD_TEXT@@


\paragraph{Variance components.} @@VARIANCE_TEXT@@

\subsection{Checks of Policy Mode and Network Components}
Two software-model comparisons check the effect of policy mode and of individual learning components:

\paragraph{1. Pure versus safety-gated policy.}
Pure D3QN is compared with the heuristic \code{safety} mode in \code{controller/policy_selector.py}. Safety mode normalizes Q-values and subtracts a cost based on projected utilization above 70\%, delay, loss, and hops; it is not a hard capacity guarantee. @@POLICY_TEXT@@ All other results in this chapter use pure mode.

\paragraph{2. Component ablation.} Four variants are compared: (i) Plain DQN (a local single-stream, uniform-replay baseline), (ii) Double DQN without dueling, (iii) Dueling Double DQN without PER, and (iv) Full D3QN with Prioritized Experience Replay. 


Each variant was trained with the same sequential trainer and evaluated on 5 workload seeds $\times$ 5 fabrics (\code{ablation_study_results.json}):

@@ABLATION_TABLE@@

@@ABLATION_TEXT@@

\paragraph{3. Reward sensitivity with retraining.}
The congestion barrier has two free parameters, the threshold $\theta$ and the congestion weight $w_C$. Nine agents were retrained from scratch on a $3\times3$ grid ($\theta\in\{0.6,0.7,0.8\}$, $w_C\in\{0.5,1,2\}$, all other weights at their defaults) and evaluated on the same 5 workload seeds $\times$ 5 fabrics with the \emph{default} routing cost, so every setting is judged on one objective (\code{reward_sensitivity_retraining_results.json}, Figure~\ref{fig:reward_sensitivity}). @@SENSITIVITY_TEXT@@

\begin{figure}[htbp]
\centering
\includegraphics[width=\textwidth]{reward_sensitivity_multiseed_surface.png}
\caption{Reward sensitivity after retraining: routing cost, mean latency and loss for each barrier threshold $\theta$ and congestion weight $w_C$ (one training seed per setting).}
\label{fig:reward_sensitivity}
\end{figure}

\paragraph{4. Static stress scenarios.} Two open-loop scenarios on the five fabrics (cores held at 95\% load, and 500 simultaneous flows) compare D3QN with Dijkstra SPF only (\code{stress_test_load_balancing.py}, \code{stress_test_blind_topologies.py}). D3QN moves traffic off the saturated cores, but any load-aware policy does the same here, so these are sanity checks, not evidence against load-aware heuristics.

\subsection{Generalization to Unseen Random Topologies}
The deployed model was evaluated without any retraining on @@UNSEEN_N@@ random connected meshes of 10--20 nodes whose topology seeds are disjoint from the meshes used in training (\code{EC499tests/evaluate_unseen_topologies.py}). The closed-loop protocol is identical to Table~\ref{tab:tournament_results}, against all six baselines.

@@UNSEEN_TABLE@@

D3QN is cheaper than every classical method on @@UNSEEN_CLS_WINS@@ of the @@UNSEEN_N@@ graphs and has the lowest cost of all seven algorithms on @@UNSEEN_WINS@@; Greedy is cheapest on @@UNSEEN_GREEDY_WINS@@. @@UNSEEN_MEAN_TEXT@@ The graphs come from the same random-graph family as part of the training data, so this shows generalization to unseen \emph{instances}; it does not establish transfer to arbitrary network classes or sizes.

@@HELDOUT_TEXT@@



@@HEAVY_SECTION@@

@@FRESH_SECTION@@

@@FORESIGHT_SECTION@@

@@V4_SECTION@@

@@FINAL_EXISTING_SECTION@@

@@BUSINESS_SECTION@@

\subsection{Peak Utilisation Compared with a MILP Optimum}
\label{sec:milp}
This comparison answers a narrower question than the rest of the chapter: how close does each policy come to the lowest possible \emph{peak} link utilisation? For 20 flows placed at once on each fabric, the unsplittable multi-commodity flow problem over the same candidate paths was solved exactly as a mixed-integer linear program with HiGHS (\code{scipy.optimize.milp}, \code{experiment_phase1_suite.py}):
\begin{align}
\min_{\alpha, \mathbf{x}} \quad & \alpha \notag \\
\text{subject to} \quad & \sum_{p \in \mathcal{P}_k} x_{k, p} = 1 \quad \forall k \in \mathcal{K} \label{eq:milp_choice} \\
& \sum_{k \in \mathcal{K}} \sum_{p \in \mathcal{P}_k : e \in p} d_k x_{k, p} \le \alpha \cdot C_e \quad \forall e \in E \label{eq:milp_cap} \\
& x_{k, p} \in \{0, 1\}, \quad 0 \le \alpha \le 5, \notag
\end{align}
where $d_k$ is the demand of flow $k$, $\mathcal{P}_k$ its candidate paths and $C_e$ the capacity of link $e$. Constraint~(\ref{eq:milp_choice}) puts each flow on exactly one path, and $\alpha^*$ is the smallest achievable peak utilisation. A solution is used only if the solver reports optimality (status~0).

@@ORACLE_TABLE@@

\textbf{How to read Table~\ref{tab:oracle}.} The percentage in brackets is how far a policy's peak utilisation is above $\alpha^*$. It is \emph{not} an optimality gap for D3QN: D3QN minimises the composite cost of Equation~(\ref{eq:reward_full}), in which peak utilisation is only one term next to delay, jitter, loss and hops, and it routes flows one at a time as they arrive, whereas the MILP sees all 20 flows at once and optimises peak utilisation alone. A policy can therefore have a large excess here and still a low routing cost. @@ORACLE_TEXT@@ The table shows that D3QN does not minimise peak utilisation; it does not show how far D3QN is from the best achievable routing cost, which was not computed. HiGHS needed @@ORACLE_TIME@@~ms per instance, against well under a millisecond per D3QN decision.

\subsection{Dashboard and Controller-Endpoint Recovery}
\label{sec:ha_results}
Figure~\ref{fig:ha_dashboard} shows the web dashboard with the topology, link rates, routing decisions and endpoint status.

\begin{figure}[htbp]
\centering
\includegraphics[width=0.85\textwidth]{dashboard_upper_panoramic.png}
\caption{The web dashboard.}
\label{fig:ha_dashboard}
\end{figure}

The endpoint list of Section~\ref{sec:ha_design} was tested by stopping the active controller process while a client sent REST requests, all on one host. Changing the active endpoint in the local list took \textbf{@@HA_PROMO@@~ms} (mean of @@HA_PROMO_N@@ trials; this is only the bookkeeping inside the pool), and the client's request succeeded on the standby after \textbf{@@HA_RECOVERY@@~ms}. In one saved cascaded run (\code{logs/ha_controller_failover_results.json}) the client recovered after @@HA_RECOVERY@@~ms when the primary stopped and after @@HA_RECOVERY2@@~ms when the first standby then stopped. These numbers describe an HTTP retry against local processes. Packet forwarding during the failure, OpenFlow reconnection, and the behaviour when every controller is down were not measured; Open vSwitch keeps its installed flow entries in \code{fail_mode=secure}, so existing flows may continue, but this was not tested.

\subsection{Limitations of the Evaluation}
\label{sec:eval_limits}
\begin{itemize}
    \item \textbf{Small practical gain.} The best result for the final D3QN is about 4\% lower cost than Greedy under heavy load, on fabrics whose core is already congested; under standard load it ties with Greedy, and in Mininet it loses clearly on the Tree. A plain Greedy rule gives nearly the same benefit with no training, so the extra complexity is justified only for networks like those the model was trained on.
    \item \textbf{Mininet procedure.} The background stream is started before the warm-up and ping and runs for a fixed time, so it can end before the measured iperf transfer does; the trials therefore do not hold the background load constant during every measurement. There are only 10 repeats per condition, all on one virtual machine, and TCP retransmissions were not recorded, so ICMP echo loss is only a reachability check. The intervals are exploratory and not corrected for multiple comparisons.
    \item \textbf{Modelled metrics.} In the software model, delay and loss come from an M/M/1/K queue model and jitter from a heuristic; they are not packet measurements.
    \item \textbf{Failure handling.} The fast-failover group protects only the first link of a flow, in the forward direction, and the controller has no handler for removed links (Section~\ref{sec:failover_test}); the select (WCMP) group is not used by the live controller and was not tested. The controller-endpoint test covers HTTP retry between processes on one host only.
    \item \textbf{Operating limits.} One decision takes 0.216--0.279~ms on the test CPU, but link loads are polled every 1--3~s, so the state can be up to one polling interval old. The model was trained offline for @@DECISIONS@@ decisions (@@TRAIN_TIME@@~s); training it on live traffic would route badly while it explores. Per-flow rules use switch table entries, which are limited on hardware switches.
    \item \textbf{Scope.} Five model fabrics, @@UNSEEN_N@@ unseen random meshes per test set and two Mininet topologies (@@MININET_VERSION@@ in the first run). The results do not establish behaviour on other network classes, on hardware or in production.
\end{itemize}
\subsection{Chapter Summary}
\begin{itemize}
    \item D3QN (base) has a lower mean routing cost than every classical method on the reference fabrics (@@DQN_COST@@ against @@BASE_COST@@ for @@BASE_NAME@@) and on unseen meshes, but it is level with the Greedy minimum-cost rule: dearer on the original test set, cheaper on the fresh one (Section~\ref{sec:fresh_test}).
    \item Perfect knowledge of future flows would beat Greedy by 5--8\%, and a slow sampled-future planner beats it on development data (Section~\ref{sec:foresight}).
    \item The final D3QN, taught by that planner, beats Greedy under heavy load on its own untouched test and ties under standard load (Section~\ref{sec:v4}); in Mininet it is close to Greedy on the Fat-Tree and clearly worse on the Tree (Section~\ref{sec:mininet_final}).
    \item The evaluation is limited to a queue model and one emulated testbed (Section~\ref{sec:eval_limits}).
\end{itemize}
'''

# ---------------------------------------------------------------------------
# Fill every number from the saved artifacts (see results_data.py).
# ---------------------------------------------------------------------------
import results_data as _rd

_K = _rd.key_numbers()


def _f(x, nd=2):
    return f"{x:.{nd}f}"


def _workload_text():
    wb = _rd.workload_bootstrap()
    if not wb:
        return "Workload-seed results are not available; run \\code{EC499tests/evaluate_multiseed.py}."

    def _ci(e, nd=2):
        return f"[{_f(e['ci95_low'], nd)}, {_f(e['ci95_high'], nd)}]"

    def _verdict(e):
        return ('interval favours D3QN' if e['ci95_low'] > 0 else
                'interval favours the baseline' if e['ci95_high'] < 0 else 'interval includes zero')

    cost = []
    for base in ('Greedy (Min Cost)', 'WSP (Widest Path)', 'LLR (Least Loaded)', 'ECMP', 'OSPF (RFC 2328)'):
        e = wb['effects'].get(base, {}).get('routing_cost')
        if e:
            cost.append(f"{base}: {_f(e['mean_improvement'])} (95\\% CI {_ci(e)}, D3QN cheaper in "
                        f"{_f(e['win_rate_pct'], 0)}\\% of pairs; {_verdict(e)})")
    lat = []
    for base in ('WSP (Widest Path)', 'LLR (Least Loaded)', 'OSPF (RFC 2328)'):
        e = wb['effects'].get(base, {}).get('latency_ms')
        if e:
            lat.append(f"{base}: {_f(e['mean_improvement'], 1)}~ms (CI {_ci(e, 1)})")
    g = wb['effects'].get('Greedy (Min Cost)', {}).get('routing_cost')
    w = wb['effects'].get('WSP (Widest Path)', {}).get('routing_cost')
    reading = ""
    if g and w:
        reading = (" Read together: the gap to Greedy is small and its confidence interval contains zero, so the two "
                   "cannot be told apart on cost, although Greedy is cheaper in most individual pairs; the average "
                   "advantage over WSP is large but rests on a minority of seed--fabric pairs "
                   f"(D3QN cheaper in {_f(w['win_rate_pct'], 0)}\\%), so its interval "
                   + ("excludes zero only narrowly." if w['ci95_low'] > 0 else "reaches zero.")
                   + " The intervals exclude zero in D3QN's favour only against "
                   + _join([b.split(' (')[0] for b, v in wb['effects'].items()
                            if v.get('routing_cost', {}).get('ci95_low', -1) > 0]) + ".")
    return (f"Re-running the tournament on five workload seeds gives {wb['n']} paired seed--fabric observations "
            "per baseline (\\code{EC499tests/evaluate_multiseed.py}, two-way cluster bootstrap, 10,000 resamples). "
            "Paired differences in mean routing cost (baseline minus D3QN, so positive values favour D3QN) are: "
            + '; '.join(cost) + "." + reading +
            " Paired differences in mean delay are " + '; '.join(lat) +
            ".")


def _consistency_sentence():
    wb = _rd.workload_bootstrap()
    if not wb:
        return ""
    clear = [b.split(' (')[0] for b, v in wb['effects'].items() if v.get('routing_cost', {}).get('ci95_low', -1) > 0]
    unclear = [b.split(' (')[0] for b, v in wb['effects'].items()
               if 'routing_cost' in v and v['routing_cost']['ci95_low'] <= 0 <= v['routing_cost']['ci95_high']]
    return (f"over {wb['n']} paired seed--fabric cases, however, the cost advantage is reliable only against "
            f"{_join(clear)}, while the intervals against {_join(unclear)} include zero.")


def _variance_text():
    vd = _rd.variance_decomposition()
    if not vd:
        return "Variance components are not available; run the experiment suite."
    b = vd['bottleneck_util']
    l = vd['mean_latency_ms']
    return (f"Across 5 independently trained models $\\times$ 5 workload seeds $\\times$ 5 fabrics (125 cases, "
            "\\code{multiple_model_seeds_results.json}), the descriptive variance decomposition attributes "
            f"{_f(b['topology_pct'], 1)}\\% of the variance in peak utilization to the fabric, "
            f"{_f(b['model_seed_pct'], 2)}\\% to the training seed and {_f(b['workload_seed_pct'], 2)}\\% to the "
            f"workload seed (latency: {_f(l['topology_pct'], 1)}\\%, {_f(l['model_seed_pct'], 2)}\\%, "
            f"{_f(l['workload_seed_pct'], 2)}\\%). Interactions are absorbed in the residual and no significance "
            "test is implied.")


def _policy_text():
    wb = _rd.workload_bootstrap()
    if not wb:
        return ""
    pm = wb['policy_mode']
    return (f"Over the same 25 paired cases, safety mode changes mean delay from {_f(pm['latency_ms']['pure_mean'], 1)} "
            f"to {_f(pm['latency_ms']['safety_mean'], 1)}~ms and estimated loss from "
            f"{_f(pm['packet_loss_pct']['pure_mean'], 2)}\\% to {_f(pm['packet_loss_pct']['safety_mean'], 2)}\\%, "
            f"at a decision-time cost of {_f(-pm['decision_time_ms']['safety_improvement'], 3)}~ms.")


_ABL_NAMES = {'plain_dqn': 'Plain DQN (single target, uniform replay)',
              'double_dqn_no_dueling': 'Double DQN (no dueling)',
              'dueling_double_dqn_no_per': 'Dueling Double DQN (uniform replay)',
              'full_d3qn': 'Full D3QN (dueling, double, PER)'}


def _ablation_table():
    ab = _rd.ablation()
    if not ab:
        return "Ablation results are not available; run the experiment suite."
    rows = []
    for k, name in _ABL_NAMES.items():
        if k not in ab:
            continue
        sm = ab[k]
        cost = sm.get('routing_cost', {}).get('mean')
        cost_txt = _f(cost, 2) if cost is not None else '--'
        rows.append(f"{name} & {cost_txt} & {_f(sm['bottleneck_util']['mean'], 1)} & "
                    f"{_f(sm['mean_latency_ms']['mean'], 1)} & {_f(sm['packet_loss_pct']['mean'], 2)} \\\\")
    ref = _rd.baseline_reference()
    if ref:
        for a in ('WSP (Widest Path)', 'LLR (Least Loaded)'):
            rows.append(f"\\textit{{Reference: {a}}} & {_f(ref[a], 2)} & -- & -- & -- \\\\")
    return ("\\begin{table}[htbp]\n\\centering\n\\caption{Component ablation (means over 5 workload seeds $\\times$ 5 "
            "fabrics; peak utilization is network-wide).}\n\\label{tab:ablation}\n\\scriptsize\n"
            "\\begin{tabularx}{\\textwidth}{X c c c c}\n\\toprule\n\\textbf{Variant} & \\textbf{Cost} & "
            "\\textbf{Peak util. (\\%)} & \\textbf{Latency (ms)} & \\textbf{Loss (\\%)} \\\\\n\\midrule\n"
            + '\n'.join(rows) + "\n\\bottomrule\n\\end{tabularx}\n\\end{table}\n")


def _ablation_text():
    ab = _rd.ablation()
    if not ab or 'full_d3qn' not in ab:
        return ""
    d = _rd._exp('ablation_study_results.json')
    boots = d.get('paired_bootstrap_against_full_d3qn', {})
    has_cost = all('routing_cost' in ab[k] for k in ab)
    metric = 'routing_cost' if has_cost else 'mean_latency_ms'
    best = min(ab, key=lambda k: ab[k][metric]['mean'])
    better, worse, unclear = [], [], []
    for k, b in boots.items():
        ci = b.get(metric)
        if not ci:
            continue
        # positive difference = full D3QN better (lower is better for both metrics used here)
        (better if ci['ci95_low'] > 0 else worse if ci['ci95_high'] < 0 else unclear).append(_ABL_NAMES.get(k, k))
    label = 'routing cost' if has_cost else 'mean delay'
    parts = [f"All four variants are trained with the same procedure as the deployed model (1,000 episodes, "
             f"best-validation checkpoint). The lowest mean {label} is obtained by the {_ABL_NAMES.get(best, best)} "
             f"variant."]
    if better:
        parts.append(f"The paired 95\\% bootstrap interval shows the full D3QN to be cheaper than {', '.join(better)}.")
    if worse:
        parts.append(f"It is more expensive than {', '.join(worse)}, so that component does not help in this setting.")
    if unclear:
        parts.append(f"The interval includes zero for {', '.join(unclear)}: with one training seed per variant, "
                     "that difference is not resolved here (see the multi-seed repeat below).")
    ref = _rd.baseline_reference()
    if ref:
        wsp = ref['WSP (Widest Path)']
        beat = [_ABL_NAMES.get(k, k) for k in ab if ab[k].get('routing_cost', {}).get('mean', float('inf')) < wsp]
        parts.append(f"On the same 25 instances the strongest baseline, WSP, costs {_f(wsp)}; "
                     f"{len(beat)} of the {len(ab)} variants are cheaper than it.")
    parts.append(_multiseed_ablation_text())
    return ' '.join(parts)


def _multiseed_ablation_text():
    d = _rd.multiseed_ablation()
    if not d:
        return ""
    vs = d['variant_summaries']
    names = {'plain_dqn': 'plain DQN', 'double_dqn': 'double DQN', 'dueling_ddqn': 'dueling DDQN',
             'full_d3qn': 'full D3QN'}
    n = len(d['metadata']['training_seeds'])
    costs = ', '.join(f"{names.get(k, k)} {_f(v['routing_cost']['inter_seed_mean'])} $\\pm$ "
                      f"{_f(v['routing_cost']['inter_seed_std'])}" for k, v in vs.items())
    txt = (f"To separate training noise from the components, the ablation was repeated with {n} training seeds per "
           f"variant ({n * len(vs)} models, \\code{{multiseed\\_ablation\\_study\\_results.json}}). Mean cost "
           f"($\\pm$ standard deviation across training seeds): {costs}. ")
    effects = []
    for comp, label in (('full_d3qn_vs_plain_dqn', 'full D3QN versus plain DQN'),
                        ('full_d3qn_vs_double_dqn', 'full D3QN versus double DQN'),
                        ('full_d3qn_vs_dueling_ddqn', 'PER (full D3QN versus dueling DDQN)')):
        e = d['three_way_bootstrap_paired_effects'].get(comp, {}).get('routing_cost')
        if not e:
            continue
        verdict = ('favours the full model' if e['ci95_low'] > 0 else
                   'favours the simpler variant' if e['ci95_high'] < 0 else 'includes zero')
        effects.append(f"{label}: {_f(e['point_estimate'])} [{_f(e['ci95_low'])}, {_f(e['ci95_high'])}], which "
                       f"{verdict}")
    if effects:
        txt += ("Three-way cluster-bootstrap 95\\% intervals of the cost reduction (positive = first variant "
                "cheaper): " + '; '.join(effects) + ".")
    return txt


def _heldout_text():
    ho = _rd.held_out()
    if not ho:
        return ""
    b = ho['bottleneck_util']
    l = ho['mean_latency_ms']
    txt = ("A stricter test trains a model only on synthetic random graphs and selects its checkpoint on validation "
           "meshes only, so the five reference fabrics are never seen, and then evaluates it on those fabrics "
           "(\\code{held_out_topologies_results.json}). ")
    if 'routing_cost' in ho:
        c = ho['routing_cost']
        txt += (f"Its mean routing cost is {_f(c['held_out_mean'])} versus {_f(c['in_curriculum_mean'])} for the "
                f"same configuration trained with the fabrics (paired-bootstrap 95\\% CI of the difference "
                f"[{_f(c['paired_bootstrap']['ci95_low'])}, {_f(c['paired_bootstrap']['ci95_high'])}]). ")
        ref = _rd.baseline_reference()
        if ref:
            wsp = ref['WSP (Widest Path)']
            rel = "lower" if c['held_out_mean'] < wsp else "higher"
            txt += (f"WSP costs {_f(wsp)} on the same instances, so the held-out model's mean cost is {rel} than "
                    "WSP's although it has never seen these topologies")
            d = _rd._exp('held_out_topologies_results.json')
            r = _rd._exp('baseline_reference_results.json')
            if d and r and d['metadata']['evaluated_topologies'] == r['metadata']['topologies']:
                import numpy as _np
                ho = _np.mean(_np.array(d['held_out_raw']['routing_cost']), axis=0)
                wp = _np.mean(_np.array(r['routing_cost_matrix']['WSP (Widest Path)']), axis=0)
                txt += (f"; per fabric it is cheaper than WSP on {int((ho < wp).sum())} of {len(ho)}, so that mean is "
                        "driven by the high-cost Tree fabric")
            txt += ". "
    txt += (f"Its mean peak utilization is {_f(b['held_out_mean'], 1)}\\% versus {_f(b['in_curriculum_mean'], 1)}\\%, "
            f"and its mean delay {_f(l['held_out_mean'], 1)} versus {_f(l['in_curriculum_mean'], 1)}~ms.")
    return txt


def _sensitivity_text():
    rs = _rd.reward_sensitivity()
    if not rs:
        return "The sweep results are not available; run experiment 5 of the suite."
    costs = {k: v['metrics']['routing_cost_mean'] for k, v in rs.items() if 'routing_cost_mean' in v.get('metrics', {})}
    if not costs:
        return ""
    best = min(costs, key=lambda k: costs[k])
    default = 'theta_0.7_wcong_1.0'
    b = rs[best]
    txt = (f"The lowest cost, {_f(costs[best])}, is obtained with $\\theta={b['theta_congestion']}$ and "
           f"$w_C={b['w_congestion']}$; across the grid the cost ranges from {_f(min(costs.values()))} to "
           f"{_f(max(costs.values()))}. ")
    if default in costs:
        if best == default:
            txt += "The default setting ($\\theta=0.7$, $w_C=1$) is the best of the grid. "
        else:
            txt += (f"The default setting ($\\theta=0.7$, $w_C=1$) costs {_f(costs[default])}. The defaults were fixed "
                    "before this sweep and were not changed afterwards, because choosing them from these test-seed "
                    "results would bias the main comparison. ")
    ms = _rd.multiseed_sweep()
    if ms:
        means = {k: v['routing_cost']['mean'] for k, v in ms.items()}
        sds = [v['routing_cost']['std'] for v in ms.values()]
        mb = min(means, key=lambda k: means[k])
        n = len(next(iter(ms.values()))['seeds_evaluated'])
        txt += (f"Repeating the sweep with {n} training seeds per setting ({n * len(ms)} models), the mean cost ranges "
                f"from {_f(min(means.values()))} to {_f(max(means.values()))}, with a seed-to-seed standard deviation "
                f"of {_f(min(sds))}--{_f(max(sds))} within a setting; the lowest mean is at $\\theta="
                f"{ms[mb]['theta_congestion']}$, $w_C={ms[mb]['w_congestion']}$"
                + (f", and the default setting averages {_f(means[default])}." if default in means else "."))
        spread = max(means.values()) - min(means.values())
        txt += (" The differences between settings are of the same order as the variation between training seeds "
                "(no setting is clearly better), so within the tested range the result is not sensitive to these two "
                "parameters."
                if spread < 2 * max(sds) else
                " Some settings differ by more than the seed-to-seed variation.")
    else:
        txt += ("With a single training seed per setting, part of the spread reflects training variability rather "
                "than the reward parameters themselves.")
    return txt


def _secondary_text():
    """Secondary metrics of D3QN against the strongest baseline, stated from the data."""
    base = _K['best_baseline']
    pairs = [('bottleneck utilization', _K['dqn_util'], _K['base_util'], True, 1, '\\%'),
             ('jitter', _K['dqn_jit'], _K['base_jit'], True, 2, '~ms'),
             ("Jain's fairness index", _K['dqn_jain'], _K['base_jain'], False, 3, '')]
    better, worse = [], []
    for name, d, b, low, nd, unit in pairs:
        item = f"{name} {_f(d, nd)}{unit} versus {_f(b, nd)}{unit}"
        ((better if (d < b) == low else worse) if d != b else worse).append(item)
    txt = "\\textbf{Secondary metrics.} Against " + base + ", D3QN"
    if better:
        txt += " is better on " + "; ".join(better)
    if worse:
        txt += (" and" if better else "") + " is worse on " + "; ".join(worse)
    txt += (". Widest-path and least-loaded routing directly target the instantaneous bottleneck and load spread, "
            "so the margins on these single statistics are small; D3QN's advantage is in the combined objective, "
            "chiefly delay and loss.")
    return txt


def _static_text():
    """Where OSPF / Dijkstra SPF have the highest delay, counted per fabric."""
    t = _rd.TOURNAMENT
    static = ('OSPF (RFC 2328)', 'Dijkstra SPF')
    n = len(t['topologies'])
    def worst(m, i):
        return max(t[m], key=lambda a: t[m][a][i])
    worst_lat = sum(worst('latency_ms', i) in static for i in range(n))
    worst_loss = sum(worst('packet_loss_pct', i) in static for i in range(n))
    exceptions = sorted({f"{_rd._short(t['topologies'][i])} ({worst(m, i).split(' (')[0]})"
                         for m in ('latency_ms', 'packet_loss_pct') for i in range(n) if worst(m, i) not in static})
    txt = ("\\textbf{Static protocols.} OSPF and Dijkstra SPF ignore load and keep using the jammed core. One of "
           f"them has the highest delay on {worst_lat} of {n} fabrics and the highest loss on {worst_loss} of {n}")
    if exceptions:
        ex = {}
        for e in exceptions:
            topo, algo = e[:-1].split(' (')
            ex.setdefault(algo, []).append(topo)
        txt += "; " + "; ".join(f"on {_join(sorted(set(v)))} the worst is {k}" for k, v in ex.items())
    return txt + "."


_MN_TOPO = {'fattree': 'Fat-Tree', 'tree': 'Tree'}
_MN_POL = {'d3qn': 'D3QN', 'greedy': 'Greedy', 'llr': 'LLR', 'spf': 'SPF'}
_MN_POL_LONG = {'d3qn': 'D3QN', 'greedy': 'greedy minimum cost', 'llr': 'least-loaded LLR', 'spf': 'hop-count SPF'}
_NUM = {2: 'two', 3: 'three', 4: 'four', 5: 'five'}


def _join(items):
    items = list(items)
    return items[0] if len(items) == 1 else ', '.join(items[:-1]) + ' and ' + items[-1]


def _mn_cell(m, nd):
    if not m or m.get('mean') is None:
        return '---'
    ci = m.get('bootstrap_95_ci')
    return f"{m['mean']:.{nd}f}" + (f" $[{ci[0]:.{nd}f},{ci[1]:.{nd}f}]$" if ci else '')



def _mininet_demand_note():
    """Factual comparison of the packet-test load with the load the evaluated controller was built for."""
    import os
    import re
    trials = _rd._exp('mininet_measured_trials.json') or {}
    rows, env = trials.get('trials', []), trials.get('environment', {})
    udp = sorted({t['offered_rate_mbps'] for t in rows if t.get('protocol') == 'udp' and t.get('offered_rate_mbps')})
    bg = sorted({t['background_rate_mbps'] for t in rows if t.get('background_rate_mbps')})
    if not udp:
        return ''
    load = (r"The UDP trials offer " + '/'.join(f"{v:g}" for v in udp) + r"~Mbps per flow on top of a "
            + '/'.join(f"{v:g}" for v in bg) + r"~Mbps background stream, over links of 30--100~Mbps. ")
    if env.get('flow_reroute_enabled'):
        return (r"\paragraph{Flow size and re-optimisation.} " + load
                + r"In this run every policy re-decided each flow once its measured rate was known "
                  r"(Section~\ref{sec:reroute}), and the deployed model was trained with flows up to 80~Mbps.")
    cfg = open(os.path.join(_rd.PROJECT, 'config.py'), encoding='utf-8').read()
    default_rate = float(re.search(r'"SDN_DEFAULT_FLOW_RATE_MBPS", ([\d.]+)', cfg).group(1))
    return (r"\paragraph{Load outside the training range.} " + load
            + r"The model evaluated in this run was trained on flows of 1.5--20~Mbps, and the controller did not "
              r"revisit a path after the first packet, so the demand feature used the configured default of "
            + f"{default_rate:g}" + r"~Mbps. The learned policy was therefore operating outside its training "
              r"distribution, which is consistent with least-loaded routing doing better under UDP load. Heavier "
              r"training flows and measured-rate re-optimisation (Section~\ref{sec:reroute}) address this.")


def _mininet_section():
    mn = _rd.mininet()
    if not mn:
        return (r"\subsection{Packet-Level Mininet Trials}\label{sec:mininet_eval}" "\n"
                "No packet-level analysis is available; run the Mininet experiment (Appendix) to produce it.")
    a, env = mn['analysis'], mn['environment']
    rows = sorted(a['summaries'], key=lambda r: (r['topology'], r['protocol'], r['policy']))
    n = a['successful_trials']
    pols = [x for x in ('d3qn', 'greedy', 'llr', 'spf') if any(r['policy'] == x for r in rows)]
    model_note = (r"These trials were run with \textbf{D3QN (base)}, the model of Table~\ref{tab:tournament_results} "
                  "(the model SHA-256 recorded by the run matches \\code{models/dqn_router.pth}); the final model was run "
                  "later in a separate 200-trial matrix (Section~\\ref{sec:mininet_final})."
                  if mn['current_model'] else
                  r"\textbf{These trials were run with a previous model version}; they validate the controller and "
                  "forwarding pipeline but are not a measurement of the model in Table~\\ref{tab:tournament_results}, "
                  "and should be repeated with the current checkpoint.")
    t1 = '\n'.join(f"{_MN_TOPO.get(r['topology'], r['topology'])} & {r['protocol'].upper()} & {_MN_POL.get(r['policy'], r['policy'])} & "
                   f"{_mn_cell(r['throughput_mbps'], 2)} & {_mn_cell(r['loss_pct'], 2)} \\\\" for r in rows)
    t2 = '\n'.join(f"{_MN_TOPO.get(r['topology'], r['topology'])} & {r['protocol'].upper()} & {_MN_POL.get(r['policy'], r['policy'])} & "
                   f"{_mn_cell(r['rtt_avg_ms'], 2)} & {_mn_cell(r['packet_loss_pct'], 0)} & "
                   f"{_mn_cell(r['controller_decision_mean_ms'], 3)} \\\\" for r in rows)
    findings = []
    for topo in ('fattree', 'tree'):
        for proto in ('tcp', 'udp'):
            parts = []
            for c in a['paired_comparisons']:
                if c['topology'] != topo or c['protocol'] != proto:
                    continue
                base = _MN_POL[c['comparison'].split('_vs_')[1]]
                for metric, label, unit in (('throughput_mbps', 'throughput', ' Mbps'), ('loss_pct', 'UDP datagram loss', ' points')):
                    e = c.get(metric) or {}
                    if e.get('mean_improvement') is None or not e.get('bootstrap_95_ci'):
                        continue
                    lo, hi = e['bootstrap_95_ci']
                    verdict = ('D3QN better' if lo > 0 else f'{base} better' if hi < 0 else 'no clear difference')
                    parts.append(f"vs {base} {label} {e['mean_improvement']:+.2f}{unit} [{lo:.2f}, {hi:.2f}] ({verdict})")
            if parts:
                findings.append(f"\\item \\textbf{{{_MN_TOPO[topo]} {proto.upper()}:}} " + '; '.join(parts) + '.')
    dq = [r['controller_decision_mean_ms']['mean'] for r in rows if r['policy'] == 'd3qn' and r['controller_decision_mean_ms'].get('mean') is not None]
    other = [r['controller_decision_mean_ms']['mean'] for r in rows if r['policy'] != 'd3qn' and r['controller_decision_mean_ms'].get('mean') is not None]
    if dq and other:
        findings.append(f"\\item \\textbf{{Controller overhead:}} D3QN decisions average {min(dq):.2f}--{max(dq):.2f}~ms versus "
                        f"{min(other):.3f}--{max(other):.3f}~ms for " + _join(sorted({_MN_POL[r['policy']] for r in rows if r['policy'] != 'd3qn'})) + ".")
    return (r"""\subsection{Packet-Level Mininet Trials}
\label{sec:mininet_eval}
A """ + str(n) + r"""-trial packet test was run in Linux network namespaces with Mininet and Open vSwitch (OpenFlow 1.3), using \code{EC499tests/reproduce_mininet_packet_experiment.py} (run \code{""" + str(a.get('source_run_id')) + r"""}). """ + model_note + r"""

The design crosses two topologies (Fat-Tree and Tree with bypass links), two protocols (TCP and UDP constant-bit-rate), """ + _NUM.get(len(pols), str(len(pols))) + r""" routing policies (""" + _join([_MN_POL_LONG[x] for x in pols]) + r""") and 10 replicates in randomized order. Each trial records \code{iperf} throughput, UDP datagram loss, ICMP round-trip time and echo loss, Open vSwitch statistics and controller decision time. TCP retransmissions are not instrumented, so ICMP echo loss is a reachability diagnostic, not TCP loss. Intervals are 10,000-iteration bootstrap 95\% intervals from \code{analyze_mininet_measured_trials.py}; ICMP round-trip times and echo loss are kept in the analysis file and are not interpreted here. """ + (r"\textbf{Link-parameter limitation.} " + _rd.mininet_phrases()['link_note'] if _rd.mininet_phrases()['link_note'] else '') + r"""

\begin{table}[htbp]
\centering
\caption{Measured transport results: means and 95\% bootstrap intervals}
\label{tab:mininet_measured_summary}
\footnotesize
\setlength{\tabcolsep}{3pt}
\begin{tabularx}{\textwidth}{l c c >{\centering\arraybackslash}X >{\centering\arraybackslash}X}
\toprule
Topology & Protocol & Policy & Throughput (Mbps) & UDP datagram loss (\%) \\
\midrule
""" + t1 + r"""
\bottomrule
\end{tabularx}
\end{table}



Paired by replicate (positive values favour D3QN; 95\% intervals in brackets):
\begin{itemize}
""" + '\n'.join(findings) + r"""
\end{itemize}
""" + _mininet_demand_note() + """
""")


def _heavy_section():
    h = _rd.heavy_load()
    if not h:
        return ''
    lab = lambda a: _rd.LABEL.get(a, a)  # noqa: E731
    m = h['means']
    dq = m[_rd.DQN]
    cb = min((a for a in _rd.CLASSICAL if a in m), key=lambda a: m[a])
    verdict = (f"D3QN's mean cost is {dq:.2f}, {100.0 * (m[cb] - dq) / m[cb]:.1f}\\% below the best classical method "
               f"({lab(cb)}, {m[cb]:.2f})" if dq < m[cb] else
               f"{lab(cb)} has a lower mean cost than D3QN ({m[cb]:.2f} versus {dq:.2f})")
    if _rd.GREEDY in m:
        g = m[_rd.GREEDY]
        verdict += (f", and {'below' if dq < g else 'above'} Greedy's {g:.2f}")
    return (r"""\subsection{Heavy-Flow Workload}
\label{sec:heavy_load}
Packet-level deployment carries flows of tens of Mbps on 30--100~Mbps links, much larger than the 3--7~Mbps flows of the main protocol. The same five fabrics, core jam and arrival clock were therefore also tested with """
            + f"{h['flows']} flows of {h['demand'][0]:g}--{h['demand'][1]:g}~Mbps" + r""" (test workload seed 42; \code{run_benchmarks.py}). This protocol was used, with workload seed 7, in checkpoint validation, so selection rewards competence at both flow sizes; its test seed was never seen in training or selection.

""" + _rd.heavy_table() + r"""
\begin{figure}[htbp]
\centering
\includegraphics[width=0.9\textwidth]{heavy_load_routing_cost.png}
\caption{Heavy-flow workload: each algorithm's cost relative to the cheapest algorithm on that fabric (1.0 = best).}
\label{fig:heavy_load}
\end{figure}

""" + verdict + f"; it is cheapest on {h['wins']} of {h['n']} fabrics, and its normalised ratio is "
            f"{h['ratios'][_rd.DQN]:.3f} against {min(v for a, v in h['ratios'].items() if a != _rd.DQN):.3f} for the best other algorithm.")


def _oracle_table():
    o = _rd.oracle()
    if not o:
        return "Oracle results are not available; run the experiment suite."
    rows = []
    for tid, entry in o.items():
        comp = entry['algorithm_comparisons']
        cells = []
        for a in ('Dijkstra SPF', 'WSP (Widest Path)', 'LLR (Least Loaded)', 'D3QN (Ours)'):
            c = comp.get(a)
            cells.append(f"{_f(c['achieved_peak_util_pct'], 1)} ({_f(c['optimality_gap_pct'], 0)}\\%)" if c else '--')
        rows.append(f"{tid} & {_f(entry['theoretical_optimal_peak_pct'], 1)} & " + ' & '.join(cells) + " \\\\")
    return ("\\begin{table}[htbp]\n\\centering\n\\caption{Peak utilization (\\%) on 20-flow static instances and excess over the "
            "MILP minimum in brackets (not an optimality gap for D3QN's own cost).}\n\\label{tab:oracle}\n\\scriptsize\n"
            "\\begin{tabularx}{\\textwidth}{l c *{4}{>{\\centering\\arraybackslash}X}}\n\\toprule\n"
            "\\textbf{Fabric} & \\textbf{MILP $\\alpha^*$} & \\textbf{Dijkstra SPF} & \\textbf{WSP} & \\textbf{LLR} & "
            "\\textbf{D3QN (base)} \\\\\n\\midrule\n" + '\n'.join(rows) + "\n\\bottomrule\n\\end{tabularx}\n\\end{table}\n")


def _oracle_text():
    o = _rd.oracle()
    if not o:
        return ""
    algos = ('WSP (Widest Path)', 'LLR (Least Loaded)', 'D3QN (Ours)')
    gaps = {a: [e['algorithm_comparisons'][a]['optimality_gap_pct'] for e in o.values()
                if a in e['algorithm_comparisons']] for a in algos}
    best = min(gaps, key=lambda a: sum(gaps[a]) / max(1, len(gaps[a])))
    d = gaps['D3QN (Ours)']
    txt = (f"On this statistic D3QN is {_f(min(d), 0)}--{_f(max(d), 0)}\\% above the optimum, against "
           f"{_f(min(gaps['WSP (Widest Path)']), 0)}--{_f(max(gaps['WSP (Widest Path)']), 0)}\\% for WSP and "
           f"{_f(min(gaps['LLR (Least Loaded)']), 0)}--{_f(max(gaps['LLR (Least Loaded)']), 0)}\\% for LLR")
    if best != 'D3QN (Ours)':
        txt += (f"; the load-balancing heuristics come closer to the min--max optimum, consistent with D3QN "
                "accepting a higher peak on some links in exchange for lower delay, hop count and loss under its "
                "composite cost.")
    else:
        txt += "."
    return txt


def _oracle_time():
    o = _rd.oracle()
    if not o:
        return "--"
    t = [e['oracle_solve_time_ms'] for e in o.values()]
    return f"{min(t):.0f}--{max(t):.0f}"


def _multiseed_stats():
    ms = _rd.MULTISEED
    runs = ms['runs']
    base = {a: v for a, v in ms['baselines_test'].items() if a in _rd.CLASSICAL}
    best_fab = min(v['routing_cost'] for v in base.values())
    unseen_vals = [v.get('unseen_routing_cost') for v in base.values() if v.get('unseen_routing_cost') is not None]
    best_unseen = min(unseen_vals) if unseen_vals else float('inf')
    fab_beat = sum(1 for r in runs if r['test']['routing_cost'] < best_fab)
    unseen_beat = sum(1 for r in runs if r['test'].get('unseen_routing_cost', float('inf')) < best_unseen)
    summ = ms['summary']
    better = min(summ, key=lambda k: summ[k]['routing_cost_mean'])
    return fab_beat, unseen_beat, len(runs), better, summ


def _multiseed_text():
    fab_beat, unseen_beat, n, better, summ = _multiseed_stats()
    g = better.split('=')[1]
    others = [k for k in summ if k != better]
    cmp = ''
    if others:
        o = others[0]
        cmp = (f" Configuration $\\gamma={g}$ has the lower mean fabric cost "
               f"({summ[better]['routing_cost_mean']:.2f} versus {summ[o]['routing_cost_mean']:.2f} for "
               f"$\\gamma={o.split('=')[1]}$)" + (
                   "), so in this benchmark looking ahead to later flows does not pay off on average; the immediate "
                   "post-placement cost already captures most of the effect of a placement." if float(g) == 0 else
                   "), so accounting for the effect of a placement on later flows pays off on average.")[1:])
    gr = _rd.MULTISEED['baselines_test'].get(_rd.GREEDY)
    gtxt = ''
    if gr:
        runs = _rd.MULTISEED['runs']
        gb = sum(1 for r in runs if r['test']['routing_cost'] < gr['routing_cost'])
        gu = sum(1 for r in runs if r['test'].get('unseen_routing_cost', 1e9) < (gr.get('unseen_routing_cost') or 0))
        gtxt = (f" Against Greedy ({gr['routing_cost']:.2f} on the fabrics, {gr['unseen_routing_cost']:.3f} on the meshes), "
                f"{gb} of {n} models are cheaper on the fabrics and {gu} of {n} on the meshes.")
    return (f"{fab_beat} of the {n} models have a lower mean cost on the reference fabrics than the best classical "
            f"method, and {unseen_beat} of {n} have a lower mean cost on the unseen test meshes." + gtxt + cmp)


_p99 = _rd.p99_latency()
_lost = _K['lost_topos']
_d = _rd.TOURNAMENT['routing_cost']
_cls_lost = [_rd._short(t) for i, t in enumerate(_rd.TOURNAMENT['topologies'])
             if _d[_rd.DQN][i] > min(_d[a][i] for a in _rd.CLASSICAL) + 1e-9]
_lost_text = (f" ({', '.join(_cls_lost)})" if _cls_lost else "")

def _unseen_mean_text():
    d, b = _K['unseen_dqn_cost'], _K['unseen_base_cost']
    rel = "lower" if d < b else "higher"
    txt = (f"Its mean cost is {rel} than that of the strongest classical method, {_K['unseen_best_base']} "
           f"({_f(d, 3)} versus {_f(b, 3)})")
    if _K['unseen_greedy_cost'] is not None:
        g = _K['unseen_greedy_cost']
        txt += f", and {'lower' if d < g else 'higher'} than Greedy's {_f(g, 3)}"
    return txt + "."


def _ratio_text():
    """Normalised score: each topology weighted equally (cost relative to the best algorithm there)."""
    fr = _K['fab_ratio']
    base = min((a for a in fr if a != 'DQN (Ours)'), key=lambda a: fr[a])
    cls = min((a for a in fr if a in _rd.CLASSICAL), key=lambda a: fr[a])
    dq = fr['DQN (Ours)']
    rel = "the best" if dq <= fr[base] else "second to " + base
    return ("Because absolute costs differ by more than an order of magnitude between fabrics, a per-topology normalised "
            "score is also reported: the mean over fabrics of each algorithm's cost divided by the lowest cost "
            f"achieved on that fabric. D3QN scores {_f(dq, 3)} ({rel}), against {_f(fr[base], 3)} for {base} "
            + (f"and {_f(fr[cls], 3)} for the best classical method, {cls} " if cls != base else "")
            + "(1.000 would mean lowest cost on every fabric).")


def _foresight_section():
    fs = _rd.foresight()
    if not fs:
        return ""
    sm, pr = fs['summary'], fs['protocol']
    wl = pr['workloads']
    rows = []
    for w, label in (('standard', 'Standard'), ('heavy', 'Heavy')):
        if w not in sm:
            continue
        x = sm[w]
        mc = x['mean_cost']

        def g(key):
            e = x[key]
            return f"{_f(e['mean'], 1)} [{_f(e['ci95_low'], 1)}, {_f(e['ci95_high'], 1)}]"
        rows.append(f"{label} & {_f(mc['greedy_cost'])} & {_f(mc['d3qn_cost'])} & {_f(mc['rollout_cost'])} & "
                    f"{_f(mc['planner_cost'])} & {_f(mc['test_model_planner_cost'])} \\\\")
        rows.append(f"\\quad gain vs Greedy (\\%) & -- & {_f(-x['d3qn_minus_greedy_pct']['mean'], 1)} "
                    f"[{_f(-x['d3qn_minus_greedy_pct']['ci95_high'], 1)}, {_f(-x['d3qn_minus_greedy_pct']['ci95_low'], 1)}] & "
                    f"{g('rollout_gain_over_greedy_pct')} & {g('planner_gain_over_greedy_pct')} & "
                    f"{g('test_model_planner_gain_over_greedy_pct')} \\\\")
    st, hv = sm.get('standard'), sm.get('heavy')

    def phrase(x):
        c = x['rollout_gain_over_greedy_pct']
        p = x['planner_gain_over_greedy_pct']
        t = x['test_model_planner_gain_over_greedy_pct']

        def sig(e, pos, neg):
            return pos if e['ci95_low'] > 0 else neg if e['ci95_high'] < 0 else 'no clear difference from Greedy'
        return (f"perfect foresight gains {_f(c['mean'], 1)}\\% on average (up to {_f(c['max'], 1)}\\%); planning "
                f"with the training traffic model gives {_f(p['mean'], 1)}\\% "
                f"({sig(p, 'a reliable gain', 'a reliable loss')}; better than Greedy on {p['instances_better']} "
                f"and worse on {p['instances_worse']} of {x['instances']} instances), and planning with the test "
                f"traffic model gives {_f(t['mean'], 1)}\\% ({sig(t, 'a reliable gain', 'a reliable loss')}; "
                f"better on {t['instances_better']}, worse on {t['instances_worse']})")
    text = (r"""\subsection{How Much Could Planning Ahead Gain?}\label{sec:foresight}
The deployed policy uses $\gamma=0$ and matches the Greedy rule, and the $\gamma=0.9$ models, which could in
principle plan ahead, were worse. This leaves two explanations: there is little to gain from planning ahead in
this problem, or there is a gain that the agent did not learn. \code{EC499tests/evaluate_foresight_headroom.py}
measures the first directly on the tournament protocol (five fabrics $\times$ workload seeds @@FS_SEEDS@@; standard
workload: @@FS_STD@@; heavy workload: @@FS_HEAVY@@). All policies choose among the same four candidate paths and are
scored on the tournament's mean per-flow routing cost:
\begin{itemize}
    \item \textbf{Clairvoyant rollout of Greedy.} For each flow every candidate is tried, the rest of the episode is
    routed by Greedy using the \emph{actual} future flows, and the candidate with the lowest total cost is kept. A
    rollout is never worse than its base policy on a deterministic problem, so its gain is a lower bound on what
    perfect foresight could add. No real controller has this information.
    \item \textbf{Sampled-future planner.} The same rollout, but over @@FS_M@@ imagined continuations of
    @@FS_H@@ flows drawn from the \emph{training} traffic model (what the RL agent saw). Horizon and sample count were
    fixed before the first run.
    \item \textbf{Planner with the test traffic model.} As above, but the imagined flows come from the test
    workload's own distribution. This variant was added after a two-instance smoke test (Tree and NSFNET, seed 42)
    showed the training-model planner losing heavily on NSFNET; it separates knowing the traffic
    \emph{distribution} from knowing the actual future.
\end{itemize}

\begin{table}[htbp]
\centering
\caption{Mean routing cost, and mean per-instance gain over Greedy with 95\% bootstrap intervals (positive = cheaper than Greedy), over @@FS_N@@ instances per workload.}
\label{tab:foresight}
\resizebox{\textwidth}{!}{%
\begin{tabular}{lccccc}
\toprule
Workload & Greedy & D3QN & Clairvoyant rollout & Planner (training model) & Planner (test model) \\
\midrule
@@FS_ROWS@@
\bottomrule
\end{tabular}}
\end{table}

On the standard workload @@FS_STD_PHRASE@@. On the heavy workload @@FS_HEAVY_PHRASE@@.
@@FS_READING@@
""")
    reading = ""
    if st and hv:
        def lo(x, k):
            return x[k]['ci95_low']

        def hi(x, k):
            return x[k]['ci95_high']
        c_ok = lo(st, 'rollout_gain_over_greedy_pct') > 0 and lo(hv, 'rollout_gain_over_greedy_pct') > 0
        p_bad = hi(st, 'planner_gain_over_greedy_pct') < 0 or hi(hv, 'planner_gain_over_greedy_pct') < 0
        t_gain = lo(st, 'test_model_planner_gain_over_greedy_pct') > 0 or lo(hv, 'test_model_planner_gain_over_greedy_pct') > 0
        parts = []
        if c_ok:
            parts.append("Planning ahead therefore has measurable value in this problem: knowing the upcoming flows "
                         "would let a policy beat Greedy, so Greedy is not optimal.")
        else:
            parts.append("Even perfect foresight gains little over Greedy, which explains why no policy, learned or "
                         "not, does much better than it here.")
        if p_bad:
            parts.append("Planning with the training traffic model is reliably worse than Greedy, plausibly because "
                         "the training mix contains many large flows that never arrive in the standard test workload, "
                         "so a planner that reserves capacity for them wastes it. The $\\gamma=0.9$ agents learned their values from the same "
                         "traffic model, which is consistent with their being worse than the $\\gamma=0$ agents.")
        if t_gain:
            parts.append("With the correct traffic distribution part of the clairvoyant gain is realisable without "
                         "seeing the future.")
        elif c_ok:
            if _rd.strong_planner_dev() and _rd.strong_planner_dev()['summary']['standard']['ci95'][0] > 0:
                parts.append("Even with the correct traffic distribution this simple planner (few samples, a horizon "
                             "shorter than a flow's lifetime) shows no reliable gain over Greedy; most of the "
                             "clairvoyant gain comes from knowing \\emph{which} flows will arrive, which random "
                             "arrivals do not reveal. A less noisy planner does recover part of it, as shown next.")
            else:
                parts.append("Even with the correct traffic distribution the planner shows no reliable gain over Greedy. "
                             "The value of foresight comes from knowing \\emph{which} flows will arrive, and under the "
                             "random, independent arrivals of this benchmark that cannot be predicted from the distribution. "
                             "No realisable policy tested here, learned or planned, beats Greedy, so the result that D3QN "
                             "matches Greedy reflects the problem rather than only the learning method. This is a finding "
                             "about the tested planner and horizon, not a proof that no better policy exists.")
        reading = ' '.join(parts)
    sp = _rd.strong_planner_dev()
    if sp:
        cfg, su = sp['settings'], sp['summary']

        def _sp(w):
            x = su[w]
            return (f"{_f(x['mean_gain_pct'], 1)}\\% [{_f(x['ci95'][0], 1)}, {_f(x['ci95'][1], 1)}] "
                    f"(better than Greedy on {x['better']} and worse on {x['worse']} of {x['n']} instances)")
        by_topo = {}
        for r in sp['rows']:
            if r['workload'] == 'standard':
                by_topo.setdefault(r['topology'], []).append(r['gain_pct'])
        best = max(by_topo, key=lambda k: sum(by_topo[k]) / len(by_topo[k])) if by_topo else None
        reading += (" \\paragraph{A stronger realisable planner (development data).} The literature reviewed in "
                    "Section~\\ref{sec:strong_baselines_lit} notes that a rollout with few samples is noisy: picking the "
                    "best of several noisy estimates favours whichever path got lucky. A variance-reduced version was "
                    f"therefore run on development workload seeds {cfg['seeds'][0]}--{cfg['seeds'][-1]}, which are not "
                    f"test data: {cfg['samples']} imagined futures shared by all candidates, a horizon of {cfg['horizon']} "
                    f"flows (longer than any flow lifetime), only Greedy's best {cfg['top_k']} candidates, and a deviation "
                    f"from Greedy only when the paired advantage has $t > {cfg['t_crit']:g}$ "
                    "(\\code{EC499tests/dev_strong_rollout_check.py}). It beats Greedy by "
                    f"{_sp('standard')} on the standard workload and by {_sp('heavy')} on the heavy one"
                    + (f", with the largest gains on {_rd._short(best) if best not in ('tree',) else 'Tree'}" if best else '')
                    + ". So a realisable policy can beat Greedy with ordinary traffic, but it needs a few seconds of "
                    "simulation per decision (median 2.6~s for the teacher planner on the project virtual machine), too slow for a controller that receives a flow every 0.4~s. "
                    + ("This planner is the teacher for the improved model of Section~\\ref{sec:v4}." if _rd.v4_results() else
                       "It is used as the teacher for the final D3QN, whose protocol was fixed in advance in "
                       "\\code{EC499tests/V4_PROTOCOL.md}."))
    return (text.replace('@@FS_ROWS@@', '\n'.join(rows))
            .replace('@@FS_SEEDS@@', f"{pr['workload_seeds'][0]}--{pr['workload_seeds'][-1]}")
            .replace('@@FS_STD@@', f"{wl['standard']['flows']} flows of {wl['standard']['demand_mbps'][0]:g}--{wl['standard']['demand_mbps'][1]:g}~Mbps")
            .replace('@@FS_HEAVY@@', f"{wl['heavy']['flows']} flows of {wl['heavy']['demand_mbps'][0]:g}--{wl['heavy']['demand_mbps'][1]:g}~Mbps")
            .replace('@@FS_M@@', str(pr['planner']['samples'])).replace('@@FS_H@@', str(pr['planner']['horizon_flows']))
            .replace('@@FS_N@@', str(st['instances'] if st else 0))
            .replace('@@FS_STD_PHRASE@@', phrase(st) if st else '')
            .replace('@@FS_HEAVY_PHRASE@@', phrase(hv) if hv else '')
            .replace('@@FS_READING@@', reading))


def _v4_section():
    v = _rd.v4_results()
    if not v:
        return ''
    tr1 = _rd.v4_training('v4') or {}
    tr = _rd.v4_training() or tr1
    replaced = _rd.final_replaced()
    sel = tr.get('selected', {})
    sel1 = tr1.get('selected', {})
    refs = tr.get('references', {})
    names = [('D3QN-v4', 'D3QN (round 1)'), ('D3QN v3', 'D3QN (base)'), ('WSP (Widest Path)', 'WSP'),
             ('LLR (Least Loaded)', 'LLR'), ('Strong planner', 'Planner$^{\\dagger}$')]

    def cell(x):
        if not x:
            return '--'
        return f"{x['mean']:+.1f} [{x['ci95'][0]:+.1f}, {x['ci95'][1]:+.1f}]"

    def below(t):
        g = t.get('references', {}).get('Greedy (Min Cost)', {}).get('validation_score', 0)
        return sum(1 for r in t.get('runs', []) if r['validation_score'] < g), len(t.get('runs', []))
    rows = []
    for proto in ('standard', 'heavy'):
        for kind, lab in (('fabric', 'fabrics'), ('mesh', 'meshes')):
            b = v['summary'][f'{proto}/{kind}']
            rows.append(f"{proto.capitalize()}, {lab} ({b['n']}) & " + ' & '.join(cell(_rd._v4_gain(b, k)) for k, _ in names) + r' \\')
    d1, d = tr1.get('data', {}), tr.get('data', {})
    b1, n1 = below(tr1)
    b2, n2 = below(tr)
    spf = _rd._v4_gain(v['summary']['standard/fabric'], 'Strong planner')
    st1 = _rd._v4_gain(v['summary']['standard/fabric'], 'D3QN-v4')
    tests = _rd.final_tests()
    word = {'beats Greedy': 'beats', 'tie with Greedy': 'ties', 'worse than Greedy': 'worse'}

    def tcell(m, blk, verdict_proto=None):
        if not m or not m['gain'].get(blk):
            return '--'
        x = m['gain'][blk]
        mark = ''
        if verdict_proto and m['verdict'][verdict_proto] == 'beats Greedy':
            mark = '$^{\\ast}$'
        return f"{x['mean']:+.2f} [{x['ci95'][0]:+.2f}, {x['ci95'][1]:+.2f}]{mark}"
    trows = []
    for t in tests:
        for proto in ('standard', 'heavy'):
            for kind, lab in (('fabric', 'fabrics'), ('mesh', 'meshes')):
                blk = f'{proto}/{kind}'
                vp = proto if kind == 'fabric' else None
                base = (t['final'] or t['round1'] or {}).get('base_gain', {}).get(blk)
                base_txt = f"{base['mean']:+.2f}" if base else '--'
                first = f"{t['name']} ({'untouched for D3QN' if t['untouched_for'] == 'final' else 'untouched for round 1'})" if (proto, kind) == ('standard', 'fabric') else ''
                trows.append(f"{first} & {proto}, {lab} & {tcell(t['final'], blk, vp)} & {tcell(t['round1'], blk, vp)} & "
                             f"{base_txt} \\\\")
        trows.append(r'\midrule')
    trows = trows[:-1]
    tu, ru = _rd.final_untouched()
    others = [t for t in tests if t['untouched_for'] != 'final' and t['final']]
    r1 = [t for t in tests if t['round1']]
    vword = {'beats Greedy': 'beats Greedy', 'tie with Greedy': 'ties with Greedy (the interval includes zero)',
             'worse than Greedy': 'is worse than Greedy'}

    txt = (r"""\subsection{The Final Model: a Planner-Taught D3QN}
\label{sec:v4}
The analysis above shows that a realisable planner can beat Greedy but is too slow to deploy. The final D3QN tries to keep its decisions while removing its cost, following the residual and policy-iteration ideas of Section~\ref{sec:strong_baselines_lit}. The protocol, including the method, the threshold grid, the test sets and when a retrained model may replace the current one, was written down before each step (\code{EC499tests/V4_PROTOCOL.md}, four dated amendments).

\paragraph{Method.} The strong planner (24 shared futures, 75-flow horizon) was run on training-only topologies and workloads and, at every routing decision, recorded the 22-feature state, Greedy's candidate and the planner's estimate of how much cheaper each other candidate is than Greedy's in the long run (\code{v4_generate_planner_data.py}). A network with the base model's dueling architecture (input: the state plus a one-hot flag for Greedy's candidate) was trained by regression to predict these advantages, which is Monte-Carlo evaluation of Greedy followed by one policy-improvement step. The policy takes Greedy's path unless another candidate's predicted advantage exceeds a threshold $\tau$, so it is Greedy plus learned corrections and costs one forward pass per flow. Five seeds and $\tau \in \{0, 0.25, 0.5, 1\}$ were scored on the validation set used for the base model (lower is better) and the best configuration was kept.

\paragraph{Two training rounds.} """
           f"In the first round, compute time limited the teacher data to {d1.get('instances', '?')} of 160 planned instances "
           f"({d1.get('decisions', '?')} decisions; the generator was stopped at a pre-announced cutoff). {b1} of {n1} configurations "
           f"scored below Greedy ({refs.get('Greedy (Min Cost)', {}).get('validation_score', float('nan')):.4f}; D3QN (base) "
           f"{refs.get('D3QN v3 (deployed)', {}).get('validation_score', float('nan')):.4f}), and the selected one (seed {sel1.get('seed')}, "
           f"$\\tau={sel1.get('tau', 0):g}$) scored {sel1.get('validation_score', float('nan')):.4f}. This model, called D3QN (round 1) "
           f"below, was tested once on test set 1 and once more on a second untouched test set. ")
    if replaced:
        txt += (f"In the second round the generator was resumed with unchanged settings until all {d.get('instances', '?')} instances "
                f"existed ({d.get('decisions', '?')} decisions) and the same training was rerun. {b2} of {n2} configurations scored "
                f"below Greedy, and the selected one (seed {sel.get('seed')}, $\\tau={sel.get('tau', 0):g}$) scored "
                f"{sel.get('validation_score', float('nan')):.4f}, better than the round-1 model. By the rule fixed before the "
                "retraining, the replacement was decided by this validation score alone, before the new model's test was run, so "
                "the retrained model is the final D3QN. With three times the data, the learned advantages are less noisy: a "
                "lower threshold is selected and the model overrides Greedy more often. ")
    txt += (r"""Choosing the best of 20 configurations on one validation set flatters the selected one, which is why each model was judged on test sets that played no part in its training or selection.

\paragraph{Tests.} Each test set has five new workload seeds on the five fabrics and ten new random meshes, under both workloads, and was evaluated once per model with the same pre-registered rule: a model beats Greedy on a workload if the 95\% bootstrap interval of its per-instance cost advantage on the fabrics excludes zero. Test sets 1 and 2 were untouched for the round-1 model; test set 3 was fixed before the retraining and is the final D3QN's own untouched test. The final D3QN was also run once on test sets 1 and 2 (reporting only, nothing was changed afterwards); for it these are an additional check, not untouched tests. Table~\ref{tab:final_tests} gives the results.

\begin{table}[htbp]
\centering
\caption{Planner-taught models on the three test sets: mean per-instance cost advantage over Greedy in \%, 95\% bootstrap CI (positive = cheaper than Greedy). $^{\ast}$Beats Greedy by the pre-registered rule (fabrics only). Last column: D3QN (base), mean only.}
\label{tab:final_tests}
\scriptsize
\resizebox{\textwidth}{!}{%
\begin{tabular}{llccc}
\toprule
Test set & Workload, topologies & D3QN (final) & D3QN (round 1) & D3QN (base) \\
\midrule
""" + '\n'.join(trows) + r"""
\bottomrule
\end{tabular}}
\end{table}

""")
    if ru:
        g = ru['gain']
        txt += (f"On its own untouched test the final D3QN {vword[ru['verdict']['heavy']]} on the heavy workload "
                f"({g['heavy/fabric']['mean']:+.2f}\\% [{g['heavy/fabric']['ci95'][0]:+.2f}, {g['heavy/fabric']['ci95'][1]:+.2f}], "
                f"cheaper on {g['heavy/fabric']['better']} and dearer on {g['heavy/fabric']['worse']} of the 25 instances) and "
                f"{vword[ru['verdict']['standard']]} on the standard workload ({g['standard/fabric']['mean']:+.2f}\\% "
                f"[{g['standard/fabric']['ci95'][0]:+.2f}, {g['standard/fabric']['ci95'][1]:+.2f}]). ")
    if others:
        nh = sum(t['final']['verdict']['heavy'] == 'beats Greedy' for t in others)
        ns = sum(t['final']['verdict']['standard'] == 'beats Greedy' for t in others)
        allf = [t['final'] for t in tests if t['final']]
        nw = sum(m['verdict'][p] == 'worse than Greedy' for m in allf for p in ('standard', 'heavy'))
        txt += (f"On the two earlier test sets it beats Greedy on the heavy workload in {nh} of {len(others)} and on the standard "
                f"workload in {ns} of {len(others)}; over all {2 * len(allf)} workload--test-set combinations it is never "
                "significantly worse than Greedy. " if nw == 0 else
                f"On the two earlier test sets it beats Greedy on the heavy workload in {nh} of {len(others)} and on the standard "
                f"workload in {ns} of {len(others)}; it is significantly worse than Greedy in {nw} of {2 * len(allf)} combinations. ")
    if r1:
        ns1 = sum(t['round1']['verdict']['standard'] == 'beats Greedy' for t in r1)
        nh1 = sum(t['round1']['verdict']['heavy'] == 'beats Greedy' for t in r1)
        txt += (f"The round-1 model, which almost never overrode Greedy ($\\tau=1$), beat it narrowly on the standard workload "
                f"in {'both' if ns1 == len(r1) == 2 else f'{ns1} of {len(r1)}'} of its untouched tests (lower interval ends {', '.join(f'{t['round1']['gain']['standard/fabric']['ci95'][0]:+.2f}' for t in r1)}\\%) "
                f"and on the heavy workload in {'neither' if nh1 == 0 and len(r1) == 2 else f'{nh1} of {len(r1)}'}. ")
    txt += ("The final model's gain is larger under heavy load, where a single badly placed 15--60~Mbps flow costs more and "
            "the planner's corrections matter most. On the meshes, all intervals include zero for both models. ")
    txt += (r"""

Table~\ref{tab:v4} shows test set 1 in full for the round-1 model, with the classical baselines and the teacher planner, which was run there as a reference only.

\begin{table}[htbp]
\centering
\caption{Test set 1 (seeds 2041--2045, meshes 21--30) for the round-1 model: mean per-instance cost advantage over Greedy in \%, with 95\% bootstrap CI. $^{\dagger}$The strong planner is a reference only (a few seconds of simulation per decision).}
\label{tab:v4}
\scriptsize
\resizebox{\textwidth}{!}{%
\begin{tabular}{lccccc}
\toprule
Workload, topologies ($n$) & """ + ' & '.join(l for _, l in names) + r""" \\
\midrule
""" + '\n'.join(rows) + r"""
\bottomrule
\end{tabular}}
\end{table}

""")
    if spf and st1:
        share = 100.0 * st1['mean'] / spf['mean'] if spf['mean'] > 0 else None
        txt += (f"There the planner is {spf['mean']:+.1f}\\% [{spf['ci95'][0]:+.1f}, {spf['ci95'][1]:+.1f}] relative to Greedy on "
                f"the standard fabrics, so the round-1 network kept about {share:.0f}\\% of the teacher's gain"
                if share else f"There the planner is {spf['mean']:+.1f}\\% relative to Greedy on the standard fabrics")
        txt += (". The planner was not rerun on test sets 2 and 3, so the share kept by the final model is not measured. "
                "So learning from a planner does produce a policy that beats Greedy at the cost of one forward pass, but "
                "the gain is a few per cent at most, is clearest under heavy load, and is only part of the planner's.\n")
    return txt


def _final_existing_section():
    rows = _rd.final_model_table_rows()
    if not rows:
        return ''
    body = '\n'.join(f"{lab} & \\textbf{{{fin:.{nd}f}}} & {base:.{nd}f} & {gr:.{nd}f} & {bc:.{nd}f} ({bn}) \\\\"
                     for lab, fin, base, gr, bn, bc in rows for nd in [3 if fin < 10 else 2])
    n = len(rows)
    beats_base = sum(fin < base - 1e-9 for _, fin, base, *_ in rows)
    le_greedy = sum(fin <= gr + 1e-9 for _, fin, _, gr, *_ in rows)
    worst = max(rows, key=lambda r: (r[1] - r[3]) / r[3])
    std = rows[0]
    return (r"""\subsection{The Final D3QN on the Earlier Test Sets}
\label{sec:final_existing}
The frozen final D3QN was also run once on the seven test sets used earlier for D3QN (base), so the two can be compared on the same instances (\code{EC499tests/evaluate_improved_existing_tests.py}, output \code{logs/final\_v5\_existing\_tests.json}; the round-1 model's run is in \code{logs/improved\_existing\_tests.json}). These test sets had been looked at during the base-model study, so for the final model they are an additional check rather than an untouched test; nothing was changed after the run. The runner uses the official tournament code, replacing only the agent's path choice, and first confirmed that it reproduces the saved base-model results exactly. Table~\ref{tab:final_existing} gives the mean routing cost.

\begin{table}[htbp]
\centering
\caption{Mean routing cost of the final D3QN on the earlier test sets (lower is better).}
\label{tab:final_existing}
\small
\begin{tabular}{lcccc}
\toprule
Test set & D3QN & D3QN (base) & Greedy & Best classical \\
\midrule
""" + body + r"""
\bottomrule
\end{tabular}
\end{table}

"""
            + f"The final D3QN is cheaper than D3QN (base) on {beats_base} of {n} test sets and costs no more than Greedy on "
              f"{le_greedy} of {n}; its largest excess over Greedy is "
              f"{100 * (worst[1] - worst[3]) / worst[3]:.2f}\\% ({worst[0].lower()}). On the original standard test it costs "
              f"{std[1]:.2f}, against {std[2]:.2f} for the base model, {std[3]:.2f} for Greedy and {std[5]:.2f} for {std[4]}. "
              + (lambda fab, mesh: f"On the fabric sets it is cheaper than Greedy on {sum(f < g for _, f, _, g, *_ in fab)} of "
                 f"{len(fab)} (by {min(100 * (g - f) / g for _, f, _, g, *_ in fab):.1f}--{max(100 * (g - f) / g for _, f, _, g, *_ in fab):.1f}\\%); "
                 f"on the mesh sets its cost is within {max(abs(100 * (f - g) / g) for _, f, _, g, *_ in mesh):.2f}\\% of Greedy's. ")(
                  [r for r in rows if 'fabric' in r[0]], [r for r in rows if 'mesh' in r[0]])
              + "It keeps Greedy's choice unless the learned advantage is large, so its costs follow Greedy's closely, with "
              "gains where the planner's corrections apply.\n")


def _business_section():
    """Enterprise network: tournament on every topology and live Mininet scaling (logs written 2026-12-18)."""
    import json as _json
    import os
    tpath = os.path.join(_rd.LOGS, 'all_topologies_tournament.json')
    spath = os.path.join(_rd.LOGS, 'business_live_scale.json')
    if not (os.path.exists(tpath) and os.path.exists(spath)):
        return ''
    T, L = _json.load(open(tpath)), _json.load(open(spath))
    R = T['results']
    FIN, BAS, GR, OS = 'D3QN final (v5)', 'D3QN base', 'Greedy (Min Cost)', 'OSPF (RFC 2328)'
    names = {'tree': 'Tree', 'fattree': 'Fat-Tree', 'abilene': 'Abilene', 'nsfnet': 'NSFNET', 'spineleaf': 'Spine-Leaf',
             'random': 'Random mesh (seed 1)'}
    keys = list(R['standard'])

    def lab(k):
        return names.get(k, 'Business, scale ' + k.split('-')[1] if k.startswith('business') else k)

    def cell(c, alg):
        v = c[alg]
        txt = f"{v:.2f}" if v >= 10 else f"{v:.3f}"
        return r'\textbf{' + txt + '}' if v <= min(c.values()) + 1e-9 else txt
    rows = []
    for k in keys:
        cs, ch = R['standard'][k]['routing_cost'], R['heavy'][k]['routing_cost']
        rows.append(f"{lab(k)} & {R['standard'][k]['switches']} & " + ' & '.join(cell(cs, a) for a in (FIN, GR, OS))
                    + ' & ' + ' & '.join(cell(ch, a) for a in (FIN, GR, OS)) + r' \\')
    allc = [(p, k, R[p][k]['routing_cost']) for p in ('standard', 'heavy') for k in keys]
    n = len(allc)
    beat_ospf = sum(c[FIN] < c[OS] for _, _, c in allc)
    le_greedy = sum(c[FIN] <= c[GR] + 1e-9 for _, _, c in allc)
    lowest = sum(c[FIN] <= min(c.values()) + 1e-9 for _, _, c in allc)
    bus = [k for k in keys if k.startswith('business')]
    ex = {p: [(R[p][k]['switches'], 100 * (R[p][k]['routing_cost'][FIN] - R[p][k]['routing_cost'][GR]) / R[p][k]['routing_cost'][GR]) for k in bus]
          for p in ('standard', 'heavy')}
    vs_ospf = [100 * (R[p][k]['routing_cost'][OS] - R[p][k]['routing_cost'][FIN]) / R[p][k]['routing_cost'][OS]
               for p in ('standard', 'heavy') for k in bus]
    runs = L['runs']
    lrows = []
    for r in runs:
        ok = r['outcome'] == 'ok'
        lrows.append(f"{r['switches']} & {r['links']} & {r['hosts']} & " + (f"{r['startup_s']}" if r['startup_s'] else '--')
                     + f" & {r['discovered_switches']}/{r['switches']} & {r['discovered_links']}/{r['links']} & "
                     + (f"{r['ping_received']}/{r['ping_sent']}" if r['ping_sent'] else '0 received')
                     + f" & {r['controller_rss_mb']} \\\\")
    good = [r for r in runs if r['outcome'] == 'ok']
    bad = [r for r in runs if r['outcome'] != 'ok']
    m = L['machine']
    return (r"""\subsection{Enterprise Network and Scale}
\label{sec:business}
All earlier tests use networks of 7--20 switches. To see how the system behaves on a network shaped like a company's, and how large a network the prototype can run, an enterprise topology was added (\code{build_business_topology} in \code{topology/topology_library.py}). It has an HQ campus (two core switches; per building two distribution and four dual-homed access switches), a data centre (two spines and two racks per unit of scale), a WAN edge with an MPLS router and an internet router, and WAN regions with four branch offices each. Every branch has two uplinks: a small, low-delay private line (20--50~Mbps, 2~ms) and a large, slower internet VPN (100~Mbps, 12~ms). Choosing between them is the decision an SD-WAN controller makes. Link speeds are scaled down about tenfold so that Mininet's traffic shaping stays accurate. One unit of scale adds 14 switches: scale~$s$ has $6 + 14s$ switches.

\paragraph{Routing cost on every topology.} The closed-loop tournament of Table~\ref{tab:tournament_results} was run on the five fabrics, the 20-node random mesh used in the live runs and the business network at scales """
            + ', '.join(str(s) for s in T['business_scales'])
            + r""" (\code{EC499tests/evaluate_all_topologies.py}, output \code{logs/all\_topologies\_tournament.json}). It uses the official tournament code with the standard and the heavy workload (seed 42), and first confirmed that it reproduces the saved base-model results on the five fabrics exactly. The business networks were not used in training or model selection.

\begin{table}[htbp]
\centering
\caption{Routing cost on every topology, standard and heavy workload (lower is better). D3QN is the final model. Bold marks the lowest cost of all eight policies (six baselines and both D3QN models); where no value is bold, WSP, LLR or D3QN (base) was lowest.}
\label{tab:business_cost}
\small
\begin{tabular}{lrcccccc}
\toprule
 & & \multicolumn{3}{c}{Standard} & \multicolumn{3}{c}{Heavy} \\
\cmidrule(lr){3-5}\cmidrule(lr){6-8}
Topology & Switches & D3QN & Greedy & OSPF & D3QN & Greedy & OSPF \\
\midrule
""" + '\n'.join(rows) + r"""
\bottomrule
\end{tabular}
\end{table}

"""
            + f"Over the {n} topology--workload pairs the final D3QN is cheaper than OSPF in {beat_ospf}, costs no more than Greedy in "
              f"{le_greedy} and is the cheapest of all eight policies in {lowest}. On the business network it costs "
              f"{min(vs_ospf):.0f}--{max(vs_ospf):.0f}\\% less than OSPF, because it uses both branch uplinks and the redundant campus links. "
              + (lambda xs, xh: f"Against Greedy, however, it costs more at every size: {xs[0][1]:.1f}\\% more at {xs[0][0]} switches and up to "
                 f"{max(xs, key=lambda e: e[1])[1]:.1f}\\% ({max(xs, key=lambda e: e[1])[0]} switches) under the standard workload, "
                 f"{xh[0][1]:.1f}\\% and up to {max(xh, key=lambda e: e[1])[1]:.1f}\\% ({max(xh, key=lambda e: e[1])[0]} switches) under the heavy workload. ")(
                  ex['standard'], ex['heavy'])
              + 
              "The final model was trained on networks of at most 20 nodes, and its overrides of the Greedy choice transfer less well "
              "to networks many times larger; on such networks the plain Greedy rule is the better choice.\n\n"
            + r"""\paragraph{Live scaling in Mininet.} The business network was then run live (Ryu controller with the final D3QN, Open vSwitch and Mininet; \code{./run_live.sh business} with \code{SDN_BUSINESS_SCALE}) at growing size on one machine with """
            + f"{m['cpus']} CPU cores and {m['ram_gb']:.0f}~GB of memory"
            + r""" (output \code{logs/business\_live\_scale.json}). Table~\ref{tab:business_live} gives, for each size, the time until the Mininet prompt, the switches and links the controller discovered, the result of a ping test between a sample of hosts and the controller's memory.

\begin{table}[htbp]
\centering
\caption{Live Ryu and Mininet runs of the business network at growing size (-- : not recorded).}
\label{tab:business_live}
\small
\begin{tabular}{rrrrcccr}
\toprule
Switches & Links & Hosts & Start-up (s) & Switches found & Links found & Pings received & Memory (MB) \\
\midrule
""" + '\n'.join(lrows) + r"""
\bottomrule
\end{tabular}
\end{table}

"""
            + f"Up to {good[-1]['switches']} switches and {good[-1]['links']} links every switch and link was discovered and every sampled ping "
              f"was answered; the controller used at most {max(r['controller_cpu_pct'] for r in good):.0f}\\% of one core and about "
              f"{max(r['controller_rss_mb'] for r in good)}~MB. Start-up time grows faster than the network (about "
              f"{good[0]['startup_s'] / good[0]['switches']:.1f}~s per switch at {good[0]['switches']} switches and "
              f"{good[-1]['startup_s'] / good[-1]['switches']:.1f}~s at {good[-1]['switches']}), mostly for creating the shaped links. "
            + (f"At {bad[0]['switches']} switches the run failed twice: all switches connected, but at most {bad[0]['discovered_links']} of "
               f"{bad[0]['links']} links were discovered and no host could reach another (start-up alone took {bad[0]['startup_s']}~s). "
               "The second attempt left the dashboard API alone during discovery, so the dashboard was not the cause. Open vSwitch disconnected the switches "
               "repeatedly because the controller did not answer its 5-second inactivity probe. With the probe raised to 60~s the "
               "reconnection storm stopped, but the link count stayed the same and all switches again timed out together about two "
               "minutes later, while the controller used only about a fifth of one core. The single-threaded Ryu event loop therefore stops "
               "serving the switches at this size; the cause inside the controller was not isolated. The prototype's practical limit "
               f"on this machine lies between {good[-1]['switches']} and {bad[0]['switches']} switches.\n"
               if bad else '\n'))

def _mininet_final_section():
    m = _rd.mininet_final()
    if not m:
        return ''
    S, Pp = m['summ'], m['pairs']
    final = m['model'] == 'final'
    pols = [('spf', 'SPF'), ('llr', 'LLR'), ('greedy', 'Greedy'), ('d3qn', 'D3QN (base)'), ('d3qn_final', m['name'])]
    rows = []
    for topo, tl in (('fattree', 'Fat-Tree'), ('tree', 'Tree')):
        for proto in ('tcp', 'udp'):
            cells = []
            for k, _ in pols:
                x = S.get((topo, proto, k))
                thr = x['throughput_mbps']['mean'] if x else None
                ls = x['loss_pct']['mean'] if x and proto == 'udp' else None
                cells.append('--' if thr is None else f"{thr:.1f}" + (f" ({ls:.0f}\\%)" if ls is not None else ''))
            rows.append(f"{tl}, {proto.upper()} & " + ' & '.join(cells) + r' \\')

    def pc(P, topo, proto, comp):
        c = P.get((topo, proto, comp), {}).get('throughput_mbps', {})
        if not c or c.get('mean_improvement') is None:
            return '--'
        lo, hi = c['bootstrap_95_ci']
        return f"{c['mean_improvement']:+.1f}~Mbps [{lo:+.1f}, {hi:+.1f}]"

    def sig(P, topo, proto, comp):
        c = P.get((topo, proto, comp), {}).get('throughput_mbps', {})
        if not c or c.get('bootstrap_95_ci') is None:
            return 0
        lo, hi = c['bootstrap_95_ci']
        return 1 if lo > 0 else (-1 if hi < 0 else 0)
    dec = [S[k]['controller_decision_mean_ms']['mean'] for k in S if k[2] == 'd3qn_final']
    r1 = m.get('round1')
    if final:
        intro = (r"The same Mininet matrix was run with the final D3QN (Section~\ref{sec:v4}) added as a fifth policy "
                 r"(\code{SDN_ROUTING_POLICY=d3qn_final} with \code{SDN_V4_MODEL_PATH} set to \code{models/dqn_router_v5.pth}; run \code{"
                 + str(m['run_id']) + "}, " + str(m['trials']) + r" of 200 trials succeeded; V4\_PROTOCOL.md amendment~5). "
                 + (r"An earlier run with the round-1 model (\code{" + str(r1['run_id']) + "}, " + str(r1['trials'])
                    + " trials) is summarised after the table. " if r1 else '')
                 + r"Table~\ref{tab:mininet_final} gives mean throughput (and UDP datagram loss).")
        cap = r"Mininet run with the final D3QN: mean \code{iperf} throughput in Mbps over 10 replicates (UDP datagram loss in brackets)."
    else:
        intro = (r"The same Mininet matrix was repeated with the planner-taught model added as a fifth policy "
                 r"(\code{SDN_ROUTING_POLICY=d3qn_final}; run \code{" + str(m['run_id']) + "}, " + str(m['trials'])
                 + r" of 200 trials succeeded). This run took place before the retraining described in Section~\ref{sec:v4}, "
                 r"so it uses the round-1 model. Table~\ref{tab:mininet_final} gives mean throughput (and UDP datagram loss).")
        cap = r"Mininet run with the round-1 planner-taught model: mean \code{iperf} throughput in Mbps over 10 replicates (UDP datagram loss in brackets)."
    ft = sig(Pp, 'fattree', 'tcp', 'd3qn_final_vs_greedy'), sig(Pp, 'fattree', 'udp', 'd3qn_final_vs_greedy')
    word = {1: 'better than', -1: 'worse than', 0: 'not clearly different from'}
    who = 'final' if final else 'round-1'
    body = (f"On the Fat-Tree the {who} model is {word[ft[0]]} Greedy for TCP ({pc(Pp, 'fattree', 'tcp', 'd3qn_final_vs_greedy')}) "
            f"and {word[ft[1]]} Greedy for UDP ({pc(Pp, 'fattree', 'udp', 'd3qn_final_vs_greedy')}); all five policies are within "
            "about one megabit per second there"
            + (", apart from LLR's UDP mean, which one high trial raises. " if final else ". ")
            + f"On the Tree topology the {who} model is clearly worse than Greedy: paired throughput difference "
            f"{pc(Pp, 'tree', 'tcp', 'd3qn_final_vs_greedy')} for TCP and {pc(Pp, 'tree', 'udp', 'd3qn_final_vs_greedy')} for UDP, "
            "with round-trip times equal to shortest-path routing's. Re-creating the controller's first decision offline "
            "(\\code{EC499tests/check_mininet_first_decision.py}) shows why. On the empty network the round-1 model's predicted "
            "advantage for the shortest candidate, which uses one of the Tree's 30~Mbps bypass links, is 1.33, above its "
            "threshold of 1, and the final model's is 3.1, above its threshold of 0.5; both therefore override Greedy's longer "
            "but faster path. The topology itself is not new to the model: the same Tree, with the same 100/50/30~Mbps links "
            "and delays, is one of the five training fabrics. What differs is the load. Every training workload starts with "
            "half of the core at 90\\%, so in all 15,200 planner-labelled training states the busiest link is at least 90\\% "
            "full, whereas a trial starts on an idle network that carries one background stream and one measured flow. The "
            "first decision is therefore made in a state the model never saw, where its predicted advantage cannot be "
            "trusted. ")
    if final and r1:
        body += (f"The earlier round-1 run gave the same picture (Tree, against Greedy: {pc(r1['pairs'], 'tree', 'tcp', 'd3qn_final_vs_greedy')} "
                 f"for TCP, {pc(r1['pairs'], 'tree', 'udp', 'd3qn_final_vs_greedy')} for UDP), so the retraining, which "
                 "gave the larger gain in the queue model, did not fix it. ")
    body += ("This is the most likely explanation of the loss, not a proven one: in the queue model the same model, started on "
             "an idle Tree, was still cheaper than Greedy on average (Section~\\ref{sec:after_eval}), so the small number of "
             "large flows in the packet trials may matter as well. On this topology the packet-level results favour Greedy, "
             "not the planner-taught model. "
             + (f"Its mean decision time in the controller was {min(dec):.2f}--{max(dec):.2f}~ms. " if dec else '')
             + "Round-trip-time means include single trials of several hundred milliseconds or more for some policies and are "
             "not interpreted.\n")
    return (r"""
\subsubsection{Packet-Level Trials with the Planner-Taught Model}
\label{sec:mininet_final}
""" + intro + r"""

\begin{table}[htbp]
\centering
\caption{""" + cap + r"""}
\label{tab:mininet_final}
\small
\begin{tabular}{lccccc}
\toprule
Topology, protocol & """ + ' & '.join(l for _, l in pols) + r""" \\
\midrule
""" + '\n'.join(rows) + r"""
\bottomrule
\end{tabular}
\end{table}

""" + body)



def _after_eval_section():
    """Changes made after the packet trials (V4_PROTOCOL.md amendments 7 and 8)."""
    d = _rd._logjson('v4_dev/load_support_check.json')
    if not d:
        return ''
    S = d['summary']

    def c(load, w, k):
        e = S[f'{load}/{w}/{k}']
        return f"{e['mean']:+.1f} [{e['ci95'][0]:+.1f}, {e['ci95'][1]:+.1f}]"
    rows = '\n'.join(f"{int(100 * l)}\\% & {c(l, 'standard', 'none')} & {c(l, 'standard', 'box')} & {c(l, 'heavy', 'none')} & "
                     f"{c(l, 'heavy', 'box')} \\\\" for l in (0.0, 0.3, 0.6, 0.9))
    tree = [100 * (r['greedy'] - r['none']) / r['greedy'] for r in d['rows']
            if r['fabric'] == 'tree' and r['load'] == 0.0 and r['workload'] == 'standard']
    return (r"""
\subsubsection{Changes Made After These Trials}
\label{sec:after_eval}
The following changes to the delivered software were made after the results above were known. No network weights were changed, no reported result was produced with them, and none of them has been measured in repeated packet trials (\code{EC499tests/V4_PROTOCOL.md}, amendments~7 and~8).

\paragraph{Load guard.} The final D3QN may now override Greedy only if every feature of the state lies inside the range covered by its training data; otherwise Greedy's path is taken. The range comes from the training data alone (\code{models/dqn\_router\_v5\_range.json}). Table~\ref{tab:load_guard} compares the model with and without the guard in the queue model when the core starts at different loads, on development workloads that are not test data.

\begin{table}[htbp]
\centering
\caption{Development check of the load guard: mean cost advantage over Greedy in \%, with 95\% bootstrap interval (positive = cheaper), by the load of the core at the start; five fabrics $\times$ five workload seeds.}
\label{tab:load_guard}
\footnotesize
\begin{tabular}{lcccc}
\toprule
 & \multicolumn{2}{c}{Standard traffic} & \multicolumn{2}{c}{Heavy traffic} \\
Core load at start & without guard & with guard & without guard & with guard \\
\midrule
""" + rows + r"""
\bottomrule
\end{tabular}
\end{table}

On standard traffic the unguarded model is clearly worse than Greedy when the network starts idle or at 30\%, and the guard removes that loss; under heavy traffic the intervals of both versions include zero at these loads. At 90\%, where every test in this report starts, the guard changed nothing on the development workloads or on the validation set, so the queue-model results above are kept. The result differs between fabrics: on the idle Tree the unguarded model was still """ + f"{sum(tree) / len(tree):.1f}" + r"""\% cheaper than Greedy on standard traffic, so this check does not by itself explain the loss on the Mininet Tree. A packet run comparing the two versions was started and stopped early; it was not analysed.

\paragraph{Link failures.} The controller now reacts when a switch port goes down: it removes the link and re-routes the running flows that used it. The test of Section~\ref{sec:failover_test} describes the controller without this handler. The handler was only checked by hand on the live Tree and Fat-Tree.

\paragraph{Faults found in the controller.} Two faults were corrected that were present during the packet trials. When a switch held two rules for one flow, their counters were mixed, so the flow's measured rate could freeze at an old value; and a switch in the middle of a path could make a second routing decision for a flow that had already been routed. Both affect re-routing under any policy. Whether they changed decisions in the reported trials was not checked, which is a further limitation of the packet-level results.
""")


def _failover_section():
    fo = _rd.failover()
    if not fo:
        return ''
    C = fo['conditions']
    rows = []
    for key, ff, cut, proto in (('ff_on/cut_A/udp', 'on', 'A (first link)', 'UDP'), ('ff_on/cut_A/tcp', 'on', 'A (first link)', 'TCP'),
                                ('ff_on/cut_A/udp/late', 'on', 'A, cut at 25 s', 'UDP'),
                                ('ff_off/cut_A/udp', 'off', 'A (first link)', 'UDP'), ('ff_off/cut_A/tcp', 'off', 'A (first link)', 'TCP'),
                                ('ff_on/cut_B/udp', 'on', 'B (next link)', 'UDP'), ('ff_on/cut_B/tcp', 'on', 'B (next link)', 'TCP'),
                                ('ff_off/cut_B/udp', 'off', 'B (next link)', 'UDP'), ('ff_off/cut_B/tcp', 'off', 'B (next link)', 'TCP')):
        c = C.get(key)
        if not c:
            continue
        i = c['interruption_s']
        rows.append(f"{ff} & {cut} & {proto} & {c['recovered']} of {c['n']} & {i['median']:.1f} [{i['min']:.1f}, {i['max']:.1f}] \\\\")
    dg = fo['post_hoc_diagnostics']
    tcp = C['ff_on/cut_A/tcp']
    rev_bad = sum(x['reverse_path_uses_cut_link'] for x in dg['ff_on_cut_A_tcp_reverse_path'])
    unp = dg['unprotected_recoveries']
    n_unp = sum(C[k]['n'] for k in C if not k.startswith('ff_on/cut_A'))
    before = [x for x in unp if x['interruption_s'] <= 1.0]
    after = [x for x in unp if x['interruption_s'] > 1.0]
    back = sum(bool(x['final_path_uses_cut_link']) for x in after)
    e = fo['pre_registered_expectations']
    late = C.get('ff_on/cut_A/udp/late', {})
    return (r"""
\subsubsection{Fast-Failover Group Test}
\label{sec:failover_test}
The fast-failover groups of Section~\ref{sec:group_tables} were switched off in the trials above, so they were tested separately in a run whose design and expected outcomes were written down before it started (\code{EC499tests/V4_PROTOCOL.md}, amendment~6; \code{EC499tests/failover_group_experiment.py}). The Fat-Tree carried one flow from h1 to h16 under the deployed configuration (final D3QN, measured-rate re-optimisation on, no background traffic), and one link of the flow's path, read from the installed OpenFlow rules, was taken down 8~s into a 20~s transfer. Cut~A is the first link out of the ingress switch, the one the group watches; cut~B is the next link, from the aggregation switch towards the core. Each combination of fast-failover on or off, cut A or B, and UDP at 20~Mbps or unlimited TCP was repeated 10 times in random order, and 10 further UDP trials cut link~A after 25~s, when the unused backup rules have passed their 15~s idle timeout (""" + str(sum(c['n'] for c in C.values())) + r""" trials, all completed). The receiver reported every 0.1~s. The \emph{interruption} is the time after the cut with a received rate below half of the reference (20~Mbps for UDP, the pre-cut mean for TCP), and a flow has \emph{recovered} if its rate over the last 5~s is at least 90\% (UDP) or 50\% (TCP) of the reference.

\begin{table}[htbp]
\centering
\caption{Fast-failover test on the Fat-Tree: flows that recovered from the link cut, and interruption in seconds (median [min, max]; 12~s means no recovery before the end of the transfer).}
\label{tab:failover}
\small
\begin{tabular}{lllcc}
\toprule
Fast-failover & Link cut & Protocol & Recovered & Interruption (s) \\
\midrule
""" + '\n'.join(rows) + r"""
\bottomrule
\end{tabular}
\end{table}

\begin{itemize}
    \item \textbf{The group protects the first link for traffic in the forward direction.} With fast-failover on, every UDP flow survived the cut of link~A without a single 0.1~s interval below half rate (""" + e['E1_ff_protects_first_link']['observed'] + r""", meeting the pre-registered expectation), and so did all """ + str(late.get('recovered', 0)) + r""" late cuts, so the idle timeout of the backup rules did not remove the protection within 25~s.
    \item \textbf{It does not protect the return direction.} TCP recovered in only """ + f"{tcp['recovered']} of {tcp['n']}" + r""" of these trials. The group sits on the ingress switch of the h1$\to$h16 flow; the h16$\to$h1 path that carries TCP's acknowledgements is chosen separately and has its own group at the other end. In the """ + str(rev_bad) + r""" trials in which that return path used the cut link, the acknowledgements were lost and the transfer stalled; in the other """ + str(tcp['n'] - rev_bad) + r""" TCP was back at full rate within 0.4~s. This explanation was found after the run, from the controller logs.
    \item \textbf{Nothing else handles a link failure.} Without fast-failover, or when the cut link is not the first one, the flow normally stopped for the rest of the transfer, because the controller has no handler for a removed link. """ + f"{len(unp)} of these {n_unp}" + r""" trials did recover, so the pre-registered expectations that none would were not met, but every one of them followed a measured-rate re-optimisation (Section~\ref{sec:reroute}) rather than any failure handling: in """ + str(len(before)) + r""" the flow had been moved off the link in the 1.5~s between reading the path and cutting it, and in """ + str(len(after)) + r""" the drop in measured rate made the controller re-decide and it happened to pick a path that avoids the dead link; in """ + str(back) + r""" of these it later moved the flow back onto that link, which it still treats as up.
\end{itemize}
The fast-failover group therefore works as designed, but only for the first link and one direction of a flow; it does not make the network tolerant of link failures. That would need a controller handler that removes failed links and recomputes the affected paths in both directions, or protection groups on every switch of both paths. The select (WCMP) group could not be tested at packet level, because the live controller never installs it (Section~\ref{sec:group_tables}).
""")


def _fresh_section():
    f = _rd.fresh_test()
    if not f:
        return ''
    st, hv = f['workloads']['standard'], f['workloads']['heavy']
    lab = lambda a: _rd.LABEL.get(a, a)  # noqa: E731

    def line(w, x, part, nd):
        return (f"{part}: D3QN {_f(x['dqn'], nd)}, Greedy {_f(x['greedy'], nd)}, best classical "
                f"{_f(x['classical_cost'], nd)} ({lab(x['classical_best'])}); "
                f"{x['runs_below_greedy']} of {x['runs_n']} trained $\\gamma={f['deployed']['gamma']:g}$ models are below Greedy")
    items = '\n'.join(f"    \\item \\textbf{{{w.capitalize()} workload.}} " + line(w, e['fabric'], 'fabrics', 2) + '; '
                      + line(w, e['mesh'], 'meshes', 3) + '.' for w, e in (('standard', st), ('heavy', hv)))
    return (r"""\subsection{Fresh Test Set}
\label{sec:fresh_test}
The test workload (seed 42) and test meshes (seeds 1--10) used above had been looked at while earlier versions of the study were revised (Section~\ref{sec:benchmark_protocol}), so they can no longer be called untouched. Before the final models were trained, a second test set was therefore fixed and written down (\code{archive/v2_no_cost_feature/V3_PROTOCOL.md}): workload seed """
            + str(f['protocol']['workload_seed']) + f", ten new random meshes (seeds {f['protocol']['mesh_seeds'][0]}--{f['protocol']['mesh_seeds'][-1]}), "
            r"""both the standard and the heavy workload. It was evaluated once, after model selection, by \code{EC499tests/evaluate_fresh_test.py}, and no choice was made from it.

""" + _rd.fresh_table() + "\n\\begin{itemize}\n" + items + "\n\\end{itemize}\n"
            + _rd.fresh_sentence() + "\n")


def _greedy_claim():
    """Claims-table cell: D3QN vs Greedy on the original and (if run) the fresh test set."""
    vg = _K['vs_greedy_pct']
    if vg is None:
        return '--'
    fr = _rd.fresh_test()
    fg = fr['workloads']['standard']['fabric']['vs_greedy_pct'] if fr else None
    verdict = ('Mixed' if fg is not None and (vg > 0) != (fg > 0) else 'Not met' if vg > 0 else 'Met')
    txt = (f"\\textbf{{{verdict}}}: Greedy costs {_f(_K['greedy_cost'])}, {abs(vg):.1f}\\% "
           + ('lower' if vg > 0 else 'higher') + " than D3QN")
    if fg is not None:
        txt += f"; on the fresh test set D3QN is {abs(fg):.1f}\\% {'lower' if fg < 0 else 'higher'}"
    return txt


_TOKENS = {
    '@@FRESH_SECTION@@': _fresh_section(),
    '@@FRESH_SENTENCE@@': _rd.fresh_sentence(),
    '@@GREEDY_SENTENCE@@': _rd.greedy_sentence(),
    '@@GREEDY_COST@@': _f(_K['greedy_cost']) if _K['greedy_cost'] is not None else '--',
    '@@VS_GREEDY@@': _f(_K['vs_greedy_pct'], 1) if _K['vs_greedy_pct'] is not None else '--',
    '@@VS_GREEDY_ABS@@': (f"{abs(_K['vs_greedy_pct']):.1f}\\% {'lower' if _K['vs_greedy_pct'] > 0 else 'higher'}"
                          if _K['vs_greedy_pct'] is not None else '--'),
    '@@GREEDY_CLAIM@@': _greedy_claim(),
    '@@PER_FABRIC_TEXT@@': _rd.per_fabric_classical(),
    '@@TOPO_CLS_WINS@@': str(_K['topo_classical_wins']),
    '@@UNSEEN_CLS_WINS@@': str(_K['unseen_classical_wins']),
    '@@UNSEEN_GREEDY_WINS@@': str(_rd.UNSEEN['summary']['routing_cost_wins'].get(_rd.GREEDY, 0)),
    '@@TOURNAMENT_TABLE@@': _rd.tournament_table(),
    '@@MULTISEED_TABLE@@': _rd.multiseed_table(),
    '@@UNSEEN_TABLE@@': _rd.unseen_table(),
    '@@ABLATION_TABLE@@': _ablation_table(),
    '@@ABLATION_TEXT@@': _ablation_text(),
    '@@ORACLE_TABLE@@': _oracle_table(),
    '@@ORACLE_TIME@@': _oracle_time(),
    '@@ORACLE_TEXT@@': _oracle_text(),
    '@@MININET_SECTION@@': _mininet_section() + _mininet_final_section() + _failover_section() + _after_eval_section(),
    '@@HEAVY_SECTION@@': _heavy_section(),
    '@@FORESIGHT_SECTION@@': _foresight_section(),
    '@@V4_SECTION@@': _v4_section(),
    '@@FINAL_EXISTING_SECTION@@': _final_existing_section(),
    '@@BUSINESS_SECTION@@': _business_section(),
    '@@MININET_VERSION@@': _rd.mininet_phrases()['version'],
    '@@MININET_SUMMARY@@': _rd.mininet_phrases()['summary'].replace('%', '\\%') + ('' if _rd.mininet_phrases()['current'] else ' They should be repeated with the current checkpoint before packet-level claims are made for it.'),
    '@@MININET_RUN@@': str((_rd.mininet() or {}).get('analysis', {}).get('source_run_id', 'not available')),
    '@@SECONDARY_TEXT@@': _secondary_text(),
    '@@STATIC_TEXT@@': _static_text(),
    '@@WORKLOAD_TEXT@@': _workload_text(),
    '@@CONSISTENCY_SENTENCE@@': _consistency_sentence(),
    '@@VARIANCE_TEXT@@': _variance_text(),
    '@@POLICY_TEXT@@': _policy_text(),
    '@@HELDOUT_TEXT@@': _heldout_text(),
    '@@SENSITIVITY_TEXT@@': _sensitivity_text(),
    '@@NTESTS@@': str(_rd.test_count()),
    '@@N_E2E@@': str(_rd.all_test_counts()[1]), '@@N_API@@': str(_rd.all_test_counts()[2]),
    '@@N_ALLT@@': str(sum(_rd.all_test_counts())),
    '@@ALLTESTS@@': '{} automated tests ({} unit, {} end-to-end, {} API)'.format(sum(_rd.all_test_counts()), *_rd.all_test_counts()),
    '@@DQN_COST@@': _f(_K['dqn_cost']), '@@BASE_COST@@': _f(_K['base_cost']), '@@OSPF_COST@@': _f(_K['ospf_cost']),
    '@@DQN_LAT@@': _f(_K['dqn_lat'], 1), '@@BASE_LAT@@': _f(_K['base_lat'], 1), '@@OSPF_LAT@@': _f(_K['ospf_lat'], 1),
    '@@DQN_LOSS@@': _f(_K['dqn_loss']), '@@BASE_LOSS@@': _f(_K['base_loss']), '@@OSPF_LOSS@@': _f(_K['ospf_loss']),
    '@@DQN_UTIL@@': _f(_K['dqn_util'], 1), '@@BASE_UTIL@@': _f(_K['base_util'], 1),
    '@@DQN_JIT@@': _f(_K['dqn_jit']), '@@BASE_JIT@@': _f(_K['base_jit']),
    '@@DQN_JAIN@@': _f(_K['dqn_jain'], 3), '@@BASE_JAIN@@': _f(_K['base_jain'], 3),
    '@@BASE_NAME@@': _K['best_baseline'],
    '@@TOPO_WINS@@': str(_K['topo_wins']), '@@TOPO_N@@': str(_K['topo_count']),
    '@@LOST_TOPOS_TEXT@@': _lost_text,
    '@@UNSEEN_WINS@@': str(_K['unseen_wins']), '@@UNSEEN_N@@': str(_K['unseen_count']),
    '@@UNSEEN_DQN_COST@@': _f(_K['unseen_dqn_cost'], 3), '@@UNSEEN_BASE_COST@@': _f(_K['unseen_base_cost'], 3),
    '@@UNSEEN_BASE_NAME@@': _K['unseen_best_base'],
    '@@UNSEEN_MEAN_TEXT@@': _unseen_mean_text(),
    '@@RATIO_TEXT@@': _ratio_text(),
    '@@DEPLOYED_GAMMA@@': f"{_K['deployed_gamma']:g}",
    '@@DEPLOYED_SEED@@': str(_K['deployed_seed']),
    '@@MULTISEED_TEXT@@': _multiseed_text(),
    '@@MS_FAB_BEAT@@': str(_multiseed_stats()[0]), '@@MS_UNSEEN_BEAT@@': str(_multiseed_stats()[1]),
    '@@MS_N@@': str(_multiseed_stats()[2]),
    '@@EPISODES@@': f"{_K['episodes']:,}".replace(',', '{,}'), '@@FLOWS@@': str(_K['flows_per_episode']),
    '@@DECISIONS@@': f"{_K['decisions']:,}".replace(',', '{,}'), '@@TRAIN_TIME@@': f"{_K['train_time_s']:.0f}",
    '@@P99_DQN@@': _f(_p99['DQN (Ours)'], 1), '@@P99_BASE@@': _f(_p99[_K['best_baseline']], 1),
    '@@P99_OSPF@@': _f(_p99['OSPF (RFC 2328)'], 1),
}
CHAPTER_4_EVAL_RESULTS = _rd.fill_ha(CHAPTER_4_EVAL_RESULTS)
for _tok, _val in _TOKENS.items():
    CHAPTER_4_EVAL_RESULTS = CHAPTER_4_EVAL_RESULTS.replace(_tok, _val)
_left = [t for t in set(__import__('re').findall(r'@@[A-Z0-9_]+@@', CHAPTER_4_EVAL_RESULTS))]
if _left:
    raise RuntimeError(f"Unfilled report tokens: {_left}")
