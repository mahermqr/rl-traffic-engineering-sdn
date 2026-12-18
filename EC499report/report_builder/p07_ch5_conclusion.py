# Chapter 5: Conclusion (every number is read from the saved results; see results_data.py)

import results_data as _rd

_K = _rd.key_numbers()
_MNP = _rd.mininet_phrases()
_P = '\\%'


def _f(x, nd=2):
    return f"{x:.{nd}f}"


def _signed(x, nd=2):
    return f"{x:+.{nd}f}".replace('-', '$-$')


def _main_results():
    base = _K['best_baseline'].split(' (')[0]
    clear, unclear, n = _rd.consistency_lists()
    vg = _K['vs_greedy_pct']
    fr = _rd.fresh_test()
    fg = fr['workloads']['standard']['fabric']['vs_greedy_pct'] if fr else None
    cls_lost = sum(1 for i in range(_K['topo_count'])
                   if _rd.TOURNAMENT['routing_cost'][_rd.DQN][i]
                   > min(_rd.TOURNAMENT['routing_cost'][a][i] for a in _rd.CLASSICAL) + 1e-9)
    p1 = (f"In the closed-loop software model, D3QN (base) has a lower mean routing cost than each of the five classical "
          f"methods on the reference fabrics ({_f(_K['dqn_cost'])} against {_f(_K['base_cost'])} for {base}, the strongest) "
          f"and is cheaper than all of them on {_K['unseen_classical_wins']} of {_K['unseen_count']} unseen random meshes. "
          f"This is an advantage on average: on {cls_lost} of {_K['topo_count']} fabrics the classical method that suits "
          f"that fabric best is cheaper (Section~\\ref{{sec:results}}), and over {n} paired seed--fabric cases the "
          f"advantage is reliable against {_rd.join_names(clear)} but not against {_rd.join_names(unclear)}.")
    p2 = (f"Against the Greedy rule, which computes the same cost for every candidate and takes the cheapest, D3QN (base) "
          f"is level: {abs(vg):.1f}{_P} {'dearer' if vg > 0 else 'cheaper'} on the original test set"
          + (f" and {abs(fg):.1f}{_P} {'dearer' if fg > 0 else 'cheaper'} on the fresh one" if fg is not None else '')
          + ". With a discount factor of zero and the post-placement cost in its state, the best it can do is reproduce "
          "Greedy, and the agents trained to look ahead ($\\gamma=0.9$) were worse. ")
    fs = _rd.foresight()
    sp = _rd.strong_planner_dev()
    if fs:
        st, hv = fs['summary']['standard'], fs['summary']['heavy']
        p2 += (f"The foresight analysis (Section~\\ref{{sec:foresight}}) shows that Greedy is not optimal: knowing the "
               f"actual future flows would make it {_f(st['rollout_gain_over_greedy_pct']['mean'], 1)}{_P} cheaper on "
               f"standard and {_f(hv['rollout_gain_over_greedy_pct']['mean'], 1)}{_P} cheaper on heavy traffic. ")
    if sp:
        x = sp['summary']['standard']
        p2 += (f"Without that knowledge, only a variance-reduced planner that simulates many possible futures beat Greedy "
               f"({_f(x['mean_gain_pct'], 1)}{_P} on development data), and it needs seconds per decision.")
    t3, r3 = _rd.final_untouched()
    p3 = ''
    if r3:
        h, s = r3['gain']['heavy/fabric'], r3['gain']['standard/fabric']
        p3 = (f"The final D3QN learns from that planner when to override Greedy, at the cost of one forward pass. On its own "
              f"untouched test set it is {_f(h['mean'])}{_P} cheaper than Greedy under heavy load (95{_P} interval "
              f"{_f(h['ci95'][0])} to {_f(h['ci95'][1])}) and level under standard load ({_signed(s['mean'])}{_P}, interval "
              f"{_signed(s['ci95'][0])} to {_signed(s['ci95'][1])}), and it is never significantly worse than Greedy on the "
              "two earlier test sets (Section~\\ref{sec:v4}). ")
    m = _rd.mininet_final()
    if m:
        def d(topo, proto):
            return m['pairs'][(topo, proto, 'd3qn_final_vs_greedy')]['throughput_mbps']['mean_improvement']
        p3 += (f"In Mininet it is close to Greedy on the Fat-Tree ({_signed(d('fattree', 'tcp'), 1)}~Mbps for TCP, "
               f"{_signed(d('fattree', 'udp'), 1)}~Mbps for UDP) but clearly worse on the Tree ({_signed(d('tree', 'tcp'), 1)} "
               f"and {_signed(d('tree', 'udp'), 1)}~Mbps). The trials start from an idle network, which the model never "
               "saw in training (Section~\\ref{sec:mininet_final}).")
    p4 = ("The practical gain from learning is therefore small. A Greedy rule built on the same cost model needs no "
          "training and is nearly as good; the final model adds a few per cent under heavy load on congested networks like "
          "those it was trained on, and can be worse elsewhere. The more lasting results of the project are the platform, which "
          "connects learning, an OpenFlow controller and a dashboard and can be rerun from saved data, and the evaluation "
          "method: a learned router should be compared with the greedy rule that optimises its own objective, on test sets "
          "fixed before training, and checked at packet level under loads it was not trained on.")
    return '\n\n'.join(x for x in (p1, p2, p3, p4) if x)


