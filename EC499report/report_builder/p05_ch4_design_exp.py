# Chapter 4: The Proposed System (Part 1 - Design and Experiments)

CHAPTER_4_DESIGN_EXP = r'''% ============================================================================
% CHAPTER 4: THE PROPOSED SYSTEM (DESIGN, EXPERIMENTS, EVALUATION, RESULTS)
% ============================================================================
\chapter{Project Design and Implementation}
\label{chap:project}

This chapter documents the completed system and its tests. It follows the department template through four sections: \textbf{Design} (Section~\ref{sec:design}), \textbf{Experiments} (Section~\ref{sec:experiments}), \textbf{Testing \& Evaluation} (Section~\ref{sec:testing}), and \textbf{Results and Discussion} (Section~\ref{sec:results}).

% ----------------------------------------------------------------------------
% 4.1 DESIGN
% ----------------------------------------------------------------------------
\section{Design}
\label{sec:design}

\subsection{Requirements and Implemented Modules}
The design translates the project objectives into cooperating modules. Routing must obtain network-state information, generate valid candidates, select a route, and install forwarding rules. The dashboard and saved logs allow that behaviour to be inspected. Table~\ref{tab:implemented_modules} identifies the main files.

\begin{table}[htbp]
\centering
\caption{Implemented Modules and Their Responsibilities}
\label{tab:implemented_modules}
\small
\begin{tabularx}{\textwidth}{p{5.0cm} >{\raggedright\arraybackslash}X}
\toprule
Module & Responsibility \\
\midrule
\code{controller/}\newline\code{main_controller.py} & Receives switch events and packet-in messages, coordinates discovery, and requests statistics. \\
\code{controller/}\newline\code{state_manager.py} & Maintains topology, host locations, link counters, path candidates, and software-model flow state. \\
\code{agent/}\newline\code{dqn_router.py} & Defines networks, action selection, training updates, and checkpoint handling. \\
\code{agent/}\newline\code{prioritized_replay.py} & Stores transitions and samples them using cumulative priorities. \\
\code{controller/}\newline\code{policy_selector.py} & Provides the common pure and heuristic-assisted selection interface. \\
\code{controller/}\newline\code{routing_module.py} & Converts selected routes into OpenFlow forwarding rules. \\
\code{controller/}\newline\code{web_dashboard.py} & Provides telemetry, inspection, and software-model controls. \\
\code{controller/}\newline\code{ha_controller_pool.py} & Probes endpoints and retries client requests through a standby. \\
\bottomrule
\end{tabularx}
\end{table}

\subsection{Implementation Considerations}
The controller and scientific tools use separate Python environments because their dependencies differ. The runner preserves the virtual-environment interpreter path so Ryu can import its required packages. A short unscored transport stream precedes the ping measurements, allowing host learning and reactive rule installation. Its output is retained alongside the measured data.

Dashboard controls that manipulate software-model state are distinct from operations on the live Mininet forwarding plane. HTTP recovery is also tested separately from routing-policy performance; experimental fast-failover groups are disabled in the packet comparison.


\subsection{Top-Level Closed-Loop Control Architecture}
The proposed platform operates as an autonomous closed-loop control system structured across three functional planes: the \textbf{Data Plane}, the \textbf{Control Plane}, and the \textbf{Intelligence Plane}. Figure~\ref{fig:closed_loop_arch} illustrates the top-level architectural layout and the continuous interaction cycle.

\begin{figure}[htbp]
\centering
\begin{tikzpicture}[
    scale=0.88, every node/.style={transform shape},
    planebox/.style={draw=gray!30, fill=gray!4, rounded corners=6pt, dashed},
    swbox/.style={draw=orange!80!black, fill=orange!12, rounded corners=4pt, thick, align=center, minimum width=2.1cm, minimum height=0.95cm, font=\scriptsize\bfseries},
    ctrlbox/.style={draw=blue!80!black, fill=blue!12, rounded corners=4pt, thick, align=center, minimum width=2.1cm, minimum height=0.95cm, font=\scriptsize\bfseries},
    drlbox/.style={draw=teal!80!black, fill=teal!12, rounded corners=4pt, thick, align=center, minimum width=2.1cm, minimum height=0.95cm, font=\scriptsize\bfseries},
    lbl/.style={font=\footnotesize\bfseries, color=gray!70!black},
    arr/.style={->, >=Stealth, thick},
    darr/.style={<->, >=Stealth, thick}
]

% Background Planes
\draw[planebox] (-1.4, -0.75) rectangle (13.4, 0.95);
\draw[planebox] (-1.4, 1.45) rectangle (13.4, 3.15);
\draw[planebox] (-1.4, 3.65) rectangle (13.4, 5.35);

% Data Plane
\node[swbox] (sw1) at (0.0, 0.0) {OVS Switch $S_1$\\ {\tiny (LLDP Forwarding)}};
\node[swbox] (sw2) at (4.0, 0.0) {OVS Switch $S_2$\\ {\tiny (Port Counters)}};
\node[swbox] (sw3) at (8.0, 0.0) {OVS Switch $S_3$\\ {\tiny (Software Flow Table 0)}};
\node[swbox] (sw4) at (12.0, 0.0) {OVS Switch $S_4$\\ {\tiny (Buffer Queues)}};
\draw[thick, double, color=gray!60!black] (sw1) -- (sw2) -- (sw3) -- (sw4);
\node[lbl, anchor=west] at (-1.2, 0.72) {DATA PLANE (Infrastructure Layer / OpenFlow 1.3)};

% Control Plane
\node[ctrlbox] (c_topo) at (0.0, 2.2) {Topology Discovery\\ {\tiny (LLDP Snoop)}};
\node[ctrlbox] (c_mon)  at (4.0, 2.2) {Telemetry Collector\\ {\tiny (PortStats Poller)}};
\node[ctrlbox] (c_flow) at (8.0, 2.2) {FlowMod Dispatcher\\ {\tiny (Path Installer)}};
\node[ctrlbox] (c_ha)   at (12.0, 2.2) {HA Controller Pool\\ {\tiny (Health Probes)}};
\node[lbl, anchor=west] at (-1.2, 2.92) {CONTROL PLANE (Ryu Framework / Southbound Engine)};

% DRL Application Plane
\node[drlbox] (d_ksp)   at (0.0, 4.4) {Yen's $K$-Path Pool\\ {\tiny ($K=4$ Loopless Action)}};
\node[drlbox] (d_state) at (4.0, 4.4) {State Encoder\\ {\tiny (10D Norm Vector)}};
\node[drlbox] (d_d3qn)  at (8.0, 4.4) {D3QN Policy Net\\ {\tiny (Dueling Double DQN)}};
\node[drlbox] (d_per)   at (12.0, 4.4) {Binary SumTree PER\\ {\tiny ($O(\log N)$ Sampling)}};
\node[lbl, anchor=west] at (-1.2, 5.12) {INTELLIGENCE PLANE (Deep Reinforcement Learning Engine)};

% Collinear Orthogonal Connections
\draw[arr, color=orange!80!black] (sw1) -- node[right, font=\tiny, fill=white, inner sep=1pt] {LLDP Snoop} (c_topo);
\draw[arr, color=blue!80!black] (c_topo) -- node[right, font=\tiny, fill=white, inner sep=1pt] {Graph $G(V,E)$} (d_ksp);

\draw[arr, color=orange!80!black] (sw2) -- node[right, font=\tiny, fill=white, inner sep=1pt] {OFPPortStatsReply} (c_mon);
\draw[arr, color=teal!80!black] (c_mon) -- node[right, font=\tiny, fill=white, inner sep=1pt] {$\Delta t$ Raw Stats} (d_state);

\draw[arr, color=teal!80!black] (d_ksp) -- node[above, font=\tiny, fill=white, inner sep=1.5pt] {$K$ Candidate Paths} (d_state);
\draw[arr, color=teal!80!black] (d_state) -- node[above, font=\tiny, fill=white, inner sep=1.5pt] {State $\mathbf{s} \in \mathbb{R}^{10}$} (d_d3qn);
\draw[darr, color=purple!70!black] (d_d3qn) -- node[above, font=\tiny, fill=white, inner sep=1.5pt] {TD Error $\delta$} (d_per);

\draw[arr, color=blue!80!black] (d_d3qn) -- node[right, font=\tiny, fill=white, inner sep=1pt] {Selected Path $a^*$} (c_flow);
\draw[arr, color=blue!80!black] (c_flow) -- node[right, font=\tiny, fill=white, inner sep=1pt] {OFPFlowMod (Add/Mod)} (sw3);

\draw[darr, color=blue!80!black] (c_ha) -- node[right, font=\tiny, fill=white, inner sep=1pt] {Multi-Target OFP} (sw4);
\end{tikzpicture}
\caption{Closed-Loop SDN Control Plane and DRL Application Architecture.}
\label{fig:closed_loop_arch}
\end{figure}

The closed loop operates continuously:
\begin{enumerate}
    \item Open vSwitch (OVS) switches in the Data Plane execute packet forwarding via software flow tables.
    \item The Ryu controller polls port counters at a configurable interval ($3.0$~s by default in \code{config.py} for Mininet packet runs, or $1.0$~s during high-frequency telemetry evaluation) using \code{OFPPortStatsRequest}.
    \item First-order differentials $\Delta tx\_bytes$ are computed to derive instantaneous link load $\lambda_e(t)$ and utilization $u_e(t) = \lambda_e(t) / C_e$.
    \item The State Encoder synthesizes a normalized 22-dimensional state vector $\mathbf{s}_t \in \mathbb{R}^{22}$ for the arriving flow (its source, destination and demand).
    \item The PyTorch D3QN engine performs a forward inference pass ($0.24$~ms) to select a candidate loopless path $a_t^* = \arg\max_a Q(\mathbf{s}_t, a)$.
    \item The FlowMod Dispatcher generates \code{OFPFlowMod} messages instructing switches to program corresponding forwarding rules.
    \item Experiences $(\mathbf{s}_t, a_t, r_t, \mathbf{s}_{t+1}, d_t)$ are stored in the binary SumTree PER buffer for asynchronous training.
\end{enumerate}

\subsection{22-Dimensional State Representation and Action Masking}
\label{sec:state_space}
The agent decides one path per arriving flow. Its state therefore describes the $K=4$ candidate paths \emph{for that flow}, including the flow's demand $b$ (Mbps). For each candidate $P_i$ the state manager computes five features, and two global features are appended, giving $5K+2 = 22$ values in $[0,1]$ (Table~\ref{tab:state_vector}).

\begin{table}[htbp]
\centering
\caption{22-Dimensional Normalized State Vector ($K=4$ candidate paths, $i = 0,\dots,3$)}
\label{tab:state_vector}
\scriptsize
\begin{tabularx}{\textwidth}{c l X l}
\toprule
\textbf{Indices} & \textbf{Feature} & \textbf{Description} & \textbf{Normalization} \\
\midrule
$s_{0..3}$ & $\hat{u}_i$ & Current bottleneck utilization of $P_i$ (polled load plus decaying shadow reservations) & $\min(1, \max_{e \in P_i} u_e)$ \\
$s_{4..7}$ & $\hat{u}^{+}_i$ & Projected bottleneck utilization if the flow is placed on $P_i$ & $\min\!\left(1, \max_{e \in P_i}(u_e + b/c_e)\,/\,1.5\right)$ \\
$s_{8..11}$ & $\hat{D}_i$ & End-to-end delay of $P_i$ (propagation plus queueing) & $\log(1+D_i)/\log(1+1000\text{ ms})$ \\
$s_{12..15}$ & $\hat{H}_i$ & Hop count of $P_i$ & $\min(1, H_i/10)$ \\
$s_{16..19}$ & $\hat{C}_i$ & Routing cost (Eq.~\ref{eq:reward_full}) the flow would have on $P_i$ after placement: load $u_e + b/c_e$ on every link, M/M/1/K delay and loss & $\min\!\left(1, \log(1+C_i)/\log(1+1000)\right)$ \\
$s_{20}$ & $\hat{u}_{\text{peak}}$ & Peak utilization over all links & $\min(1, \max_{e \in E} u_e)$ \\
$s_{21}$ & $\hat{b}$ & Flow demand & $\min(1, b / 100\text{ Mbps})$ \\
\bottomrule
\end{tabularx}
\end{table}

The projected-utilization feature is what lets the agent account for link \emph{capacity}: a lightly loaded but thin link (e.g.\ the 30~Mbps cross-links of the tree fabric) looks attractive to a least-loaded heuristic, yet a 15~Mbps flow would push it to 50\% or more. The logarithmic delay scale keeps paths distinguishable from 2~ms up to the 1~s queueing cap; a linear $D/50$~ms scale saturates at 1.0 for every path of a congested fabric and removes the delay signal exactly when it matters.

\paragraph{Handling Variable Candidate Path Counts and Invalid Action Masking:}
When fewer than $K=4$ loopless paths exist between a pair, two mechanisms keep the formulation consistent:
\begin{enumerate}
    \item \textbf{Worst-case padding:} every feature of a missing candidate is set to $1.0$, so the input keeps a fixed dimension of 22.
    \item \textbf{Masking in action selection and in learning targets:} the greedy and $\epsilon$-greedy choices are restricted to the $K_{\text{avail}}$ existing candidates,
    \begin{equation}
    a^* = \arg\max_{a \in \{0, \dots, K_{\text{avail}}-1\}} Q(\mathbf{s}, a),
    \end{equation}
    and the replay buffer stores $K_{\text{avail}}$ of the \emph{next} state, so the Double-DQN bootstrap maximises only over actions that exist in $\mathbf{s}_{t+1}$ (Section~\ref{sec:training_formulation}). Without the second mask, Q-values of non-existent paths would leak into the targets.
\end{enumerate}

\paragraph{Fixed Summary Path Features vs. True Graph Invariance:}
This 22-dimensional state representation operates on \emph{summary path statistics} rather than raw graph adjacency matrices. This design choice enables the model to ingest paths from different topologies without changing neural network weights or tensor dimensions. However, this is distinct from true graph permutation equivariance (such as that offered by Message-Passing Graph Neural Networks); our zero-shot generalization findings represent empirical transfer over the tested graph distributions, rather than a theoretical proof of arbitrary graph invariance.

\subsection{Candidate Action Space Pruning via 4-Tier Hybrid Diversity Routing}
To bound the number of selectable routes and guarantee loop-freedom, the agent's action space $\mathcal{A}$ is constrained to $K = 4$ loopless candidate paths. Rather than relying solely on Yen's $K$-shortest paths algorithm \cite{yen1971finding}, the state manager (\code{controller/state_manager.py}) synthesizes a 4-tier hybrid candidate pool combining hop-count optimality, edge-disjoint path diversity, and dynamic non-linear load awareness. Figure~\ref{fig:yen_ksp} illustrates the underlying spur-search mechanism of Yen's algorithm utilized during candidate generation.

\begin{figure}[htbp]
\centering
\begin{tikzpicture}[
    scale=0.88, every node/.style={transform shape},
    gnode/.style={circle, draw=blue!80!black, fill=blue!15, thick, minimum size=0.9cm, font=\small\bfseries},
    rootnode/.style={circle, draw=green!70!black, fill=green!20, thick, minimum size=0.9cm, font=\small\bfseries},
    devnode/.style={circle, draw=red!80!black, fill=red!20, thick, minimum size=0.9cm, font=\small\bfseries},
    spurnode/.style={circle, draw=orange!80!black, fill=orange!20, thick, minimum size=0.9cm, font=\small\bfseries},
    path1edge/.style={line width=2.5pt, color=green!60!black, ->, >=Stealth},
    spuredge/.style={line width=2.5pt, color=orange!80!black, ->, >=Stealth, dashed},
    normedge/.style={thick, color=gray!60!black, ->, >=Stealth},
    maskededge/.style={line width=2pt, color=red!70!black, ->, >=Stealth, dotted}
]

% Graph Nodes
\node[rootnode] (S) at (0, 1.8) {$S$};
\node[devnode] (A) at (3.2, 3.5) {$v_{\text{dev}}$};
\node[gnode] (B) at (3.2, 0.1) {$B$};
\node[gnode] (C) at (6.8, 3.5) {$C$};
\node[spurnode] (E) at (6.8, 0.1) {$E$};
\node[rootnode] (D) at (10.0, 1.8) {$D$};

% Edges
\draw[path1edge] (S) -- (A);
\draw[maskededge] (A) -- (C);
\draw[path1edge] (C) -- (D);
\draw[normedge] (S) -- (B);
\draw[spuredge] (A) -- (E);
\draw[normedge] (B) -- (E);
\draw[spuredge] (E) -- (D);

% Edge Labels explicitly placed at safe midpoints
\node[font=\scriptsize\bfseries, color=green!60!black, fill=white, inner sep=1.5pt] at (1.2, 2.9) {Root Path};
\node[font=\scriptsize\bfseries, color=red!70!black, fill=white, inner sep=1.5pt] at (5.0, 3.9) {Masked Edge $(v_{\text{dev}}, C)$};
\node[font=\scriptsize\bfseries, color=green!60!black, fill=white, inner sep=1.5pt] at (8.6, 2.9) {Primary Egress};
\node[font=\scriptsize\bfseries, color=orange!80!black, fill=white, inner sep=2pt] at (4.7, 1.8) {Spur Search};
\node[font=\scriptsize\bfseries, color=orange!80!black, fill=white, inner sep=1.5pt] at (8.6, 0.7) {Spur Path};

% Description Boxes
\node[draw=green!60!black, fill=green!10, rounded corners=3pt, font=\scriptsize, align=left] at (2.2, -1.3) {
\textbf{Shortest Path $P_1$ (Dijkstra):}\\
$S \rightarrow v_{\text{dev}} \rightarrow C \rightarrow D$ (Cost = 14)
};

\node[draw=orange!80!black, fill=orange!10, rounded corners=3pt, font=\scriptsize, align=left] at (7.8, -1.3) {
\textbf{Candidate Path $P_2$ (Spur via $E$):}\\
$S \rightarrow v_{\text{dev}} \rightarrow E \rightarrow D$ (Cost = 18)\\
\textit{Loop-free candidate stored in Queue $B$}
};

\end{tikzpicture}
\caption{Loopless Candidate Route Synthesis via Yen's $K$-Shortest Paths Algorithm.}
\label{fig:yen_ksp}
\end{figure}

The 4-tier candidate routing pipeline computes selectable paths as follows:
\begin{enumerate}
    \item \textbf{Tier 0 ($P_0$ --- Shortest Path):} The global minimum-hop path computed via Dijkstra's algorithm:
    \begin{equation}
    P_0 = \text{Dijkstra}(G, s, t).
    \end{equation}
    \item \textbf{Tier 1 ($P_1$ --- Second Shortest Path):} The second loopless path $P_1 = \text{Yen}_2(G, s, t)$ produced by Yen's deviation search, providing immediate secondary topological proximity.
    \item \textbf{Tier 2 ($P_2$ --- Disjoint Diverse Bypass Path):} Selected from the set of loopless simple paths $\mathcal{P}_{\text{simple}}$ to minimize physical edge overlap with primary path $P_0$:
    \begin{equation}
    P_2 = \arg\min_{P \in \mathcal{P}_{\text{simple}} \setminus \{P_0, P_1\}} |E(P) \cap E(P_0)|,
    \end{equation}
    breaking ties by path hop length. This guarantees an alternate detour path when primary links experience localized bottlenecks.
    \item \textbf{Tier 3 ($P_3$ --- Dynamic Load-Aware Path):} Recomputed on each routing invocation using Dijkstra's algorithm parameterized by a non-linear congestion cost function $c_{\text{dynamic}}(e)$:
    \begin{equation}
    \label{eq:dynamic_cost}
    P_3 = \text{Dijkstra}(G, s, t; \, c_{\text{dynamic}}),
    \end{equation}
    where for edge $e = (u, v)$ with base latency $d_e$ and effective link utilization $u_{\text{eff}}(e)$:
    \begin{equation}
    \label{eq:dynamic_cost_formula}
    c_{\text{dynamic}}(e) = d_e \cdot \left[ 1.0 + 25.0 \cdot \left(\max(0.0, \, u_{\text{eff}}(e) - 0.55)\right)^2 \right].
    \end{equation}
    Below $55\%$ utilization, $c_{\text{dynamic}}(e)$ equals base latency $d_e$; above $55\%$, the cost increases quadratically, steering Tier 3 routing around congested core links.
\end{enumerate}

\paragraph{Active Closed-Loop Shadow Reservation and Decay:}
Because OpenFlow port statistics polling occurs periodically (nominal interval $\Delta t = 3.0$~s in default Mininet configuration, configurable down to $1.0$~s for fast evaluation), multiple elephant flows dispatched in rapid succession can pile up on the same egress link before physical telemetry reflects the increased utilization (micro-herd effect). To prevent this, the controller applies an instantaneous shadow bandwidth reservation $u_{\text{shadow}}(e, t)$ upon path installation, which decays exponentially over time according to a configured half-life $\tau_{1/2} = 1.5$~s:
\begin{equation}
\label{eq:shadow_decay}
u_{\text{shadow}}(e, t) = \sum_{f \in \mathcal{F}_e} \frac{R_f}{C_e} \cdot 2^{-\frac{t - t_{0, f}}{\tau_{1/2}}},
\end{equation}
where $R_f$ is the estimated flow rate (nominal $15.0$~Mbps), $C_e$ is the link capacity, and $t_{0, f}$ is the flow arrival timestamp. The effective utilization consumed by the state encoder and dynamic path generator is thus:
\begin{equation}
\label{eq:effective_utilization}
u_{\text{eff}}(e, t) = u_{\text{meas}}(e, t) + u_{\text{shadow}}(e, t).
\end{equation}

\paragraph{Weighted Cost Multi-Path (WCMP) Softmax Flow Distribution:}
When multipath distribution is enabled via OpenFlow 1.3 Select Group tables (\code{OFPGT_SELECT}), the routing module (\code{controller/routing_module.py}) calculates continuous traffic split proportions across candidate paths using a temperature-scaled Softmax over path quality scores:
\begin{equation}
\label{eq:wcmp_score}
\text{score}(p) = -\left(\beta_{\text{wcmp}} \cdot \max_{e \in p} u_e + 0.05 \cdot \sum_{e \in p} d_e\right),
\end{equation}
where $\beta_{\text{wcmp}} = 4.0$. The normalized flow forwarding probability distribution $P(p)$ is formulated as:
\begin{equation}
\label{eq:wcmp_probability}
P(p) = \frac{\exp\left(\text{score}(p) - \max_{p'} \text{score}(p')\right)}{\sum_{p'' \in \mathcal{P}} \exp\left(\text{score}(p'') - \max_{p'} \text{score}(p')\right)}.
\end{equation}
These continuous probabilities are discretized into integer OpenFlow bucket weights $W(p) \in [1, 100]$:
\begin{equation}
\label{eq:wcmp_bucket_weights}
W(p) = \max\left(1, \, \text{round}\left(100 \cdot P(p)\right)\right),
\end{equation}
which are directly loaded into the OpenFlow switch bucket action list.

\subsection{D3QN Neural Network Architecture}
The D3QN neural network architecture is illustrated in Figure~\ref{fig:d3qn_network}.

\begin{figure}[htbp]
\centering
\begin{tikzpicture}[
    scale=0.82, every node/.style={transform shape},
    neuron/.style={circle, draw=blue!70!black, fill=blue!15, thick, minimum size=0.65cm, inner sep=0pt},
    valneu/.style={circle, draw=teal!70!black, fill=teal!20, thick, minimum size=0.65cm, inner sep=0pt},
    advneu/.style={circle, draw=orange!80!black, fill=orange!20, thick, minimum size=0.65cm, inner sep=0pt},
    outneu/.style={circle, draw=purple!80!black, fill=purple!20, thick, minimum size=0.65cm, inner sep=0pt},
    aggbox/.style={draw=purple!80!black, fill=purple!10, rounded corners=4pt, thick, align=center, font=\scriptsize\bfseries},
    arr/.style={->, >=Stealth, thick}
]

% Input State
\node[neuron] (i1) at (0, 2.5) {};
\node[neuron] (i2) at (0, 1.7) {};
\node[neuron] (i3) at (0, 0.9) {};
\node at (0, 0.2) {$\vdots$};
\node[neuron] (i10) at (0, -0.6) {};
\node[above=0.2cm of i1, font=\footnotesize\bfseries, align=center] {State Vector\\ $\mathbf{s} \in \mathbb{R}^{10}$};

% Shared Layer 1
\node[neuron] (h1_1) at (2.0, 2.8) {};
\node[neuron] (h1_2) at (2.0, 2.0) {};
\node[neuron] (h1_3) at (2.0, 1.2) {};
\node at (2.0, 0.4) {$\vdots$};
\node[neuron] (h1_4) at (2.0, -0.9) {};
\node[above=0.25cm of h1_1, font=\scriptsize\bfseries, align=center] {Dense 64\\ \tiny +LN +ReLU};

% Shared Layer 2
\node[neuron] (h2_1) at (4.4, 2.8) {};
\node[neuron] (h2_2) at (4.4, 2.0) {};
\node[neuron] (h2_3) at (4.4, 1.2) {};
\node at (4.4, 0.4) {$\vdots$};
\node[neuron] (h2_4) at (4.4, -0.9) {};
\node[above=0.25cm of h2_1, font=\scriptsize\bfseries, align=center] {Dense 128\\ \tiny +LN +ReLU};

% Connect Inputs to Hidden
\foreach \i in {i1,i2,i3,i10} {
    \foreach \j in {h1_1,h1_2,h1_3,h1_4} {
        \draw[gray!40] (\i) -- (\j);
    }
}
\foreach \i in {h1_1,h1_2,h1_3,h1_4} {
    \foreach \j in {h2_1,h2_2,h2_3,h2_4} {
        \draw[gray!40] (\i) -- (\j);
    }
}

% Value Stream (Upper)
\node[valneu] (v1) at (6.8, 2.5) {};
\node[valneu] (v2) at (6.8, 1.7) {};
\node[valneu] (v_out) at (8.8, 2.1) {$V$};
\node[above=0.25cm of v1, font=\scriptsize\bfseries, color=teal!70!black, align=center] {Value Stream\\ \tiny $V(s) \in \mathbb{R}$};
\foreach \i in {h2_1,h2_2} {
    \draw[teal!60] (\i) -- (v1);
    \draw[teal!60] (\i) -- (v2);
}
\draw[arr, teal!80!black] (v1) -- (v_out);
\draw[arr, teal!80!black] (v2) -- (v_out);

% Advantage Stream (Lower)
\node[advneu] (a1) at (6.8, 0.2) {};
\node[advneu] (a2) at (6.8, -0.6) {};
\node[advneu] (a3) at (6.8, -1.4) {};
\node[above=0.35cm of a1, font=\scriptsize\bfseries, color=orange!80!black, align=center] {Advantage Stream\\ \tiny $A(s, a) \in \mathbb{R}^K$};
\foreach \i in {h2_3,h2_4} {
    \draw[orange!60] (\i) -- (a1);
    \draw[orange!60] (\i) -- (a2);
    \draw[orange!60] (\i) -- (a3);
}

\node[advneu] (a_out1) at (8.8, 0.6) {$A_1$};
\node[advneu] (a_out2) at (8.8, 0.0) {$A_2$};
\node[advneu] (a_out3) at (8.8, -0.6) {$A_3$};
\node[advneu] (a_out4) at (8.8, -1.2) {$A_4$};
\foreach \i in {a1,a2,a3} {
    \draw[orange!70] (\i) -- (a_out1);
    \draw[orange!70] (\i) -- (a_out2);
    \draw[orange!70] (\i) -- (a_out3);
    \draw[orange!70] (\i) -- (a_out4);
}

% Dueling Aggregation Block
\node[aggbox, minimum width=2.4cm, minimum height=1.6cm] (agg) at (11.0, 0.6) {
Dueling Aggregation\\
\scriptsize $Q(s, a) = V(s) + {}$\\
\scriptsize $\left(A(s, a) - \frac{1}{K}\sum A\right)$
};
\draw[arr, teal!80!black] (v_out) -| (agg.north);
\draw[arr, orange!80!black] (a_out1) -- (agg.west |- a_out1);
\draw[arr, orange!80!black] (a_out2) -- (agg.west |- a_out2);
\draw[arr, orange!80!black] (a_out3) -- (agg.west |- a_out3);
\draw[arr, orange!80!black] (a_out4) -- (agg.west |- a_out4);

% Final Q outputs
\node[outneu] (q1) at (13.2, 1.5) {$Q_1$};
\node[outneu] (q2) at (13.2, 0.7) {$Q_2$};
\node[outneu] (q3) at (13.2, -0.1) {$Q_3$};
\node[outneu] (q4) at (13.2, -0.9) {$Q_4$};
\node[above=0.2cm of q1, font=\footnotesize\bfseries, color=purple!80!black] {Action Values};

\draw[arr, purple!80!black] (agg.east |- q1) -- (q1);
\draw[arr, purple!80!black] (agg.east |- q2) -- (q2);
\draw[arr, purple!80!black] (agg.east |- q3) -- (q3);
\draw[arr, purple!80!black] (agg.east |- q4) -- (q4);

\end{tikzpicture}
\caption{Dueling Double Deep Q-Network (D3QN) Architecture.}
\label{fig:d3qn_network}
\end{figure}

The exact network specifications implemented in \code{agent/dqn_router.py} are:
\begin{itemize}
    \item \textbf{Input Layer:} 22 continuous neurons accepting the state vector $\mathbf{s} \in \mathbb{R}^{22}$.
    \item \textbf{Shared Feature Representation Network ($10,176$ parameters):} Dense layer ($22 \to 64$ units, $1,472$ weights) with Layer Normalization (\code{LayerNorm}, $128$ weights) and ReLU activation, followed by a second dense layer ($64 \to 128$ units, $8,320$ weights) with \code{LayerNorm} ($256$ weights) and ReLU activation.
    \item \textbf{Value Stream $V(s)$ ($8,449$ parameters):} Dense layer ($128 \to 64$ units, $8,256$ weights) with \code{LayerNorm} ($128$ weights), ReLU activation, and final linear scalar projection ($64 \to 1$, $65$ weights) outputting $V(s) \in \mathbb{R}$.
    \item \textbf{Advantage Stream $A(s, a)$ ($8,644$ parameters):} Dense layer ($128 \to 64$ units, $8,256$ weights) with \code{LayerNorm} ($128$ weights), ReLU activation, and final linear vector projection ($64 \to 4$, $260$ weights) outputting $A(s, a) \in \mathbb{R}^4$.
    \item \textbf{Aggregation Layer ($0$ trainable parameters):} Mean-centered advantage aggregation yielding $Q(s, a)$ via (\ref{eq:dueling_aggregation}).
    \item \textbf{Total Model Parameters:} $10,176 + 8,449 + 8,644 = \mathbf{27,269}$ trainable parameters, matching the inspected PyTorch parameter count and Appendix~\ref{app:manual}.
\end{itemize}

\subsection{Multi-Objective Routing Cost and Reward}
\label{sec:reward}
A single definition (\code{controller/reward.py}) is used by the offline trainer, the live controller's online learner, the benchmark (as the composite ``routing cost'') and the dashboard. For a path $p$ with the flow already placed on it,
\begin{equation}
\label{eq:reward_full}
C(p) = w_H H(p) + w_D D(p) + w_J J(p) + w_L L(p) + \Gamma(u_{\max}), \qquad R(p) = -0.1\,C(p),
\end{equation}
where $H$ is the hop count, $D$ the end-to-end delay (ms), $J$ the jitter (ms), $L$ the packet loss (\%) and $u_{\max}$ the bottleneck utilization. The defaults are $w_H=0.35$, $w_D=0.06$, $w_J=0.25$, $w_L=0.50$ and, with $\theta=0.70$ and $w_C=1.0$,
\begin{equation}
\label{eq:barrier_function}
\Gamma(u) = w_C u^2 + 12 w_C \left(\max(0, \, u - \theta)\right)^2 .
\end{equation}
The scale factor $0.1$ keeps per-step rewards of order one. Measuring the metrics \emph{after} placement means the flow's own load counts: a choice that saturates a thin link is penalised even if the link was idle before. $\Gamma$ is finite for overloaded links ($u>1$), so it discourages congestion but is not a hard capacity constraint.

\subsection{Training Formulation: Sequential Closed-Loop MDP}
\label{sec:training_formulation}
Routing is trained as a sequential decision problem over a \emph{stream of flow arrivals}, which is how the controller actually operates:
\begin{itemize}
    \item \textbf{Episode.} One network (one of the five reference fabrics, or with probability $0.3$ a random 10--20 node mesh) with a randomized background load and congestion pattern (light load, partial or full core jams at 55--98\%, or random hotspots), followed by 40 flow arrivals and lifetimes of 5--40~s. Each demand is log-uniform on 1.5--20~Mbps, or with probability 0.25 on 20--80~Mbps, so heavy flows of the size seen in packet-level deployment are part of training.
    \item \textbf{Transition.} For flow $t$ the agent observes $\mathbf{s}_t$, chooses a path, and the flow is placed and holds its bandwidth for its lifetime. A simulated clock advances by 0.2--0.8~s, expired flows release their bandwidth, and $\mathbf{s}_{t+1}$ is the state seen by the \emph{next} arriving flow. Because placements persist, a choice now changes what later flows experience. The last flow of an episode is terminal.
    \item \textbf{Target.} Double DQN with the next-state action mask,
    \begin{equation}
    y_t = r_t + (1-d_t)\,\gamma\, Q_{\theta^-}\!\left(\mathbf{s}_{t+1}, \arg\max_{a < K_{\text{avail}}(\mathbf{s}_{t+1})} Q_\theta(\mathbf{s}_{t+1}, a)\right).
    \end{equation}
    With $\gamma=0$ the agent optimises each placement myopically; with $\gamma>0$ it can trade immediate cost for less congestion later. Both are evaluated (Section~\ref{sec:multiseed_anova}).
    \item \textbf{Exploration and selection.} $\epsilon$ decays linearly from $1.0$ to $0.05$ over the first 60\% of episodes and is $0.02$ afterwards. Every 25 episodes the greedy policy is scored on a \emph{validation set}: the five reference fabrics plus five validation random meshes (mesh seeds 1001--1005), all with workload seed 7. The score is the mean, over these ten instances, of the policy's routing cost divided by the cost of the best load-aware heuristic (WSP or LLR) on the same instance, so $1.0$ means parity. The best-scoring weights are kept, and across independently trained runs the run with the best score is deployed. All reported results use a disjoint \emph{test} set (workload seed 42; unseen meshes use seeds 1--10), which is never used for selection.
    \item \textbf{Why the validation set contains meshes.} A first study validated on the five fabrics only. Its selected model was among the weakest of its ten runs on unseen meshes, although eight of the ten runs outperformed the best heuristic there; fabric-only validation therefore did not reflect the intended deployment conditions. Validation meshes were added and all models were retrained. This change was made after observing test results, which is why every run's test results are reported (Table~\ref{tab:multiseed}) rather than only those of the deployed model; the first study is kept in \code{archive/study_fabric_only_validation/}.
    \item \textbf{Why training and validation include heavy flows.} The second study trained on 1.5--20~Mbps flows and validated on the light workload only, and the controller routed each flow once, on its first packet. In the 120-trial packet-level test, whose UDP flows offer 65~Mbps, its model was worse than least-loaded routing in 4 of 6 paired comparisons and better in none. Heavy training flows (20--80~Mbps with probability 0.25), a heavy-flow validation workload, and measured-rate re-optimisation in the controller (Section~\ref{sec:reroute}) were therefore added and every model was retrained. This change, too, was made after observing test results; the second study's models, results and packet-level analysis are kept in \code{archive/v1_light_demand_results/}.
@@TELEMETRY_ITEM@@
    \item \textbf{Why the state contains the post-placement cost (third study).} The second study never compared D3QN with the obvious myopic rule: put the flow on the candidate whose routing cost after placement (Eq.~\ref{eq:reward_full}) is lowest. On the validation set that rule scored 0.862, better than every one of the ten second-study models (best 0.898). A pilot on validation data only (one seed, 1000 episodes) that added each candidate's post-placement cost to the state scored 0.863 with $\gamma=0$, 0.900 with $\gamma=0.5$ and 0.919 with $\gamma=0.9$. The feature was added (22-dimensional state), the rule was added as a baseline everywhere (\emph{Greedy (Min Cost)}), and every model was retrained with the unchanged protocol. Because the original test set had by then been examined twice, a fresh test set (workload seed 2031, unseen meshes 11--20, Mininet seed 2031) was fixed and written down before any third-study model was trained (\code{archive/v2_no_cost_feature/V3_PROTOCOL.md}); both test sets are reported. The second study's models and results are kept in \code{archive/v2_no_cost_feature/}.
\end{itemize}
An earlier version of the trainer treated every decision as an independent snapshot but still bootstrapped from a re-evaluated state of the same source/destination pair, i.e.\ from a successor decision that never occurs; the formulation above replaces it.

\subsection{Binary SumTree Prioritized Experience Replay Architecture}
Figure~\ref{fig:sumtree_per} depicts the binary SumTree implementation of PER.

\begin{figure}[htbp]
\centering
\begin{tikzpicture}[
    scale=0.88, every node/.style={transform shape},
    treenode/.style={circle, draw=teal!80!black, fill=teal!15, thick, minimum size=0.8cm, font=\footnotesize\bfseries, align=center},
    leafnode/.style={rectangle, draw=orange!80!black, fill=orange!20, rounded corners=3pt, thick, minimum width=1.1cm, minimum height=0.7cm, font=\scriptsize\bfseries, align=center},
    databox/.style={rectangle, draw=blue!80!black, fill=blue!10, rounded corners=2pt, thick, minimum width=1.3cm, minimum height=0.6cm, font=\tiny\ttfamily, align=center},
    arr/.style={->, >=Stealth, thick},
    treeedge/.style={thick, color=gray!70!black}
]

% Root Level 0
\node[treenode, fill=teal!30] (n0) at (6.0, 4.5) {42.8\\{\tiny $p_{\text{tot}}$}};
\node[font=\footnotesize\bfseries, color=teal!80!black] at (6.0, 5.4) {Binary SumTree: $O(\log N)$ Priority Propagation};

% Level 1
\node[treenode] (n1) at (2.6, 3.0) {28.3};
\node[treenode] (n2) at (9.4, 3.0) {14.5};
\draw[treeedge] (n0) -- (n1);
\draw[treeedge] (n0) -- (n2);

% Level 2
\node[treenode] (n3) at (1.0, 1.5) {18.1};
\node[treenode] (n4) at (4.2, 1.5) {10.2};
\node[treenode] (n5) at (7.8, 1.5) {6.4};
\node[treenode] (n6) at (11.0, 1.5) {8.1};
\draw[treeedge] (n1) -- (n3);
\draw[treeedge] (n1) -- (n4);
\draw[treeedge] (n2) -- (n5);
\draw[treeedge] (n2) -- (n6);

% Leaves Level 3
\node[leafnode] (l0) at (0.2, 0.0) {$p_1$\\12.4};
\node[leafnode] (l1) at (1.8, 0.0) {$p_2$\\5.7};
\node[leafnode] (l2) at (3.4, 0.0) {$p_3$\\2.1};
\node[leafnode] (l3) at (5.0, 0.0) {$p_4$\\8.1};
\node[leafnode] (l4) at (7.0, 0.0) {$p_5$\\1.9};
\node[leafnode] (l5) at (8.6, 0.0) {$p_6$\\4.5};
\node[leafnode] (l6) at (10.2, 0.0) {$p_7$\\3.2};
\node[leafnode] (l7) at (11.8, 0.0) {$p_8$\\4.9};

\draw[treeedge] (n3) -- (l0);
\draw[treeedge] (n3) -- (l1);
\draw[treeedge] (n4) -- (l2);
\draw[treeedge] (n4) -- (l3);
\draw[treeedge] (n5) -- (l4);
\draw[treeedge] (n5) -- (l5);
\draw[treeedge] (n6) -- (l6);
\draw[treeedge] (n6) -- (l7);

% Data Buffer Array
\node[databox] (d0) at (0.2, -1.3) {$e_1(s,a,r,s')$};
\node[databox] (d1) at (1.8, -1.3) {$e_2(s,a,r,s')$};
\node[databox] (d2) at (3.4, -1.3) {$e_3(s,a,r,s')$};
\node[databox] (d3) at (5.0, -1.3) {$e_4(s,a,r,s')$};
\node[databox] (d4) at (7.0, -1.3) {$e_5(s,a,r,s')$};
\node[databox] (d5) at (8.6, -1.3) {$e_6(s,a,r,s')$};
\node[databox] (d6) at (10.2, -1.3) {$e_7(s,a,r,s')$};
\node[databox] (d7) at (11.8, -1.3) {$e_8(s,a,r,s')$};

\draw[arr, dashed, color=blue!70!black] (l0) -- (d0);
\draw[arr, dashed, color=blue!70!black] (l1) -- (d1);
\draw[arr, dashed, color=blue!70!black] (l2) -- (d2);
\draw[arr, dashed, color=blue!70!black] (l3) -- (d3);
\draw[arr, dashed, color=blue!70!black] (l4) -- (d4);
\draw[arr, dashed, color=blue!70!black] (l5) -- (d5);
\draw[arr, dashed, color=blue!70!black] (l6) -- (d6);
\draw[arr, dashed, color=blue!70!black] (l7) -- (d7);

% Buffer caption below array
\node[font=\footnotesize\bfseries, color=blue!80!black] at (6.0, -2.1) {Circular Transition Buffer $\mathcal{D}$ (Runtime Capacity $N = 5,000$ Transitions)};

\end{tikzpicture}
\caption{Prioritized Experience Replay (PER) Binary SumTree Data Structure.}
\label{fig:sumtree_per}
\end{figure}

For the runtime buffer capacity $N = 5,000$ transitions and mini-batch size $B = 32$ (matching Table~\ref{tab:hyperparameters} and \code{config.py}), the total priority range $[0, p_{\text{total}}]$ is divided into $B = 32$ equal segments. A stratified random value $v_k \sim \left[k \cdot \frac{p_{\text{total}}}{B}, \, (k+1) \cdot \frac{p_{\text{total}}}{B}\right)$ is sampled from each segment and resolved to a leaf in $O(\log N)$ steps.

\subsection{Health-Checked Active/Standby Multi-Controller Pool}
For controller-endpoint recovery, the platform implements a 3-node multi-controller pool (\code{controller/ha_controller_pool.py}). Rather than employing heavyweight distributed consensus daemons (e.g., ZooKeeper or full Raft replicated state machines), the system deploys an active/standby architecture with HTTP health probing, local primary selection, and automated client failover redirection. Figure~\ref{fig:ha_failover} details the pool architecture and failover timeline.

\begin{figure}[htbp]
\centering
\begin{tikzpicture}[
    scale=0.80, every node/.style={transform shape},
    cnode/.style={rectangle, draw=blue!80!black, fill=blue!10, rounded corners=5pt, thick, minimum width=3.4cm, minimum height=1.8cm, font=\small, align=center},
    leadernode/.style={rectangle, draw=green!60!black, fill=green!15, rounded corners=5pt, very thick, minimum width=3.6cm, minimum height=2.0cm, font=\small, align=center},
    stepbox/.style={rectangle, draw=orange!80!black, fill=orange!10, rounded corners=3pt, thick, minimum width=2.8cm, minimum height=0.9cm, font=\footnotesize\bfseries, align=center},
    arr/.style={->, >=Stealth, thick},
    darr/.style={<->, >=Stealth, thick, dashed}
]

% Cluster Nodes
\node[leadernode] (c1) at (0, 3.8) {\textbf{Primary Controller}\\ OFP: \texttt{6633}, REST: \texttt{8080}\\ Active Routing Dispatcher\\ Status: \texttt{PRIMARY}};
\node[cnode] (c2) at (-3.6, 0.4) {\textbf{Standby Backup 1}\\ OFP: \texttt{6634}, REST: \texttt{8081}\\ Ready Standby Endpoint\\ Status: \texttt{STANDBY}};
\node[cnode] (c3) at (3.6, 0.4) {\textbf{Standby Backup 2}\\ OFP: \texttt{6635}, REST: \texttt{8082}\\ Ready Standby Endpoint\\ Status: \texttt{STANDBY}};

\draw[darr, color=teal!70!black] (c1.south west) to[bend right=10] node[pos=0.5, left=2pt, font=\scriptsize\bfseries, fill=white, inner sep=2pt] {Health Probe (\texttt{/api/health})} (c2.north);
\draw[darr, color=teal!70!black] (c1.south east) to[bend left=10] node[pos=0.5, right=2pt, font=\scriptsize\bfseries, fill=white, inner sep=2pt] {Health Probe (\texttt{/api/health})} (c3.north);
\draw[darr, color=blue!60!black] (c2.east) -- node[below=3pt, font=\scriptsize\bfseries, fill=white, inner sep=2pt] {Standby Health Probe} (c3.west);

% Failover Sequence (Right side)
\node[stepbox, fill=red!15, draw=red!70!black] (s1) at (8.8, 4.0) {1. Primary Failure\\ \scriptsize{Process Stop / Connection Drop}};
\node[stepbox] (s2) at (8.8, 2.7) {2. Health Probe Failure\\ \scriptsize{Connection Refused Caught}};
\node[stepbox] (s3) at (8.8, 1.4) {3. Standby Selection\\ \scriptsize{Iterate to Next Healthy Node}};
\node[stepbox, fill=green!20, draw=green!70!black] (s4) at (8.8, 0.1) {4. Local Bookkeeping\\ \scriptsize{Promotion Latency: \textbf{@@HA_PROMO@@ ms}}};
\node[stepbox, fill=teal!20, draw=teal!70!black] (s5) at (8.8, -1.2) {5. Client HTTP Recovery\\ \scriptsize{Total Recovery: \textbf{@@HA_RECOVERY@@ ms}}};

\draw[arr, color=gray!70!black] (s1) -- (s2);
\draw[arr, color=gray!70!black] (s2) -- (s3);
\draw[arr, color=gray!70!black] (s3) -- (s4);
\draw[arr, color=gray!70!black] (s4) -- (s5);

\node[font=\footnotesize\bfseries, color=blue!80!black] at (0, -1.0) {Active/Standby Controller Pool ($N=3$)};
\node[font=\footnotesize\bfseries, color=gray!70!black] at (8.8, 4.8) {Measured Failover Stage Breakdown};

\end{tikzpicture}
\caption{3-Node Active/Standby Controller Pool and Failover Stage Timeline.}
\label{fig:ha_failover}
\end{figure}

\paragraph{Architecture and Failover Mechanics:}
The multi-controller pool operates as follows:
\begin{itemize}
    \item \textbf{Normal Operation:} Controller 1 serves as the active primary (OpenFlow port 6633, REST port 8080). Controllers 2 and 3 operate as warm standby nodes on separate ports (6634/8081 and 6635/8082). Open vSwitch instances are configured with multi-controller target strings (\code{tcp:127.0.0.1:6633}, \code{tcp:127.0.0.1:6634}, \code{tcp:127.0.0.1:6635}).
    \item \textbf{Health Probing and Failure Detection:} Node vitality is probed via HTTP GET \code{/api/health} with a configurable timeout ($\le 1.0$~s).
    \item \textbf{Local Promotion Bookkeeping ($@@HA_PROMO@@$~ms):} When failover is triggered, the pool updates its internal active index pointer and appends an event to the failover history log. In Python, this memory pointer reassignment and dictionary bookkeeping executes in \textbf{@@HA_PROMO@@~ms}.
    \item \textbf{End-to-End Client HTTP Recovery ($@@HA_RECOVERY@@$~ms):} Client REST requests dispatched via \code{execute_request()} catch socket connection errors (\code{ConnectionRefusedError}, \code{URLError}) and automatically retry against the next healthy standby node, completing full end-to-end client HTTP recovery in \textbf{@@HA_RECOVERY@@~ms}.
    \item \textbf{Process-Level Virtual Address Space Isolation:} To isolate process address spaces, the Primary, Standby 1, and Standby 2 controller instances run as completely separated operating system processes with independent virtual memory spaces (isolated heaps, stacks, and private NetworkX topology graphs). A process crash does not directly overwrite another process's memory, although all instances share host resources and can be affected by host-level failures.
    \item \textbf{Data-Plane Continuity Limitation:} Existing Open vSwitch flow entries can continue forwarding while the controller process is unavailable. This behavior was not measured as an end-to-end, loss-free failover guarantee; flows requiring new rules or state recovery may be affected.
\end{itemize}

\subsection{OpenFlow 1.3 Group Tables and Data-Plane Protection}
\label{sec:group_tables}
While standard OpenFlow flow entries forward packets to a single output port, OpenFlow 1.3 Group Tables (ONF TS-025 \S5.6) enable advanced multi-path forwarding, multicast replication, and autonomous data-plane link protection \cite{onf2012openflow}. A group table entry consists of a 32-bit \code{group_id}, a group type, and an ordered list of action buckets (\code{OFPBucket}), each with optional parameters such as \code{weight}, \code{watch_port}, and \code{watch_group}.

The prototype controller (\code{controller/routing_module.py}) configures three distinct OpenFlow 1.3 group types:
\begin{enumerate}
    \item \textbf{Fast Failover (\code{OFPGT_FF}):} Deployed for sub-millisecond link protection without invoking controller round-trips. Each bucket monitors an egress switch port via \code{watch_port}. The switch hardware/OVS evaluates bucket liveness in hardware; as long as the primary \code{watch_port} link state is UP, all traffic traverses Bucket 0. The instant the primary port drops, the datapath automatically shifts traffic to Bucket 1 (the backup path) without control-plane intervention.
    \item \textbf{Select (\code{OFPGT_SELECT}):} Deployed for Weighted Cost Multi-Path (WCMP) load balancing. Actions are distributed across buckets proportionally to their assigned 16-bit integer weights $W(p) \in [1, 100]$ computed via the Softmax distribution in (\ref{eq:wcmp_bucket_weights}). The switch hashes packet 5-tuples (IP source/destination, protocol, transport ports) to select a bucket, preserving per-flow packet ordering.
    \item \textbf{All (\code{OFPGT_ALL}):} Deployed for broadcast, multicast, and flood-tree distribution, duplicating packets to all active buckets (e.g., for LLDP link discovery and ARP resolution).
\end{enumerate}

Table~\ref{tab:group_tables} summarizes the OpenFlow 1.3 group table structures and configurations implemented in the prototype.

\begin{table}[htbp]
\centering
\caption{OpenFlow 1.3 Group Table Specifications Implemented in the Prototype}
\label{tab:group_tables}
\small
\begin{tabularx}{\textwidth}{l l p{3.2cm} X}
\toprule
\textbf{Group Type} & \textbf{Identifier} & \textbf{Monitored Attributes} & \textbf{Operational Semantic in EC499} \\
\midrule
\code{OFPGT_FF} & \code{group_id = 600} & \code{watch_port = out_port}, \code{watch_group = ANY} & Instantaneous hardware failover to backup bypass upon link carrier drop. \\
\code{OFPGT_SELECT} & \code{group_id = 500} & \code{weight = W(p)} ($1 \le W \le 100$) & 5-tuple flow hashing across candidate paths scaled by Softmax load scores. \\
\code{OFPGT_ALL} & \code{group_id = 100} & None (applies all buckets) & Multicast broadcast duplication for topology discovery and ARP handling. \\
\bottomrule
\end{tabularx}
\end{table}

\subsection{Closed-Loop Control Execution Timeline}
Figure~\ref{fig:control_sequence} illustrates the sequence of telemetry ingestion, inference, and software flow-rule installation.

\begin{figure}[htbp]
\centering
\begin{tikzpicture}[
    scale=0.88, every node/.style={transform shape},
    lifeline/.style={thick, dashed, color=gray!60!black},
    entity/.style={rectangle, draw=blue!80!black, fill=blue!15, rounded corners=3pt, thick, minimum width=2.4cm, minimum height=0.8cm, font=\small\bfseries, align=center},
    msg/.style={->, >=Stealth, thick},
    note/.style={rectangle, draw=teal!70!black, fill=teal!10, rounded corners=2pt, font=\scriptsize, align=center}
]

% Lifelines
\node[entity] (sw) at (0, 0) {OVS Switch\\(Data Plane)};
\node[entity] (ryu) at (4.0, 0) {Ryu Controller\\(Control Plane)};
\node[entity] (drl) at (8.0, 0) {D3QN Engine\\(AI Plane)};
\node[entity] (tcam) at (12.0, 0) {OVS Flow Table\\(Software Data Plane)};

\draw[lifeline] (sw) -- (0, -7.0);
\draw[lifeline] (ryu) -- (4.0, -7.0);
\draw[lifeline] (drl) -- (8.0, -7.0);
\draw[lifeline] (tcam) -- (12.0, -7.0);

% Sequence Messages with padded badges
\draw[msg, color=blue!80!black] (4.0, -0.9) -- node[above, font=\scriptsize, fill=white, inner sep=1.5pt] {\texttt{OFPPortStatsRequest} ($\Delta t = 1.0$ s)} (0, -1.3);
\draw[msg, color=orange!80!black] (0, -1.7) -- node[above, font=\scriptsize, fill=white, inner sep=1.5pt] {\texttt{OFPPortStatsReply} (Byte/Packet deltas)} (4.0, -2.1);

\node[note] at (4.0, -2.8) {Feature Normalization\\$\mathbf{s}_t \in \mathbb{R}^{10}$ ($+0.30$ ms)};

\draw[msg, color=teal!80!black] (4.0, -3.5) -- node[above, font=\scriptsize, fill=white, inner sep=1.5pt] {Forward State $\mathbf{s}_t$} (8.0, -3.8);

\node[note] at (8.0, -4.5) {PyTorch Forward Pass\\$\arg\max Q(s,a)$ ($0.24$ ms)};

\draw[msg, color=purple!80!black] (8.0, -5.2) -- node[above, font=\scriptsize, fill=white, inner sep=1.5pt] {Selected Path $a^*$} (4.0, -5.5);
\draw[msg, color=red!70!black] (4.0, -6.0) -- node[pos=0.25, above, font=\scriptsize, fill=white, inner sep=1.5pt] {\texttt{OFPFlowMod} (\texttt{OFPFC\_ADD})} (12.0, -6.4);

\node[note] at (12.0, -6.8) {Flow Rule Dispatched\\Illustrative Estimate: $<3.2$ ms};

\end{tikzpicture}
\caption{End-to-End Control-Loop Telemetry and Inference Execution Timeline.}
\label{fig:control_sequence}
\end{figure}

The illustrated timing is a component-level estimate from the prototype during rapid telemetry evaluation ($\Delta t = 1.0$~s). In nominal long-run Mininet emulation, the polling interval is set to $\Delta t = 3.0$~s via \code{config.py} to minimize OpenFlow control channel overhead. It excludes polling delay, controller scheduling, switch transport, and rule-application variability, so it is not an end-to-end bound.

\subsection{Measured-Rate Re-Optimisation}
\label{sec:reroute}
A path is chosen on a flow's first packet, before the controller can know how fast the flow will be, so that decision uses the configured default demand (\code{SDN_DEFAULT_FLOW_RATE_MBPS}). Once OpenFlow flow statistics report the flow's measured rate, \code{RoutingModule.reoptimize_flows()} asks the \emph{same} policy again with the measured rate. The flow's own measured load is removed from its current path while deciding, so it is not counted twice, and the flow is moved only if the policy now prefers another candidate path. A hold time of 2~s, a minimum rate change of $\max(2\text{ Mbps}, 25\%)$ and at most three moves per flow prevent oscillation. The mechanism applies identically to D3QN, LLR, Greedy and SPF (SPF never changes its choice), so packet-level comparisons remain like for like; it can be disabled with \code{SDN_ENABLE_FLOW_REROUTE=false}. Re-routes are counted and shown on the dashboard.

\paragraph{Section Synthesis and Transition to Experiments:}
The architectural components designed in Section~\ref{sec:design}---including the normalized 22-dimensional state encoder, the D3QN inference network, the 4-tier hybrid candidate path generation pipeline, and the OpenFlow 1.3 flow and group table dispatchers---establish the foundational framework for adaptive, congestion-aware traffic engineering. To rigorously evaluate the stability, convergence characteristics, routing optimality, and empirical performance envelope of this integrated platform, Section~\ref{sec:experiments} details the experimental evaluation testbeds, baseline algorithms, and multi-topology benchmark scenarios.

% ----------------------------------------------------------------------------
% 4.2 EXPERIMENTS
% ----------------------------------------------------------------------------
\section{Experiments}
\label{sec:experiments}

\subsection{Evaluation Environment and Testbed Provisioning}
The packet-run manifest identifies a VMware Linux host, kernel 7.0.0-31\footnote{The Linux kernel version 7.0.0-31 and Python 3.14.4 correspond to the bleeding-edge Ubuntu rolling release virtual machine testbed active in Spring 2026 on which the packet evaluation experiments were directly executed and recorded.}, Open vSwitch 3.7.1, Mininet 2.3.0, iperf 2.2.1, and runner Python 3.14.4; Ryu uses a separate Python 3.10 environment. Appendix~\ref{app:manual} retains the supplied VM configuration. GPU training and historical OS versions are not inferred from this manifest. Table~\ref{tab:hyperparameters} lists current code defaults; experiment scripts may override them.

\begin{table}[htbp]
\centering
\caption{D3QN Routing Agent and PER Hyperparameter Specifications}
\label{tab:hyperparameters}
\footnotesize
\begin{tabularx}{\textwidth}{l X l}
\toprule
\textbf{Hyperparameter} & \textbf{Physical Meaning / Role} & \textbf{Configured Value} \\
\midrule
State Dimension & Number of continuous normalized features & $22$ ($5K+2$) \\
Candidate Path Action Count $K$ & Number of loopless candidate routes & $4$ \\
Shared Hidden Layers & Fully connected feature extraction layers & $64 \to 128$ units + LayerNorm \\
Stream Hidden Layers & Value and Advantage sub-stream layers & $64$ units each \\
Activation Function & Non-linear neuron activation & ReLU \\
Learning Rate $\eta$ & Adam optimizer parameter & $1.0 \times 10^{-3}$ \\
Discount Factor $\gamma$ & Temporal discount factor & $@@DEPLOYED_GAMMA@@$ (deployed); $0$ and $0.9$ evaluated \\
Target Soft-Update $\tau$ & Polyak tracking coefficient & $0.005$ \\
Target Network Sync Interval & Periodic target sync step interval (fallback when $\tau=0$) & $10$ steps \\
Gradient Clipping Norm & Maximum $L_2$ gradient clipping threshold & $1.0$ \\
Replay Buffer Capacity $N$ & Binary SumTree transition capacity (configurable) & $5,000$ \\
Batch Size $B$ & Minibatch SGD training size & $32$ \\
PER Prioritization Exponent $\alpha$ & Degree of priority sampling & $0.6$ \\
PER Importance Sampling $\beta$ & Annealed bias correction factor & $0.4 \to 1.0$ \\
PER Minimum Priority $\epsilon_{\text{per}}$ & Small constant preventing zero priority & $0.01$ \\
Exploration Schedule & Epsilon-greedy exploration & linear $1.0 \to 0.05$ over 60\% of episodes, then $0.02$ \\
Training Budget & Episodes $\times$ flows per episode & $@@EPISODES@@ \times @@FLOWS@@ = @@DECISIONS@@$ decisions \\
Model Selection & Checkpoint choice & best validation score (cost ratio to best heuristic, 5 fabrics + 5 validation meshes), every 25 episodes \\
\bottomrule
\end{tabularx}
\end{table}

\subsection{Benchmark Network Topologies}
To evaluate scalability, the platform is benchmarked across five standard topologies representing different networking domains. Figure~\ref{fig:benchmark_topos} illustrates the Fat-Tree Clos datacenter topology and the Spine-Leaf cloud fabric in TikZ.

\begin{figure}[htbp]
\centering
\begin{tikzpicture}[
    scale=0.78, every node/.style={transform shape},
    cnode/.style={circle, draw=red!80!black, fill=red!20, thick, minimum size=0.6cm, font=\tiny\bfseries},
    anode/.style={circle, draw=blue!80!black, fill=blue!20, thick, minimum size=0.6cm, font=\tiny\bfseries},
    enode/.style={circle, draw=green!70!black, fill=green!20, thick, minimum size=0.6cm, font=\tiny\bfseries},
    hnode/.style={rectangle, draw=gray!70!black, fill=gray!15, rounded corners=1pt, minimum width=0.45cm, minimum height=0.3cm, font=\tiny},
    link/.style={thick, color=gray!70!black}
]

% Fat-Tree Subfigure
\node[font=\small\bfseries, color=black] at (3.5, 4.3) {(a) 4-Ary Fat-Tree Clos Datacenter Topology ($k=4$)};

% Core Switches (4)
\node[cnode] (c1) at (1.0, 3.4) {$C_1$};
\node[cnode] (c2) at (2.6, 3.4) {$C_2$};
\node[cnode] (c3) at (4.4, 3.4) {$C_3$};
\node[cnode] (c4) at (6.0, 3.4) {$C_4$};

% Aggregation Switches (4)
\node[anode] (a1) at (0.6, 2.0) {$A_1$};
\node[anode] (a2) at (2.2, 2.0) {$A_2$};
\node[anode] (a3) at (4.8, 2.0) {$A_3$};
\node[anode] (a4) at (6.4, 2.0) {$A_4$};

% Edge Switches (4)
\node[enode] (e1) at (0.6, 0.7) {$E_1$};
\node[enode] (e2) at (2.2, 0.7) {$E_2$};
\node[enode] (e3) at (4.8, 0.7) {$E_3$};
\node[enode] (e4) at (6.4, 0.7) {$E_4$};

% Host Racks (8)
\foreach \i in {1,2} {
    \node[hnode] (h\i) at ({0.2 + (\i-1)*0.7}, -0.4) {$h_\i$};
    \draw[link] (e1) -- (h\i);
}
\foreach \i in {3,4} {
    \node[hnode] (h\i) at ({1.8 + (\i-3)*0.7}, -0.4) {$h_\i$};
    \draw[link] (e2) -- (h\i);
}
\foreach \i in {5,6} {
    \node[hnode] (h\i) at ({4.4 + (\i-5)*0.7}, -0.4) {$h_\i$};
    \draw[link] (e3) -- (h\i);
}
\foreach \i in {7,8} {
    \node[hnode] (h\i) at ({6.0 + (\i-7)*0.7}, -0.4) {$h_\i$};
    \draw[link] (e4) -- (h\i);
}

% Edge-Agg links
\draw[link] (e1) -- (a1); \draw[link] (e1) -- (a2);
\draw[link] (e2) -- (a1); \draw[link] (e2) -- (a2);
\draw[link] (e3) -- (a3); \draw[link] (e3) -- (a4);
\draw[link] (e4) -- (a3); \draw[link] (e4) -- (a4);

% Agg-Core links
\draw[link] (a1) -- (c1); \draw[link] (a1) -- (c2);
\draw[link] (a2) -- (c3); \draw[link] (a2) -- (c4);
\draw[link] (a3) -- (c1); \draw[link] (a3) -- (c2);
\draw[link] (a4) -- (c3); \draw[link] (a4) -- (c4);

% Spine-Leaf Subfigure (Right Side)
\begin{scope}[shift={(8.5, 0)}]
\node[font=\small\bfseries, color=black] at (3.0, 4.3) {(b) Spine-Leaf Cloud Fabric};

% Spines (3)
\node[cnode, minimum size=0.7cm] (sp1) at (1.0, 2.7) {$S_1$};
\node[cnode, minimum size=0.7cm] (sp2) at (3.0, 2.7) {$S_2$};
\node[cnode, minimum size=0.7cm] (sp3) at (5.0, 2.7) {$S_3$};

% Leaves (4)
\node[anode, minimum size=0.7cm] (lf1) at (0.3, 0.7) {$L_1$};
\node[anode, minimum size=0.7cm] (lf2) at (2.1, 0.7) {$L_2$};
\node[anode, minimum size=0.7cm] (lf3) at (3.9, 0.7) {$L_3$};
\node[anode, minimum size=0.7cm] (lf4) at (5.7, 0.7) {$L_4$};

% Full bipartite mesh
\foreach \s in {sp1, sp2, sp3} {
    \foreach \l in {lf1, lf2, lf3, lf4} {
        \draw[link] (\s) -- (\l);
    }
}
\end{scope}

\end{tikzpicture}
\caption{Conceptual Architectural Layout of Benchmark Datacenter Fabrics: (a) Fat-Tree Clos (schematic representation illustrating 4 core, 4 aggregation, and 4 edge switches for visual clarity; the full evaluated $k=4$ fabric deploys 20 switches and 16 hosts); (b) Spine-Leaf Fabric (schematic showing 3 spines and 4 leaves; the full evaluated tournament fabric models 4 spines, 8 leaves, and 32 hosts).}
\label{fig:benchmark_topos}
\end{figure}

The five benchmark topologies are:
\begin{enumerate}
    \item \textbf{Hierarchical Tree (7 Switches, 8 Hosts):} A 3-tier enterprise tree with 1 root core switch, 2 distribution switches, and 4 access switches.
    \item \textbf{Fat-Tree Clos (20 Switches, 16 Hosts):} A full 4-ary multi-rooted datacenter fabric with 4 core switches, 8 aggregation switches, 8 edge switches, and 16 compute hosts (36 network nodes total) \cite{al2008scalable}.
    \item \textbf{Abilene Internet2 US Backbone (12 Switches, 15 Inter-City Links):} Real-world nationwide telecommunication backbone.
    \item \textbf{NSFNet Mesh (14 Switches, 21 Bi-Directional Links):} Classic irregular research WAN mesh.
    \item \textbf{Spine-Leaf Fabric (12 Switches, 32 Hosts):} High-density cloud datacenter fabric with 4 spine switches, 8 leaf switches, and 32 attached hosts with full bipartite cross-connections.
\end{enumerate}

\subsection{Software-Model Benchmark Protocol}
\label{sec:benchmark_protocol}
All software-model comparisons (\code{EC499tests/benchmark_routing_algorithms.py}) use one closed-loop protocol, shared by the training validation, the experiment suite and the dashboard:
\begin{itemize}
    \item \textbf{Initial congestion:} half of each fabric's core nodes have their links set to 90\% utilization; all other links start at 15\%.
    \item \textbf{Workload:} 150 flows per fabric drawn from a seeded local generator (uniform edge-to-edge pairs, 3--7~Mbps, lifetimes 15--30~s). Every algorithm routes the \emph{identical} flow sequence on its own copy of the network.
    \item \textbf{Simulated clock:} flow $i$ arrives at $0.4\,i$~s and releases its bandwidth when its lifetime ends, so roughly 40--75 flows are active at once and load accumulates in a closed loop.
    \item \textbf{Measurement:} after each flow is placed, the chosen path's bottleneck utilization, delay, jitter and loss are computed with the M/M/1/K model (the flow's own load included); the composite cost of Equation~(\ref{eq:reward_full}) is recorded for every algorithm. The pre-placement (``arrival'') bottleneck is stored as well.
    \item \textbf{Workload seeds:} seed 7 is reserved for validation during training and seed 42 for all reported test results.
\end{itemize}
Earlier versions of the harness stamped flows with the wall clock but expired them against a separate offset clock, so flows effectively never expired until a burst; that bug is fixed and the resulting load is heavier and more realistic.

\subsection{Routing Baselines}
The D3QN platform is evaluated against six routing baselines:
\begin{enumerate}
    \item \textbf{OSPF (RFC 2328) \cite{moy1998ospf}:} Shortest paths using inverse-capacity costs; this benchmark does not run OSPF adjacency or link-state advertisement protocols.
    \item \textbf{Dijkstra Shortest Path First (SPF) \cite{dijkstra1959note}:} Hop-count shortest path routing.
    \item \textbf{Equal-Cost Multi-Path (ECMP):} Hash-based flow splitting across strictly equal-cost paths.
    \item \textbf{Widest Shortest Path (WSP):} Selects the path with maximum residual bottleneck capacity among minimum-hop paths.
    \item \textbf{Greedy Least-Loaded Routing (LLR):} Dynamically selects the candidate path with lowest instantaneous bottleneck utilization.
    \item \textbf{Greedy minimum cost (Greedy):} Places the flow on the candidate whose routing cost after placement (Eq.~\ref{eq:reward_full}; the flow's demand added to every link, M/M/1/K delay and loss) is lowest. It optimises exactly the immediate quantity the D3QN reward measures and is the natural myopic reference for a $\gamma=0$ agent; it has the same information as the D3QN state.
\end{enumerate}
'''

