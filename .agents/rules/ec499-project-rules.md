---
name: ec499-project-rules
description: Architectural guidelines, controller constraints, and compilation standards for the EC499 SDN Traffic Engineering project.
always_on: true
---

# EC499 Adaptive SDN Traffic Engineering Rules

## 1. High-Availability (HA) Controller Pool
- **Cluster Ports**:
  - Primary Controller (Master): OpenFlow 1.3 Port `6633`, REST `8080` (or `8180` in multi-process tests)
  - Hot-Standby Backup 1 (Slave): OpenFlow 1.3 Port `6634`, REST `8081` (or `8181`)
  - Hot-Standby Backup 2 (Slave): OpenFlow 1.3 Port `6635`, REST `8082` (or `8182`)
- **Open vSwitch Connection**:
  - Always configure OVS switches with all 3 controllers:
    `ovs-vsctl set-controller <bridge> tcp:127.0.0.1:6633 tcp:127.0.0.1:6634 tcp:127.0.0.1:6635`
- **Fail-Secure Mode**:
  - In a total outage (all 3 controllers down), data-plane switches must remain in OpenFlow Fail-Secure mode: existing flow table rules forward cached packets without drop, while new flow-miss arrivals are dropped at the switch until a controller recovers. Never terminate data-plane packet forwarding during control plane outages.

## 2. D3QN Reinforcement Learning Architecture
- **State Representation**: Continuous 10-dimensional TE metrics (port rates, queue utilization, normalized delays, packet loss).
- **Action Space**: Action-masked candidate route selection via Yen's $K$-shortest paths ($K=4$).
- **Experience Replay**: Proportional Prioritized Experience Replay (SumTree PER) with importance sampling weights $\beta$.
- **Exploration**: Epsilon-greedy schedule decaying from $\epsilon_0 = 1.0$ to $\epsilon_{\text{min}} = 0.01$.

## 3. Report & Slides Compilation Standards
- **Master Report**:
  - Generated via `report_builder/build_report.py`.
  - Compiled using `tectonic -X compile Project_Report_EC499_Final.tex`.
  - Must include IEEE Paper 9171590 (Chen et al. 2020) comparative baseline and 120-trial Mininet empirical packet validation data.
- **Defense Slides**:
  - HTML presentation deck: `EC499slides/index.html`.
  - Rendered vector PDF: `EC499_Defense_Slides.pdf` (32 widescreen slides).
  - PowerPoint deck: `EC499_Final_Defense_Presentation.pptx`.

## 4. Chat Communication & Human-Readable Formatting
- **Strictly Human-Readable Chat Text**:
  - Never output raw LaTeX math notation (e.g. `$\mathcal{O}(1)$`, `$\mathcal{O}(\log N)$`, `$<0.05\text{ ms}$`, `$\theta_{\text{safe}}$`) in chat messages, markdown tables, or responses.
  - The chat markdown renderer does not process LaTeX math blocks; raw syntax displays literally with backslashes and dollar signs.
  - Always use plain, human-readable text and standard symbols:
    - Write `O(1)` or `constant time` instead of `$\mathcal{O}(1)$`.
    - Write `O(log N)` instead of `$\mathcal{O}(\log N)$`.
    - Write `< 0.05 ms` and `0.001 ms (1 microsecond)` instead of `$<0.05\text{ ms}$` and `$0.001\text{ ms}$`.
    - Write `theta_safe = 90%`, `alpha = 0.6`, `delta_t = 1.0s` instead of LaTeX macros.
  - Preserve LaTeX macros solely inside actual `.tex` files.
