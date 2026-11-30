<p align="center"><img src="docs/assets/banner.svg" alt="companion-orders: Deterministic Second Brain OS & Executive Engine" width="100%"></p>

<p align="center">
  <img src="https://img.shields.io/badge/python-3.11%2B-blue" alt="Python 3.11+">
  <img src="https://img.shields.io/badge/dependencies-zero-success" alt="Zero Dependencies">
  <img src="https://img.shields.io/badge/storage-SQLite%20WAL%20%2B%20FTS5-0ea5e9" alt="SQLite WAL + FTS5">
  <img src="https://img.shields.io/badge/license-MIT-slate" alt="MIT License">
</p>

**Language:** English · [Türkçe](README.tr.md)

# companion-orders

**companion-orders** turns a passive Markdown or Obsidian vault into a deterministic, domain-agnostic executive operating system.

Most second-brain setups fail in three predictable ways: notes accumulate without synthesis, to-do lists ignore blocking dependencies, and architectural decisions decay silently when assumptions break. `companion-orders` solves all three locally using Python's standard library—keeping Markdown files as the human source of truth while maintaining a fast analytical SQLite + FTS5 + graph index strictly outside the vault.

## Live Briefing Preview

<p align="center"><img src="docs/assets/demo-brief.svg" alt="companion_orders.py brief terminal preview" width="100%"></p>

## System Architecture

<p align="center"><img src="docs/assets/architecture.svg" alt="companion-orders system architecture and dual-backend pipeline" width="100%"></p>

### Core Guarantees

- **Zero Vault Pollution:** All mutable SQLite databases, WAL journals, locks, and generated reports reside outside `--vault` (`%LOCALAPPDATA%/companion-orders/<hash>` on Windows or `$XDG_STATE_HOME/companion-orders/<hash>` on Linux/macOS). Passing a `--state-dir` or `--report` inside `--vault` is rejected (`exit 2`).
- **Zero Domain Coupling:** Contains zero hardcoded personal categories. Projects, areas, and knowledge communities are discovered dynamically from YAML/JSON frontmatter, folder topology (PARA / Johnny.Decimal), and weighted Label Propagation graph clusters.
- **Dual-Backend Safety (`standalone` + `beyin-bridge`):** Works out of the box on any plain Markdown/Obsidian vault with OS lockfiles + `expected_sha256` verification. When `beyin.py` and `.beyin-runtime.json` are detected, it automatically bridges writes (`note-create`, `note-edit`, `sync`) through Beyin V3 without lock or hash collisions.
- **Privacy & Secret Redaction by Design:** Notes marked `visibility: private` or inside sensitive folders (`private`, `secrets`, `credentials`, `health`, `finance`, `tax`) never enter FTS5 indices, graph neighbor dumps, resurfacing, or agent hook outputs. High-confidence token patterns (`ghp_`, `sk-`, `AKIA`, PEM keys) block writes and never echo secret values.

## Mathematical Engines

<p align="center"><img src="docs/assets/scoring-engine.svg" alt="DAG Priority Inheritance, Momentum vs Bikeshedding, and Spaced Resurfacing" width="100%"></p>

1. **DAG Priority Inheritance & Cycle Guard (`orders`, `brief`):**
   - Tasks declare blockers via `[blocked-by:: tsk-id]`. Blocked tasks are gated out of ready orders, while blockers inherit discounted downstream urgency ($W_{\text{eff}}(b) = \max(W_{\text{base}}(b), 0.92 \cdot W_{\text{eff}}(u))$), surfacing low-priority bottlenecks that block `P0` deliverables (`PRIORITY_INHERITED`).
   - Tarjan's Strongly Connected Components (SCC) algorithm catches circular task dependencies (`DAG_CYCLE_MEMBER`).
   - Tasks deferred $\ge 3$ times receive `KILL_OR_COMMIT`; tasks $> 240$ minutes receive `SPLIT_REQUIRED`.
2. **Momentum vs. Bikeshedding Diagnostics (`projects`):**
   - Exponential event momentum ($M$) is contrasted against Weibull output staleness ($D_{\text{stale}}$), where *only* concrete outputs (completed tasks or logged decisions—never prose edits!) reset staleness.
   - Automatically flags `BIKESHEDDING` ($\ge 4$ note edits in 14d with $0$ tasks closed), `SCOPE_CREEP` ($\text{SCR}_{14} > 2.0$), `NEGLECTED_COMMITMENT`, and `CONTEXT_THRASHING` (Shannon focus entropy).
