#!/usr/bin/env python3
"""External SQLite + FTS5 state store, incremental rename-aware sync, and Dual-Backend Adapter.

Supports Standalone Obsidian/Markdown vaults and seamless delegation to Avenox Beyin V3
when `beyin.py` + `.beyin-runtime.json` are present.
"""
from __future__ import annotations

import sys

sys.dont_write_bytecode = True

import contextlib
import dataclasses
import datetime as dt
import hashlib
import json
import math
import os
import sqlite3
import subprocess
import tempfile
import time
from collections import Counter
from pathlib import Path
from typing import Any, Callable, Mapping

import co_parser

SCHEMA_VERSION = "2.0"

DEFAULT_CONFIG: dict[str, Any] = {
    "schema_version": 1,
    "wip_limit": 3,
    "default_cadence_days": 7,
    "min_concept_words": 120,
    "duplicate_jaccard_threshold": 0.45,
    "priority_inheritance_gamma": 0.92,
    "resurface_cooldown_days": 7,
    "hook_default_budget_tokens": 1800,
}


class BoundaryError(ValueError):
    """Raised when a state or report path violates vault isolation or SHA locks."""


def utc_now_iso(now: dt.datetime | None = None) -> str:
    ts = now or dt.datetime.now(dt.timezone.utc)
    if ts.tzinfo is None:
        ts = ts.replace(tzinfo=dt.timezone.utc)
    return ts.astimezone(dt.timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def parse_iso_date(val: str | None) -> dt.date | None:
    if not val:
        return None
    clean = str(val).strip()
    if "T" in clean:
        clean = clean.split("T", 1)[0]
    try:
        return dt.date.fromisoformat(clean[:10])
    except ValueError:
        return None


def parse_iso_datetime(val: str | None) -> dt.datetime | None:
    if not val:
        return None
    s = str(val).strip()
    if s.endswith("Z"):
        s = s[:-1] + "+00:00"
    try:
        parsed = dt.datetime.fromisoformat(s)
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=dt.timezone.utc)
        return parsed.astimezone(dt.timezone.utc)
    except ValueError:
        d = parse_iso_date(val)
        if d:
            return dt.datetime(d.year, d.month, d.day, tzinfo=dt.timezone.utc)
        return None


def is_within(candidate: Path, parent: Path) -> bool:
    try:
        cand_resolved = candidate.resolve()
        parent_resolved = parent.resolve()
        cand_resolved.relative_to(parent_resolved)
        return True
    except ValueError:
        return False


def discover_vault_root(explicit_vault: str | Path | None = None, start_dir: Path | None = None) -> Path:
    if explicit_vault:
        root = Path(explicit_vault).expanduser().resolve()
        if not root.exists() or not root.is_dir():
            raise BoundaryError(f"Vault directory does not exist: {root}")
        return root

    cur = (start_dir or Path.cwd()).resolve()
    markers = (".beyin-runtime.json", "beyin.py", ".obsidian", ".companion-orders.json", "AGENTS.md")
    for directory in (cur, *cur.parents):
        if any((directory / m).exists() for m in markers):
            return directory
    return cur


def resolve_state_dir(
    vault_root: Path,
    explicit_state_dir: str | Path | None = None,
    env: Mapping[str, str] | None = None,
) -> Path:
    environ = env if env is not None else os.environ
    vault_canonical = str(vault_root.resolve())
    vault_hash = hashlib.sha256(vault_canonical.encode("utf-8")).hexdigest()[:16]

    raw_override = explicit_state_dir or environ.get("COMPANION_ORDERS_STATE_DIR")
    if raw_override:
        state_path = Path(raw_override).expanduser().resolve()
    elif sys.platform == "win32":
        local_app = environ.get("LOCALAPPDATA")
        base = Path(local_app) if local_app else (Path.home() / "AppData" / "Local")
        state_path = (base / "companion-orders" / vault_hash).resolve()
    else:
        xdg = environ.get("XDG_STATE_HOME")
        base = Path(xdg) if xdg else (Path.home() / ".local" / "state")
        state_path = (base / "companion-orders" / vault_hash).resolve()

    if is_within(state_path, vault_root):
        raise BoundaryError(
            f"State directory ({state_path}) must reside outside vault_root ({vault_root}) to prevent vault pollution."
        )
    state_path.mkdir(parents=True, exist_ok=True)
    return state_path


def load_vault_config(vault_root: Path, state_dir: Path) -> dict[str, Any]:
    cfg = dict(DEFAULT_CONFIG)
    for candidate in (state_dir / "config.json", vault_root / ".companion-orders.json"):
        if candidate.exists() and candidate.is_file():
            try:
                loaded = json.loads(candidate.read_text(encoding="utf-8"))
                if isinstance(loaded, dict):
                    cfg.update(loaded)
            except (OSError, json.JSONDecodeError):
                pass
    return cfg


def detect_backend_mode(vault_root: Path, requested: str = "auto") -> str:
    if requested in {"standalone", "beyin-bridge"}:
        return requested
    if (vault_root / "beyin.py").is_file() and (vault_root / ".beyin-runtime.json").is_file():
        return "beyin-bridge"
    return "standalone"


def discover_companion_dir(vault_root: Path) -> Path:
    """Locate existing Companion directory or default to 'Companion' without creating duplicates."""
    candidates = [
        vault_root / "🔮 850-Companion",
        vault_root / "850-Companion",
        vault_root / "Companion",
        vault_root / "00-Companion",
    ]
    for c in candidates:
        if c.is_dir():
            return c
    # Scan top-level folders for Core.md or Soul.md
    try:
        for child in sorted(vault_root.iterdir()):
            if child.is_dir() and not child.name.startswith("."):
                if (child / "Core.md").is_file() or (child / "Soul.md").is_file():
                    return child
    except OSError:
        pass
    return vault_root / "Companion"


