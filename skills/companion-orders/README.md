<p align="center"><img src="docs/assets/banner.svg" alt="companion-orders: Deterministic Second Brain OS & Executive Engine" width="100%"></p>

<p align="center">
  <img src="https://img.shields.io/badge/python-3.11%2B-blue" alt="Python 3.11+">
  <img src="https://img.shields.io/badge/dependencies-zero-success" alt="Zero Dependencies">
  <img src="https://img.shields.io/badge/cockpit-127.0.0.1%20Live%20UI-2dd4bf" alt="127.0.0.1 Live Cockpit">
  <img src="https://img.shields.io/badge/storage-SQLite%20WAL%20%2B%20FTS5-0ea5e9" alt="SQLite WAL + FTS5">
  <img src="https://img.shields.io/badge/license-MIT-slate" alt="MIT License">
</p>

**Language:** English · [Türkçe](README.tr.md)

# companion-orders

**companion-orders** transforms a passive Markdown or Obsidian vault into a visually observable, directly controllable Second-Brain Operating System.

## Interactive Brain Control Cockpit (`127.0.0.1`)

Launch a zero-dependency, offline-capable graphical command cockpit in your browser—or export a self-contained `.html` snapshot:

```powershell
# Live interactive server (strictly 127.0.0.1 loopback + Origin & CSRF token verified)
python scripts/companion_orders.py --vault <vault-path> cockpit --port 8765 --open

# Standalone read-only HTML snapshot outside the vault
python scripts/companion_orders.py --vault <vault-path> cockpit --export-html <outside-path.html>
```

<p align="center"><img src="docs/assets/cockpit-preview.svg" alt="companion-orders Interactive Brain Control Cockpit UI" width="100%"></p>

### What You See & Control Inside the Cockpit

1. **Force-Directed Knowledge Graph:** Pan, zoom, drag nodes, filter hubs or **Blind Spots** (dashed amber nodes cited across multiple clusters that have not been written yet), and inspect 4-axis centrality bars (`Graph Score`, `Authority`, `Cross-Bridge`, `PageRank`).
2. **Momentum vs. Weibull Staleness Quadrant:** Spot immediately which projects are `FLOWING` (emerald) versus `BIKESHEDDING` (crimson: repeated prose edits with zero closed tasks).
3. **Direct Execution Controls:** Mark orders `✓ Done`, switch priorities (`P0..P3`), or capture new tasks—writing atomically with OS lockfiles + SHA-256 verification (and bridging automatically to `beyin.py` if present).
4. **Binary Knife Pareto Simulator & ADR Control:** Score competing options with interactive sliders, watch Pareto-dominated choices drop to `ICEBOX_P3`, lock the winner as a bi-temporal ADR, and `Validate` / `Falsify` active decisions.

## Passive Memory vs. Active Brain Control

<p align="center"><img src="docs/assets/comparison-matrix.svg" alt="Passive Second-Brain vs companion-orders Brain Control OS" width="100%"></p>

## System Architecture & Mathematical Engines

<p align="center"><img src="docs/assets/architecture.svg" alt="companion-orders system architecture and dual-backend pipeline" width="100%"></p>

<p align="center"><img src="docs/assets/scoring-engine.svg" alt="DAG Priority Inheritance, Momentum vs Bikeshedding, and Spaced Resurfacing" width="100%"></p>

## Terminal Briefing Preview

<p align="center"><img src="docs/assets/demo-brief.svg" alt="companion_orders.py brief terminal preview" width="100%"></p>

## Complete 20-Command CLI Reference

| Command | Purpose |
| --- | --- |
| `cockpit [--port 8765] [--open] [--export-html <p>]` | Launch live `127.0.0.1` graphical Brain Control Cockpit or export standalone HTML. |
| `brief [--top 5]` | Executive command dashboard: focus health, top unblocked orders, ADR alerts, resurfaced note. |
| `sync [--full]` | Incremental `(mtime_ns, size)` + `body_sha256` rename-preserving vault sync (`~7ms` warm). |
| `doctor` | 12-point audit: isolation, SQLite `quick_check`, FTS5, DAG acyclicity, secrets, wikilinks, WIP. |
| `orders list \| plan \| knife` | Score tasks with DAG breakdown, pack a `--budget-hours` day plan, or run Pareto **Binary Knife**. |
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
| `install-hooks \| uninstall-hooks` | Non-destructively wire or remove hooks with timestamped config backups (coexists with `beyin-v3`). |
| `distill stage \| list \| approve \| merge \| reject` | Two-stage learning quarantine preventing duplicate rule/concept sprawl. |
| `stats [--days 14]` | Quantitative telemetry: Session Say-Do ratio, net task burn, ADR calibration, and graph connectivity. |
| `retro [--days 7]` | Synthesize evidence-backed weekly retrospective across deliverables, friction, ADRs, and blind spots. |

## Verification

```powershell
python -m unittest discover -s skills/companion-orders/tests -v
```