3. **Bi-Temporal ADR Decision Ledger (`decision`):**
   - Tracks both *Valid Time* (`valid_from` .. `review_at`) and immutable append-only *Transaction Time* (`version_no = 1, 2, ...`).
   - Every decision requires explicit `falsification_criteria`. `decision check` scans vault notes (English & Turkish) for reversal markers near watched terms to raise `CONTRADICTION_SUSPECTED` and `REVIEW_DUE` alerts.
4. **Graph Centrality, Blind Spots, MOC & Canvas (`graph`, `lint`, `moc`, `canvas`):**
   - Computes damped PageRank, HITS Hub/Authority scores, and cross-cluster Bridge scores.
   - **Blind Spot Radar ($S_{\text{blind}}$):** Ranks unresolved `[[wikilinks]]` and thin stubs ($<120$ words) cited across multiple clusters—highlighting which missing concept note yields the highest structural leverage.
   - Synthesizes non-destructive fenced Map of Content (`moc`) blocks and interactive **Obsidian JSON Canvas 1.0** command boards (`canvas`).
5. **Ebbinghaus Spaced Resurfacing, Inbox Triage & Bounded Hooks (`resurface`, `triage`, `hook`, `distill`, `stats`):**
   - Surfaces older high-value notes combining `BM25 + 2-hop Personalized PageRank` with Ebbinghaus recall decay ($1 - e^{-\Delta t / S_m}$) and a 7-day cooldown.
   - Routes unsorted `Inbox/` captures to matching projects/hubs (`triage`), packs strictly token-budgeted 5-tier context for `claude` / `codex` / `antigravity` hooks (`hook`), quarantines session learnings against duplicates (`distill`), and tracks session **Say-Do commitment ratios** (`stats`).

## CLI Command Reference

All commands support deterministic `--json` output and external `--report <path.json>`:

| Command | Purpose |
| --- | --- |
| `sync [--full]` | Incremental `(mtime_ns, size)` + `body_sha256` rename-preserving vault sync (`~7ms` warm). |
| `doctor` | 12-point audit: isolation, SQLite quick_check, FTS5, DAG acyclicity, secrets, wikilinks, WIP. |
| `brief [--top 5]` | Executive command dashboard: focus health, top unblocked orders, ADR alerts, resurfaced note. |
| `orders list \| plan \| knife` | Score tasks with DAG breakdown, pack a `--budget-hours` day plan, or cut 3+ options to top 2 via Pareto **Binary Knife**. |
| `task list \| add \| update` | Atomically create or update inline/file tasks while tracking `defer_count` and project events. |
| `projects [--sort momentum\|staleness\|creep]` | Inspect dynamically discovered projects and `FLOWING` / `BIKESHEDDING` / `SCOPE_CREEP` states. |
| `decision new \| list \| review \| check` | Manage bi-temporal ADRs, append `validate`/`falsify`/`supersede` revisions, and run contradiction radar. |
| `graph overview \| neighbors <note>` | View PageRank/HITS hubs, emergent clusters, blind spots, backlinks, and 2-hop PPR neighbors. |
| `lint [--strict]` | Audit broken wikilinks (with fuzzy typo suggestions), orphans, blind spots, MinHash duplicates, and secrets. |
| `triage` | Route unsorted `Inbox/` notes to matching projects/hubs and surface chronic deferrals + stale sessions. |
| `moc [--scope <slug\|all>] [--write]` | Update fenced `<!-- companion-orders:moc -->` atlas blocks without touching surrounding human prose. |
| `canvas [--write-canvas <rel.canvas>]` | Export an interactive 4-column Obsidian JSON Canvas 1.0 Executive Command Board. |
| `resurface [--query <q>] [--mark-shown]` | Surface forgotten relevant notes via `BM25 + 2-hop PPR × Ebbinghaus` forgetting curve. |
| `session start \| end` | Track committed session orders, prepend `Last-Session.md` cards with archival compaction, stage learnings. |
| `hook <event> --target <claude\|codex\|antigravity>` | Fail-open (`exit 0`), 5-tier token-knapsack context injector guaranteed never to exceed `--budget-tokens`. |
| `distill stage \| list \| approve \| merge \| reject` | Two-stage learning quarantine preventing duplicate rule/concept sprawl. |
| `stats [--days 14]` | Quantitative telemetry: Session Say-Do ratio, net task burn, ADR calibration, and graph connectivity. |

## Verification

```powershell
python -m unittest discover -s skills/companion-orders/tests -v
```