@contextlib.contextmanager
def file_write_lock(state_dir: Path, timeout_sec: float = 5.0):
    lock_path = state_dir / "writer.lock"
    deadline = time.monotonic() + timeout_sec
    fd: int | None = None
    while True:
        try:
            fd = os.open(str(lock_path), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            os.write(fd, str(os.getpid()).encode("ascii"))
            break
        except FileExistsError:
            if time.monotonic() >= deadline:
                raise BoundaryError(f"Timed out acquiring writer lock: {lock_path}")
            time.sleep(0.05)
    try:
        yield
    finally:
        if fd is not None:
            try:
                os.close(fd)
            except OSError:
                pass
        try:
            lock_path.unlink(missing_ok=True)
        except OSError:
            pass


class VaultAdapter:
    """Handles safe atomic file mutations in Standalone or Beyin V3 Bridge mode."""

    def __init__(
        self,
        vault_root: Path,
        state_dir: Path,
        *,
        backend: str = "auto",
        beyin_runner: Callable[[list[str], str | None], tuple[int, dict[str, Any]]] | None = None,
    ) -> None:
        self.vault_root = vault_root.resolve()
        self.state_dir = state_dir.resolve()
        self.mode = detect_backend_mode(self.vault_root, backend)
        self._beyin_runner = beyin_runner or self._default_beyin_runner

    def _default_beyin_runner(self, args: list[str], stdin_payload: str | None = None) -> tuple[int, dict[str, Any]]:
        cmd = [sys.executable, str(self.vault_root / "beyin.py"), "--vault", str(self.vault_root), *args, "--json"]
        proc = subprocess.run(
            cmd,
            input=stdin_payload,
            capture_output=True,
            text=True,
            encoding="utf-8",
            shell=False,
            timeout=20,
        )
        out = proc.stdout.strip()
        parsed: dict[str, Any] = {}
        if out:
            try:
                obj = json.loads(out)
                if isinstance(obj, dict):
                    parsed = obj
            except json.JSONDecodeError:
                parsed = {"raw_stdout": out}
        return proc.returncode, parsed

    def read_note_with_sha(self, rel_posix: str) -> tuple[str, str]:
        target = (self.vault_root / rel_posix).resolve()
        if not is_within(target, self.vault_root):
            raise BoundaryError(f"Target escapes vault root: {rel_posix}")
        if not target.is_file():
            raise FileNotFoundError(f"Note not found: {rel_posix}")
        raw = target.read_bytes()
        sha = hashlib.sha256(raw).hexdigest()
        return raw.decode("utf-8-sig"), sha

    def write_new_note(self, rel_posix: str, content: str, *, frontmatter: dict[str, Any] | None = None) -> str:
        target = (self.vault_root / rel_posix).resolve()
        if not is_within(target, self.vault_root):
            raise BoundaryError(f"Target escapes vault root: {rel_posix}")
        if target.exists():
            raise BoundaryError(f"Refusing to overwrite existing note: {rel_posix}")

        full_text = content
        if frontmatter is not None and not content.lstrip().startswith("---"):
            fm_json = json.dumps(frontmatter, indent=2, ensure_ascii=False)
            full_text = f"---\n{fm_json}\n---\n\n{content.lstrip()}"

        if co_parser.scan_secrets_redacted(full_text):
            raise BoundaryError("High-confidence secret pattern detected in note payload; refusing write.")

        if self.mode == "beyin-bridge":
            payload = json.dumps({"source": rel_posix, "content": full_text}, ensure_ascii=False)
            code, resp = self._beyin_runner(["note-create", "--file", "-"], payload)
            if code == 0 and (self.vault_root / rel_posix).exists():
                return hashlib.sha256((self.vault_root / rel_posix).read_bytes()).hexdigest()
            # Fallback to atomic standalone write + sync if CLI signature differs across Beyin versions

        with file_write_lock(self.state_dir):
            target.parent.mkdir(parents=True, exist_ok=True)
            encoded = full_text.encode("utf-8")
            fd, tmp_name = tempfile.mkstemp(dir=str(target.parent), prefix=".co-tmp-")
            try:
                os.write(fd, encoded)
                os.fsync(fd)
                os.close(fd)
                fd = -1
                os.replace(tmp_name, str(target))
            finally:
                if fd >= 0:
                    os.close(fd)
                if os.path.exists(tmp_name):
                    try:
                        os.unlink(tmp_name)
                    except OSError:
                        pass
        return hashlib.sha256(encoded).hexdigest()

    def edit_note_locked(self, rel_posix: str, expected_sha256: str, old_text: str, new_text: str) -> str:
        target = (self.vault_root / rel_posix).resolve()
        if not is_within(target, self.vault_root):
            raise BoundaryError(f"Target escapes vault root: {rel_posix}")
        if not target.is_file():
            raise FileNotFoundError(f"Note not found: {rel_posix}")

        if co_parser.scan_secrets_redacted(new_text):
            raise BoundaryError("High-confidence secret pattern detected in replacement text; refusing edit.")

        if self.mode == "beyin-bridge":
            payload = json.dumps(
                {
                    "source": rel_posix,
                    "expected_sha256": expected_sha256,
                    "edits": [{"old": old_text, "new": new_text}],
                },
                ensure_ascii=False,
            )
            code, _ = self._beyin_runner(["note-edit", "--file", "-"], payload)
            if code == 0:
                return hashlib.sha256(target.read_bytes()).hexdigest()
            if code == 2:
                raise BoundaryError(f"SHA-256 conflict rejected by beyin-bridge on {rel_posix}")

        with file_write_lock(self.state_dir):
            raw_bytes = target.read_bytes()
            actual_sha = hashlib.sha256(raw_bytes).hexdigest()
            if actual_sha != expected_sha256:
                raise BoundaryError(
                    f"SHA-256 conflict on {rel_posix}: expected {expected_sha256[:12]}, found {actual_sha[:12]}"
                )
            text = raw_bytes.decode("utf-8-sig")
            count = text.count(old_text)
            if count == 0:
                raise BoundaryError(f"Target snippet not found in {rel_posix}")
            if count > 1:
                raise BoundaryError(f"Ambiguous edit: target snippet appears {count} times in {rel_posix}")
            updated = text.replace(old_text, new_text, 1)
            encoded = updated.encode("utf-8")
            fd, tmp_name = tempfile.mkstemp(dir=str(target.parent), prefix=".co-tmp-")
            try:
                os.write(fd, encoded)
                os.fsync(fd)
                os.close(fd)
                fd = -1
                os.replace(tmp_name, str(target))
            finally:
                if fd >= 0:
                    os.close(fd)
                if os.path.exists(tmp_name):
                    try:
                        os.unlink(tmp_name)
                    except OSError:
                        pass
        return hashlib.sha256(encoded).hexdigest()

    def replace_entire_note_locked(self, rel_posix: str, expected_sha256: str | None, new_full_text: str) -> str:
        target = (self.vault_root / rel_posix).resolve()
        if not target.exists():
            return self.write_new_note(rel_posix, new_full_text)
        current_text, actual_sha = self.read_note_with_sha(rel_posix)
        if expected_sha256 and actual_sha != expected_sha256:
            raise BoundaryError(f"SHA-256 conflict on {rel_posix}")
        if current_text == new_full_text:
            return actual_sha
        return self.edit_note_locked(rel_posix, actual_sha, current_text, new_full_text)

    def trigger_beyin_sync_if_bridged(self) -> bool:
        if self.mode != "beyin-bridge":
            return False
        try:
            code, _ = self._beyin_runner(["sync"], None)
            return code == 0
        except (OSError, subprocess.SubprocessError):
            return False


SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS schema_meta (
    key         TEXT PRIMARY KEY,
    value       TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS sync_runs (
    run_id          INTEGER PRIMARY KEY AUTOINCREMENT,
    started_at      TEXT NOT NULL,
    finished_at     TEXT,
    mode            TEXT NOT NULL,
    files_scanned   INTEGER NOT NULL DEFAULT 0,
    files_indexed   INTEGER NOT NULL DEFAULT 0,
    files_deleted   INTEGER NOT NULL DEFAULT 0,
    files_renamed   INTEGER NOT NULL DEFAULT 0,
    duration_ms     INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS notes (
    note_id             INTEGER PRIMARY KEY AUTOINCREMENT,
    note_uid            TEXT NOT NULL UNIQUE,
    rel_path            TEXT NOT NULL UNIQUE,
    title               TEXT NOT NULL,
    note_type           TEXT NOT NULL DEFAULT 'note',
    area_key            TEXT,
    project_key         TEXT,
    status              TEXT,
    is_private          INTEGER NOT NULL DEFAULT 0,
    secret_count        INTEGER NOT NULL DEFAULT 0,
    sha256              TEXT NOT NULL,
    body_sha256         TEXT NOT NULL,
    mtime_ns            INTEGER NOT NULL,
    size_bytes          INTEGER NOT NULL,
    word_count          INTEGER NOT NULL DEFAULT 0,
    heading_count       INTEGER NOT NULL DEFAULT 0,
    frontmatter_json    TEXT NOT NULL DEFAULT '{}',
    fts_title           TEXT NOT NULL DEFAULT '',
    fts_headings        TEXT NOT NULL DEFAULT '',
    fts_tags            TEXT NOT NULL DEFAULT '',
    fts_body            TEXT NOT NULL DEFAULT '',
    shingles_json       TEXT NOT NULL DEFAULT '[]',
    minhash_sig         BLOB,
    created_at          TEXT NOT NULL,
    updated_at          TEXT NOT NULL,
    last_viewed_at      TEXT,
    review_count        INTEGER NOT NULL DEFAULT 0,
    last_resurfaced_at  TEXT
);

CREATE INDEX IF NOT EXISTS idx_notes_type_status ON notes(note_type, status);
CREATE INDEX IF NOT EXISTS idx_notes_project ON notes(project_key);
CREATE INDEX IF NOT EXISTS idx_notes_area ON notes(area_key);
CREATE INDEX IF NOT EXISTS idx_notes_body_sha ON notes(body_sha256);

CREATE TABLE IF NOT EXISTS note_sections (
    section_id      INTEGER PRIMARY KEY AUTOINCREMENT,
    note_id         INTEGER NOT NULL REFERENCES notes(note_id) ON DELETE CASCADE,
    heading_level   INTEGER NOT NULL,
    heading_text    TEXT NOT NULL,
    anchor_slug     TEXT NOT NULL,
    start_line      INTEGER NOT NULL,
    end_line        INTEGER NOT NULL,
    section_sha256  TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_sections_note ON note_sections(note_id);

CREATE TABLE IF NOT EXISTS note_tags (
    note_id         INTEGER NOT NULL REFERENCES notes(note_id) ON DELETE CASCADE,
    tag             TEXT NOT NULL,
    source          TEXT NOT NULL,
    PRIMARY KEY (note_id, tag)
);
CREATE INDEX IF NOT EXISTS idx_tags_tag ON note_tags(tag);

CREATE TABLE IF NOT EXISTS links (
    link_id         INTEGER PRIMARY KEY AUTOINCREMENT,
    src_note_id     INTEGER NOT NULL REFERENCES notes(note_id) ON DELETE CASCADE,
    dst_note_id     INTEGER REFERENCES notes(note_id) ON DELETE SET NULL,
    raw_target      TEXT NOT NULL,
    target_anchor   TEXT,
    alias           TEXT,
    context_type    TEXT NOT NULL DEFAULT 'body',
    edge_weight     REAL NOT NULL DEFAULT 1.0,
    line_no         INTEGER NOT NULL,
    snippet         TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS idx_links_src ON links(src_note_id);
CREATE INDEX IF NOT EXISTS idx_links_dst ON links(dst_note_id);
CREATE INDEX IF NOT EXISTS idx_links_raw ON links(raw_target);

CREATE TABLE IF NOT EXISTS graph_metrics (
    node_key            TEXT PRIMARY KEY,
    note_id             INTEGER UNIQUE REFERENCES notes(note_id) ON DELETE CASCADE,
    phantom_title       TEXT,
    in_degree           INTEGER NOT NULL DEFAULT 0,
    out_degree          INTEGER NOT NULL DEFAULT 0,
    pagerank            REAL NOT NULL DEFAULT 0.0,
    authority_score     REAL NOT NULL DEFAULT 0.0,
    hub_score           REAL NOT NULL DEFAULT 0.0,
    bridge_score        REAL NOT NULL DEFAULT 0.0,
    graph_score         REAL NOT NULL DEFAULT 0.0,
    cluster_id          INTEGER NOT NULL DEFAULT 0,
    blind_spot_score    REAL NOT NULL DEFAULT 0.0,
    computed_at         TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS tasks (
    task_id         TEXT PRIMARY KEY,
    note_id         INTEGER NOT NULL REFERENCES notes(note_id) ON DELETE CASCADE,
    line_no         INTEGER NOT NULL,
    raw_text        TEXT NOT NULL,
    clean_text      TEXT NOT NULL,
    state           TEXT NOT NULL,
    priority        TEXT NOT NULL DEFAULT 'P2',
    project_key     TEXT,
    area_key        TEXT,
    due_at          TEXT,
    scheduled_at    TEXT,
    est_minutes     INTEGER,
    is_note_task    INTEGER NOT NULL DEFAULT 0,
    first_seen_at   TEXT NOT NULL,
    completed_at    TEXT,
    defer_count     INTEGER NOT NULL DEFAULT 0,
    last_due_at     TEXT,
    last_priority   TEXT
);
CREATE INDEX IF NOT EXISTS idx_tasks_state_prio ON tasks(state, priority);
CREATE INDEX IF NOT EXISTS idx_tasks_project ON tasks(project_key, state);

CREATE TABLE IF NOT EXISTS task_dependencies (
    blocker_task_id TEXT NOT NULL,
    blocked_task_id TEXT NOT NULL REFERENCES tasks(task_id) ON DELETE CASCADE,
    relation_type   TEXT NOT NULL DEFAULT 'hard',
    PRIMARY KEY (blocker_task_id, blocked_task_id)
);

CREATE TABLE IF NOT EXISTS project_events (
    event_id        INTEGER PRIMARY KEY AUTOINCREMENT,
    project_key     TEXT NOT NULL,
    event_type      TEXT NOT NULL,
    ref_id          TEXT,
    occurred_at     TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_proj_events ON project_events(project_key, occurred_at DESC);

CREATE TABLE IF NOT EXISTS decision_revisions (
    revision_id             INTEGER PRIMARY KEY AUTOINCREMENT,
    decision_id             TEXT NOT NULL,
    version_no              INTEGER NOT NULL,
    note_id                 INTEGER REFERENCES notes(note_id) ON DELETE SET NULL,
    title                   TEXT NOT NULL,
    status                  TEXT NOT NULL,
    impact_tier             TEXT NOT NULL DEFAULT 'medium',
    area_key                TEXT,
    project_key             TEXT,
    context_summary         TEXT NOT NULL,
    options_json            TEXT NOT NULL DEFAULT '[]',
    chosen_option           TEXT NOT NULL,
    rationale               TEXT NOT NULL,
    assumptions_json        TEXT NOT NULL DEFAULT '[]',
    falsification_criteria  TEXT NOT NULL,
    watch_terms_json        TEXT NOT NULL DEFAULT '[]',
    confidence              REAL NOT NULL DEFAULT 0.75,
    valid_from              TEXT NOT NULL,
    review_at               TEXT,
    valid_until             TEXT,
    recorded_at             TEXT NOT NULL,
    superseded_at           TEXT,
    superseded_by_decision  TEXT,
    UNIQUE(decision_id, version_no)
);
CREATE INDEX IF NOT EXISTS idx_decisions_active ON decision_revisions(decision_id, status) WHERE superseded_at IS NULL;

CREATE TABLE IF NOT EXISTS decision_alerts (
    alert_id            INTEGER PRIMARY KEY AUTOINCREMENT,
    decision_id         TEXT NOT NULL,
    alert_type          TEXT NOT NULL,
    severity            TEXT NOT NULL,
    evidence_note_id    INTEGER REFERENCES notes(note_id) ON DELETE CASCADE,
    evidence_snippet    TEXT,
    score               REAL NOT NULL DEFAULT 1.0,
    state               TEXT NOT NULL DEFAULT 'open',
    created_at          TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS sessions (
    session_id          TEXT PRIMARY KEY,
    agent_runtime       TEXT NOT NULL DEFAULT 'generic',
    started_at          TEXT NOT NULL,
    ended_at            TEXT,
    focus_project_key   TEXT,
    committed_order_ids TEXT NOT NULL DEFAULT '[]',
    completed_order_ids TEXT NOT NULL DEFAULT '[]',
    summary             TEXT,
    next_step           TEXT
);

CREATE TABLE IF NOT EXISTS distill_candidates (
    candidate_id        TEXT PRIMARY KEY,
    source_session_id   TEXT REFERENCES sessions(session_id) ON DELETE SET NULL,
    source_note_id      INTEGER REFERENCES notes(note_id) ON DELETE SET NULL,
    candidate_kind      TEXT NOT NULL,
    target_area_key     TEXT,
    proposed_title      TEXT NOT NULL,
    proposed_body       TEXT NOT NULL,
    rationale           TEXT,
    nearest_existing_id INTEGER REFERENCES notes(note_id) ON DELETE SET NULL,
    similarity_score    REAL NOT NULL DEFAULT 0.0,
    recommendation      TEXT NOT NULL DEFAULT 'PROMOTE_NEW',
    evidence_count      INTEGER NOT NULL DEFAULT 1,
    state               TEXT NOT NULL DEFAULT 'staged',
    promoted_rel_path   TEXT,
    created_at          TEXT NOT NULL,
    reviewed_at         TEXT
);
"""


@dataclasses.dataclass(frozen=True)
class SyncSummary:
    mode: str
    files_scanned: int
    files_indexed: int
    files_deleted: int
    files_renamed: int
    duration_ms: int


class CompanionStore:
    """SQLite WAL + FTS5 backed analytical index for an Obsidian/Markdown vault."""

    def __init__(self, vault_root: Path, state_dir: Path, config: dict[str, Any] | None = None) -> None:
        self.vault_root = vault_root.resolve()
        self.state_dir = state_dir.resolve()
        if is_within(self.state_dir, self.vault_root):
            raise BoundaryError("State directory must be outside vault_root.")
        self.state_dir.mkdir(parents=True, exist_ok=True)
        self.db_path = self.state_dir / "index.sqlite3"
        self.config = config or load_vault_config(self.vault_root, self.state_dir)
        self.conn = sqlite3.connect(str(self.db_path))
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA journal_mode = WAL;")
        self.conn.execute("PRAGMA synchronous = NORMAL;")
        self.conn.execute("PRAGMA foreign_keys = ON;")
        self.has_fts5 = False
        self._init_schema()

    def close(self) -> None:
        try:
            self.conn.close()
        except sqlite3.Error:
            pass

    def _init_schema(self) -> None:
        with self.conn:
            self.conn.executescript(SCHEMA_SQL)
            try:
                self.conn.execute(
                    """
                    CREATE VIRTUAL TABLE IF NOT EXISTS notes_fts USING fts5(
                        note_id UNINDEXED,
                        title,
                        headings,
                        tags_text,
                        body
                    );
                    """
                )
                self.has_fts5 = True
            except sqlite3.OperationalError:
                self.has_fts5 = False

            cur_root = self.conn.execute("SELECT value FROM schema_meta WHERE key = 'vault_root'").fetchone()
            canonical = str(self.vault_root)
            if cur_root is None:
                self.conn.execute(
                    "INSERT INTO schema_meta(key, value) VALUES ('vault_root', ?), ('schema_version', ?)",
                    (canonical, SCHEMA_VERSION),
                )
            elif cur_root["value"] != canonical:
                raise BoundaryError(
                    f"State DB is bound to vault {cur_root['value']}, refusing to mix with {canonical}"
                )

    def _upsert_fts(self, note_id: int, doc: co_parser.ParsedDocument) -> None:
        if not self.has_fts5:
            return
        self.conn.execute("DELETE FROM notes_fts WHERE note_id = ?", (str(note_id),))
        if doc.is_private:
            return
        self.conn.execute(
            "INSERT INTO notes_fts(note_id, title, headings, tags_text, body) VALUES (?, ?, ?, ?, ?)",
            (
                str(note_id),
                doc.normalized_fts_title,
                doc.normalized_fts_headings,
                doc.normalized_fts_tags,
                doc.normalized_fts_body,
            ),
        )

    def search_bm25(self, query: str, *, limit: int = 20, include_private: bool = False) -> dict[int, float]:
        """Return normalized [0..1] BM25 relevance scores keyed by note_id."""
        tokens = co_parser.tokenize_for_search(query)
        if not tokens:
            return {}

        raw_scores: dict[int, float] = {}
        if self.has_fts5:
            fts_expr = " OR ".join(f'"{t}"' for t in dict.fromkeys(tokens))
            try:
                rows = self.conn.execute(
                    """
                    SELECT CAST(note_id AS INTEGER) AS nid,
                           bm25(notes_fts, 0.0, 10.0, 5.0, 4.0, 1.0) AS rk
                    FROM notes_fts
                    WHERE notes_fts MATCH ?
                    ORDER BY rk ASC
                    LIMIT ?
                    """,
                    (fts_expr, limit * 3),
                ).fetchall()
                for r in rows:
                    # SQLite FTS5 bm25() returns negative numbers where smaller = better
                    raw_scores[int(r["nid"])] = max(0.001, -float(r["rk"]))
            except sqlite3.OperationalError:
                raw_scores = {}

        if not raw_scores:
            # Pure-Python Okapi BM25 fallback (also handles edge tokens)
            priv_clause = "" if include_private else "WHERE is_private = 0"
            all_rows = self.conn.execute(
                f"SELECT note_id, fts_title, fts_headings, fts_tags, fts_body FROM notes {priv_clause}"
            ).fetchall()
            if not all_rows:
                return {}
            docs_tokens: dict[int, Counter[str]] = {}
            doc_lens: dict[int, int] = {}
            df: Counter[str] = Counter()
            for r in all_rows:
                weighted = (
                    (r["fts_title"] + " ") * 4
                    + (r["fts_headings"] + " ") * 2
                    + (r["fts_tags"] + " ") * 2
                    + r["fts_body"]
                ).split()
                cnt = Counter(weighted)
                nid = int(r["note_id"])
                docs_tokens[nid] = cnt
                doc_lens[nid] = max(1, len(weighted))
                for tok in set(tokens):
                    if tok in cnt:
                        df[tok] += 1
            n_docs = len(all_rows)
            avgdl = sum(doc_lens.values()) / max(1, n_docs)
            k1, b = 1.5, 0.75
            for nid, cnt in docs_tokens.items():
                score = 0.0
                dl = doc_lens[nid]
                for tok in dict.fromkeys(tokens):
                    tf = cnt.get(tok, 0)
                    if tf == 0:
                        continue
                    idf = math.log(1.0 + (n_docs - df[tok] + 0.5) / (df[tok] + 0.5))
                    denom = tf + k1 * (1.0 - b + b * (dl / avgdl))
                    score += idf * ((tf * (k1 + 1.0)) / denom)
                if score > 0:
                    raw_scores[nid] = score

        if not raw_scores:
            return {}

        if not include_private:
            priv_ids = {
                int(r["note_id"])
                for r in self.conn.execute("SELECT note_id FROM notes WHERE is_private = 1").fetchall()
            }
            for pid in priv_ids:
                raw_scores.pop(pid, None)
        if not raw_scores:
            return {}

        max_s = max(raw_scores.values())
        ranked = sorted(raw_scores.items(), key=lambda kv: kv[1], reverse=True)[:limit]
        return {nid: round(sc / max_s, 4) for nid, sc in ranked}

    def sync_vault(self, *, full: bool = False, now: dt.datetime | None = None) -> SyncSummary:
        t0 = time.perf_counter()
        now_iso = utc_now_iso(now)
        mode = "full" if full else "incremental"

        existing_rows = {
            r["rel_path"]: dict(r)
            for r in self.conn.execute(
                "SELECT note_id, note_uid, rel_path, sha256, body_sha256, mtime_ns, size_bytes FROM notes"
            ).fetchall()
        }

        disk_files: dict[str, tuple[Path, os.stat_result]] = {}
        for root, dirs, files in os.walk(self.vault_root, followlinks=False):
            root_path = Path(root)
            # Prune excluded directories in-place for O(1) subtree skip
            dirs[:] = [
                d
                for d in sorted(dirs)
                if d.lower() not in co_parser.EXCLUDED_DIRS and not (root_path / d).is_symlink()
            ]
            for fname in sorted(files):
                if not fname.lower().endswith(".md"):
                    continue
                fpath = root_path / fname
                if fpath.is_symlink():
                    continue
                rel_posix = fpath.relative_to(self.vault_root).as_posix()
                if co_parser.is_excluded_rel_path(rel_posix):
                    continue
                try:
                    st = fpath.stat()
                except OSError:
                    continue
                disk_files[rel_posix] = (fpath, st)

        scanned = len(disk_files)
        indexed = 0
        renamed = 0
        deleted = 0

        missing_paths = set(existing_rows.keys()) - set(disk_files.keys())
        new_paths = set(disk_files.keys()) - set(existing_rows.keys())

        # Pre-read candidate new files to detect renames via body_sha256
        parsed_cache: dict[str, tuple[co_parser.ParsedDocument, os.stat_result]] = {}
        missing_by_body_sha: dict[str, list[dict[str, Any]]] = {}
        for mp in sorted(missing_paths):
            row = existing_rows[mp]
            missing_by_body_sha.setdefault(row["body_sha256"], []).append(row)

        with self.conn:
            for rel_posix in sorted(new_paths):
                fpath, st = disk_files[rel_posix]
                raw_bytes = fpath.read_bytes()
                temp_doc = co_parser.parse_markdown_bytes(rel_posix, raw_bytes)
                if temp_doc is None:
                    continue
                candidates = missing_by_body_sha.get(temp_doc.body_sha256) or []
                if candidates:
                    matched_old = candidates.pop(0)
                    missing_paths.discard(matched_old["rel_path"])
                    preserved_uid = matched_old["note_uid"]
                    self.conn.execute(
                        "UPDATE notes SET rel_path = ? WHERE note_id = ?",
                        (rel_posix, matched_old["note_id"]),
                    )
                    existing_rows[rel_posix] = {**matched_old, "rel_path": rel_posix, "sha256": ""}
                    renamed += 1
                    re_doc = co_parser.parse_markdown_bytes(rel_posix, raw_bytes, existing_uid=preserved_uid)
                    if re_doc is not None:
                        parsed_cache[rel_posix] = (re_doc, st)
                else:
                    parsed_cache[rel_posix] = (temp_doc, st)

            # Delete genuinely removed notes
            for dead_path in sorted(missing_paths):
                dead_id = existing_rows[dead_path]["note_id"]
                if self.has_fts5:
                    self.conn.execute("DELETE FROM notes_fts WHERE note_id = ?", (str(dead_id),))
                self.conn.execute("DELETE FROM notes WHERE note_id = ?", (dead_id,))
                deleted += 1

            # Index new or modified files
            for rel_posix, (fpath, st) in sorted(disk_files.items()):
                prev = existing_rows.get(rel_posix)
                if (
                    not full
                    and prev is not None
                    and prev["sha256"]
                    and int(prev["mtime_ns"]) == st.st_mtime_ns
                    and int(prev["size_bytes"]) == st.st_size
                ):
                    continue

                if rel_posix in parsed_cache:
                    doc, _ = parsed_cache[rel_posix]
                else:
                    raw_bytes = fpath.read_bytes()
                    raw_sha = hashlib.sha256(raw_bytes).hexdigest()
                    if not full and prev is not None and prev["sha256"] == raw_sha:
                        self.conn.execute(
                            "UPDATE notes SET mtime_ns = ?, size_bytes = ? WHERE note_id = ?",
                            (st.st_mtime_ns, st.st_size, prev["note_id"]),
                        )
                        continue
                    doc = co_parser.parse_markdown_bytes(
                        rel_posix,
                        raw_bytes,
                        existing_uid=prev["note_uid"] if prev else None,
                    )
                    if doc is None:
                        continue

                self._index_single_document(doc, st, prev, now_iso)
                indexed += 1

            if indexed > 0 or deleted > 0 or renamed > 0 or full:
                self._resolve_wikilinks()

            dur_ms = int(round((time.perf_counter() - t0) * 1000))
            self.conn.execute(
                """
                INSERT INTO sync_runs(started_at, finished_at, mode, files_scanned, files_indexed, files_deleted, files_renamed, duration_ms)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (now_iso, utc_now_iso(), mode, scanned, indexed, deleted, renamed, dur_ms),
            )

        return SyncSummary(
            mode=mode,
            files_scanned=scanned,
            files_indexed=indexed,
            files_deleted=deleted,
            files_renamed=renamed,
            duration_ms=dur_ms,
        )

    def _index_single_document(
        self,
        doc: co_parser.ParsedDocument,
        st: os.stat_result,
        prev_row: dict[str, Any] | None,
        now_iso: str,
    ) -> None:
        mtime_iso = dt.datetime.fromtimestamp(st.st_mtime, tz=dt.timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
        fm_updated = str(doc.frontmatter.get("updated") or doc.frontmatter.get("updated_at") or "").strip()
        if fm_updated and parse_iso_datetime(fm_updated) is not None:
            mtime_iso = utc_now_iso(parse_iso_datetime(fm_updated))
        created_iso = str(doc.frontmatter.get("created") or doc.frontmatter.get("created_at") or mtime_iso)
        fm_json = json.dumps({} if doc.is_private else doc.frontmatter, ensure_ascii=False, sort_keys=True)
        shingles_json = json.dumps(sorted(doc.shingles), ensure_ascii=False)

        if prev_row is None:
            # Ensure note_uid uniqueness even if two files copy-pasted frontmatter id
            uid_cand = doc.note_uid
            collision = self.conn.execute("SELECT note_id FROM notes WHERE note_uid = ?", (uid_cand,)).fetchone()
            if collision is not None:
                uid_cand = f"{uid_cand}-{hashlib.sha256(doc.rel_path.encode('utf-8')).hexdigest()[:6]}"
            cur = self.conn.execute(
                """
                INSERT INTO notes(
                    note_uid, rel_path, title, note_type, area_key, project_key, status,
                    is_private, secret_count, sha256, body_sha256, mtime_ns, size_bytes,
                    word_count, heading_count, frontmatter_json,
                    fts_title, fts_headings, fts_tags, fts_body,
                    shingles_json, minhash_sig, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    uid_cand,
                    doc.rel_path,
                    doc.title,
                    doc.note_type,
                    doc.area_key,
                    doc.project_key,
                    doc.status,
                    1 if doc.is_private else 0,
                    len(doc.secret_findings),
                    doc.sha256,
                    doc.body_sha256,
                    st.st_mtime_ns,
                    st.st_size,
                    doc.word_count,
                    len(doc.headings),
                    fm_json,
                    doc.normalized_fts_title,
                    doc.normalized_fts_headings,
                    doc.normalized_fts_tags,
                    doc.normalized_fts_body,
                    shingles_json,
                    doc.minhash_sig,
                    created_iso,
                    mtime_iso,
                ),
            )
            note_id = int(cur.lastrowid)
        else:
            note_id = int(prev_row["note_id"])
            self.conn.execute(
                """
                UPDATE notes SET
                    title = ?, note_type = ?, area_key = ?, project_key = ?, status = ?,
                    is_private = ?, secret_count = ?, sha256 = ?, body_sha256 = ?,
                    mtime_ns = ?, size_bytes = ?, word_count = ?, heading_count = ?,
                    frontmatter_json = ?, fts_title = ?, fts_headings = ?, fts_tags = ?, fts_body = ?,
                    shingles_json = ?, minhash_sig = ?, updated_at = ?
                WHERE note_id = ?
                """,
                (
                    doc.title,
                    doc.note_type,
                    doc.area_key,
                    doc.project_key,
                    doc.status,
                    1 if doc.is_private else 0,
                    len(doc.secret_findings),
                    doc.sha256,
                    doc.body_sha256,
                    st.st_mtime_ns,
                    st.st_size,
                    doc.word_count,
                    len(doc.headings),
                    fm_json,
                    doc.normalized_fts_title,
                    doc.normalized_fts_headings,
                    doc.normalized_fts_tags,
                    doc.normalized_fts_body,
                    shingles_json,
                    doc.minhash_sig,
                    mtime_iso,
                    note_id,
                ),
            )

        if doc.project_key:
            self.conn.execute(
                "INSERT INTO project_events(project_key, event_type, ref_id, occurred_at) VALUES (?, 'note_edited', ?, ?)",
                (doc.project_key, doc.rel_path, mtime_iso),
            )

        self._upsert_fts(note_id, doc)

        # Refresh child sections, tags, links
        self.conn.execute("DELETE FROM note_sections WHERE note_id = ?", (note_id,))
        for sec in doc.headings:
            self.conn.execute(
                """
                INSERT INTO note_sections(note_id, heading_level, heading_text, anchor_slug, start_line, end_line, section_sha256)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (note_id, sec.level, sec.text, sec.slug, sec.start_line, sec.end_line, sec.section_sha256),
            )

        self.conn.execute("DELETE FROM note_tags WHERE note_id = ?", (note_id,))
        for tag_name, tag_src in doc.tags:
            self.conn.execute(
                "INSERT OR IGNORE INTO note_tags(note_id, tag, source) VALUES (?, ?, ?)",
                (note_id, tag_name, tag_src),
            )

        self.conn.execute("DELETE FROM links WHERE src_note_id = ?", (note_id,))
        for wl in doc.links:
            self.conn.execute(
                """
                INSERT INTO links(src_note_id, dst_note_id, raw_target, target_anchor, alias, context_type, edge_weight, line_no, snippet)
                VALUES (?, NULL, ?, ?, ?, ?, ?, ?, ?)
                """,
                (note_id, wl.raw_target, wl.target_anchor, wl.alias, wl.context_type, wl.edge_weight, wl.line_no, wl.snippet),
            )

        # Reconcile tasks while preserving history (first_seen_at, defer_count, completed_at)
        old_tasks = {
            r["task_id"]: dict(r)
            for r in self.conn.execute("SELECT * FROM tasks WHERE note_id = ?", (note_id,)).fetchall()
        }
        seen_task_ids: set[str] = set()
        prio_rank = {"P0": 0, "P1": 1, "P2": 2, "P3": 3}

        for pt in doc.tasks:
            # Handle duplicate inline task text within the same file
            tid = pt.task_id
            if tid in seen_task_ids:
                tid = f"{tid}-L{pt.line_no}"
            seen_task_ids.add(tid)

            old_t = old_tasks.get(tid)
            # Check global collision with another note
            global_existing = self.conn.execute(
                "SELECT note_id FROM tasks WHERE task_id = ?", (tid,)
            ).fetchone()
            if global_existing is not None and int(global_existing["note_id"]) != note_id:
                tid = f"{tid}-{note_id}"
                old_t = old_tasks.get(tid)

            if old_t is None:
                comp_at = mtime_iso if pt.state == "done" else None
                self.conn.execute(
                    """
                    INSERT INTO tasks(
                        task_id, note_id, line_no, raw_text, clean_text, state, priority,
                        project_key, area_key, due_at, scheduled_at, est_minutes, is_note_task,
                        first_seen_at, completed_at, defer_count, last_due_at, last_priority
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0, ?, ?)
                    """,
                    (
                        tid,
                        note_id,
                        pt.line_no,
                        "[redacted-private]" if doc.is_private else pt.raw_text,
                        "[redacted-private]" if doc.is_private else pt.clean_text,
                        pt.state,
                        pt.priority,
                        pt.project_key,
                        pt.area_key,
                        pt.due_at,
                        pt.scheduled_at,
                        pt.est_minutes,
                        1 if pt.is_note_task else 0,
                        mtime_iso,
                        comp_at,
                        pt.due_at,
                        pt.priority,
                    ),
                )
                if pt.project_key:
                    ev_type = "task_completed" if pt.state == "done" else "task_created"
                    self.conn.execute(
                        "INSERT INTO project_events(project_key, event_type, ref_id, occurred_at) VALUES (?, ?, ?, ?)",
                        (pt.project_key, ev_type, tid, mtime_iso),
                    )
            else:
                defer_count = int(old_t["defer_count"])
                old_due = old_t["last_due_at"]
                if old_due and pt.due_at and pt.due_at > old_due:
                    defer_count += 1
                old_prio = old_t["last_priority"] or old_t["priority"]
                if prio_rank.get(pt.priority, 2) > prio_rank.get(old_prio, 2):
                    defer_count += 1

                comp_at = old_t["completed_at"]
                if pt.state == "done" and old_t["state"] != "done":
                    comp_at = now_iso
                    if pt.project_key:
                        self.conn.execute(
                            "INSERT INTO project_events(project_key, event_type, ref_id, occurred_at) VALUES (?, 'task_completed', ?, ?)",
                            (pt.project_key, tid, now_iso),
                        )
                elif pt.state != "done" and old_t["state"] == "done":
                    comp_at = None
                    if pt.project_key:
                        self.conn.execute(
                            "INSERT INTO project_events(project_key, event_type, ref_id, occurred_at) VALUES (?, 'task_reopened', ?, ?)",
                            (pt.project_key, tid, now_iso),
                        )

                self.conn.execute(
                    """
                    UPDATE tasks SET
                        line_no = ?, raw_text = ?, clean_text = ?, state = ?, priority = ?,
                        project_key = ?, area_key = ?, due_at = ?, scheduled_at = ?, est_minutes = ?,
                        completed_at = ?, defer_count = ?, last_due_at = ?, last_priority = ?
                    WHERE task_id = ?
                    """,
                    (
                        pt.line_no,
                        "[redacted-private]" if doc.is_private else pt.raw_text,
                        "[redacted-private]" if doc.is_private else pt.clean_text,
                        pt.state,
                        pt.priority,
                        pt.project_key,
                        pt.area_key,
                        pt.due_at,
                        pt.scheduled_at,
                        pt.est_minutes,
                        comp_at,
                        defer_count,
                        pt.due_at or old_due,
                        pt.priority,
                        tid,
                    ),
                )

            self.conn.execute("DELETE FROM task_dependencies WHERE blocked_task_id = ?", (tid,))
            for blocker_id in pt.blocked_by:
                if blocker_id and blocker_id != tid:
                    self.conn.execute(
                        "INSERT OR IGNORE INTO task_dependencies(blocker_task_id, blocked_task_id, relation_type) VALUES (?, ?, 'hard')",
                        (blocker_id, tid),
                    )

        for stale_tid in set(old_tasks.keys()) - seen_task_ids:
            self.conn.execute("DELETE FROM tasks WHERE task_id = ?", (stale_tid,))

        # Sync Markdown ADR notes into decision_revisions if frontmatter defines decision fields
        if doc.note_type == "decision" and not doc.is_private:
            fm = doc.frontmatter
            dec_id = str(fm.get("decision_id") or fm.get("id") or "").strip()
            chosen = str(fm.get("chosen") or fm.get("chosen_option") or "").strip()
            falsify = str(fm.get("falsification_criteria") or fm.get("invalidation_trigger") or "").strip()
            if dec_id and chosen and falsify:
                cur_rev = self.conn.execute(
                    "SELECT * FROM decision_revisions WHERE decision_id = ? AND superseded_at IS NULL",
                    (dec_id,),
                ).fetchone()
                status_val = str(fm.get("decision_status") or fm.get("status") or "active").strip().lower()
                review_at = str(fm.get("review_at") or "").strip() or None
                ctx_sum = str(fm.get("context") or doc.title).strip()
                rationale = str(fm.get("rationale") or doc.title).strip()
                watch_raw = fm.get("watch_terms") or []
                watch_list = [str(w) for w in watch_raw] if isinstance(watch_raw, list) else [w.strip() for w in str(watch_raw).split(",") if w.strip()]
                if cur_rev is None:
                    self.conn.execute(
                        """
                        INSERT INTO decision_revisions(
                            decision_id, version_no, note_id, title, status, impact_tier,
                            area_key, project_key, context_summary, options_json, chosen_option,
                            rationale, assumptions_json, falsification_criteria, watch_terms_json,
                            confidence, valid_from, review_at, recorded_at
                        ) VALUES (?, 1, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, '[]', ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            dec_id,
                            note_id,
                            doc.title,
                            status_val,
                            str(fm.get("impact") or "medium"),
                            doc.area_key,
                            doc.project_key,
                            ctx_sum,
                            json.dumps(fm.get("options") or [chosen], ensure_ascii=False),
                            chosen,
                            rationale,
                            falsify,
                            json.dumps(watch_list, ensure_ascii=False),
                            float(fm.get("confidence") or 0.75),
                            created_iso[:10],
                            review_at,
                            now_iso,
                        ),
                    )
                else:
                    self.conn.execute("UPDATE decision_revisions SET note_id = ? WHERE revision_id = ?", (note_id, cur_rev["revision_id"]))

    def _resolve_wikilinks(self) -> None:
        note_rows = self.conn.execute("SELECT note_id, rel_path, title FROM notes").fetchall()
        by_rel_no_ext: dict[str, int] = {}
        by_stem: dict[str, int] = {}
        by_folded_stem: dict[str, int] = {}
        by_title: dict[str, int] = {}

        for r in note_rows:
            nid = int(r["note_id"])
            rel = str(r["rel_path"])
            rel_no_ext = rel[:-3].lower() if rel.lower().endswith(".md") else rel.lower()
            by_rel_no_ext[rel_no_ext] = nid
            stem = Path(rel).stem
            by_stem.setdefault(stem.lower(), nid)
            by_folded_stem.setdefault(co_parser.fold_text(stem), nid)
            by_title.setdefault(co_parser.fold_text(str(r["title"])), nid)

        link_rows = self.conn.execute("SELECT link_id, raw_target FROM links").fetchall()
        for lr in link_rows:
            raw = str(lr["raw_target"]).strip()
            low = raw.lower()
            folded = co_parser.fold_text(raw)
            dst_id = (
                by_rel_no_ext.get(low)
                or by_stem.get(low)
                or by_folded_stem.get(folded)
                or by_title.get(folded)
            )
            self.conn.execute("UPDATE links SET dst_note_id = ? WHERE link_id = ?", (dst_id, lr["link_id"]))
