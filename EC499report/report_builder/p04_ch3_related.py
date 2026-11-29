# Chapter 3: Related Work

CHAPTER_3_RELATED = r'''
\chapter{Related Work}
\label{chap:related}

This chapter reviews systems relevant to the project's route selector, controller integration, and evaluation. Recent work is considered first, followed by the earlier routing methods used as references. The purpose is to explain the design choices, rather than to claim that this prototype replaces those systems.

\section{Recent Learning-Based Routing Systems}
\subsection{ENERO}
ENERO combines a graph-based reinforcement-learning policy with a local-search stage to improve WAN routing configurations \cite{almasan2022enero}. Its two-stage design is relevant because it shows that a learned decision can be combined with a conventional optimisation method. The present project instead selects one of four candidate paths using a fixed summary vector. This is simpler to integrate with the controller, but retains less information about the graph.

\subsection{Graph-Based Routing Agents}
Almasan et al. combine graph neural networks with reinforcement learning for an optical-routing use case \cite{almasan2022gnn}. Their work evaluates transfer to unseen topologies. It informs the choice to examine transfer separately in this project, while also identifying a limitation of the ten-feature representation. The current implementation uses path summaries and does not implement a graph neural network; its transfer results therefore apply only to the sampled graphs and workloads.

\subsection{RouteNet-Fermi}
RouteNet-Fermi predicts network delay, jitter, and loss using a graph neural network \cite{almasan2022routenet}. It is a performance model rather than the same route-selection task. Its relevance is the need to represent topology, traffic, and queue behaviour accurately. The present project uses a simpler analytical queue model and checks it against separate packet-emulation observations. Results from the two evaluation methods are reported separately.

\section{Earlier Systems and Routing Baselines}
RL-Routing studies reinforcement-learning routing with throughput and delay rewards and compares it with OSPF and least-loaded routing \cite{chen2020rlrouting}. This supports the inclusion of simple routing baselines in the project. Stampa et al. also investigate learned routing configurations for reducing delay \cite{stampa2017deep}. The local plain-DQN ablation is a project implementation baseline, not a reproduction of either publication.

Earlier SDN systems demonstrate other ways to allocate traffic. Hedera schedules flows in data-centre networks \cite{al2010hedera}, while B4 and SWAN use centralised optimisation for WAN traffic allocation \cite{jain2013b4,hong2013achieving}. They provide context for controller-based traffic management, but differ from the small virtual testbed and per-flow route selector built here.

The project also compares with shortest-path and equal-cost forwarding methods \cite{moy1998ospf}. These baselines are useful because they are inexpensive and provide predictable reference behaviour. Least-loaded routing provides a further check on whether the trained model offers a practical benefit over a load-aware heuristic.

\section{Learned Routing Against Strong Baselines}\label{sec:strong_baselines_lit}
Most reported gains of learned routing are measured against baselines that ignore load, such as OSPF, shortest-path, ECMP or a random choice among candidate paths. When the reference is a strong optimiser the picture changes. A multi-agent GNN that sets OSPF weights beat default OSPF clearly but was only comparable to the constraint-programming optimiser DEFO, within about 2\% on an unseen topology \cite{bernardez2021ml}; its successor matched several TE optimisers across more than 75 topologies while being orders of magnitude faster \cite{bernardez2023magnneto}. Teal satisfies more demand than optimisers that are given a time budget but is near-optimal, not better, against a linear program that is allowed to finish \cite{xu2023teal}. In ``Learning to Route'', optimal oblivious routing was hard to beat and the learned agent won only on demand matrices with exploitable structure \cite{valadarsky2017learning}, and DOTE, which learns directly from demand history without RL, reported a reinforcement-learning TE baseline performing poorly \cite{perry2023dote}. The closest published setting to this project, a DQN with a graph network choosing among the four shortest paths, was not compared with any load-aware greedy rule \cite{almasan2022gnn}. No work reviewed here shows a learned policy beating a greedy rule that minimises the post-placement cost for per-flow online routing with random arrivals.

Theory gives a reason. Under random arrivals simple greedy rules are close to the best policy that does not know the future: two random choices already give an exponential improvement over one in load balancing \cite{mitzenmacher2001power}, and a greedy ``Bayes selector'' has bounded regret against the hindsight optimum in a broad class of online allocation problems \cite{vera2021bayesian}. Where learned policies have improved on a strong heuristic, they learned only a correction to it and compared on the same instance: residual policy learning \cite{silver2018residual}, a greedy-rollout baseline in learned combinatorial optimisation \cite{kool2019attention}, and rollout with the heuristic as the base policy, which cannot be worse than the heuristic when its costs are estimated accurately \cite{bertsekas2020rollout}. A lower discount factor can also act as a regulariser \cite{amit2020discount}, which is consistent with the $\gamma=0$ models doing better than the $\gamma=0.9$ models in this project. These results shaped the final analyses: Greedy (Min Cost) is included as a baseline everywhere, and Chapter~\ref{chap:project} measures how much any policy could gain by looking ahead (Section~\ref{sec:foresight}).

\section{How Related Work Informed the Project}
Table~\ref{tab:related_work} relates the reviewed systems to the final implementation.

\begin{table}[htbp]
\centering
\caption{Related Systems and Their Relevance to the Project}
\label{tab:related_work}
\small
\begin{tabularx}{\textwidth}{p{3.0cm} >{\raggedright\arraybackslash}X >{\raggedright\arraybackslash}X}
\toprule
System or approach & Relevant feature & Project design decision \\
\midrule
ENERO (2022) & Learned routing combined with local search & Compare the neural policy with a separate heuristic-assisted mode. \\
DRL with GNNs (2022) & Graph-based representation and transfer tests & Keep the present input small and state its transfer limits. \\
RouteNet-Fermi (2023) & Learned prediction of network performance & Distinguish the analytical model from packet measurements. \\
RL-Routing (2020) & Throughput/delay rewards and routing comparisons & Include SPF and least-loaded baselines. \\
Hedera, B4, and SWAN & Controller-based traffic allocation & Use a controller to install routes and collect counters. \\
\bottomrule
\end{tabularx}
\end{table}

To systematically situate this dissertation within the broader traffic-engineering landscape, Table~\ref{tab:taxonomy} presents a comparative taxonomy contrasting the EC499 platform against representative classical SDN systems, centralized optimization frameworks, and deep reinforcement learning routing architectures across six key architectural dimensions: algorithmic methodology, state observation representation, action space structure, control plane substrate, loop/forwarding safety mechanisms, and empirical evaluation fidelity.

\begin{table}[htbp]
\centering
\caption{Comparative Taxonomy Contrasting EC499 with State-of-the-Art SDN TE and DRL Routing Systems.}
\label{tab:taxonomy}
\scriptsize
\setlength{\tabcolsep}{2.5pt}
\begin{tabularx}{\linewidth}{>{\raggedright\arraybackslash}p{1.7cm} >{\raggedright\arraybackslash}p{2.1cm} >{\raggedright\arraybackslash}X >{\raggedright\arraybackslash}p{1.6cm} >{\raggedright\arraybackslash}p{1.6cm} >{\raggedright\arraybackslash}X >{\raggedright\arraybackslash}X}
\toprule
\textbf{System} & \textbf{Algorithm} & \textbf{State Representation} & \textbf{Action Space} & \textbf{Substrate} & \textbf{Safety Mechanism} & \textbf{Evaluation Fidelity} \\
\midrule
Hedera \cite{al2010hedera} & Demand-fit heuristic & Host flow rates & Discrete path set & OpenFlow & Flow pre-reservation & Hardware \& Mininet \\
B4 / SWAN \cite{jain2013b4,hong2013achieving} & Centralized LP / TE & Tunnel traffic matrices & Continuous split ratios & OpenFlow / BGP & Bandwidth reservations & Production WAN hardware \\
Stampa et al. \cite{stampa2017deep} & Single DQN & Traffic matrix vector & Discrete path index & OpenFlow / Ryu & None (unconstrained) & OMNeT++ discrete-event sim \\
RL-Routing \cite{chen2020rlrouting} & Deep DRL (DDPG) & Link utilization vector & Continuous flow fractions & OpenFlow & Boundary clipping & Mininet network emulation \\
ENERO \cite{almasan2022enero} & DRL + Local Search & Graph (Message-Passing GNN) & Discrete link weights & P4 / OpenFlow & Local search validation & OMNeT++ packet simulation \\
RouteNet-Fermi \cite{almasan2022routenet} & Graph Neural Net & Graph topology \& queues & Performance inference & SDN Telemetry & GNN calibration & Hardware testbed \& sim \\
\midrule
\textbf{EC499 (This Work)} & \textbf{Dueling D3QN + SumTree PER} & \textbf{22-feature per-path state incl.\ post-placement cost} & \textbf{Discrete $K=4$ loopless candidate paths} & \textbf{Ryu OpenFlow 1.3 (Flow/Group)} & \textbf{Precomputed simple paths \& shadow reservation} & \textbf{Closed-loop queue model (fixed test sets) + 160-trial Mininet emulation} \\
\bottomrule
\end{tabularx}
\end{table}

\section{Research Gap}\label{sec:research_gap}
The reviewed work leaves three gaps that this project addresses on a small scale.
\begin{enumerate}
    \item \textbf{Weak baselines.} Most learned-routing results are reported against load-unaware routing (OSPF, shortest path, ECMP). Few compare per-flow learned routing with a greedy rule that optimises the \emph{same} cost after placing the flow, which is the natural strongest baseline (Section~\ref{sec:strong_baselines_lit}). This project includes that rule (Greedy, Min Cost) in every comparison and reports where it wins.
    \item \textbf{Evaluation protocol.} Learned routers are often tuned and tested on the same traffic. This project separates training, validation and test data, fixes later test sets in writing before the models are trained, and uses paired confidence intervals over several training seeds.
    \item \textbf{From simulation to a working controller.} Many studies stay in simulation. This project runs the policy inside an OpenFlow~1.3 controller with a dashboard and a standby controller, and checks it with packet-level Mininet trials.
\end{enumerate}
The project also asks the question the literature raises but rarely tests directly: when a policy matches a strong greedy rule, is the reason the learning method or the problem itself? A foresight analysis and a planner-taught version of the model, the final D3QN answer it for this setting (Sections~\ref{sec:foresight} and~\ref{sec:v4}).

\section{Chapter Summary}
The reviewed work supports the use of network-state information, reproducible comparisons, and explicit transfer tests. The project brings these ideas together in a smaller software prototype with controller integration, a dashboard, and separate recovery tests. The next chapter describes the implemented modules, the experiment procedures, and the final results.
'''
