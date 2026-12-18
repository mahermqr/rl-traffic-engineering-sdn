import os,re,sys
R=os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),'')
t=open(R+'Project_Report_EC499_Final.tex').read()
bad=[]
def rep(a,b,n=1):
    global t
    c=t.count(a)
    if c!=n: bad.append((c,a[:110])); return
    t=t.replace(a,b)
def cut(a,b,new):
    """replace from marker a up to (not including) marker b"""
    global t
    if t.count(a)!=1: bad.append((t.count(a),'CUT '+a[:90])); return
    i=t.index(a); j=t.find(b,i+len(a))
    if j<0: bad.append((0,'CUTEND '+b[:90])); return
    t=t[:i]+new+t[j:]
# ---------------------------------------------------------------- preamble
rep(r'\graphicspath{{../logs/plots/}{report_artifacts/figures/}{./}}',r'\graphicspath{{report_artifacts/figures/vy/}{../logs/plots/}{report_artifacts/figures/}{./}}')
rep('\\begin{document}\n','\\makeatletter\n\\def\\UrlBreaks{\\do\\/\\do\\_\\do\\.\\do\\-\\do\\=\\do\\:}\n\\makeatother\n\\begin{document}\n')
rep('% 5. ACKNOWLEDGEMENT\n','% 5. ABSTRACT AND ACKNOWLEDGEMENT\n')
rep('% ============================================================================\n% 6. ABSTRACT\n% ============================================================================\n','')
# ---------------------------------------------------------------- abstract
rep('In packet-level Mininet trials it matches the greedy rule on a Fat-Tree but is clearly worse on a Tree; the trials start from an idle network, whereas the model was trained only on congested ones.',
    'In packet-level Mininet trials it is close to the greedy rule on a Fat-Tree, where the route made little difference, but clearly worse on a Tree; the trials start from an idle network, whereas the final model was trained only on congested ones.')
