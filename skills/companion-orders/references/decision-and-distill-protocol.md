# Bi-Temporal ADR Decision Ledger & Learning Distillation Protocol

## 1. Bi-Temporal ADR Lifecycle (`decision`)

Every high-leverage architectural or operational choice is recorded with two orthogonal timelines in `decision_revisions`:

1. **Valid Time (`valid_from` .. `review_at` / `valid_until`):** When the decision governs real-world execution and when its assumptions must be re-tested.
2. **Transaction Time (`recorded_at` .. `superseded_at`):** Immutable append-only audit history. Reviewing a decision (`validate`, `falsify`, or `supersede`) closes `superseded_at` on `version_no = k` and inserts `version_no = k + 1` without deleting prior reasoning.

### Mandatory ADR Fields
- `title`, `context`, `options`, `chosen`
- `rationale`: Why alternatives were rejected
- `falsification_criteria`: Concrete, observable condition under which this decision must be reversed
- `review_at`: Scheduled audit horizon (default `30d`)
- `watch_terms`: Domain tokens monitored across future vault notes

### Automated Decision Alerts (`decision check`)
- `REVIEW_DUE`: Triggered when `today >= review_at` on an active decision.
- `CONTRADICTION_SUSPECTED`: Triggered when vault notes or candidate text mention an ADR's watched/chosen terms alongside reversal/negation markers (English & Turkish) or high lexical overlap with `falsification_criteria`.

## 2. Two-Stage Learning Distillation (`distill`)

Session takeaways never write directly into permanent rule or concept folders without deduplication:

1. **Stage (`distill stage` or `session end --learn`):** Places candidate rules/concepts in `distill_candidates` (`state = 'staged'`) and computes 4-shingle Jaccard + BM25 similarity against existing `rule` and `concept` notes, plus contradiction checks against active ADRs:
   - `SUPERSEDE_ADR_REQUIRED`: Conflicts with an active ADR; review the ADR first.
   - `MERGE_RECOMMENDED` (`similarity >= 0.65`): Overlaps an existing rule/concept; merge via `distill merge <ID>` instead of creating duplicate notes.
   - `PROMOTE_NEW`: Clean novel rule/concept; promote via `distill approve <ID>`, which writes a provenance-linked note under `rules/` or `knowledge/concepts/`.

## 3. Bounded Multi-Harness Hook Packing (`hook`)

`companion_orders.py hook <event> --target <claude|codex|antigravity|generic> --budget-tokens 1800` packs five priority tiers (`CORE` 14%, `RULES` 18%, `ORDERS` 32%, `DECISIONS` 16%, `MEMORY` 20%) using a conservative token upper bound so injected context never overflows the budget, failing open (`exit 0`) on uninitialized directories.
