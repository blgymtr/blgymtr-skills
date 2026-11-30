---
name: companion-orders
description: Index, audit, and prioritize any Markdown or Obsidian second-brain vault using external SQLite+FTS5 state, DAG task priority inheritance, project momentum/staleness diagnostics, bi-temporal ADR decision ledgers, PageRank/blind-spot graph analysis, Ebbinghaus memory resurfacing, and token-budgeted session hooks. Use when starting or closing working sessions, triaging competing priorities, recording falsifiable decisions, auditing vault graph hygiene, or distilling reusable rules and concepts. Do not use to store mutable runtime state inside the vault, overwrite historical session logs destructively, expose private/secret notes, or treat local priority scores as proof of external real-world facts.
---

# Companion Orders

Turn a passive Markdown or Obsidian vault into a deterministic, domain-agnostic executive operating system without polluting vault files or coupling to personal domains.

## Non-negotiable boundaries

- Keep all derived SQLite databases, locks, and JSON reports strictly outside `--vault` (`--state-dir` or OS local state directory).
- Never embed hardcoded personal domains, usernames, or machine paths. Discover areas, projects, and clusters dynamically from frontmatter, folder topology, and link structure.
- Redact secret values and exclude `visibility: private` or sensitive directories (`private`, `secrets`, `credentials`, `health`, `finance`, `tax`) from FTS5 search, resurfacing, and hook context.
- Never overwrite `Last-Session.md` or ADR history destructively; prepend new session cards with archival compaction and append immutable `version_no + 1` revisions for decisions.
- When `beyin.py` and `.beyin-runtime.json` exist in `--vault`, auto-activate `beyin-bridge` mode so note locking, SHA-256 verification, and shared sync remain conflict-free.

## Workflow

1. Audit vault health, isolation, and active focus before planning work (see [references/architecture-and-boundaries.md](references/architecture-and-boundaries.md)):

   ```powershell
   python scripts/companion_orders.py --vault <vault-path> --json doctor
   python scripts/companion_orders.py --vault <vault-path> --json brief
   ```

2. Resolve multi-task dependencies, daily capacity, or 3+ competing options using [references/scoring-and-algorithms.md](references/scoring-and-algorithms.md):

   ```powershell
   python scripts/companion_orders.py --vault <vault-path> --json orders plan --budget-hours 6 --max-p0 2
   python scripts/companion_orders.py --vault <vault-path> --json orders knife --candidates-json <options.json> --lock-decision
   ```

3. Track falsifiable decisions, inspect graph blind spots, resurface forgotten context, and quarantine session learnings via [references/decision-and-distill-protocol.md](references/decision-and-distill-protocol.md):

   ```powershell
   python scripts/companion_orders.py --vault <vault-path> --json decision check
   python scripts/companion_orders.py --vault <vault-path> --json lint --strict
   python scripts/companion_orders.py --vault <vault-path> --json triage
   python scripts/companion_orders.py --vault <vault-path> --json moc --scope all --write
   python scripts/companion_orders.py --vault <vault-path> --json canvas --write-canvas dashboards/command.canvas
   python scripts/companion_orders.py --vault <vault-path> --json resurface --query "<active-topic>"
   python scripts/companion_orders.py --vault <vault-path> --json stats --days 14
   python scripts/companion_orders.py --vault <vault-path> --json retro --days 7
   python scripts/companion_orders.py --vault <vault-path> cockpit --port 8765 --open
   python scripts/companion_orders.py --vault <vault-path> --json session end --summary "<work-done>" --next-step "<next-action>"
   ```

## Required conclusion labels

- System & lint gate: `VERIFIED_HEALTHY`, `HEALTHY_WITH_WARNINGS`, or `BLOCKED`
- Project diagnostics: `FLOWING`, `STEADY`, `BIKESHEDDING`, `SCOPE_CREEP`, `NEGLECTED_COMMITMENT`, `BLOCKED`, or `IDLE`
- Order & decision flags: `PRIORITY_INHERITED`, `OVERDUE`, `KILL_OR_COMMIT`, `SPLIT_REQUIRED`, `CLEAR_WINNER`, `CLOSE_CALL_COMMIT_ONE`, `REVIEW_DUE`, `CONTRADICTION_SUSPECTED`
- Distillation gate: `PROMOTE_NEW`, `MERGE_RECOMMENDED`, or `SUPERSEDE_ADR_REQUIRED`