# ---------------------------------------------------------------- abbreviations
ab=[('API','Application Programming Interface'),('ARP','Address Resolution Protocol'),
('CDF','Cumulative Distribution Function'),('CI','Confidence Interval'),('CLI','Command-Line Interface'),('CPU','Central Processing Unit'),('CSV','Comma-Separated Values'),('D3QN','Dueling Double Deep Q-Network'),('DDQN','Double Deep Q-Network'),
('DQN','Deep Q-Network'),('DRL','Deep Reinforcement Learning'),('ECMP','Equal-Cost Multi-Path'),('FF','Fast Failover'),('FlowMod','OpenFlow Flow Modification Message'),
('GNN','Graph Neural Network'),('HTTP','Hypertext Transfer Protocol'),('ICMP','Internet Control Message Protocol'),('IETF','Internet Engineering Task Force'),('IP','Internet Protocol'),
('IS','Importance Sampling'),('JSON','JavaScript Object Notation'),('LLDP','Link Layer Discovery Protocol'),('LLR','Least-Loaded Routing'),('MDP','Markov Decision Process'),('MILP','Mixed-Integer Linear Program'),
('NAT','Network Address Translation'),('ONF','Open Networking Foundation'),('OSPF','Open Shortest Path First'),('OVS','Open vSwitch'),('P4','Programming Protocol-Independent Packet Processors'),('PER','Prioritized Experience Replay'),
('PPO','Proximal Policy Optimisation'),('QoS','Quality of Service'),('RAM','Random-Access Memory'),('REST','Representational State Transfer'),('RFC','Request for Comments'),('RL','Reinforcement Learning'),('RTT','Round-Trip Time'),('SDN','Software-Defined Networking'),('SPF','Shortest Path First (minimum hop count)'),
('TCP','Transmission Control Protocol'),('TD','Temporal Difference'),('TE','Traffic Engineering'),('UDP','User Datagram Protocol'),('VM','Virtual Machine'),('WAN','Wide Area Network'),('WCMP','Weighted-Cost Multi-Path'),('WSP','Widest Shortest Path')]
i=t.index('\\textbf{AI} & Artificial'); j=t.index('\\bottomrule\n\\end{longtable}')
t=t[:i]+'\n'.join(f'\\textbf{{{a}}} & {b} \\\\' for a,b in ab)+'\n'+t[j+len('\\bottomrule\n'):]
ABB=[a for a,_ in ab]
# ---------------------------------------------------------------- ch 1
rep('(160 trials with the base model, then 200 trials adding the final model)','(160 trials with the base model, then 200 trials that add the final model, and 90 link-failure trials)')
rep('The completed deliverables are the Python implementation, trained model,','The completed deliverables are the Python implementation, the trained models,')
rep('provides an explicit traceability matrix mapping each of the six project objectives defined in Section~\\ref{sec:aim_objectives} to its corresponding design section, experimental evaluation, and technical appendix.','maps each of the six project objectives of Section~\\ref{sec:aim_objectives} to the sections and appendices that cover it.')
rep('Traceability Matrix Mapping Project Objectives to Dissertation Sections and Appendices.','Project objectives and where they are covered')
rep('\\begin{tabularx}{\\linewidth}{lXp{3.8cm}p{3.2cm}}','\\begin{tabularx}{\\linewidth}{l >{\\raggedright\\arraybackslash}X >{\\raggedright\\arraybackslash}p{3.2cm} >{\\raggedright\\arraybackslash}p{3.8cm}}')
rep('\\textbf{Core Engineering Scope} & \\textbf{Design \\& Implementation}','\\textbf{Scope} & \\textbf{Design \\& Implementation}')
rep('Network state manager \\& 4-tier candidate routing','Network-state manager and candidate paths')
rep('Ryu OpenFlow controller \\& real-time dashboard','Ryu OpenFlow controller and dashboard')
rep('Baseline routing heuristics (SPF, ECMP, WSP, LLR, MILP)','Routing baselines (OSPF, SPF, ECMP, WSP, LLR, Greedy) and the MILP reference')
rep('Section~\\ref{sec:mininet_eval}, App.~\\ref{app:test_suite}','Sections~\\ref{sec:results}, \\ref{sec:mininet_eval}, \\ref{sec:mininet_final}, App.~\\ref{app:test_suite}')
rep('5-topology software tournament; Mininet runs','Five-fabric software tournament; Mininet runs')
rep('Active/standby controller endpoints \\& client HTTP retry & Section~\\ref{sec:design} & Section~\\ref{sec:results}','Active/standby endpoints and client HTTP retry & Section~\\ref{sec:design} & Section~\\ref{sec:ha_results}')
# ---------------------------------------------------------------- ch 2
rep('summarizes the software packages, libraries, and protocols employed across the control, data, and experimental planes, detailing their specific architectural roles and selection rationales.','lists the software used, its role, and why it was chosen.')
rep('equal-cost multipath routing, widest-shortest-path routing, and least-loaded routing. These','equal-cost multipath routing, widest-path routing, least-loaded routing, and a greedy minimum-cost rule. These')
rep('The packet experiment uses the separate hop-count SPF and least-loaded policies.','The packet experiments compare the D3QN policies with hop-count SPF, least-loaded routing and the greedy minimum-cost rule.')
rep('due to the Jensen-type inequality $\\mathbb{E}[\\max_a (Q(s, a) + \\epsilon_a)] \\ge \\max_a \\mathbb{E}[Q(s, a)]$ when evaluation noise $\\epsilon_a$ is present.','because, for zero-mean estimation noise $\\epsilon_a$, Jensen\'s inequality gives $\\mathbb{E}[\\max_a (Q(s, a) + \\epsilon_a)] \\ge \\max_a Q(s, a)$.')
rep('via a Polyak soft-update rule (Polyak-Rupert tracking) with soft-update parameter','by a soft (Polyak) update with rate')
rep('A complete mathematical proof of this identifiability condition and gradient uniqueness is provided in Appendix~\\ref{app:math_proofs}.','Appendix~\\ref{app:math_proofs} shows why this makes $V(s)$ identifiable.')
rep('The discrete sampling probability distribution across buffer capacity $N$ is defined as:','With $N$ transitions in the buffer, the sampling probability is')
rep('scaled by the buffer capacity $N$ and normalized','where $N$ is again the number of stored transitions, normalized')
rep('is annealed linearly from initial value $\\beta_0 = 0.4$ toward $1.0$ at the conclusion of training:','grows linearly from $\\beta_0 = 0.4$ by $\\Delta\\beta = 0.001$ per sampled batch $t$, so it reaches $1.0$ after 600 batches, early in training:')
cut('The software model estimates queueing effects','The Mininet experiment records a different',r'''The software model estimates queueing effects with an analytical finite-buffer $M/M/1/K$ queue on each directed link $e \in E$. Let $\lambda_e$ be the Poisson arrival rate and $\mu_e$ the exponential service rate, so the link's traffic intensity is $\rho = \lambda_e / \mu_e = u_e$. With a buffer of $K = 256$ packets, the steady-state loss probability $P_K$ is
\begin{equation}
\label{eq:mm1k_loss}
P_K = \begin{cases} \dfrac{(1 - \rho)\rho^K}{1 - \rho^{K+1}} & \text{if } \rho \neq 1, \\[2mm] \dfrac{1}{K+1} & \text{if } \rho = 1. \end{cases}
\end{equation}
The expected number of packets in the system is
\begin{equation}
\label{eq:mm1k_length}
L = \frac{\rho}{1 - \rho} - \frac{(K+1)\rho^{K+1}}{1 - \rho^{K+1}} \quad (\rho \neq 1), \qquad L = \frac{K}{2} \quad (\rho = 1).
\end{equation}
Little's law with the accepted arrival rate $\lambda_e(1 - P_K)$ gives the mean waiting time $W_q$, and the model's link delay adds it to the link's base delay $d_e$:
\begin{equation}
\label{eq:mm1k_waiting}
W_q = \frac{L}{\lambda_e(1 - P_K)} - \frac{1}{\mu_e}, \qquad D(e) = d_e + \min(W_q,\, 1000~\text{ms}).
\end{equation}
Two modelling choices matter when reading the results: the mean service time $1/\mu_e$ is set equal to the link's base delay $d_e$, so queueing delay grows with the base delay as well as with the load, and the waiting time of one link is capped at 1~s. A path's delay is the sum over its links, and its loss is $1-\prod_{e}(1-P_K(e))$. Real traffic is burstier than this model, so its outputs are controlled estimates, not measurements.

''')
rep('The project also includes a pool that probes controller endpoints','The project also includes a list of controller endpoints that are probed')
rep('The project also includes a list of controller endpoints that are probed and retries client requests through an available standby.','The project also includes a pool of controller endpoints that probes each one and retries client requests on an available standby.')
# ---------------------------------------------------------------- ch 3
rep('Recent work is considered first, followed by the earlier routing methods used as references. The purpose','Recent work comes first, followed by the earlier routing methods used as references. The purpose')
rep('Its two-stage design is relevant because it shows that','It is relevant because it shows that')
cut('To systematically situate this dissertation','\\section{Research Gap}',r'''Table~\ref{tab:taxonomy} compares the reviewed systems with this project by method, the network state they observe, what they decide, and how they were evaluated.

\begin{table}[htbp]
\centering
\caption{This project compared with related traffic-engineering systems}
\label{tab:taxonomy}
\scriptsize
\setlength{\tabcolsep}{3pt}
\begin{tabularx}{\linewidth}{>{\raggedright\arraybackslash}p{2.5cm} >{\raggedright\arraybackslash}X >{\raggedright\arraybackslash}X >{\raggedright\arraybackslash}X >{\raggedright\arraybackslash}X}
\toprule
\textbf{System} & \textbf{Method} & \textbf{Observes} & \textbf{Decides} & \textbf{Evaluated in} \\
\midrule
Hedera \cite{al2010hedera} & Global First Fit or simulated annealing & Estimated demands of large flows & One path per large flow & Hardware testbed and simulation \\
\addlinespace
B4 \cite{jain2013b4} & Central TE with fair allocation & Demands between sites & Traffic split over tunnels & Production WAN \\
\addlinespace
SWAN \cite{hong2013achieving} & Central TE & Demands between sites & Rates and paths of services & Testbed and data-driven simulation \\
\addlinespace
Stampa et al.\ \cite{stampa2017deep} & Actor--critic, deterministic policy gradient & Traffic matrix & Link weights & OMNeT++ simulation \\
\addlinespace
RL-Routing \cite{chen2020rlrouting} & Deep RL & Network-wide state & Paths between switches & Simulation on several topologies \\
\addlinespace
ENERO \cite{almasan2022enero} & DRL (PPO) with a GNN, then local search & Topology and link utilisation & Segment-routing path of each demand & Topology Zoo networks \\
\addlinespace
DRL with GNN \cite{almasan2022gnn} & DQN with a GNN & Link capacities on the graph & One of the four shortest paths per demand & Optical-network model, unseen topologies \\
\addlinespace
RouteNet-Fermi \cite{almasan2022routenet} & Supervised GNN & Topology, routing, traffic, queues & Nothing: predicts delay, jitter, loss & Simulation, testbed, real traces \\
\midrule
\textbf{This project} & D3QN; the final version is trained on a planner's decisions & 22 path features, including post-placement cost & One of up to four loop-free paths per flow & Queue model with fixed test sets; Mininet with Open vSwitch \\
\bottomrule
\end{tabularx}
\end{table}

''')
rep('Few compare per-flow learned routing with','None of the work reviewed here compares per-flow learned routing with')
rep('in every comparison and reports where it wins.','in all the main comparisons and reports where it wins.')
rep('with a dashboard and a standby controller, and checks it','with a dashboard, and checks it')
rep('a planner-taught version of the model, the final D3QN answer it for this setting','a planner-taught version of the model (the final D3QN) address it for this setting')
rep('is included as a baseline everywhere, and Chapter','is included as a baseline in all the main comparisons, and Chapter')
# ---------------------------------------------------------------- ch 4 design
rep('\\code{controller/}\\newline\\code{routing_module.py} &','\\code{agent/}\\newline\\code{v4_policy.py} & Final D3QN: Greedy\'s path unless a learned advantage exceeds a threshold. \\\\\n\\code{controller/}\\newline\\code{reward.py} & Routing cost and reward shared by training, benchmarks and controller. \\\\\n\\code{controller/}\\newline\\code{queue_model.py} & Queueing delay and loss of a link. \\\\\n\\code{controller/}\\newline\\code{routing_module.py} &')
rep('Dashboard controls that manipulate software-model state are distinct from operations on the live Mininet forwarding plane. HTTP recovery is also tested separately from routing-policy performance; experimental fast-failover groups are disabled in the packet comparison.','In simulation mode the dashboard\'s controls change the software model only; in live mode they act on the running Mininet network. HTTP recovery is tested separately from routing performance, and the fast-failover groups are disabled in the packet comparison of the routing policies.')
rep('is a closed-loop control system structured across three functional planes:','is a closed control loop with three parts:')
rep('illustrates the top-level architectural layout and the continuous interaction cycle.','shows how they interact.')
rep('\\node[lbl, anchor=west] at (-1.2, 0.72) {DATA PLANE (Infrastructure Layer / OpenFlow 1.3)};','\\node[lbl] at (2.0, 0.72) {DATA PLANE};')
rep('\\node[lbl, anchor=west] at (-1.2, 2.92) {CONTROL PLANE (Ryu Framework / Southbound Engine)};','\\node[lbl] at (2.0, 2.92) {CONTROL PLANE};')
rep('\\node[lbl, anchor=west] at (-1.2, 5.12) {INTELLIGENCE PLANE (Deep Reinforcement Learning Engine)};','\\node[lbl] at (2.0, 5.12) {INTELLIGENCE PLANE};')
rep('{HA Controller Pool\\\\ {\\tiny (Health Probes)}}','{Endpoint Pool\\\\ {\\tiny (Health Probes)}}')
rep('{Multi-Target OFP}','{Controller targets}')
rep("{Yen's $K$-Path Pool\\\\ {\\tiny ($K=4$ Loopless Action)}}","{Candidate Paths\\\\ {\\tiny (up to $K=4$, loop-free)}}")
rep('OVS Switch $S_1$\\\\ {\\tiny (LLDP Forwarding)}','OVS Switch $S_1$\\\\ {\\tiny (LLDP)}')
rep('{LLDP Snoop} (c_topo)','{LLDP} (c_topo)'); rep('{\\tiny (LLDP Snoop)}','{\\tiny (Ryu, LLDP)}')
rep('{22D Norm Vector}' if '{22D Norm Vector}' in t else '(22D Norm Vector)','(22 features)')
rep('at a configurable interval ($3.0$~s by default in \\code{config.py} for Mininet packet runs, or $1.0$~s during high-frequency telemetry evaluation) using','at a configurable interval ($3$~s by default, also in the Mininet runs) using')
rep('First-order differentials $\\Delta tx\\_bytes$ are computed to derive instantaneous link load $\\lambda_e(t)$ and utilization $u_e(t) = \\lambda_e(t) / C_e$.','Differences between successive byte counters give the link load $\\lambda_e(t)$ and utilization $u_e(t) = \\lambda_e(t) / C_e$, averaged over the polling interval.')
rep('The PyTorch D3QN engine performs a forward inference pass ($0.24$~ms) to select a candidate loopless path','The D3QN network selects a candidate path (about $0.45$~ms per decision in the benchmark, including the state encoding)')
rep('are stored in the binary SumTree PER buffer for asynchronous training.','can be stored in the replay buffer for training in the background. This applies to D3QN (base) only; the final model is not trained while it routes.')
rep('(polled load plus decaying shadow reservations)','(polled load plus shadow reservations)')
rep('($C_i$)' if t.count('($C_i$)')==1 else 'matching the inspected PyTorch parameter count and Appendix~\\ref{app:manual}.','matching the parameter count reported by PyTorch.')
rep('are produced by the state manager (\\code{controller/state_manager.py}) from four rules','are produced by the state manager (\\code{controller/state_manager.py}) from the 16 shortest loopless paths and one load-aware path by four rules')
rep("The global minimum-hop path computed via Dijkstra's algorithm:","The minimum-hop path (Dijkstra's algorithm with every link cost equal to one):")
rep("produced by Yen's deviation search, ","in order of hop count, found with Yen's algorithm.")
rep('Selected from the set of loopless simple paths $\\mathcal{P}_{\\text{simple}}$ to minimize physical edge overlap with primary path $P_0$:','The path among the 16 shortest loopless paths $\\mathcal{P}_{\\text{simple}}$ that shares the fewest links with $P_0$:')
rep('breaking ties by hop count, so it shares as few links as possible with the shortest path.','with ties broken by hop count.')
rep('Disjoint Diverse Bypass Path','Low-Overlap Path')
rep("the cost increases quadratically, steering Tier 3 routing around congested core links.\n\\end{enumerate}","the cost increases quadratically, which steers this path around congested links.\n\\end{enumerate}\nIf the load-aware path is already in the set, the next shortest path takes the free place.")
rep('occurs periodically (nominal interval $\\Delta t = 3.0$~s in default Mininet configuration, configurable down to $1.0$~s for fast evaluation), multiple elephant flows dispatched','happens only every $3$~s by default, several large flows that arrive')
rep('several large flows that arrive in rapid succession','several large flows that arrive in quick succession')
rep('Dense layer ($22 \\to 64$ units, $1,472$ weights)','Dense layer ($22 \\to 64$ units, $1{,}472$ parameters)')
t=re.sub(r'\$([\d,{}]+)\$ weights\)',r'$\1$ parameters)',t)
rep('(\\code{LayerNorm}, $128$ weights)' if '(\\code{LayerNorm}, $128$ weights)' in t else 'with Layer Normalization (\\code{LayerNorm}, $128$ parameters)','with layer normalization (\\code{LayerNorm}, $128$ parameters)')
rep('\\node[above=0.35cm of a1, font=\\scriptsize\\bfseries, color=orange!80!black, align=center]','\\node[below=0.12cm of a3, font=\\scriptsize\\bfseries, color=orange!80!black, align=center]')
rep('The score is the mean, over these ten instances, of the policy\'s routing cost divided by the cost of the best load-aware heuristic (WSP or LLR) on the same instance, so $1.0$ means parity.','Each network is run with the standard and with the heavy workload (Section~\\ref{sec:heavy_load}), giving 20 instances. The score is the mean over these instances of the policy\'s routing cost divided by the cost of the better of WSP and LLR on the same instance, so $1.0$ means parity and lower is better.')
rep('All reported results use a disjoint \\emph{test} set (workload seed 42; unseen meshes use seeds 1--10), which is never used for selection.','Test results use other seeds, which are never used for selection: workload seed 42 and meshes 1--10 for the original test set, and the seeds named in each section for the later ones.')
rep('\\textbf{Episode.} One network','\\textbf{Episode (D3QN (base)).} One network')
rep('Binary SumTree: $O(\\log N)$ Priority Propagation','Binary SumTree: $O(\\log N)$ update and sampling')
cut('The controller can be started as three Ryu processes','\\subsection{OpenFlow Group Tables}',r'''The design reserves three controller endpoints on one host (OpenFlow ports 6633--6635, REST ports 8080--8082), and \code{topology/mininet_topo.py} gives Open vSwitch all three as controller targets. \code{controller/ha_controller_pool.py} keeps the list of endpoints, probes each with an HTTP \code{GET} of \code{/api/health} (timeout at most 1~s) and marks the first healthy one as active. A client request sent through \code{execute_request()} that fails with a connection error is retried on the next healthy endpoint. This is an active/standby list with client retry, not a distributed controller: the endpoints do not share or replicate state, there is no election, consensus or OpenFlow role handling, and a host failure stops all of them.

In live operation only one Ryu controller runs; the delivered launcher does not start standbys. The recovery test in Section~\ref{sec:ha_results} therefore uses three copies of the dashboard's REST server (\code{controller/web_dashboard.py} with the software model), not three Ryu controllers. It measures HTTP requests only, not OpenFlow reconnection or packet forwarding during a failure.

''')
rep('so a failure of the first link is bypassed without asking the controller. The group','so traffic bypasses a failed first link without asking the controller. The group')
rep('Flooding for ARP and discovery uses an ordinary \\code{OFPGT_ALL} group.','Broadcast packets such as ARP requests do not use groups: the controller sends them as packet-out messages to the host-facing ports only, which avoids loops.')
rep('GPU training and historical OS versions are not inferred from this manifest. Table~\\ref{tab:hyperparameters} lists the settings used to train both models.','Table~\\ref{tab:hyperparameters} lists the settings used to train both models.')
rep('$\\beta$ annealed $0.4\\to1.0$ (+0.001 per sampled batch), minimum priority 0.01','$\\beta$ from $0.4$ to $1.0$ (+0.001 per sampled batch), priority offset $\\epsilon_{\\text{per}}=0.01$')
rep('To evaluate scalability, the platform is benchmarked across five standard topologies representing different networking domains. Figure~\\ref{fig:benchmark_topos} illustrates the Fat-Tree Clos datacenter topology and the Spine-Leaf cloud fabric in TikZ.','The platform is benchmarked on five topologies with different structures and 7 to 20 switches; larger networks were not tested. Figure~\\ref{fig:benchmark_topos} sketches the two data-centre fabrics.')
rep('Conceptual Architectural Layout of Benchmark Datacenter Fabrics: (a) Fat-Tree Clos (schematic representation illustrating 4 core, 4 aggregation, and 4 edge switches for visual clarity; the full evaluated $k=4$ fabric deploys 20 switches and 16 hosts); (b) Spine-Leaf Fabric (schematic showing 3 spines and 4 leaves; the full evaluated tournament fabric models 4 spines, 8 leaves, and 32 hosts).','Simplified sketches of two benchmark fabrics: (a) Fat-Tree (two of the four pods; the evaluated $k=4$ fabric has 20 switches and 16 hosts); (b) Spine-Leaf (3 spines and 4 leaves shown; the evaluated fabric has 4 spines and 8 leaves).')
rep('(a) 4-Ary Fat-Tree Clos Datacenter Topology ($k=4$)','(a) Fat-Tree ($k=4$), two of four pods'); rep('(b) Spine-Leaf Cloud Fabric','(b) Spine-Leaf')
cut('    \\item \\textbf{Hierarchical Tree (7 Switches, 8 Hosts):}','\\end{enumerate}',r'''    \item \textbf{Tree (7 switches, 8 links, 8 hosts):} one core, two distribution and four access switches, with two 30~Mbps bypass links between access switches (core links 100~Mbps, access links 50~Mbps).
    \item \textbf{Fat-Tree (20 switches, 32 links, 16 hosts):} a 4-ary data-centre fabric with 4 core, 8 aggregation and 8 edge switches \cite{al2008scalable}.
    \item \textbf{Abilene (12 switches, 15 links):} based on the Internet2 research backbone in the United States.
    \item \textbf{NSFNET (14 switches, 21 links):} an irregular research backbone mesh.
    \item \textbf{Spine-Leaf (12 switches, 32 links, 8 hosts):} a two-layer data-centre fabric with 4 spine and 8 leaf switches; every leaf connects to every spine.
''')
rep('end\\{enumerate}' if False else 'half of each fabric\'s core nodes have their links set to 90\\% utilization; all other links start at 15\\%.','about half of each fabric\'s core nodes (on the Tree, its single core switch) have their links set to 90\\% utilization; all other links start at 15\\%.')
rep('seed 7 is reserved for validation during training and seed 42 for all reported test results.','seed 7 is reserved for validation and seed 42 is the original test seed. Later test sets and multi-seed checks use the seeds stated in their sections.')
cut('The D3QN platform is evaluated against six routing baselines:','% ----------------------------------------------------------------------------\n% 4.3',r'''The D3QN is compared with six routing baselines, five classical methods and one greedy rule. WSP, LLR and Greedy choose among the same four candidate paths as the D3QN; the first three compute their own shortest paths.
\begin{enumerate}
    \item \textbf{OSPF \cite{moy1998ospf}:} shortest path with inverse-capacity link costs; the OSPF protocol itself (adjacencies, link-state advertisements) is not run.
    \item \textbf{Dijkstra shortest path first (SPF) \cite{dijkstra1959note}:} path with the fewest hops.
    \item \textbf{Equal-cost multi-path (ECMP):} each flow takes one of the minimum-hop paths, chosen by a flow hash.
    \item \textbf{Widest path (WSP):} candidate with the lowest bottleneck utilization, ties broken by delay and then hops. The textbook widest-shortest-path rule considers minimum-hop paths only; this version may take any candidate, which makes it a stronger baseline under load.
    \item \textbf{Least-loaded routing (LLR):} candidate with the lowest weighted load, $0.65$ times the highest plus $0.35$ times the mean link utilization on the path.
    \item \textbf{Greedy minimum cost (Greedy):} candidate whose routing cost after placement (Eq.~\ref{eq:reward_full}; the flow's demand added to every link, M/M/1/K delay and loss) is lowest. It optimises exactly the immediate quantity the D3QN reward measures and is the natural reference for a $\gamma=0$ agent; it has the same information as the D3QN state.
\end{enumerate}

''')
# ---------------------------------------------------------------- 4.3
cut('For each Mininet condition, the runner starts','\\subsection{Automated Test Suites}',r'''For each Mininet condition, the runner starts a fresh controller and network, launches the background stream, performs an unscored transport warm-up, records ping output, and runs the measured iperf transfer. The base-model matrix uses two networks (Tree and Fat-Tree), four policies (SPF, LLR, Greedy and D3QN (base)), TCP and UDP, and ten repeats per condition; the later matrix adds the final D3QN as a fifth policy. The measured transfer lasts 15~s, the UDP rate is set to 65~Mbps, the background rate to 45~Mbps, and the warm-up to 4~s. Because iperf~2 counts 1M as $2^{20}$, the rates actually sent are 68.2 and 47.2~Mbps. The background stream runs for a fixed 21~s from before the warm-up, so it covers only the first part of the measured transfer (Section~\ref{sec:eval_limits}). Functional tests, software-model comparisons, packet trials and the controller-endpoint test each save their raw outputs (JSON, CSV, ping text, Open vSwitch dumps and controller logs) under \code{logs/}.

The packet run with D3QN (base) is \code{mininet_20261127T065351Z_seed2031}, and the run with the final D3QN is \code{mininet_20261130T230648Z_seed2031}. For each run the trial manifest, environment record, raw outputs and analysis file with the confidence intervals are kept. Appendix~\ref{app:manual} gives the commands for repeating the tests.

''')
rep('\\textbf{Engineering Claim} & \\textbf{Verified Architectural Mechanism} & \\textbf{Source File} & \\textbf{Empirical Evidence}','\\textbf{Function or claim} & \\textbf{Mechanism} & \\textbf{Source file} & \\textbf{Evidence}')
rep('Greedy costs 24.14, 4.6\\% lower than D3QN; on the fresh test set D3QN is 4.6\\% lower','on the original test set D3QN costs 4.6\\% more than Greedy (24.14); on the fresh test set 4.6\\% less')
rep('Local change of the active endpoint & \\code{controller/ha_controller_pool.py} & Measured local bookkeeping: \\textbf{0.15 ms}','Change of the active endpoint in the dashboard\'s simulated controller panel & \\code{controller/web_dashboard.py} & Local bookkeeping: 0.15~ms')
rep('Measured HTTP recovery: \\textbf{22.19 ms}','HTTP recovery: 22.19~ms')
rep('Complete Binary SumTree Data Structure & \\code{agent/prioritized_replay.py} & \\code{test_sumtree_arithmetic}: PASS','Binary SumTree & \\code{agent/prioritized_replay.py} & \\code{test_sumtree_arithmetic} passes (correctness; speed was not measured)')
# ---------------------------------------------------------------- 4.4
rep('every part of this section except Sections~\\ref{sec:mininet_final}, \\ref{sec:v4} and~\\ref{sec:final_existing} evaluates it, and there it is simply called D3QN.','Sections~\\ref{sec:tournament} to~\\ref{sec:foresight} and~\\ref{sec:milp} evaluate it and call it simply D3QN.')
rep('\\subsection{Final Software-Model Routing Comparison}','\\subsection{Software-Model Routing Comparison}\\label{sec:tournament}')
rep('so the network can at best reproduce it, and in practice','so the network can at best reproduce its choices, and in practice')
rep('for the deployed model ($\\gamma=0$','for the selected base model ($\\gamma=0$')
rep('vs SPF throughput +0.15 Mbps [0.00, 0.37] (D3QN better)','vs SPF throughput +0.153 Mbps [0.004, 0.374] (D3QN better, but by a negligible amount)')
cut('\\paragraph{Flow size and re-optimisation.}','\\subsubsection{Packet-Level Trials with the Planner-Taught Model}',r'''\paragraph{Flow size and background load.} The links carry 30--100~Mbps, so one UDP flow of this size can fill a link. Every policy re-decided each flow once its measured rate was known (Section~\ref{sec:reroute}), and the base model was trained with flows up to 80~Mbps. The logs show that the background stream ended before the measured transfer in all 160 trials. The two overlapped for a median of 4 of the 15~s: about 6~s on the Tree and about 1~s or less on the Fat-Tree (timestamps have a resolution of one second). On the Fat-Tree, every route between the two hosts also crosses the same kind of 50~Mbps edge links. The Fat-Tree trials therefore say little about the policies: all of them reach about 48~Mbps because the measured flow was mostly alone.

''')
rep('\\subsubsection{Packet-Level Trials with the Planner-Taught Model}','\\subsection{Packet-Level Trials with the Final D3QN}')
rep('\\subsubsection{Fast-Failover Group Test}','\\subsection{Fast-Failover Group Test}')
rep('\\subsubsection{Changes Made After These Trials}','\\subsection{Changes Made After the Packet Trials}')
rep('The same Mininet matrix was run with','The Mininet matrix of Section~\\ref{sec:mininet_eval} was repeated with')
rep('all five policies are within about one megabit per second there, apart from LLR\'s UDP mean, which one high trial raises.','all five policies are within about one megabit per second there, apart from LLR\'s UDP mean, which one high trial raises. As in the base run, the background stream had usually ended by the time the Fat-Tree transfer was measured, so this small difference is not evidence of better routing under load.')
rep('shows why. On the empty network','shows why (the numbers are for the models without the load guard of Section~\\ref{sec:after_eval}, as they were tested; with the guard, which is now the default, the script prints Greedy\'s path for the final model). On the empty network')
rep('What differs is the load. Every training workload starts with half of the core at 90\\%, so in all 15,200 planner-labelled training states the busiest link is at least 90\\% full, whereas a trial starts on an idle network that carries one background stream and one measured flow.','What differs is the load. Every workload used to train the final model starts with about half of the core at 90\\%, so in all 15,200 planner-labelled training states the busiest link is at least 90\\% full, whereas a Mininet trial starts on an idle network and carries only one background stream and one measured flow.')
rep('when the unused backup rules have passed their 15~s idle timeout (90 trials, all completed)','to see whether the protection lasts (90 trials, all completed)')
rep('so the idle timeout of the backup rules did not remove the protection within 25~s.','so the protection was still in place after 25~s. The written design expected the unused backup rules to expire after 15~s; the recorded flow tables show that they were installed with a 60~s idle timeout, so this test does not show what happens once they expire.')
rep('because the controller has no handler for a removed link. 9 of','because the controller under test had no handler for a removed link. Nine of')
rep('which it still treats as up.','which it still treated as up.')
rep('That would need a controller handler that removes failed links and recomputes the affected paths in both directions, or protection groups on every switch of both paths.','That needs a controller handler that removes failed links and recomputes the affected paths in both directions (one was added later, Section~\\ref{sec:after_eval}), or protection groups on every switch of both paths.')
rep('by the load of the core at the start; five fabrics $\\times$ five workload seeds.}','by the load of the core at the start (0\\%: all links idle; otherwise the other links start at 15\\%); five fabrics $\\times$ five workload seeds. At 90\\% both versions made identical choices; their intervals differ only through random resampling.}')
rep('At 90\\%, where every test in this report starts,','At 90\\%, where every queue-model test in this report starts,')
rep('Whether they changed decisions in the reported trials was not checked, which','Whether they changed decisions in the reported trials was not checked, which')
rep('10 of the 10 models have','All 10 models have')
rep('two-way cluster bootstrap, 10,000 resamples). Paired','two-way cluster bootstrap, 10,000 resamples). Paired')
rep('Two software-model comparisons check the effect of policy mode and of individual learning components:','Four software-model checks cover the policy mode, the learning components, the reward settings and static stress:')
rep('evaluated on 5 workload seeds $\\times$ 5 fabrics (\\code{ablation_study_results.json}):','evaluated on 5 workload seeds $\\times$ 5 fabrics (Table~\\ref{tab:ablation}, \\code{ablation_study_results.json}):')
rep('All four variants are trained with the same procedure as the deployed model','All four variants were trained with the same procedure as the base model')
rep('The interval includes zero for Plain DQN (single target, uniform replay), Double DQN (no dueling), Dueling Double DQN (uniform replay): with one training seed per variant, that difference is not resolved here (see the multi-seed repeat below).','The 95\\% intervals of the differences between the full D3QN and each of the other three variants include zero, so with one training seed per variant the differences are not resolved.')
rep('4 of the 4 variants are cheaper than it.','all four variants are cheaper.')
rep('(\\code{reward_sensitivity_retraining_results.json}, Figure~\\ref{fig:reward_sensitivity}). The lowest cost','(\\code{reward_sensitivity_retraining_results.json}). The lowest cost')
rep('Repeating the sweep with 3 training seeds per setting (27 models), the mean cost','When the sweep was repeated with 3 training seeds per setting (27 models, Figure~\\ref{fig:reward_sensitivity}), the mean cost')
rep('for each barrier threshold $\\theta$ and congestion weight $w_C$ (one training seed per setting).','for each barrier threshold $\\theta$ and congestion weight $w_C$ (mean $\\pm$ standard deviation over 3 training seeds per setting).')
rep('\\code{stress_test_load_balancing.py}','\\code{stress_test_load_balancer.py}')
rep('The deployed model was evaluated without any retraining on 10 random','The base model was evaluated without any retraining on 10 random')
rep("D3QN's mean cost is 129.35, 21.4","Table~\\ref{tab:heavy_load} and Figure~\\ref{fig:heavy_load} give the results. D3QN's mean cost is 129.35, 21.4")
rep('had been looked at while earlier versions of the study were revised (Section~\\ref{sec:benchmark_protocol})','had been looked at while earlier versions of the study were revised (Appendix~\\ref{app:history})')
rep('Before the final models were trained, a second test set was therefore','Before the base models reported here were trained, a second test set was therefore')
rep('Fresh test set, fixed before the final models were trained','Fresh test set, fixed before the base models were trained')
rep('On a fresh test set fixed before the final models were trained (workload seed 2031, ten new random meshes), the deployed model','On this fresh test set (Table~\\ref{tab:fresh_test}) the selected model')
rep('trained models with the deployed discount factor are cheaper than Greedy there)','trained $\\gamma=0$ models are cheaper than Greedy there)')
rep('D3QN (deployed) &','D3QN (base) &')
rep('The deployed policy uses $\\gamma=0$ and matches the Greedy rule','The base policy uses $\\gamma=0$ and is level with the Greedy rule')
rep('On the standard workload perfect foresight gains 5.3\\%','Table~\\ref{tab:foresight} gives the results. On the standard workload perfect foresight gains 5.3\\%')
rep('a horizon shorter than a flow\'s lifetime)','a horizon of 16~s, shorter than many flow lifetimes)')
rep('(median 2.6~s for the teacher planner on the project virtual machine)','(2.7~s on average for the teacher planner of Section~\\ref{sec:v4} on the project virtual machine)')
rep('This planner is the teacher for the improved model of Section~\\ref{sec:v4}.','A version of this planner is the teacher for the final model of Section~\\ref{sec:v4}.')
rep('was written down before each step (\\code{EC499tests/V4_PROTOCOL.md}, four dated amendments).','was written down before each step (\\code{EC499tests/V4_PROTOCOL.md}, amendments~1 to~4).')
rep('was run on training-only topologies and workloads and, at every routing decision,','was run on the five reference fabrics and 40 random meshes, with workload seeds used only for training, and, at every routing decision,')
rep('(\\code{v4_generate_planner_data.py}). A network','(\\code{v4_generate_planner_data.py}). The planner draws its imagined futures from the same traffic distributions as the test workloads, so the final model was trained with knowledge of the test traffic\'s distribution and of the five fabrics, though never of the test flows themselves. A network')
rep('(5300 decisions;','(5{,}300 decisions;'); rep('(15200 decisions)','(15{,}200 decisions)')
rep('With three times the data, the learned advantages are less noisy: a lower threshold is selected and the model overrides Greedy more often.','With almost three times as many decisions to learn from, a lower threshold was selected and the model overrides Greedy more often.')
rep('1 of 20 configurations scored below Greedy','One of 20 configurations scored better than Greedy'); rep('12 of 20 configurations scored below Greedy','Twelve of 20 configurations scored better than Greedy')
rep('which almost never overrode Greedy','which rarely overrode Greedy')
rep('(lower interval ends +0.04, +0.12\\%)','(lower interval ends +0.04 and +0.12\\%)')
rep('There the planner is +2.2\\% [+1.0, +3.6] relative to Greedy on the standard fabrics','There the planner is 2.2\\% [1.0, 3.6] cheaper than Greedy on the standard fabrics')
rep('So learning from a planner does produce','Learning from a planner does therefore produce')
rep('Mean routing cost of the final D3QN on the earlier test sets (lower is better).','Mean routing cost of the final D3QN on the earlier test sets (lower is better; best value per row in bold).')
rep('\\textbf{2.389} & 2.467 & 2.389 & 2.668','\\textbf{2.389} & 2.467 & \\textbf{2.389} & 2.668')
rep('\\textbf{2.002} & 2.088 & 2.002 & 2.373','\\textbf{2.002} & 2.088 & \\textbf{2.002} & 2.372')
rep('\\textbf{36.86} & 36.80 &','36.86 & \\textbf{36.80} &')
rep('36.86' if False else '(standard, 10 unseen meshes)','(standard workload, 10 unseen meshes)')
# MILP
rep('For 20 flows placed at once on each fabric,','For 20 flows of 3--7~Mbps on each of three fabrics (Tree, Spine-Leaf and NSFNET), starting from an empty network,')
cut('\\begin{tabularx}{\\textwidth}{l c *{4}','\\end{table}',r'''\begin{tabularx}{\textwidth}{l c *{5}{>{\centering\arraybackslash}X}}
\toprule
\textbf{Fabric} & \textbf{MILP $\alpha^*$} & \textbf{SPF} & \textbf{WSP} & \textbf{LLR} & \textbf{Greedy} & \textbf{D3QN (base)} \\
\midrule
Tree & 47.4 & 98.5 (108\%) & 55.9 (18\%) & 55.9 (18\%) & 54.5 (15\%) & 62.6 (32\%) \\
Spine-Leaf & 10.1 & 30.7 (205\%) & 11.6 (16\%) & 11.5 (14\%) & 11.5 (14\%) & 24.1 (139\%) \\
NSFNET & 14.3 & 20.7 (45\%) & 16.9 (18\%) & 17.7 (24\%) & 29.1 (104\%) & 20.7 (45\%) \\
\bottomrule
\end{tabularx}
''')
rep('against 16--18\\% for WSP and 14--24\\% for LLR; the load-balancing heuristics come closer to the min--max optimum, consistent with D3QN accepting','against 16--18\\% for WSP, 14--24\\% for LLR and 14--104\\% for Greedy. The two load-balancing heuristics come closer to the min--max optimum, consistent with a cost-based policy accepting')
# HA
rep('    \\item The evaluation is limited to a queue model and one emulated testbed (Section~\\ref{sec:eval_limits}).\n','')
rep('the advantage outputs are centralized by subtracting','the advantage outputs are centered by subtracting')
rep('The first packet-level run with the current model (','The first packet-level run after these changes (')
rep('rather than only those of the deployed model; the first study','rather than only those of the selected model; the first study')
rep('fixes later test sets in writing before the models are trained,','fixes later test sets in writing before they are used,')
rep('for TCP), and a flow has \\emph{recovered} if its rate over the last 5~s is at least 90\\% (UDP) or 50\\% (TCP) of the reference.','for TCP), and a flow has \\emph{recovered} if its rate over the last 5~s is at least 90\\% (UDP) or 50\\% (TCP) of the reference. Table~\\ref{tab:failover} gives the results.')
rep('Paired by replicate (positive values favour D3QN;','Table~\\ref{tab:mininet_measured_summary} gives the means. The differences paired by replicate are (positive values favour D3QN;')
rep('The D3QN network selects a candidate path (about $0.45$~ms per decision in the benchmark, including the state encoding) $a_t^* = \\arg\\max_a Q(\\mathbf{s}_t, a)$.','The D3QN network selects the candidate path $a_t^* = \\arg\\max_a Q(\\mathbf{s}_t, a)$. One decision takes about $0.45$~ms in the benchmark, including the state encoding.')
rep('The present project uses a simpler analytical queue model and checks it against separate packet-emulation observations. Results','The present project uses a simpler analytical queue model and runs separate packet-emulation trials. Results')
rep('episode return, Double-DQN loss, bottleneck utilization of the chosen path versus the shortest path, and delay/jitter/loss.','episode return, Double-DQN loss, bottleneck utilization of the chosen path and of the shortest path, and delay and loss (means over 20 episodes; the dashed line marks the end of the exploration decay).')
rep('The web dashboard.}','The web dashboard in simulation mode, with the base model\'s parameter count in the header.}')
cut('The endpoint list of Section~\\ref{sec:ha_design} was tested','\\subsection{Limitations of the Evaluation}',r'''The endpoint list of Section~\ref{sec:ha_design} was tested by starting three copies of the dashboard's REST server on one host and stopping the active one before a client sent its next request. In the saved run (\code{logs/ha_controller_failover_results.json}) the request succeeded on the first standby \textbf{22.19~ms} after the stop began, and on the second standby after 38.51~ms when the first standby was stopped as well. These are single measurements. Separately, changing the active endpoint in the dashboard's controller panel, where the controllers are only simulated, took 0.15~ms (mean of 50 trials); this is bookkeeping in one process, not a failover time.

These numbers describe HTTP retry between local processes. No Ryu controller was stopped, and packet forwarding during a failure, OpenFlow reconnection, and the behaviour when every controller is down were not measured. Open vSwitch keeps its installed flow entries in fail mode \code{secure}, so existing flows may continue, but this was not tested.

''')
rep('it ties with Greedy, and in Mininet it loses clearly on the Tree. A plain Greedy rule gives nearly the same benefit with no training, so the extra complexity is justified only for networks like those the model was trained on.','it ties with Greedy, and in Mininet it loses clearly on the Tree. The teacher also knew the distribution of the test traffic. A plain Greedy rule gives nearly the same benefit with no training, so the extra complexity is justified at most for networks like those the model was trained on.')
rep('The background stream is started before the warm-up and ping and runs for a fixed time, so it can end before the measured iperf transfer does; the trials therefore do not hold the background load constant during every measurement.','The background stream starts before the warm-up and ping and runs for a fixed 21~s, so it ended before the measured transfer in every trial of both reported runs. It overlapped a median of 4 of the 15~s, about 6~s on the Tree and in most Fat-Tree trials 1~s or less. The throughput values are therefore mostly those of a single flow on an otherwise empty network.')
rep('in the forward direction, and the controller has no handler for removed links (Section~\\ref{sec:failover_test});','in the forward direction, and the controller in the reported trials had no handler for removed links; the handler added later has not been measured (Sections~\\ref{sec:failover_test} and~\\ref{sec:after_eval});')
rep('The controller-endpoint test covers HTTP retry between processes on one host only.','The controller-endpoint test covers HTTP retry between REST servers on one host only, not Ryu controllers.')
rep('One decision takes 0.216--0.279~ms on the test CPU, but link loads are polled every 1--3~s, so the state can be up to one polling interval old.','One decision of the base model takes 0.41--0.52~ms in the benchmark and about 1~ms in the controller, but link loads are polled every 3~s, so the state can be up to one polling interval old.')
rep('The model was trained offline for 40{,}000 decisions (294~s)','The base model was trained offline for 40{,}000 decisions (294~s)')
rep('Five model fabrics, 10 unseen random meshes per test set and two Mininet topologies (D3QN (base) in the first run).','Five model fabrics, 10 unseen random meshes per test set and two Mininet topologies, with 7 to 20 switches. The enterprise network of Section~\\ref{sec:business} was run in the software model with up to 454 switches and live with up to 230.')
rep('in Mininet it is close to Greedy on the Fat-Tree and clearly worse on the Tree (Section~\\ref{sec:mininet_final}).','in Mininet it is clearly worse than Greedy on the Tree, while the Fat-Tree trials do not separate the policies (Section~\\ref{sec:mininet_final}).')
# ---------------------------------------------------------------- ch 5, 6
rep('automated tests and a list of standby controller endpoints.','automated tests and a client-side list of controller endpoints.')
rep('200 trials with the final model and','200 trials in the matrix that adds the final model, and')
rep('on 4 of 5 fabrics the classical method that suits that fabric best is cheaper (Section~\\ref{sec:results})','on 4 of 5 fabrics the classical method that suits that fabric best is cheaper (Section~\\ref{sec:tournament})')
rep('knowing the actual future flows would make it 5.3\\% cheaper on standard and 8.2\\% cheaper on heavy traffic.','a policy that knew the actual future flows would be at least 5.3\\% cheaper on standard and 8.2\\% cheaper on heavy traffic.')
rep('In Mininet it is close to Greedy on the Fat-Tree (+0.7~Mbps for TCP, +0.6~Mbps for UDP) but clearly worse on the Tree','In Mininet it is close to Greedy on the Fat-Tree (+0.7~Mbps for TCP, +0.6~Mbps for UDP), where the measured flow was mostly alone, but clearly worse on the Tree')
rep('The trials start from an idle network, which the model never saw in training (Section~\\ref{sec:mininet_final}).','The most likely reason is that the trials start from an idle network, which the final model never saw in training (Section~\\ref{sec:mininet_final}).')
rep('The controller-endpoint test shows only that a client request is retried on a standby process on the same host (22.19~ms); it does not show uninterrupted forwarding.','The controller-endpoint test shows only that a client request is retried on a standby REST server on the same host (22.19~ms); it did not involve Ryu controllers and does not show uninterrupted forwarding.')
rep('the background stream could end before the measured transfer, and TCP','the background stream covered only about 4 of the 15 measured seconds, and TCP')
rep('the controller does not react to other link failures;','the controller did not react to other link failures;')
rep('In the tested version, the fast-failover group protects only','In the tested version, the fast-failover group protected only')
rep('and the controller endpoints share one host and no state.','and the endpoint list covers one host, with no shared state and only one running Ryu controller.')
rep('The background traffic should be kept active throughout the measured transfer and stopped only after the measurement completes.','The background traffic should be kept active throughout the measured transfer, with several flows competing for the same links, and stopped only after the measurement completes.')
rep('Since the present agent only approximates Greedy,','Since an agent that sees only the present can at best match Greedy\'s immediate cost,')
rep('and tripling the teacher data (from 61 to all 160 planned instances) gave a clear gain under heavy load on all three test sets, though under standard load','and with all 160 planned instances of teacher data instead of 61 the model beat Greedy under heavy load on all three test sets, though under standard load')
rep('and that the controller does nothing when any other link fails.','and that the controller, as tested, did nothing when any other link failed.')
rep('The next recovery test should measure packet behaviour during controller failure,','The next step is to run standby Ryu controllers, with OpenFlow roles, and to measure packet behaviour during controller failure,')
# ---------------------------------------------------------------- references
rep("``Hedera: Dynamic flow management for data center networks,'' in \\emph{Proceedings of the 7th USENIX Conference on Networked Systems Design and Implementation (NSDI)}, pp. 19--19.","``Hedera: Dynamic flow scheduling for data center networks,'' in \\emph{Proceedings of the 7th USENIX Symposium on Networked Systems Design and Implementation (NSDI)}.")
rep('vol.~219, p. 109438, 2022, doi: 10.1016/j.comnet.2022.109438.','vol.~214, art. 109166, doi: 10.1016/j.comnet.2022.109166.')
rep('vol.~196, pp. 248--261, 2022, doi','vol.~196, pp. 184--194, doi')
rep('Machine Learning (ICML)}, 2020.','Machine Learning (ICML)}.')
rep('Network Protocols (ICNP)}, 2021.','Network Protocols (ICNP)}, pp. 1--11.')
rep('Cognitive Communications and Networking}, 2023.','Cognitive Communications and Networking}, vol.~9, no.~2, pp. 494--506.')
rep('pp. 3110--3122, doi: 10.1109/TNSE.2020.3017502.','pp. 3185--3199, doi: 10.1109/TNSE.2020.3017751.')
rep('Learning Representations (ICLR)}, 2019.','Learning Representations (ICLR)}.')
rep('Vargas Frujeri, F.','Vieira Frujeri, F.')
rep('20th USENIX Symposium on Networked Systems Design and Implementation (NSDI)}, 2023.','20th USENIX Symposium on Networked Systems Design and Implementation (NSDI)}, pp. 1557--1581.')
rep("routing optimization,'' in \\emph{Proceedings of the 13th ACM International Conference on Emerging Networking Experiments and Technologies (CoNEXT)}, pp. 48--49, 2017.","routing optimization,'' arXiv:1709.07080.")
rep('(HotNets)}, pp. 185--191, 2017.','(HotNets)}, pp. 185--191.')
rep('Hasselt, H., Lanctot, M., and Freitas, N. (2016)','van Hasselt, H., Lanctot, M., and de Freitas, N. (2016)')
rep('in \\emph{Proceedings of ACM SIGCOMM}, 2023.','in \\emph{Proceedings of the ACM SIGCOMM 2023 Conference}, pp. 378--393.')
rep('IETF RFC 3393, Nov. 2002.','IETF RFC 3393.'); rep('IETF RFC 2328, Apr. 1998.','IETF RFC 2328.'); rep('ONF TS-006, Jun. 2012.','ONF TS-006.')
rep('\\bibitem[Van Hasselt et al.(2016)]','\\bibitem[van Hasselt et al.(2016)]'); rep('Van~Hasselt, H., Guez','van Hasselt, H., Guez')
# ---------------------------------------------------------------- appendix B
cut('In OpenFlow 1.3 (ONF TS-006, Section~5.1','\\section{OpenFlow 1.3 Flow Table Entry Structure}',r'''An OpenFlow~1.3 switch processes packets in a pipeline of flow tables whose entries hold instructions (ONF TS-006, Section~5.1 \cite{onf2012openflow}):
\begin{itemize}
    \item \textbf{Instructions:} \code{OFPIT_APPLY_ACTIONS} carries out its action list on the packet immediately. \code{OFPIT_WRITE_ACTIONS} instead adds actions to the packet's action set, which is carried out when the packet leaves the pipeline. The prototype uses one table (Table~0) and \code{OFPIT_APPLY_ACTIONS} with an output or group action.
    \item \textbf{Statistics:} the controller sends multipart requests (\code{OFPT_MULTIPART_REQUEST}, type 18) and receives multipart replies (\code{OFPT_MULTIPART_REPLY}, type 19), which replace the statistics messages of OpenFlow~1.0. Port counters use multipart type \code{OFPMP_PORT_STATS} (4) and flow counters \code{OFPMP_FLOW} (1).
    \item \textbf{Barriers:} after each path rule the controller sends an \code{OFPT_BARRIER_REQUEST} (type 20), so that a switch finishes the earlier messages before later ones. The controller does not wait for the \code{OFPT_BARRIER_REPLY} (type 21), so a packet can reach a switch before its rule does. Such a packet comes back to the controller and is forwarded on the path already chosen.
\end{itemize}

''')
rep('defines the exact fields programmed into Open vSwitch software Flow Table 0 for ordinary IPv4 path rules.','lists the fields of the ordinary IPv4 path rules.')
rep('Immediately execute specified actions without mutating Action Set','Carry out the actions immediately')
rep('Mice/elephant defaults: 60/180~s; same-switch shortcut: 30~s','Defaults: 60~s, or 180~s for flows of 5~Mbps or more; 30~s between hosts on the same switch')
rep('\\code{group_id} & $600$ & $500$ & 32-bit unique group identifier on switch datapath','\\code{group_id} & $600$ + flow hash & $500$ & Group identifier, one per flow for FF groups')
rep('\\begin{tabularx}{\\textwidth}{l l l X}','\\begin{tabularx}{\\textwidth}{l l l >{\\raggedright\\arraybackslash}X}')
rep('Secondary group chaining monitor','Not used'); rep('Proportional flow distribution weight from WCMP Softmax','Share of flows sent to the bucket'); rep('Datapath forwarding action applied to selected bucket','Forwarding action of the bucket')
rep('Fast Failover vs. Weighted Multipath selection','Kind of group')
rep('The controller exposes the following operational HTTP REST API endpoints:','The main HTTP endpoints are listed here; Appendix~\\ref{app:manual} describes more of them.')
t=re.sub(r'\\code\{(GET|POST) (/api[^}]*)\}',r'\\texttt{\1} \\code{\2}',t)
rep('Injects a software-model flow.','Adds a flow (software model or, in live mode, Mininet).'); rep('Changes a simulated link state.','Takes a link down (software model or, in live mode, Mininet).')
# ---------------------------------------------------------------- appendix C-E
rep('Automated Test Suite Verification Listing','Automated Test Listing')
rep('validates only the behaviours covered by these tests:\n\\begin{enumerate}','validates only the behaviours covered by these tests:\n\\begin{enumerate}[noitemsep]')
rep('A pool member is selected through local state and health probing. The 0.15~ms observation refers to local bookkeeping; the 22.19~ms observation refers to client HTTP recovery in the reported test.','The 0.15~ms value is the time the dashboard needs to mark another simulated controller as active. The 22.19~ms value is one measurement of a client request that succeeded on a standby REST server after the active one was stopped; no Ryu controller was involved.')
rep('The delivery contains the controller, routing, agent, topology, and test source; the model checkpoint; the final model-result artifacts; and the packet run \\code{mininet_20261127T065351Z_seed2031}. The packet bundle includes environment information, trial conditions, raw measurements, summaries, and analysis JSON.','The project folder contains the controller, routing, agent, topology, and test source; the model files; the saved results; and the packet runs \\code{mininet_20261127T065351Z_seed2031} (base model), \\code{mininet_20261129T235822Z_seed2031} (round~1) and \\code{mininet_20261130T230648Z_seed2031} (final model), and the fast-failover run. Each packet run includes environment information, trial conditions, raw measurements, summaries, and analysis JSON.')
rep('The packet-level results reported in this thesis come from a run with the final model and a fresh trial seed (\\code{mininet_20261127T065351Z_seed2031}): every trial','The base-model packet results of Chapter~\\ref{chap:project} come from a run with the third-study model and a fresh trial seed (\\code{mininet_20261127T065351Z_seed2031}): every trial')
rep('The controller was not changed after the fixes above.','Between these fixes and the last reported packet trial, the only functional change to the controller was the option to route with the final D3QN; the later changes are described in Section~\\ref{sec:after_eval}.')
rep('the rule was added as a baseline everywhere (\\emph{Greedy (Min Cost)})','the rule was added as a baseline (\\emph{Greedy})')
rep('was reached in three study rounds, followed by the final-model study.','was reached in three study rounds, which led to D3QN (base), followed by the final-model study.')
# ---------------------------------------------------------------- appendix F
rep('The prototype runs on Linux (Ubuntu 20.04 LTS, Ubuntu 22.04 LTS, Ubuntu 24.04 LTS, or Debian 11/12).','The prototype was developed and tested on Ubuntu 26.04 LTS. Other Linux distributions with Mininet, Open vSwitch and Python~3.10 should work but were not tested.')
rep('Hardware Requirements \\& Reference Deployment Environment','Hardware')
rep('The reference experimental setup was hosted inside a dedicated 64-bit Ubuntu virtual machine running under the VMware hypervisor','All experiments ran in a 64-bit Ubuntu virtual machine under VMware')
rep('Linux kernel 5.4 or higher (the empirical benchmark testbed was evaluated on Ubuntu Linux kernel 7.0.0-31) with Open vSwitch kernel module support.','Linux with Open vSwitch support (tested: Ubuntu 26.04 LTS, kernel 7.0.0-31).')
rep('Separate environments: the packet runner uses Python 3.14.4 (active Spring 2026 Ubuntu environment); the legacy Ryu/Eventlet controller uses Python 3.10. Ryu compatibility should be checked in the controller interpreter.','two environments: Python 3.14.4 for the experiments and Python 3.10 for the Ryu controller, because Ryu 4.34 does not run on Python 3.12 or later.')
rep('Mininet Version 2.3.0+ and Open vSwitch (OVS) 2.13+.','Mininet 2.3.0 and Open vSwitch 3.7.1 (tested versions).')
rep('PyTorch 2.0+ (CPU or CUDA).','PyTorch 2.x (the CPU version is sufficient).'); rep('Ryu SDN Framework 4.34+.','Ryu 4.34.')
rep('Google Chrome, Chromium, Firefox, or Safari with HTML5 Canvas support.','any current browser.')
rep('# From the extracted delivery bundle\ncd 03_Source\n','# From the project folder (the one that contains run_live.sh)\n')
for k,n in enumerate(['Execute Unit \\& Integration Tests (78 Tests)','Execute the Head-to-Head Tournament Benchmark','Execute Multi-Topology Stress Testing','Evaluate Generalisation to Unseen Random Graphs','Launch the Prototype (Controller + Web Dashboard)','Standalone Web Dashboard Launcher'],1):
    rep('\\subsection{%d. %s}'%(k,n),'\\subsection{%s}'%['Unit and Integration Tests','Tournament Benchmark','Stress Scenarios','Unseen Random Graphs','Starting the Live System','Dashboard Without Mininet'][k-1])
