#!/usr/bin/env python3
"""Deterministic Markdown, frontmatter, task, wikilink, morphology, and privacy parser.

Uses only the Python standard library. Redacts secret values by design and never
executes embedded content.
"""
from __future__ import annotations

import sys

sys.dont_write_bytecode = True

import dataclasses
import hashlib
import json
import re
import struct
import unicodedata
from pathlib import Path
from typing import Any

EXCLUDED_DIRS: frozenset[str] = frozenset(
    {
        ".git",
        ".hg",
        ".svn",
        ".obsidian",
        ".agents",
        ".claude",
        ".kiro",
        ".codex",
        ".trash",
        ".companion-orders",
        ".beyin-note-write",
        "node_modules",
        "__pycache__",
        ".venv",
        "venv",
        "receipts",
    }
)

SENSITIVE_SEGMENTS: frozenset[str] = frozenset(
    {
        "private",
        "secret",
        "secrets",
        "credentials",
        "passwords",
        "sifre",
        "parola",
        "saglik",
        "health",
        "medical",
        "finans",
        "finance",
        "kimlik",
        "identity",
        "vergi",
        "tax",
    }
)

SECRET_RULES: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("private_key_block", re.compile(r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----")),
    ("github_token", re.compile(r"\bgh[pousr]_[A-Za-z0-9]{30,255}\b")),
    ("aws_access_key", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("slack_token", re.compile(r"\bxox[baprs]-[A-Za-z0-9-]{10,250}\b")),
    ("api_secret_sk", re.compile(r"\bsk-(?:proj-|ant-)?[A-Za-z0-9_-]{24,250}\b")),
)

STOPWORDS: frozenset[str] = frozenset(
    {
        "the",
        "and",
        "for",
        "with",
        "that",
        "this",
        "from",
        "are",
        "was",
        "were",
        "into",
        "bir",
        "icin",
        "ile",
        "ama",
        "fakat",
        "veya",
        "gibi",
        "daha",
        "cok",
        "olan",
        "olarak",
        "ise",
        "hem",
        "her",
        "bu",
        "su",
        "da",
        "de",
        "ki",
        "mi",
        "mu",
        "ve",
    }
)

TR_CHAR_MAP = str.maketrans(
    {
        "İ": "i",
        "I": "i",
        "ı": "i",
        "Ş": "s",
        "ş": "s",
        "Ğ": "g",
        "ğ": "g",
        "Ü": "u",
        "ü": "u",
        "Ö": "o",
        "ö": "o",
        "Ç": "c",
        "ç": "c",
    }
)

TR_SUFFIXES: tuple[str, ...] = (
    "larindan",
    "lerinden",
    "larina",
    "lerine",
    "lariyla",
    "leriyle",
    "lardan",
    "lerden",
    "larin",
    "lerin",
    "liklar",
    "likler",
    "sinda",
    "sinde",
    "indan",
    "inden",
    "larla",
    "lerle",
    "daki",
    "deki",
    "taki",
    "teki",
    "dan",
    "den",
    "tan",
    "ten",
    "lar",
    "ler",
    "nin",
    "nun",
    "lik",
    "luk",
    "yla",
    "yle",
    "nda",
    "nde",
    "da",
    "de",
    "ta",
    "te",
    "na",
    "ne",
    "ya",
    "ye",
    "in",
    "un",
    "la",
    "le",
    "im",
    "um",
    "si",
    "su",
    "yi",
    "yu",
    "i",
    "u",
    "a",
    "e",
)

VOICING_ENDINGS: tuple[tuple[str, str], ...] = (
    ("kitab", "kitap"),
    ("hesab", "hesap"),
    ("cevab", "cevap"),
    ("sebep", "sebep"),
    ("kayd", "kayit"),
    ("reng", "renk"),
    ("amac", "amac"),
    ("uretim", "uretim"),
)

FENCE_RE = re.compile(r"^\s*(```|~~~)")
HEADING_RE = re.compile(r"^(#{1,6})\s+(.+?)\s*$")
WIKILINK_RE = re.compile(r"(?<!!)\[\[([^\[\]\n]+)\]\]")
INLINE_TAG_RE = re.compile(r"(?:^|(?<=\s))#([A-Za-z0-9_\-\u00C0-\u024F/]{2,64})\b")
CHECKBOX_RE = re.compile(r"^(\s*)[-*+]\s+\[([ xX/\-bB])\]\s+(.+?)\s*$")
INLINE_FIELD_RE = re.compile(r"\[([A-Za-z_][A-Za-z0-9_-]*)::\s*([^\[\]]+?)\s*\]")
BLOCK_ID_RE = re.compile(r"\s+\^([A-Za-z0-9_-]{3,40})\s*$")
PRIO_TAG_RE = re.compile(r"(?:^|\s)#(P[0-3])\b", re.IGNORECASE)
DUE_EMOJI_RE = re.compile(r"📅\s*(\d{4}-\d{2}-\d{2})")
SCHED_EMOJI_RE = re.compile(r"⏳\s*(\d{4}-\d{2}-\d{2})")
HEADING_PRIO_RE = re.compile(r"\b(P[0-3])\b")
CONFLICT_MARKER_RE = re.compile(r"^(<<<<<<< |=======$|>>>>>>> )", re.MULTILINE)
TOKEN_RE = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")


@dataclasses.dataclass(frozen=True)
class HeadingSection:
    level: int
    text: str
    slug: str
    start_line: int
    end_line: int
    section_sha256: str


@dataclasses.dataclass(frozen=True)
class WikiLink:
    raw_target: str
    target_anchor: str | None
    alias: str | None
    context_type: str
    edge_weight: float
    line_no: int
    snippet: str


@dataclasses.dataclass(frozen=True)
class ParsedTask:
    task_id: str
    line_no: int
    raw_text: str
    clean_text: str
    state: str
    priority: str
    project_key: str | None
    area_key: str | None
    due_at: str | None
    scheduled_at: str | None
    est_minutes: int | None
    blocked_by: tuple[str, ...]
    is_note_task: bool = False


@dataclasses.dataclass(frozen=True)
class SecretFinding:
    rule: str
    line_no: int


@dataclasses.dataclass(frozen=True)
class ParsedDocument:
    rel_path: str
    title: str
    note_uid: str
    note_type: str
    area_key: str | None
    project_key: str | None
    status: str | None
    is_private: bool
    sha256: str
    body_sha256: str
    word_count: int
    frontmatter: dict[str, Any]
    headings: tuple[HeadingSection, ...]
    tags: tuple[tuple[str, str], ...]
    links: tuple[WikiLink, ...]
    tasks: tuple[ParsedTask, ...]
    secret_findings: tuple[SecretFinding, ...]
    normalized_fts_title: str
    normalized_fts_headings: str
    normalized_fts_tags: str
    normalized_fts_body: str
    shingles: frozenset[str]
    minhash_sig: bytes


def fold_text(text: str) -> str:
    """Fold Turkish and Latin characters into lowercase ASCII-friendly tokens."""
    mapped = text.translate(TR_CHAR_MAP).lower()
    decomposed = unicodedata.normalize("NFKD", mapped)
    return "".join(ch for ch in decomposed if not unicodedata.combining(ch))


def stem_token(token: str) -> str:
    """Deterministic bilingual stemmer supporting Turkish and English suffixes."""
    tok = token.strip("-")
    if len(tok) <= 3 or tok.isdigit():
        return tok
    if "-" in tok:
        parts = [stem_token(p) for p in tok.split("-") if p]
        return "-".join(parts)

    # English light stemming
    if len(tok) > 5 and tok.endswith("ing"):
        cand = tok[:-3]
        if len(cand) >= 4:
            return cand
    if len(tok) > 4 and tok.endswith("ies"):
        return tok[:-3] + "y"
    if len(tok) > 4 and tok.endswith("ed") and not tok.endswith("eed"):
        cand = tok[:-2]
        if len(cand) >= 4:
            return cand

    # Turkish suffix stripping (case/possessive pass + optional plural pass)
    for suf in TR_SUFFIXES:
        if len(tok) - len(suf) >= 4 and tok.endswith(suf):
            tok = tok[: -len(suf)]
            break
    if len(tok) - 3 >= 4 and (tok.endswith("lar") or tok.endswith("ler")):
        tok = tok[:-3]

    for voiced, unvoiced in VOICING_ENDINGS:
        if tok == voiced:
            return unvoiced
    if len(tok) >= 4 and tok.endswith("s") and not tok.endswith("ss"):
        # Avoid stripping Turkish roots ending in 's' like 'ders' or 'kasa'
        if tok not in {"ders", "kars", "mars", "risk", "ters", "kaos"}:
            tok = tok[:-1]
    return tok


def tokenize_for_search(text: str, *, keep_stopwords: bool = False) -> list[str]:
    folded = fold_text(text)
    raw_tokens = TOKEN_RE.findall(folded)
    out: list[str] = []
    for raw in raw_tokens:
        if not keep_stopwords and raw in STOPWORDS:
            continue
        stemmed = stem_token(raw)
        if len(stemmed) >= 2 and (keep_stopwords or stemmed not in STOPWORDS):
            out.append(stemmed)
    return out


def slugify_heading(text: str) -> str:
    folded = fold_text(text)
    cleaned = re.sub(r"[^a-z0-9\s_-]", "", folded).strip()
    return re.sub(r"[\s_]+", "-", cleaned)


def is_excluded_rel_path(rel_posix: str) -> bool:
    parts = [p for p in rel_posix.split("/") if p]
    if not parts:
        return True
    lower_parts = [p.lower() for p in parts]
    if any(p in EXCLUDED_DIRS for p in lower_parts[:-1]):
        return True
    if len(lower_parts) >= 2 and lower_parts[0] == "daily" and lower_parts[1] == "v3":
        return True
    return False


def is_private_document(rel_posix: str, frontmatter: dict[str, Any]) -> bool:
    vis = str(frontmatter.get("visibility", "")).strip().lower()
    if vis in {"private", "secret", "restricted"}:
        return True
    if frontmatter.get("private") is True:
        return True
    for seg in rel_posix.split("/")[:-1]:
        folded_seg = fold_text(seg)
        # Strip leading emojis or numbering like '200-areas'
        tokens = set(re.findall(r"[a-z]+", folded_seg))
        if tokens & SENSITIVE_SEGMENTS or folded_seg in SENSITIVE_SEGMENTS:
            return True
    stem_folded = fold_text(Path(rel_posix).stem)
    if stem_folded in SENSITIVE_SEGMENTS:
        return True
    return False


def scan_secrets_redacted(text: str) -> tuple[SecretFinding, ...]:
    findings: list[SecretFinding] = []
    for idx, line in enumerate(text.splitlines(), start=1):
        for rule_name, pattern in SECRET_RULES:
            if pattern.search(line):
                findings.append(SecretFinding(rule=rule_name, line_no=idx))
    return tuple(findings)


def _parse_scalar(raw: str) -> Any:
    val = raw.strip()
    if not val:
        return ""
    if (val.startswith('"') and val.endswith('"')) or (val.startswith("'") and val.endswith("'")):
        return val[1:-1]
    low = val.lower()
    if low == "true":
        return True
    if low == "false":
        return False
    if low in {"null", "none", "~"}:
        return None
    if val.startswith("[") and val.endswith("]"):
        inner = val[1:-1].strip()
        if not inner:
            return []
        return [_parse_scalar(item) for item in inner.split(",") if item.strip()]
    if re.fullmatch(r"-?\d+", val):
        try:
            return int(val)
        except ValueError:
            return val
    if re.fullmatch(r"-?\d+\.\d+", val):
        try:
            return float(val)
        except ValueError:
            return val
    return val


def parse_frontmatter(raw_text: str) -> tuple[dict[str, Any], str, int]:
    """Parse JSON or subset-YAML frontmatter; return (dict, body, body_start_line)."""
    text = raw_text.lstrip("\ufeff")
    if not text.startswith("---"):
        return {}, text, 1

    lines = text.splitlines(keepends=True)
    if not lines or lines[0].strip() != "---":
        return {}, text, 1

    end_idx: int | None = None
    for idx in range(1, min(len(lines), 250)):
        if lines[idx].strip() in {"---", "..."}:
            end_idx = idx
            break
    if end_idx is None:
        return {}, text, 1

    fm_block = "".join(lines[1:end_idx]).strip()
    body = "".join(lines[end_idx + 1 :])
    body_start_line = end_idx + 2

    if not fm_block:
        return {}, body, body_start_line

    # Beyin V3 JSON frontmatter compatibility
    if fm_block.startswith("{"):
        try:
            parsed = json.loads(fm_block)
            if isinstance(parsed, dict):
                return parsed, body, body_start_line
        except json.JSONDecodeError:
            pass

    # Deterministic subset-YAML parser (supports scalars, lists, and 1-level nested maps)
    result: dict[str, Any] = {}
    current_key: str | None = None
    for raw_line in fm_block.splitlines():
        if not raw_line.strip() or raw_line.lstrip().startswith("#"):
            continue
        indent = len(raw_line) - len(raw_line.lstrip(" "))
        stripped = raw_line.strip()
        if indent == 0 and ":" in stripped:
            key, rest = stripped.split(":", 1)
            key = key.strip()
            rest = rest.strip()
            if not rest:
                result[key] = None
                current_key = key
            else:
                result[key] = _parse_scalar(rest)
                current_key = key
        elif indent > 0 and current_key is not None:
            if stripped.startswith("- "):
                item_val = _parse_scalar(stripped[2:])
                existing = result.get(current_key)
                if not isinstance(existing, list):
                    result[current_key] = [item_val]
                else:
                    existing.append(item_val)
            elif ":" in stripped:
                sub_k, sub_v = stripped.split(":", 1)
                existing = result.get(current_key)
                if not isinstance(existing, dict):
                    existing = {}
                    result[current_key] = existing
                existing[sub_k.strip()] = _parse_scalar(sub_v)

    for k, v in list(result.items()):
        if v is None:
            result[k] = ""
    return result, body, body_start_line


def parse_duration_minutes(raw: str | int | float | None) -> int | None:
    if raw is None:
        return None
    if isinstance(raw, (int, float)):
        val = int(raw)
        return val if val > 0 else None
    s = str(raw).strip().lower()
    m_hr = re.fullmatch(r"(\d+(?:\.\d+)?)\s*h(?:ours?|r|s)?", s)
    if m_hr:
        return max(1, int(round(float(m_hr.group(1)) * 60)))
    m_min = re.fullmatch(r"(\d+)\s*m(?:in(?:utes?)?)?", s)
    if m_min:
        return max(1, int(m_min.group(1)))
    if s.isdigit():
        return max(1, int(s))
    return None


def infer_topology(rel_posix: str, frontmatter: dict[str, Any]) -> tuple[str, str | None, str | None, str | None]:
    """Infer (note_type, area_key, project_key, status) without hardcoded personal domains."""
    raw_kind = str(frontmatter.get("type") or frontmatter.get("kind") or "").strip().lower()
    area_key = str(frontmatter.get("area") or "").strip() or None
    project_key = str(frontmatter.get("project") or "").strip() or None
    status = str(frontmatter.get("status") or frontmatter.get("decision_status") or "").strip().lower() or None

    parts = [p for p in rel_posix.split("/") if p]
    lower_parts = [fold_text(p) for p in parts]
    stem_lower = fold_text(Path(rel_posix).stem)

    note_type = "note"
    if raw_kind in {"project", "area", "decision", "adr", "rule", "concept", "fact", "task", "session", "daily", "core"}:
        note_type = "decision" if raw_kind == "adr" else ("concept" if raw_kind == "fact" else raw_kind)
    elif stem_lower in {"core", "soul"}:
        note_type = "core"
    elif stem_lower in {"kurallar", "rules"} or "rules" in lower_parts:
        note_type = "rule"
    elif "decisions" in lower_parts or stem_lower.startswith("adr-"):
        note_type = "decision"
    elif "tasks" in lower_parts:
        note_type = "task"
    elif "concepts" in lower_parts or "knowledge" in lower_parts:
        note_type = "concept"
    elif "daily" in lower_parts or "journal" in stem_lower or "last-session" in stem_lower:
        note_type = "session"

    # Folder-topology inference for PARA / Johnny.Decimal / standard folders
    if len(parts) >= 2:
        top_folded = lower_parts[0]
        if any(k in top_folded for k in ("project", "proje", "300-project")):
            if not project_key:
                project_key = slugify_heading(parts[1] if len(parts) > 2 else Path(parts[1]).stem)
            if note_type == "note" and len(parts) == 2:
                note_type = "project"
        elif any(k in top_folded for k in ("area", "alan", "200-area")):
            if not area_key:
                area_key = slugify_heading(parts[1] if len(parts) > 2 else Path(parts[1]).stem)
            if note_type == "note" and len(parts) == 2:
                note_type = "area"
        elif top_folded == "notes" and len(parts) >= 3 and not area_key:
            area_key = slugify_heading(parts[1])

    if project_key:
        project_key = slugify_heading(project_key)
    if area_key:
        area_key = slugify_heading(area_key)
    return note_type, area_key, project_key, status


def compute_shingles_and_minhash(body_text: str) -> tuple[frozenset[str], bytes]:
    tokens = tokenize_for_search(body_text, keep_stopwords=False)
    shingles: set[str] = set()
    if len(tokens) >= 4:
        for i in range(len(tokens) - 3):
            shingles.add(" ".join(tokens[i : i + 4]))
    else:
        folded = re.sub(r"\s+", " ", fold_text(body_text)).strip()
        if len(folded) >= 4:
            for i in range(len(folded) - 3):
                shingles.add(folded[i : i + 4])
        elif folded:
            shingles.add(folded)

    if not shingles:
        return frozenset(), b"\xff" * 256

    encoded_shingles = [s.encode("utf-8") for s in shingles]
    mins: list[int] = []
    for perm in range(64):
        key = f"co-mh-{perm:02d}".encode("ascii")
        min_val = 0xFFFFFFFF
        for item in encoded_shingles:
            digest = hashlib.blake2b(item, key=key, digest_size=4).digest()
            val = struct.unpack("<I", digest)[0]
            if val < min_val:
                min_val = val
        mins.append(min_val)
    return frozenset(shingles), struct.pack("<64I", *mins)


def estimate_minhash_jaccard(sig_a: bytes | None, sig_b: bytes | None) -> float:
    if not sig_a or not sig_b or len(sig_a) != 256 or len(sig_b) != 256:
        return 0.0
    ua = struct.unpack("<64I", sig_a)
    ub = struct.unpack("<64I", sig_b)
    if ua[0] == 0xFFFFFFFF or ub[0] == 0xFFFFFFFF:
        return 0.0
    matches = sum(1 for x, y in zip(ua, ub) if x == y)
    return matches / 64.0


def exact_jaccard(shingles_a: frozenset[str], shingles_b: frozenset[str]) -> float:
    if not shingles_a or not shingles_b:
        return 0.0
    union_len = len(shingles_a | shingles_b)
    if union_len == 0:
        return 0.0
    return len(shingles_a & shingles_b) / union_len


def _parse_wikilink_inner(inner: str, line_no: int, context_type: str, snippet: str) -> WikiLink | None:
    raw = inner.strip()
    if not raw:
        return None
    alias: str | None = None
    if "|" in raw:
        raw, alias_part = raw.split("|", 1)
        alias = alias_part.strip() or None

    target_anchor: str | None = None
    if "#" in raw:
        raw, anchor_part = raw.split("#", 1)
        target_anchor = "#" + anchor_part.strip()
    elif "^" in raw:
        raw, block_part = raw.split("^", 1)
        target_anchor = "^" + block_part.strip()

    clean_target = raw.strip().replace("\\", "/")
    if clean_target.lower().endswith(".md"):
        clean_target = clean_target[:-3]
    if not clean_target:
        return None

    weights = {
        "frontmatter": 1.5,
        "decision": 1.5,
        "heading": 1.3,
        "body": 1.0,
        "list": 0.7,
    }
    return WikiLink(
        raw_target=clean_target,
        target_anchor=target_anchor,
        alias=alias,
        context_type=context_type,
        edge_weight=weights.get(context_type, 1.0),
        line_no=line_no,
        snippet=snippet[:180],
    )


def _extract_inline_task(
    raw_line: str,
    line_no: int,
    note_uid: str,
    inherited_heading_prio: str | None,
    default_project: str | None,
    default_area: str | None,
) -> ParsedTask | None:
    m = CHECKBOX_RE.match(raw_line)
    if not m:
        return None

    mark = m.group(2)
    rest = m.group(3).strip()
    state_map = {
        " ": "open",
        "/": "in_progress",
        "-": "blocked",
        "b": "blocked",
        "B": "blocked",
        "x": "done",
        "X": "done",
    }
    state = state_map.get(mark, "open")

    fields: dict[str, str] = {}
    for fk, fv in INLINE_FIELD_RE.findall(rest):
        fields[fk.lower().replace("-", "_")] = fv.strip()

    explicit_id = fields.get("id")
    m_block = BLOCK_ID_RE.search(rest)
    if not explicit_id and m_block:
        explicit_id = m_block.group(1)

    prio: str | None = None
    if "prio" in fields or "priority" in fields:
        cand = (fields.get("prio") or fields.get("priority") or "").upper()
        if cand in {"P0", "P1", "P2", "P3"}:
            prio = cand
    if not prio:
        m_ptag = PRIO_TAG_RE.search(rest)
        if m_ptag:
            prio = m_ptag.group(1).upper()
    if not prio:
        if "🔺" in rest:
            prio = "P0"
        elif "⏫" in rest:
            prio = "P1"
        elif "🔼" in rest:
            prio = "P2"
        elif "🔽" in rest:
            prio = "P3"
    if not prio:
        prio = inherited_heading_prio or "P2"

    due_at = fields.get("due") or fields.get("due_at")
    if not due_at:
        m_due = DUE_EMOJI_RE.search(rest)
        if m_due:
            due_at = m_due.group(1)

    scheduled_at = fields.get("scheduled")
    if not scheduled_at:
        m_sched = SCHED_EMOJI_RE.search(rest)
        if m_sched:
            scheduled_at = m_sched.group(1)

    est_minutes = parse_duration_minutes(fields.get("est") or fields.get("effort"))
    project_key = slugify_heading(fields["project"]) if "project" in fields else default_project
    area_key = slugify_heading(fields["area"]) if "area" in fields else default_area

    blocked_raw = fields.get("blocked_by") or ""
    blocked_by = tuple(x.strip() for x in re.split(r"[,;]", blocked_raw) if x.strip())
    if blocked_by and state == "open":
        # Remains 'open' in raw syntax, DAG engine handles readiness dynamically
        pass

    clean = INLINE_FIELD_RE.sub("", rest)
    clean = BLOCK_ID_RE.sub("", clean)
    clean = PRIO_TAG_RE.sub(" ", clean)
    clean = DUE_EMOJI_RE.sub("", clean)
    clean = SCHED_EMOJI_RE.sub("", clean)
    for emoji in ("🔺", "⏫", "🔼", "🔽"):
        clean = clean.replace(emoji, "")
    clean = re.sub(r"\s+", " ", clean).strip()
    if not clean:
        clean = rest

    if explicit_id:
        task_id = explicit_id
    else:
        digest = hashlib.sha256(f"{note_uid}:{fold_text(clean)}".encode("utf-8")).hexdigest()[:12]
        task_id = f"tsk-{digest}"

    return ParsedTask(
        task_id=task_id,
        line_no=line_no,
        raw_text=rest,
        clean_text=clean,
        state=state,
        priority=prio,
        project_key=project_key,
        area_key=area_key,
        due_at=due_at,
        scheduled_at=scheduled_at,
        est_minutes=est_minutes,
        blocked_by=blocked_by,
        is_note_task=False,
    )


def _extract_note_level_task(
    frontmatter: dict[str, Any],
    title: str,
    note_uid: str,
    project_key: str | None,
    area_key: str | None,
) -> ParsedTask:
    raw_status = str(frontmatter.get("status") or "active").strip().lower()
    status_map = {
        "inbox": "open",
        "open": "open",
        "todo": "open",
        "active": "in_progress",
        "in_progress": "in_progress",
        "waiting": "blocked",
        "blocked": "blocked",
        "done": "done",
        "completed": "done",
        "cancelled": "cancelled",
        "canceled": "cancelled",
    }
    state = status_map.get(raw_status, "open")
    facts = frontmatter.get("facts") if isinstance(frontmatter.get("facts"), dict) else {}

    raw_prio = str(frontmatter.get("priority") or facts.get("priority") or "P2").strip().upper()
    prio = raw_prio if raw_prio in {"P0", "P1", "P2", "P3"} else "P2"

    due_at = str(frontmatter.get("due_at") or frontmatter.get("due") or "").strip() or None
    if due_at and "T" in due_at:
        due_at = due_at.split("T", 1)[0]

    scheduled_at = str(frontmatter.get("scheduled_at") or frontmatter.get("scheduled") or "").strip() or None
    est_minutes = parse_duration_minutes(frontmatter.get("est_minutes") or facts.get("est_minutes") or facts.get("est"))

    raw_blocked = frontmatter.get("blocked_by") or facts.get("blocked_by") or []
    if isinstance(raw_blocked, str):
        blocked_by = tuple(x.strip() for x in re.split(r"[,;]", raw_blocked) if x.strip())
    elif isinstance(raw_blocked, list):
        blocked_by = tuple(str(x).strip() for x in raw_blocked if str(x).strip())
    else:
        blocked_by = ()

    task_id = str(frontmatter.get("id") or note_uid).strip()
    return ParsedTask(
        task_id=task_id,
        line_no=1,
        raw_text=title,
        clean_text=title,
        state=state,
        priority=prio,
        project_key=project_key,
        area_key=area_key,
        due_at=due_at,
        scheduled_at=scheduled_at,
        est_minutes=est_minutes,
        blocked_by=blocked_by,
        is_note_task=True,
    )


def parse_markdown_bytes(
    rel_posix: str,
    raw_bytes: bytes,
    *,
    existing_uid: str | None = None,
) -> ParsedDocument | None:
    """Parse raw Markdown file bytes into a structured, normalized ParsedDocument.

    Returns None if the file is binary or contains unresolved Git conflict markers.
    """
    if b"\x00" in raw_bytes[:8192]:
        return None
    try:
        raw_text = raw_bytes.decode("utf-8-sig")
    except UnicodeDecodeError:
        raw_text = raw_bytes.decode("utf-8", errors="replace")

    if CONFLICT_MARKER_RE.search(raw_text):
        return None

    full_sha256 = hashlib.sha256(raw_bytes).hexdigest()
    frontmatter, body, body_start_line = parse_frontmatter(raw_text)
    body_bytes = body.encode("utf-8")
    body_sha256 = hashlib.sha256(body_bytes).hexdigest()

    explicit_uid = str(frontmatter.get("uid") or frontmatter.get("id") or "").strip()
    if explicit_uid:
        note_uid = explicit_uid
    elif existing_uid:
        note_uid = existing_uid
    else:
        note_uid = "nt-" + hashlib.sha256(rel_posix.encode("utf-8")).hexdigest()[:16]

    note_type, area_key, project_key, status = infer_topology(rel_posix, frontmatter)
    is_private = is_private_document(rel_posix, frontmatter)
    secret_findings = scan_secrets_redacted(raw_text)

    # Parse body line-by-line (respecting fenced code blocks)
    body_lines = body.splitlines()
    in_fence = False
    first_h1: str | None = None
    raw_headings: list[tuple[int, str, int]] = []
    links: list[WikiLink] = []
    inline_tags: set[str] = set()
    tasks: list[ParsedTask] = []
    current_heading_prio: str | None = None

    # Extract frontmatter wikilinks and tags
    fm_tags_raw = frontmatter.get("tags")
    fm_tags: set[str] = set()
    if isinstance(fm_tags_raw, list):
        for t in fm_tags_raw:
            ts = str(t).strip().lstrip("#").lower()
            if ts:
                fm_tags.add(ts)
    elif isinstance(fm_tags_raw, str) and fm_tags_raw.strip():
        for t in re.split(r"[,;\s]+", fm_tags_raw.strip()):
            ts = t.strip().lstrip("#").lower()
            if ts:
                fm_tags.add(ts)

    for fk, fv in frontmatter.items():
        fv_str = json.dumps(fv, ensure_ascii=False) if isinstance(fv, (list, dict)) else str(fv)
        for m_wl in WIKILINK_RE.finditer(fv_str):
            snippet = "[redacted-private]" if is_private else f"{fk}: {fv_str}"[:160]
            wl = _parse_wikilink_inner(m_wl.group(1), 1, "frontmatter", snippet)
            if wl:
                links.append(wl)

    for idx, line in enumerate(body_lines):
        abs_line = body_start_line + idx
        if FENCE_RE.match(line):
            in_fence = not in_fence
            continue
        if in_fence:
            continue

        m_head = HEADING_RE.match(line)
        if m_head:
            lvl = len(m_head.group(1))
            htext = m_head.group(2).strip()
            if lvl == 1 and first_h1 is None:
                first_h1 = htext
            raw_headings.append((lvl, htext, abs_line))
            m_hp = HEADING_PRIO_RE.search(htext)
            if m_hp:
                current_heading_prio = m_hp.group(1).upper()
            elif lvl <= 2:
                current_heading_prio = None

        ctx_type = "decision" if note_type == "decision" else ("heading" if m_head else ("list" if line.lstrip().startswith(("-", "*", "+")) else "body"))
        for m_wl in WIKILINK_RE.finditer(line):
            snippet = "[redacted-private]" if is_private else line.strip()
            wl = _parse_wikilink_inner(m_wl.group(1), abs_line, ctx_type, snippet)
            if wl:
                links.append(wl)

        # Strip wikilinks and URLs before scanning inline #tags
        line_no_links = WIKILINK_RE.sub(" ", re.sub(r"https?://\S+", " ", line))
        for m_tag in INLINE_TAG_RE.finditer(line_no_links):
            tag_val = m_tag.group(1).lower()
            if tag_val not in {"p0", "p1", "p2", "p3"} and not tag_val.isdigit():
                inline_tags.add(tag_val)

        task_obj = _extract_inline_task(
            line,
            abs_line,
            note_uid,
            current_heading_prio,
            project_key,
            area_key,
        )
        if task_obj:
            tasks.append(task_obj)

    fm_title = str(frontmatter.get("title") or "").strip()
    title = fm_title or first_h1 or Path(rel_posix).stem

    if note_type == "task":
        tasks.insert(0, _extract_note_level_task(frontmatter, title, note_uid, project_key, area_key))

    # Materialize heading sections with end_line and section_sha256
    total_end_line = body_start_line + max(0, len(body_lines) - 1)
    sections: list[HeadingSection] = []
    for h_i, (lvl, htext, s_line) in enumerate(raw_headings):
        e_line = raw_headings[h_i + 1][2] - 1 if h_i + 1 < len(raw_headings) else total_end_line
        rel_s = max(0, s_line - body_start_line)
        rel_e = max(rel_s, e_line - body_start_line + 1)
        sec_text = "\n".join(body_lines[rel_s:rel_e])
        sec_hash = hashlib.sha256(sec_text.encode("utf-8")).hexdigest()[:16]
        sections.append(
            HeadingSection(
                level=lvl,
                text=htext,
                slug=slugify_heading(htext),
                start_line=s_line,
                end_line=max(s_line, e_line),
                section_sha256=sec_hash,
            )
        )

    all_tags: list[tuple[str, str]] = [(t, "frontmatter") for t in sorted(fm_tags)]
    for t in sorted(inline_tags - fm_tags):
        all_tags.append((t, "inline"))

    words = re.findall(r"\b\w+\b", body)
    word_count = len(words)

    if is_private or secret_findings:
        # Never index raw private/secret text into FTS or shingles
        fts_title = " ".join(tokenize_for_search(Path(rel_posix).stem))
        fts_headings = ""
        fts_tags = ""
        fts_body = ""
        shingles: frozenset[str] = frozenset()
        minhash_sig = b"\xff" * 256
    else:
        fts_title = " ".join(tokenize_for_search(title))
        fts_headings = " ".join(tokenize_for_search(" ".join(h.text for h in sections)))
        fts_tags = " ".join(tokenize_for_search(" ".join(t for t, _ in all_tags)))
        fts_body = " ".join(tokenize_for_search(body))
        shingles, minhash_sig = compute_shingles_and_minhash(body)

    return ParsedDocument(
        rel_path=rel_posix,
        title=title,
        note_uid=note_uid,
        note_type=note_type,
        area_key=area_key,
        project_key=project_key,
        status=status,
        is_private=is_private or bool(secret_findings),
        sha256=full_sha256,
        body_sha256=body_sha256,
        word_count=word_count,
        frontmatter=frontmatter,
        headings=tuple(sections),
        tags=tuple(all_tags),
        links=tuple(links),
        tasks=tuple(tasks),
        secret_findings=secret_findings,
        normalized_fts_title=fts_title,
        normalized_fts_headings=fts_headings,
        normalized_fts_tags=fts_tags,
        normalized_fts_body=fts_body,
        shingles=shingles,
        minhash_sig=minhash_sig,
    )
