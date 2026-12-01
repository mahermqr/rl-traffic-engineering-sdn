# Chapter 5: Conclusion

CHAPTER_5_CONCLUSION = r'''
\chapter{Conclusion}
\label{chap:conclusion}

\section{Work Completed}
The project developed a software-defined traffic-engineering prototype that combines network-state monitoring, candidate-path generation, a trained routing agent, and OpenFlow rule installation. The implementation also includes routing baselines, a web dashboard, automated tests, and an active/standby controller-endpoint pool. The resulting system provides a practical environment for inspecting route choices and repeating controlled comparisons.

The work met the implementation objectives by connecting the learning components to the controller and providing saved test outputs. The routing problem is trained as a sequential decision over streams of flow arrivals, with one reward definition shared by training, the live controller, the benchmarks and the dashboard, and models are selected on a validation set that is disjoint from the test set. The @@NTESTS@@ automated checks pass for the behaviours covered by the suite, and the packet experiment completed @@MN_N@@ trials with @@MN_VERSION@@.

\section{Main Results and Usefulness}
In the closed-loop software model, the deployed D3QN policy has a lower mean composite routing cost than the five classical routing methods (@@DQN_COST@@ versus @@BASE_COST@@ for @@BASE_NAME@@ and @@OSPF_COST@@ for OSPF), with mean modelled delay of @@DQN_LAT@@~ms against @@BASE_LAT@@~ms and @@OSPF_LAT@@~ms, and is cheaper than all of them on @@UNSEEN_CLS_WINS@@ of @@UNSEEN_N@@ unseen random topologies. @@CONSISTENCY_SENTENCE@@ @@HEAVY_SENTENCE@@ @@CONCLUSION_CAVEAT@@

@@GREEDY_SENTENCE@@ @@FRESH_SENTENCE@@ The honest summary of the learning result is therefore that a dueling double DQN, trained from the reward alone, learns to approximate the one-step minimum-cost choice to within a few percent and so improves on conventional routing on average, but this project gives no consistent evidence that it does better than computing that choice directly: it is cheaper than Greedy on one test set and dearer on the other. The added value of reinforcement learning over Greedy would have to come from information or look-ahead that Greedy lacks; the $\gamma=0.9$ models, which do look ahead, were worse on average in this benchmark. @@FORESIGHT_SENTENCE@@

@@MN_SUMMARY@@ The detailed comparisons and intervals are reported in Chapter~\ref{chap:project}. The practical lesson is that a trained policy should be assessed against simple load-aware methods, and against a greedy rule that optimises its own objective, for the intended workload.

The recovery tests separately demonstrate local standby selection and client HTTP retry. The reported @@HA_PROMO@@~ms bookkeeping observation and @@HA_RECOVERY@@~ms client-recovery observation describe different operations; neither establishes uninterrupted packet forwarding.

\section{Limitations}
The results are limited to software models and packet emulation on a virtualised host. The route selector uses 22 summary features and at most four candidates, so it cannot represent every possible network state or route@@MN_LIMIT@@. Modelled jitter and loss must be distinguished from iperf and ICMP measurements. In addition, the fixed-duration background stream can finish before the measured packet transfer ends.

The endpoint pool does not maintain consistent replicated controller state, and its HTTP tests do not measure OpenFlow reconnection or packet continuity. Hardware-switch performance, production availability, and arbitrary-topology generalisation remain unverified. Within these limits, the project delivers a working platform, repeatable procedures, and recorded results that can support further development.
'''

from results_data import key_numbers as _key_numbers, test_count as _test_count
_K = _key_numbers()
from results_data import mininet_phrases as _mnp
import results_data as _rd  # noqa: E402
_MNP = _mnp()