rep('To assert software integrity across all 78 automated unit and integration tests:','To run the 78 unit and integration tests:')
rep('To run the automated routing tournament across all 5 topologies:','To run the routing tournament on all five fabrics, the heavy workload, the unseen meshes and the stress scenarios (seed 42):')
rep('Benchmark results are written to \\texttt{logs/routing\\_tournament\\_results.json}.','Results are written to \\code{logs/} and replace the saved files there.')
rep('To evaluate severe core link saturation, flow avalanches, and link failures:','To run only the static stress scenarios:')
rep('To test the pre-trained model on arbitrary unseen random graphs:','To test the base model on one new random graph:')
rep('./EC499tests/run_random_blind_test.sh --nodes 25 --flows 200','./.venv/bin/python EC499tests/evaluate_random_blind_topology.py --nodes 25 --flows 200')
rep('To start the Ryu SDN controller alongside the interactive Web Dashboard:\n\\begin{lstlisting}[language=bash]\nchmod +x run_system.sh\n./run_system.sh\n\\end{lstlisting}\nOpen a modern web browser to access the interactive HTML5 canvas dashboard:','To start the Ryu controller, the dashboard and Mininet together (asks for the administrator password):\n\\begin{lstlisting}[language=bash]\n./run_live.sh tree        # or: ./run_live.sh fattree\n\\end{lstlisting}\nThe controller routes with the final D3QN; \\code{SDN_ROUTING_POLICY} selects another policy (\\code{d3qn} for the base model, \\code{greedy}, \\code{llr} or \\code{spf}). Type \\texttt{exit} at the Mininet prompt to stop. Open the dashboard at:')
rep('The Web Dashboard can also be launched independently for testing and visualization:','The dashboard also runs alone on the software model, without Ryu or Mininet:')
rep('python3 controller/web_dashboard.py --port 8080 --topo tree','./.venv/bin/python controller/web_dashboard.py --port 8080 --topo tree')
rep('stop and restart the primary and standby controllers to show failover; the panel reports the failover times measured by \\code{run_ha_test.sh}.','simulation mode only: stop and restart the simulated primary and standby controllers; the panel also shows the recovery times saved by \\code{run_ha_test.sh}.')
rep('The embedded HTTP server exposes a complete RESTful API for external monitoring, telemetry polling, and automation scripting. The endpoints are divided into telemetry/diagnostic interfaces and active flow/simulation interfaces:','The dashboard server offers an HTTP API. Table~\\ref{tab:rest_api_telemetry} lists the read-only endpoints and Table~\\ref{tab:rest_api_control} those that compare policies or change the network.')
rep('REST API Reference: Telemetry, Diagnostics, and Model Inference Endpoints','REST API: telemetry and model endpoints'); rep('REST API Reference: Dynamic Control, Traffic Injection, and Simulation Endpoints','REST API: comparison, traffic and settings endpoints')
rep('\\begin{tabularx}{\\textwidth}{l l p{3.0cm} X}','\\begin{tabularx}{\\textwidth}{l l >{\\raggedright\\arraybackslash}p{2.6cm} >{\\raggedright\\arraybackslash}X}',2)
rep('Fast single round-trip bundle containing topology layout, network TE stats, control overhead, RL metrics, and active flows.','Topology, network statistics, control overhead, model information and active flows in one reply.')
rep('& \\texttt{topo=\\{id\\}} & Topology, network','& None & Topology, network')
rep('Returns exploration rate $\\varepsilon$, model device, parameter count, and buffer capacity.','Returns the exploration rate $\\varepsilon$, device, parameter count, learning rate and number of stored transitions.')
rep('Detailed PyTorch neural architecture inspection including layer dimensions, parameter count, and tensor shapes.','Returns the layer sizes, the parameter count and a sample prediction.')
rep('Real-time forward inference returning chosen path, candidate path alternatives, action indices, and softmax probabilities.','Returns the chosen path and, for each candidate, its Q-value, softmax probability and metrics.')
rep('Head-to-head algorithm tournament simulation returning comparative metrics, trajectories, and Pareto efficiency verdicts.','Runs the chosen policies on the same flows and returns their metrics, time series and a verdict.')
rep('Returns active flow table entries (flow ID, DPID, match criteria, actions, byte counters, duration).','Returns the active flows (switch, source and destination address, packets, bytes, rate and path).')
rep('Injects a dynamic flow into the network state manager and updates port counters.','Routes and adds a flow.')
rep('Injects an asymmetric +50~Mbps surge across the core trunks.','Adds a burst of up to six flows of 18--32~Mbps between edge switches.')
rep('Congests the core links to $96\\%$ load so that new flows are routed around them.','Raises part of the core links to $96\\%$ load.')
rep('Configures queue depths ($K$), link bandwidths, propagation delays, and physical packet drop rates.','Changes settings such as queue depth ($K$), link capacity, delay and base loss rate.')
rep('\\code{/api/plots/\\{filename\\}} & None & Serves static high-resolution benchmark and telemetry plots as PNG images.','\\code{/api/plots/<name>.png} & None & Returns a saved plot.')
rep('When running interactive emulations, the Mininet command-line interface provides real-time control:','Mininet can also be started by hand, with the controller already running:')
rep('mininet> link s1 s5 down     # Simulate physical link failure between core and agg','mininet> link c1 a0_0 down   # Cut a core-aggregation link')
rep('# Verify full Layer 2 and Layer 3 reachability','# Test reachability between all hosts'); rep('# Measure end-to-end ping RTT across pod boundaries','# Round-trip time between two pods'); rep('# Generate TCP bandwidth stream between edge hosts','# TCP throughput')
rep('sudo /usr/bin/python3 topology/mininet_topo.py --topo fattree --controller-port 6633 --no-traffic','sudo /usr/bin/python3 topology/mininet_topo.py --topo fattree --no-traffic')
rep('Executing the 160-Trial Factorial Packet Experiment','Repeating the Packet Experiments')
rep('cd EC499tests\nsudo ./run_mininet_experiment.sh --matrix --replicates 10 --seed 2031\n./run_mininet_analysis.sh','cd EC499tests\n# 160 trials: the four policies of the base run\nsudo ./run_mininet_experiment.sh --matrix --replicates 10 --seed 2031 \\\n     --policies d3qn llr spf greedy\n# 200 trials: all five policies (the default)\nsudo ./run_mininet_experiment.sh --matrix --replicates 10 --seed 2031\n./run_mininet_analysis.sh')
rep('The first command produces 160 randomized trials (2 topologies $\\times$ 4 policies (D3QN, Greedy, LLR, SPF) $\\times$ 2 protocols $\\times$ 10 replicates) and writes every raw artifact under \\code{logs/mininet\\_trials/}. The second command creates summary statistics and a figure only if successful measured trials exist; it deliberately fails rather than fabricate absent data.','Each trial writes its raw files under \\code{logs/mininet_trials/}. The analysis script creates the summary statistics and a figure, and stops with an error if there are no successful trials. The controller has changed since the reported runs (Section~\\ref{sec:after_eval}), so a repeat will not be identical; in particular the final D3QN now runs with its load guard.')
t=t.replace('mininet\\_measured\\_trials.json','mininet_measured_trials.json').replace('mininet\\_measured\\_analysis.json','mininet_measured_analysis.json')
rep('and the generated figure in the submission archive.','and the generated figure.')
rep('To inspect live OpenFlow 1.3 flow tables and port statistics from the Linux shell:','To inspect the flow tables and port counters from the Linux shell (Tree switches are named s1 to s7; on the Fat-Tree use names such as c1, a0\\_0 and e0\\_0):')
rep('Idle timeout for wildcard aggregated mice flows','Idle timeout of the rules of flows below 5~Mbps'); rep('Idle timeout for pinned elephant flows','Idle timeout of the rules of flows of 5~Mbps or more')
rep('python EC499tests/ablate_reward_weights.py','./.venv/bin/python EC499tests/ablate_reward_weights.py')
cut('\\begin{tabularx}{\\textwidth}{p{2.8cm} p{2.8cm} p{3.8cm} X}','\\end{table}',r'''\begin{tabularx}{\textwidth}{>{\raggedright\arraybackslash}p{3.0cm} >{\raggedright\arraybackslash}p{3.2cm} >{\raggedright\arraybackslash}p{4.0cm} >{\raggedright\arraybackslash}X}
\toprule
\textbf{Symptom} & \textbf{Probable cause} & \textbf{Check} & \textbf{Fix} \\
\midrule
Switches do not connect & No controller on port 6633 & \texttt{ss -ltn | grep 6633} & Start the system with \code{./run_live.sh} and read \code{logs/ryu_controller.log}. \\
\addlinespace
``Port 8080 is in use'' & Another dashboard is running & \texttt{ss -ltnp | grep 8080} & Stop it, or set \code{SDN_REST_PORT} to another port. \\
\addlinespace
Slow routing decisions & Processor contention in the virtual machine & \texttt{top} & Close other programs or set \texttt{OMP\_NUM\_THREADS=1}. \\
\addlinespace
Many old rules in a switch & Rules stay until their timeout & \texttt{sudo ovs-ofctl -O OpenFlow13 dump-flows s1} & Press \textit{Reset} in the dashboard or lower the idle timeouts above. \\
\bottomrule
\end{tabularx}
''')
# ---------------------------------------------------------------- reorder: final-model packet trials after the final model
a=t.index('\\subsection{Packet-Level Trials with the Final D3QN}'); b=t.index('\\subsection{Model-Seed and Workload Checks}')
blk=t[a:b]; t=t[:a]+t[b:]
k=t.index('\\subsection{Peak Utilisation Compared with a MILP Optimum}'); t=t[:k]+blk+t[k:]
# ---------------------------------------------------------------- wording, names
t=t.replace('WSP (Widest Path)','WSP').replace('LLR (Least Loaded)','LLR').replace('Greedy (Min Cost)','Greedy').replace('OSPF (RFC 2328)','OSPF').replace('Greedy (Min Cost)','Greedy')
t=t.replace('(Greedy, Min Cost)','(Greedy)')
for x,y in (('this thesis','this report'),('dissertation','report'),('NSFNet','NSFNET'),('the deployed model','the base model'),('The deployed model','The base model'),('the deployed run','the selected run'),('The deployed checkpoint','The selected checkpoint'),('randomized trials','randomised trials'),('vs LLR','vs LLR')): t=t.replace(x,y)
rep('$0$ deployed; $0$ and $0.9$ each trained','$0$ selected; $0$ and $0.9$ each trained')
# ---------------------------------------------------------------- British spelling + minus signs outside protected spans
pre,body=t.split('\\begin{document}',1)
prot=re.compile(r'(\\begin\{(?:lstlisting|tikzpicture|thebibliography|align|equation)\*?\}.*?\\end\{(?:lstlisting|tikzpicture|thebibliography|align|equation)\*?\}|\\(?:code|texttt|label|ref|eqref|cite|includegraphics|begin|end|vspace|hspace|setlength|titlespacing)\*?(?:\[[^\]]*\])?\{[^}]*\}(?:\{-?[^}]*\})?|\$[^$]*\$|\\\\\[[^\]]*\]|\\[A-Za-z]+\*?|https?://\S+)',re.S)
W={'utilization':'utilisation','utilizations':'utilisations','optimize':'optimise','optimizes':'optimises','optimized':'optimised','optimization':'optimisation','generalization':'generalisation','normalized':'normalised','normalizes':'normalises','normalization':'normalisation','prioritized':'prioritised','prioritization':'prioritisation','minimize':'minimise','minimizing':'minimising','maximization':'maximisation','centered':'centred','centralized':'centralised','summarizes':'summarises','randomized':'randomised','parameterized':'parameterised','parameterizing':'parameterising','formalizes':'formalises','synthesizes':'builds','fulfillment':'fulfilment','utilizes':'uses','datacenter':'data-centre','artifact':'file','artifacts':'files','initialization':'set-up','virtualization':'virtualisation','defense':'defence','generalized':'generalised','synchronization':'synchronisation','visualization':'visualisation','analyze':'analyse','rigor':'rigour'}
def sp(m):
    w=m.group(0); r=W.get(w.lower())
    if not r: return w
    return r[0].upper()+r[1:] if w[0].isupper() else r
out=[]
for s in prot.split(body):
    if s is None: continue
    if prot.fullmatch(s): out.append(s); continue
    s=re.sub(r"[A-Za-z]+",sp,s)
    s=re.sub(r'(?<=[\s\[(])-(?=\d)','$-$',s)
    out.append(s)
t=pre+'\\begin{document}'+''.join(out)
open(R+'vy.tex','w').write(t)
print('unmatched:',len(bad)); [print(' ',x) for x in bad]
rest=t[:t.index('List of Abbreviations}')]+t[t.index('\\end{longtable}'):]
for a in ABB:
    n=len(re.findall(r'(?<![A-Za-z])'+a+r's?(?![A-Za-z])',rest))
    if n<1: print('abbr unused',a)