from results_data import key_numbers as _key_numbers
_K = _key_numbers()
CHAPTER_4_DESIGN_EXP = (CHAPTER_4_DESIGN_EXP
    .replace('@@DEPLOYED_GAMMA@@', f"{_K['deployed_gamma']:g}")
    .replace('@@EPISODES@@', f"{_K['episodes']:,}".replace(',', '{,}'))
    .replace('@@FLOWS@@', str(_K['flows_per_episode']))
    .replace('@@DECISIONS@@', f"{_K['decisions']:,}".replace(',', '{,}')))

import results_data as _rd_ha  # noqa: E402
CHAPTER_4_DESIGN_EXP = _rd_ha.fill_ha(CHAPTER_4_DESIGN_EXP)


def _telemetry_item():
    """Disclosure of the switch-timed rate fix; wording depends on which packet-level run is reported."""
    env = ((_rd_ha.mininet() or {}).get('environment') or {})
    reported_after_fix = str(env.get('created_utc', '')) > '20261126T051156Z'
    head = (r"    \item \textbf{Switch-timed rate measurement.} The first packet-level run with the current model "
            r"(\code{mininet_20261126T051156Z_seed2026}) showed measured flow rates that kept rising above the offered "
            r"rate (44.5, 69.5 and then 104.4~Mbps for a 65~Mbps flow), which made flows re-route repeatedly. The "
            r"controller computed rates over the interval between the times it \emph{processed} two statistics "
            r"replies, so a queued reply gave a low rate and the next one a high rate. Flow and port rates now use the "
            r"switch-reported duration, and a re-installed rule starts a new baseline; the fix applies to every policy. "
            r"In that run D3QN was better than SPF in 5, worse in 0 and unclear in 1 of 6 paired comparisons, and "
            r"better than LLR in 2, worse in 2 and unclear in 2; its analysis is kept in "
            r"\code{archive/mininet_pre_telemetry_fix/}. This fix was made after observing those results.")
    if not reported_after_fix:
        return head + " The packet-level results reported in this thesis are from that run, before the fix; they should be repeated with the fixed controller."
    second = (r" A second run with the fixed controller and a new seed (\code{mininet_20261126T072745Z_seed2027}) exposed two "
              r"further controller faults. (i) While a new flow's rules were being installed, its next packets reached the "
              r"controller again and each was treated as a new flow, so a trial logged up to about 50 routing decisions "
              r"instead of 4 and the same flow was re-reserved and could be moved between paths. Packets of a flow routed in "
              r"the last few seconds are now forwarded on its existing path. (ii) The first statistics sample of a flow "
              r"(counted from rule installation) was used as a rate, giving two implausible readings (130 and 177~Mbps); "
              r"the first sample is now only a baseline. In that run D3QN was better than SPF in 4, worse in 0 and unclear "
              r"in 2 comparisons, and better than LLR in 0, worse in 3 and unclear in 3; its analysis is kept in "
              r"\code{archive/mininet_pre_dedup_fix/}. These fixes were also made after observing results.")
    chk = _rd_ha.mininet_run_checks()
    facts = ''
    if chk:
        facts = (f": every trial logged {chk['min_decisions']} to {chk['max_decisions']} routing decisions"
                 + (f", and no re-routing decision used a rate above {chk['max_reroute_rate']:.0f}~Mbps"
                    if chk['max_reroute_rate'] is not None else ''))
    third = (" With both fixes the second-study (v2) model was run once more "
             r"(\code{mininet_20261126T130335Z_seed2028}; its analysis is kept in "
             r"\code{archive/v2_no_cost_feature/report_data/})."
             if env.get('run_id') != 'mininet_20261126T130335Z_seed2028' else '')
    return head + second + third + (" The packet-level results reported in this thesis come from a run with the final "
                                    "model and a fresh trial seed (\\code{" + str(env.get('run_id', '')) + "})" + facts
                                    + ". The controller was not changed after the fixes above.")


CHAPTER_4_DESIGN_EXP = CHAPTER_4_DESIGN_EXP.replace('@@TELEMETRY_ITEM@@', _telemetry_item())