def _conclusion_caveat():
    fr, ur = _K['fab_ratio'], _K['unseen_ratio']
    d = 'DQN (Ours)'
    best_fab_base = min((a for a in fr if a != d), key=lambda a: fr[a])
    best_uns = min((a for a in ur if a != d), key=lambda a: ur[a])
    txt = (f"Weighting every topology equally (cost relative to the cheapest algorithm on that topology), D3QN scores "
           f"{fr[d]:.3f} on the reference fabrics against {fr[best_fab_base]:.3f} for {best_fab_base}, and "
           f"{ur[d]:.3f} on the unseen meshes against {ur[best_uns]:.3f} for {best_uns} (1.000 = cheapest everywhere). ")
    lost = _K['topo_count'] - _K['topo_wins']
    if lost:
        import results_data as _rd
        t = _rd.TOURNAMENT
        margins = []
        for i, topo in enumerate(t['topologies']):
            costs = {a: t['routing_cost'][a][i] for a in t['routing_cost']}
            best = min(costs.values())
            if costs[d] > best:
                margins.append(f"{_rd._short(topo)} by {100.0 * (costs[d] - best) / best:.1f}\\%")
        txt += (f"D3QN is not the cheapest algorithm on {lost} of the "
                f"{_K['topo_count']} fabrics (it is above the cheapest on {', '.join(margins)}).")
    return txt


for _tok, _val in {
    '@@DQN_COST@@': f"{_K['dqn_cost']:.2f}", '@@BASE_COST@@': f"{_K['base_cost']:.2f}",
    '@@OSPF_COST@@': f"{_K['ospf_cost']:.2f}", '@@BASE_NAME@@': _K['best_baseline'],
    '@@DQN_LAT@@': f"{_K['dqn_lat']:.1f}", '@@BASE_LAT@@': f"{_K['base_lat']:.1f}",
    '@@OSPF_LAT@@': f"{_K['ospf_lat']:.1f}", '@@CONCLUSION_CAVEAT@@': _conclusion_caveat(), '@@MN_N@@': str(_MNP['n']), '@@MN_VERSION@@': _MNP['version'], '@@MN_SUMMARY@@': _MNP['summary'].replace('%', '\\%'), '@@MN_LIMIT@@': ('' if _MNP['current'] else ', and the packet-level trials have not yet been repeated with the current model') + ('' if _MNP['link_specs'] else ', and the reported packet-level trials were run before the controller loaded the real emulated link capacities and delays'), '@@UNSEEN_WINS@@': str(_K['unseen_wins']), '@@HEAVY_SENTENCE@@': _rd.heavy_sentence(),
    '@@UNSEEN_N@@': str(_K['unseen_count']), '@@NTESTS@@': str(_test_count()),
    '@@UNSEEN_CLS_WINS@@': str(_K['unseen_classical_wins']), '@@GREEDY_SENTENCE@@': _rd.greedy_sentence(),
    '@@FRESH_SENTENCE@@': _rd.fresh_sentence(),
    '@@CONSISTENCY_SENTENCE@@': _rd.consistency_sentence(),
    '@@FORESIGHT_SENTENCE@@': (_rd.foresight_sentence() + ' ' + _rd.v4_sentence() + ' ' + _rd.final_existing_sentence()
                               + ((' In Mininet, however, the final model (like its first-round version) was clearly worse than Greedy on the Tree '
                                  if _rd.mininet_final()['model'] == 'final' else
                                  ' In Mininet, however, the planner-taught model (first-round version) was clearly worse than Greedy on the Tree ')
                                  + 'topology, whose link capacities differ from the training topologies (Section~\\ref{sec:mininet_final}), so its '
                                  'gain is shown only for the kinds of network it was trained on.' if _rd.mininet_final() else '')).strip(),
}.items():
    CHAPTER_5_CONCLUSION = CHAPTER_5_CONCLUSION.replace(_tok, _val)

import results_data as _rd_ha  # noqa: E402
CHAPTER_5_CONCLUSION = _rd_ha.fill_ha(CHAPTER_5_CONCLUSION)