_ALL = _rd.all_test_counts()

CHAPTER_5_CONCLUSION = r'''
\chapter{Conclusion}
\label{chap:conclusion}

\section{Work Completed}
The project built a software-defined traffic-engineering prototype that combines network-state monitoring, candidate-path generation, a trained routing agent and OpenFlow rule installation, together with routing baselines, a web dashboard, automated tests and a list of standby controller endpoints. Routing is trained as a sequence of decisions over a stream of flow arrivals, with one cost definition shared by training, the controller, the benchmarks and the dashboard, and models are chosen on a validation set kept apart from the test sets. The @@NTESTS@@ unit and integration tests (two Mininet-only tests are skipped without Mininet), @@N_E2E@@ end-to-end tests and @@N_API@@ API tests pass, and the packet-level experiments completed @@MN_N@@ trials with D3QN (base), @@MNF_N@@ trials with the final model and @@FO_N@@ trials of the fast-failover groups, which protect the first link of a flow but not its return path or any other link (Section~\ref{sec:failover_test}).

\section{Main Results and Usefulness}
@@MAIN_RESULTS@@

The controller-endpoint test shows only that a client request is retried on a standby process on the same host (@@HA_RECOVERY@@~ms); it does not show uninterrupted forwarding.

\section{Limitations}
The results come from a queue model and from packet emulation on one virtual machine. In the model, delay and loss follow an M/M/1/K queue and jitter is a heuristic estimate. In Mininet there were 10 repeats per condition on one host, the background stream could end before the measured transfer, and TCP retransmissions were not recorded. The route selector sees 22 summary features and at most four candidates, so it cannot represent every network state or route, and the final model was trained only on congested networks and lost to Greedy on the Mininet Tree. Changes made afterwards (a load guard, link-failure handling and two controller fixes, Section~\ref{sec:after_eval}) have not been measured in packet trials. In the tested version, the fast-failover group protects only the first link of a flow in one direction and the controller does not react to other link failures; the WCMP group is not used by the live controller, and the controller endpoints share one host and no state. Hardware switches, production traffic and other network classes remain untested.
'''

for _tok, _val in {
    '@@MAIN_RESULTS@@': _main_results(),
    '@@NTESTS@@': str(_ALL[0]), '@@N_E2E@@': str(_ALL[1]), '@@N_API@@': str(_ALL[2]),
    '@@MN_N@@': str(_MNP['n']),
    '@@FO_N@@': str(sum(c['n'] for c in (_rd.failover() or {}).get('conditions', {}).values())),
    '@@MNF_N@@': str((_rd.mininet_final() or {}).get('trials', 0)),
}.items():
    CHAPTER_5_CONCLUSION = CHAPTER_5_CONCLUSION.replace(_tok, _val)

CHAPTER_5_CONCLUSION = _rd.fill_ha(CHAPTER_5_CONCLUSION)
