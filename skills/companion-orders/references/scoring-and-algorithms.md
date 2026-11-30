# Mathematical Scoring & Graph Algorithms

## 1. Executive Order Score & DAG Priority Inheritance

Open tasks $t \in \mathcal{T}$ carry base priority weights $W_{\text{base}}(\text{P0})=40$, $W_{\text{base}}(\text{P1})=25$, $W_{\text{base}}(\text{P2})=12$, $W_{\text{base}}(\text{P3})=4$.

1. **Cycle Guard:** Dependency edges (`[blocked-by:: id]`) are audited with Tarjan's Strongly Connected Components (SCC) algorithm. Any cycle emits `DAG_CYCLE_MEMBER` and is excluded from priority propagation.
2. **Priority Inheritance over DAG:** If task $t$ blocks downstream open task $u$, $t$ inherits discounted urgency ($\gamma = 0.92$):
   $$W_{\text{eff}}(t) = \max\!\Big(W_{\text{base}}(t),\; \gamma \cdot \max_{u \in \text{BlockedBy}(t)} W_{\text{eff}}(u)\Big)$$
   Inherited elevations emit the `PRIORITY_INHERITED` flag alongside `inherited_from_task_id`.
3. **Unlock Leverage:** $L_{\text{unblock}}(t) = 8 \cdot |\mathcal{U}_{\text{sole}}(t)| + 4 \cdot \ln(1 + |\mathcal{R}(t)|)$, where $\mathcal{U}_{\text{sole}}(t)$ are tasks whose *only* remaining open blocker is $t$, and $\mathcal{R}(t)$ is the transitive downstream blocked set.
4. **Due Urgency:** For days remaining $\Delta d$:
   - $\Delta d \ge 0$: $U_{\text{due}}(t) = \dfrac{25}{1 + e^{0.75(\Delta d - 3.0)}}$
   - $\Delta d < 0$ (overdue): $U_{\text{due}}(t) = 25 + \min(15,\; 4\ln(1 + |\Delta d|))$ (`OVERDUE`)
5. **WIP Overflow Penalty & Effort ROI:** Active projects ranked beyond `wip_limit` ($K_{\text{wip}}=3$) incur $\Pi_{\text{wip}}(p) = 18 \cdot (\text{rank}(p) - K_{\text{wip}})$. Effort multiplier for $h$ hours is $E_{\text{roi}}(t) = 0.75 + \frac{0.25}{\sqrt{\max(0.25, h)}}$. Tasks with `est_minutes > 240` receive `SPLIT_REQUIRED`; tasks deferred $\ge 3$ times receive `KILL_OR_COMMIT`.
6. **Composite Order Score:**
   $$S_{\text{order}}(t) = \mathbb{I}[\text{unblocked}(t)] \cdot \big(W_{\text{eff}}(t) + L_{\text{unblock}}(t) + U_{\text{due}}(t) + 10 A_{\text{proj}}(p) - \Pi_{\text{wip}}(p)\big) \cdot E_{\text{roi}}(t)$$

## 2. Project Momentum, Weibull Staleness, and Scope Creep

- **Exponential Momentum:** Over project events (`task_completed=1.0`, `decision_logged=0.7`, `note_edited=0.25`, `task_created=0.15`) with 5-day half-life ($\mu = \ln(2)/5$): $M(p) = 1 - e^{-I(p)/2.5}$.
- **Weibull Staleness:** Measured strictly from the last concrete output (`task_completed` or `decision_logged`, never mere prose edits!) over cadence $C_p = 7$ days: $D_{\text{stale}}(p) = 1 - \exp(-\ln(2)(\Delta t_{\text{out}}/C_p)^2)$.
- **14-Day Scope Creep Ratio:** $\text{SCR}_{14}(p) = (N_{\text{added},14} + 0.5 N_{\text{reopened},14}) / \max(1, N_{\text{completed},14})$.
- **Diagnostic Labels:**
  - `BIKESHEDDING`: $\ge 4$ note edits in 14d, $0$ completed tasks, open tasks exist, and $D_{\text{stale}} \ge 0.45$.
  - `SCOPE_CREEP`: $\text{SCR}_{14} > 2.0$ with $\ge 5$ open tasks.
  - `NEGLECTED_COMMITMENT`: open P0/P1 tasks with $D_{\text{stale}} \ge 0.70$.
  - `FLOWING`: $M \ge 0.40$ and $D_{\text{stale}} < 0.50$.

## 3. Binary Knife Pareto Reducer (`orders knife`)

Evaluates 2+ candidate options across four $[0..10]$ axes: `strategic_impact` ($0.35$), `unblock_leverage` ($0.25$), `speed_inverse_effort` ($0.20$), and `reversibility` ($0.20$). Options strictly Pareto-dominated across all four axes are eliminated to `ICEBOX_P3`, leaving only the top 2 head-to-head contenders (`CLEAR_WINNER` when margin $\ge 8.0$ points, else `CLOSE_CALL_COMMIT_ONE`).

## 4. Knowledge Graph Centrality, Blind Spots, and Spaced Resurfacing

- **Composite Graph Score:** Combines damped PageRank ($d=0.85$), HITS Authority & Hub scores, and cross-cluster Bridge diversity: $S_{\text{graph}}(v) = 0.45\widehat{\text{PR}} + 0.30\hat{a} + 0.15\hat{h} + 0.10\widehat{B}_{\text{bridge}}$.
- **Blind Spot Score:** Highlights phantom (unresolved) or thin ($< 120$ words) nodes cited across multiple Label-Propagation clusters:
  $$S_{\text{blind}}(v) = \ln(1 + \text{in\_deg}(v)) \cdot (1 + 0.5|\mathcal{C}(\text{In}(v))|) \cdot (1 + 2\hat{a}(v)) \cdot \max\!\left(0, 1 - \frac{\text{word\_count}(v)}{120}\right)$$
- **Spaced Resurfacing:** Combines contextual proximity $R(v, Q) = 0.50\widehat{\text{BM25}} + 0.35\widehat{\text{PPR}}_{2\text{-hop}} + 0.15 J_{\text{tags}}$ with Ebbinghaus forgetting need $F(v) = 1 - e^{-\Delta t / S_m(v)}$ (stability $S_m(v) = 7.0 \cdot 1.6^r \cdot (1 + 0.25\ln(1 + \deg(v)))$) subject to a 7-day cooldown.
