# Architecture, Dual-Backend Adapter, and Safety Boundaries

## 1. Zero Vault Pollution & External State Isolation

`companion-orders` treats Markdown files inside `--vault` as the sole human source of truth. All mutable indices (`index.sqlite3`, WAL/SHM journals, writer locks) live outside the vault:

- Override: `--state-dir <external-path>` or `COMPANION_ORDERS_STATE_DIR`
- Windows default: `%LOCALAPPDATA%\companion-orders\<sha256(vault_realpath)[:16]>`
- POSIX default: `$XDG_STATE_HOME/companion-orders/<hash>` or `~/.local/state/companion-orders/<hash>`

Passing a `--state-dir` or `--report` path inside `--vault` fails immediately with exit code `2` (`BLOCKED`). All Python modules set `sys.dont_write_bytecode = True` on import so normal CLI execution never writes `__pycache__` into skill directories.

## 2. Dual-Backend Operation (`standalone` vs. `beyin-bridge`)

`VaultAdapter` inspects `--vault` at startup (`--backend auto`):

1. **`standalone` mode** (any plain Markdown or Obsidian vault):
   - Discovers areas and projects dynamically from YAML/JSON frontmatter (`type`, `kind`, `project`, `area`, `status`), PARA / Johnny.Decimal directory conventions, and weighted Label Propagation graph communities.
   - Executes writes under an exclusive OS lockfile (`writer.lock`), verifies `expected_sha256` before mutating existing notes, and commits via `tempfile` + `os.fsync` + `os.replace`.
   - Prepends session cards to `Last-Session.md` non-destructively; when file length exceeds `3,000` characters with >2 cards, older cards are moved verbatim into `<CompanionDir>/Archive/Last-Session-YYYY-MM.md`.
2. **`beyin-bridge` mode** (auto-enabled when both `beyin.py` and `.beyin-runtime.json` exist in `--vault`):
   - Keeps its analytical SQLite+FTS5 graph/DAG database in its own external `companion-orders` state directory, avoiding lock contention on Beyin's `memory.sqlite3`.
   - Delegates note creations and SHA-locked edits through `beyin.py note-create` / `note-edit` (`shell=False`, JSON over `stdin`) and triggers `beyin.py sync` after mutations so shared indices stay consistent.
   - Never modifies `.agents/hooks.json` or `.claude/settings.local.json` blocks owned by Beyin V3.

## 3. Incremental Rename-Preserving Sync

1. **Fast Stat Gate:** Walks `--vault` while pruning `.git`, `.obsidian`, `.agents`, `.claude`, `.kiro`, `.trash`, `node_modules`, and `receipts`. Unchanged `(rel_path, mtime_ns, size_bytes)` triples skip file I/O completely.
2. **Rename Detection:** When a path disappears and a new path appears in the same sync pass with an identical `body_sha256`, the `notes` record is updated in-place, preserving `note_uid`, `review_count`, `last_resurfaced_at`, and task `defer_count` history.
3. **Bilingual Indexing:** Folds and stems both English and Turkish inflections (`İ/I/ı/ç/ğ/ö/ş/ü` normalization, suffix stripping, and consonant voicing normalization) before populating `notes_fts` (with an automatic pure-Python Okapi BM25 fallback if SQLite was compiled without FTS5).

## 4. Privacy & Redaction Gate

- Notes with `visibility: private|secret|restricted`, `private: true`, or path segments matching sensitive categories (`private`, `secret`, `secrets`, `credentials`, `passwords`, `sifre`, `parola`, `saglik`, `health`, `medical`, `finans`, `finance`, `kimlik`, `identity`, `vergi`, `tax`) are flagged `is_private = 1`.
- Private notes are excluded from FTS5 bodies, MinHash shingles, task rankings, graph neighbor dumps, resurfacing, and hook context packets.
- High-confidence credential patterns (`ghp_...`, `sk-...`, `AKIA...`, `xoxb-...`, PEM private keys) block note mutations and report only `(rel_path, redacted_finding_count)` during `lint` / `doctor` — never the matched secret string.
