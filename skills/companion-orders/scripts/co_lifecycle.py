#!/usr/bin/env python3
"""Session Lifecycle, Bounded Multi-Harness Hook Packer, Two-Stage Distillation, Brief, and System Doctor."""
from __future__ import annotations

import sys

sys.dont_write_bytecode = True

import datetime as dt
import hashlib
import json
import math
import re
from pathlib import Path
from typing import Any

import co_knowledge
import co_orders
import co_parser
import co_store


def estimate_tokens(text: str) -> int:
    if not text:
        return 0
    byte_est = len(text.encode("utf-8")) / 3.6
    word_est = len(text.split()) * 1.35
    return max(1, int(math.ceil(max(byte_est, word_est))))


def truncate_to_token_budget(text: str, max_tokens: int) -> str:
    if max_tokens <= 0 or not text:
        return ""
    if estimate_tokens(text) <= max_tokens:
        return text
    lines = text.splitlines()
    kept: list[str] = []
    for line in lines:
        candidate = "\n".join([*kept, line])
        if estimate_tokens(candidate) > max_tokens:
            break
        kept.append(line)
    if kept:
        return "\n".join(kept)
    # Single very long line fallback: slice conservatively by char budget
    char_cap = max(16, int(max_tokens * 2.8))
    return text[:char_cap].rstrip() + "..."


def compose_executive_brief(
    store: co_store.CompanionStore,
    *,
    top_n: int = 5,
    area_filter: str | None = None,
    project_filter: str | None = None,
    now: dt.datetime | None = None,
) -> dict[str, Any]:
    ref_now = now or dt.datetime.now(dt.timezone.utc)
    orders_payload = co_orders.rank_executive_orders(
        store,
        now=ref_now,
        area_filter=area_filter,
        project_filter=project_filter,
        include_blocked=False,
        limit=top_n,
    )
    decision_alerts = co_knowledge.scan_decision_alerts(store, now=ref_now)
    resurfaced = co_knowledge.resurface_memories(
        store,
        project_key=project_filter,
        limit=2,
        mark_shown=False,
        now=ref_now,
    )
    blind_rows = store.conn.execute(
        """
        SELECT COALESCE(n.title, gm.phantom_title) AS title, n.rel_path,
               gm.in_degree, gm.blind_spot_score
        FROM graph_metrics gm
        LEFT JOIN notes n ON n.note_id = gm.note_id
        WHERE gm.blind_spot_score > 0 AND (n.is_private IS NULL OR n.is_private = 0)
        ORDER BY gm.blind_spot_score DESC
        LIMIT 3
        """
    ).fetchall()

    staged_cnt_row = store.conn.execute(
        "SELECT COUNT(*) AS cnt FROM distill_candidates WHERE state = 'staged'"
    ).fetchone()
    staged_cnt = int(staged_cnt_row["cnt"]) if staged_cnt_row else 0

    return {
        "focus_health": orders_payload["focus_health"],
        "project_states": orders_payload["project_states"],
        "dag_cycles": orders_payload["dag_cycles"],
        "orders": orders_payload["orders"],
        "total_ready_orders": orders_payload["total_ready_count"],
        "decision_alerts": decision_alerts[:5],
        "top_blind_spots": [dict(r) for r in blind_rows],
        "resurfaced": resurfaced,
        "staged_distillations": staged_cnt,
    }


# -----------------------------------------------------------------------------
# SESSION START / END & NON-DESTRUCTIVE COMPANION CARD COMPACTION
# -----------------------------------------------------------------------------
def start_session(
    store: co_store.CompanionStore,
    *,
    agent_runtime: str = "generic",
    focus_project: str | None = None,
    now: dt.datetime | None = None,
) -> dict[str, Any]:
    ref_now = now or dt.datetime.now(dt.timezone.utc)
    now_iso = co_store.utc_now_iso(ref_now)
    stamp = ref_now.strftime("%Y%m%d-%H%M%S")
    short_hash = hashlib.sha256(f"{now_iso}:{agent_runtime}:{focus_project}".encode("utf-8")).hexdigest()[:6]
    session_id = f"SES-{stamp}-{short_hash}"

    brief = compose_executive_brief(store, top_n=5, project_filter=focus_project, now=ref_now)
    committed_ids = [o["task_id"] for o in brief["orders"][:3]]

    with store.conn:
        store.conn.execute(
            """
            INSERT INTO sessions(session_id, agent_runtime, started_at, focus_project_key, committed_order_ids)
            VALUES (?, ?, ?, ?, ?)
            """,
            (
                session_id,
                agent_runtime,
                now_iso,
                co_parser.slugify_heading(focus_project) if focus_project else None,
                json.dumps(committed_ids),
            ),
        )

    return {
        "session_id": session_id,
        "agent_runtime": agent_runtime,
        "started_at": now_iso,
        "committed_order_ids": committed_ids,
        "brief": brief,
    }


def _prepend_session_card_non_destructive(
    store: co_store.CompanionStore,
    adapter: co_store.VaultAdapter,
    *,
    card_heading: str,
    card_body: str,
    now: dt.datetime,
) -> dict[str, Any]:
    comp_dir = co_store.discover_companion_dir(store.vault_root)
    last_sess_path = comp_dir / "Last-Session.md"
    rel_last_sess = last_sess_path.relative_to(store.vault_root).as_posix()

    new_card_block = f"{card_heading}\n{card_body.strip()}\n"
    archived_cards = 0

    if not last_sess_path.exists():
        initial_doc = f"# Last Session\n\n{new_card_block}"
        adapter.write_new_note(rel_last_sess, initial_doc)
        return {"rel_path": rel_last_sess, "archived_cards": 0}

    cur_text, cur_sha = adapter.read_note_with_sha(rel_last_sess)
    # Split into preamble (title) and existing H2 cards (`## ...`)
    parts = re.split(r"(?m)^(?=## )", cur_text)
    preamble = parts[0].rstrip() if parts else "# Last Session"
    if not preamble:
        preamble = "# Last Session"
    existing_cards = [p.strip() for p in parts[1:] if p.strip()]

    all_cards = [new_card_block.strip(), *existing_cards]
    assembled = preamble + "\n\n" + "\n\n".join(all_cards) + "\n"

    # Non-destructive archival compaction if Last-Session exceeds 3,000 chars
    if len(assembled) > 3000 and len(all_cards) > 2:
        keep_cards = all_cards[:2]
        overflow_cards = all_cards[2:]
        archive_rel = (comp_dir / "Archive" / f"Last-Session-{now.strftime('%Y-%m')}.md").relative_to(store.vault_root).as_posix()
        archive_full = store.vault_root / archive_rel
        overflow_text = "\n\n".join(overflow_cards) + "\n"
        if archive_full.exists():
            arch_cur, arch_sha = adapter.read_note_with_sha(archive_rel)
            sep = "\n" if arch_cur.endswith("\n") else "\n\n"
            adapter.replace_entire_note_locked(archive_rel, arch_sha, f"{arch_cur}{sep}{overflow_text}")
        else:
            adapter.write_new_note(archive_rel, f"# Archived Sessions ({now.strftime('%Y-%m')})\n\n{overflow_text}")
        archived_cards = len(overflow_cards)
        assembled = preamble + "\n\n" + "\n\n".join(keep_cards) + "\n"

    adapter.replace_entire_note_locked(rel_last_sess, cur_sha, assembled)
    return {"rel_path": rel_last_sess, "archived_cards": archived_cards}


def end_session(
    store: co_store.CompanionStore,
    adapter: co_store.VaultAdapter,
    *,
    summary: str,
    next_step: str,
    session_id: str | None = None,
    tag: str = "session",
    learnings: list[str] | None = None,
    now: dt.datetime | None = None,
) -> dict[str, Any]:
    ref_now = now or dt.datetime.now(dt.timezone.utc)
    if ref_now.tzinfo is None:
        ref_now = ref_now.replace(tzinfo=dt.timezone.utc)
    now_iso = co_store.utc_now_iso(ref_now)

    if not summary.strip():
        raise co_store.BoundaryError("Session summary cannot be empty.")

    if session_id:
        s_row = store.conn.execute("SELECT * FROM sessions WHERE session_id = ?", (session_id,)).fetchone()
    else:
        s_row = store.conn.execute(
            "SELECT * FROM sessions WHERE ended_at IS NULL ORDER BY started_at DESC LIMIT 1"
        ).fetchone()

    if s_row is None:
        short_h = hashlib.sha256(f"{now_iso}:{summary}".encode("utf-8")).hexdigest()[:8]
        eff_session_id = session_id or f"SES-{ref_now.strftime('%Y%m%d-%H%M%S')}-{short_h[:6]}"
        committed_ids: list[str] = []
    else:
        eff_session_id = str(s_row["session_id"])
        committed_ids = json.loads(s_row["committed_order_ids"] or "[]")

    completed_committed: list[str] = []
    if committed_ids:
        placeholders = ",".join("?" for _ in committed_ids)
        done_rows = store.conn.execute(
            f"SELECT task_id FROM tasks WHERE task_id IN ({placeholders}) AND state = 'done'",
            tuple(committed_ids),
        ).fetchall()
        completed_committed = [str(r["task_id"]) for r in done_rows]

    with store.conn:
        if s_row is None:
            store.conn.execute(
                """
                INSERT INTO sessions(session_id, agent_runtime, started_at, ended_at, committed_order_ids, completed_order_ids, summary, next_step)
                VALUES (?, 'cli', ?, ?, '[]', '[]', ?, ?)
                """,
                (eff_session_id, now_iso, now_iso, summary.strip(), next_step.strip()),
            )
        else:
            store.conn.execute(
                """
                UPDATE sessions SET ended_at = ?, completed_order_ids = ?, summary = ?, next_step = ?
                WHERE session_id = ?
                """,
                (now_iso, json.dumps(completed_committed), summary.strip(), next_step.strip(), eff_session_id),
            )

    short_sid = re.sub(r"[^A-Za-z0-9]", "", eff_session_id)[-8:]
    card_heading = f"## {ref_now.strftime('%Y-%m-%d %H:%M')} · {tag} · {short_sid}"
    card_body = (
        f"- **Summary:** {summary.strip()}\n"
        f"- **Completed Orders:** {', '.join(completed_committed) if completed_committed else 'none'}\n"
        f"- **Next Concrete Step:** {next_step.strip()}"
    )
    card_res = _prepend_session_card_non_destructive(
        store,
        adapter,
        card_heading=card_heading,
        card_body=card_body,
        now=ref_now,
    )

    staged_ids: list[str] = []
    for lrn in learnings or []:
        if lrn.strip():
            st_res = stage_distill_candidate(
                store,
                kind="rule",
                title=lrn.strip()[:72],
                body=lrn.strip(),
                session_id=eff_session_id,
                now=ref_now,
            )
            staged_ids.append(st_res["candidate_id"])

    adapter.trigger_beyin_sync_if_bridged()
    store.sync_vault(now=ref_now)

    return {
        "session_id": eff_session_id,
        "ended_at": now_iso,
        "committed_count": len(committed_ids),
        "completed_committed_ids": completed_committed,
        "last_session_note": card_res["rel_path"],
        "archived_old_cards": card_res["archived_cards"],
        "staged_learning_ids": staged_ids,
    }


# -----------------------------------------------------------------------------
# PRIORITY-TIERED TOKEN KNAPSACK HOOK PACKER
# -----------------------------------------------------------------------------
def build_hook_payload(
    store: co_store.CompanionStore,
    *,
    event: str,
    target: str = "generic",
    budget_tokens: int = 1800,
    user_prompt: str | None = None,
    now: dt.datetime | None = None,
) -> dict[str, Any]:
    ref_now = now or dt.datetime.now(dt.timezone.utc)
    safe_budget = max(120, min(8000, int(budget_tokens)))

    if event == "session-end":
        if target == "antigravity":
            return {"decision": "stop"}
        if target == "claude":
            return {"continue": True}
        return {"schema_version": "2.0", "event": event, "target": target, "ok": True}

    brief = compose_executive_brief(store, top_n=4, now=ref_now)

    # Envelope overhead reserve (~45 tokens)
    inner_budget = max(80, safe_budget - 45)
    tier_shares = [
        ("CORE", 0.14),
        ("RULES", 0.18),
        ("ORDERS", 0.32),
        ("DECISIONS", 0.16),
        ("MEMORY", 0.20),
    ]

    # Gather raw content per tier (excluding all private notes!)
    core_rows = store.conn.execute(
        "SELECT rel_path, title FROM notes WHERE note_type = 'core' AND is_private = 0 ORDER BY rel_path ASC LIMIT 1"
    ).fetchall()
    core_lines = ["[TIER 0: CORE & FOCUS]"]
    fh = brief["focus_health"]
    core_lines.append(
        f"Focus Status: {fh['status']} (Active Projects: {fh['active_projects_count']}/{fh['wip_limit']}, Entropy: {fh['focus_entropy']})"
    )
    if core_rows:
        fpath = store.vault_root / str(core_rows[0]["rel_path"])
        if fpath.is_file():
            snippet = " ".join(fpath.read_text(encoding="utf-8-sig", errors="replace").splitlines()[:6])
            core_lines.append(f"Core ({core_rows[0]['rel_path']}): {snippet[:260]}")

    rule_rows = store.conn.execute(
        "SELECT rel_path, title FROM notes WHERE note_type = 'rule' AND is_private = 0 ORDER BY updated_at DESC LIMIT 3"
    ).fetchall()
    rule_lines = ["[TIER 1: ACTIVE RULES]"]
    for rr in rule_rows:
        rp = store.vault_root / str(rr["rel_path"])
        if rp.is_file():
            bullets = [ln.strip() for ln in rp.read_text(encoding="utf-8-sig", errors="replace").splitlines() if ln.strip().startswith("-")]
            for b in bullets[:4]:
                rule_lines.append(f"{b[:180]} ({rr['rel_path']})")

    order_lines = ["[TIER 2: TOP EXECUTIVE ORDERS]"]
    for o in brief["orders"][:3]:
        fl = f" [{','.join(o['flags'])}]" if o["flags"] else ""
        order_lines.append(
            f"{o['rank']}. [{o['priority_raw']} | score={o['score']}]{fl} {o['text']} ({o['source']['rel_path']}:L{o['source']['line_no']})"
        )

    dec_lines = ["[TIER 3: DECISION LEDGER ALERTS]"]
    for a in brief["decision_alerts"][:3]:
        dec_lines.append(
            f"- [{a['alert_type']}] {a['decision_id']} '{a['title']}': falsify if '{a['falsification_criteria'][:120]}'"
        )

    mem_lines = ["[TIER 4: RELEVANT MEMORY & RESURFACED]"]
    if user_prompt and len(user_prompt.strip()) >= 4:
        hits = store.search_bm25(user_prompt, limit=3, include_private=False)
        for nid, sc in hits.items():
            nr = store.conn.execute("SELECT rel_path, title FROM notes WHERE note_id = ?", (nid,)).fetchone()
            if nr:
                mem_lines.append(f"- Match ({sc:.2f}): [[{nr['rel_path']}]] — {nr['title']}")
    for rs in brief["resurfaced"][:1]:
        mem_lines.append(f"- Resurfaced ({rs['why']}): [[{rs['rel_path']}]] — {rs['title']}")

    tier_raw_blocks = {
        "CORE": "\n".join(core_lines) if len(core_lines) > 1 else "",
        "RULES": "\n".join(rule_lines) if len(rule_lines) > 1 else "",
        "ORDERS": "\n".join(order_lines) if len(order_lines) > 1 else "",
        "DECISIONS": "\n".join(dec_lines) if len(dec_lines) > 1 else "",
        "MEMORY": "\n".join(mem_lines) if len(mem_lines) > 1 else "",
    }

    packed_sections: list[str] = []
    remaining = inner_budget
    unused_carry = 0
    for tier_name, share in tier_shares:
        raw_block = tier_raw_blocks[tier_name]
        tier_cap = min(remaining, int(inner_budget * share) + unused_carry)
        if not raw_block or tier_cap <= 8:
            unused_carry += int(inner_budget * share)
            continue
        clipped = truncate_to_token_budget(raw_block, tier_cap)
        used = estimate_tokens(clipped)
        if clipped:
            packed_sections.append(clipped)
            remaining = max(0, remaining - used)
            unused_carry = max(0, tier_cap - used)

    body_packed = "\n\n".join(packed_sections)
    wrapped = truncate_to_token_budget(
        f"<companion-orders-context event=\"{event}\">\n{body_packed}\n</companion-orders-context>",
        safe_budget,
    )
    used_total = estimate_tokens(wrapped)

    if target == "claude":
        ev_map = {
            "session-start": "SessionStart",
            "user-prompt": "UserPromptSubmit",
            "pre-compact": "PreCompact",
        }
        return {
            "hookSpecificOutput": {
                "hookEventName": ev_map.get(event, "SessionStart"),
                "additionalContext": wrapped,
            }
        }
    if target == "antigravity":
        return {"injectSteps": [{"ephemeralMessage": wrapped}]}

    return {
        "schema_version": "2.0",
        "event": event,
        "target": target,
        "budget_tokens": safe_budget,
        "used_tokens": used_total,
        "context_markdown": wrapped,
    }


# -----------------------------------------------------------------------------
# TWO-STAGE LEARNING DISTILLATION QUARANTINE
# -----------------------------------------------------------------------------
def stage_distill_candidate(
    store: co_store.CompanionStore,
    *,
    kind: str,
    title: str,
    body: str,
    area_key: str | None = None,
    rationale: str | None = None,
    session_id: str | None = None,
    source_note_rel: str | None = None,
    now: dt.datetime | None = None,
) -> dict[str, Any]:
    ref_now = now or dt.datetime.now(dt.timezone.utc)
    now_iso = co_store.utc_now_iso(ref_now)

    if kind not in {"rule", "concept"}:
        raise co_store.BoundaryError(f"Invalid distill kind '{kind}'; expected 'rule' or 'concept'.")
    if not title.strip() or not body.strip():
        raise co_store.BoundaryError("Distill candidate requires non-empty title and body.")
    if co_parser.scan_secrets_redacted(f"{title}\n{body}"):
        raise co_store.BoundaryError("Secret pattern detected in distillation candidate; refusing to stage.")

    cand_shingles, _ = co_parser.compute_shingles_and_minhash(f"{title} {body}")
    bm25_hits = store.search_bm25(f"{title} {body}", limit=10, include_private=False)

    best_nid: int | None = None
    best_rel: str | None = None
    best_sim = 0.0

    existing_targets = store.conn.execute(
        "SELECT note_id, rel_path, shingles_json FROM notes WHERE note_type IN ('rule', 'concept') AND is_private = 0"
    ).fetchall()
    for er in existing_targets:
        nid = int(er["note_id"])
        ex_shingles = frozenset(json.loads(er["shingles_json"] or "[]"))
        j_sim = co_parser.exact_jaccard(cand_shingles, ex_shingles)
        b_sim = bm25_hits.get(nid, 0.0)
        combined = max(j_sim, 0.55 * j_sim + 0.45 * b_sim)
        if combined > best_sim:
            best_sim = combined
            best_nid = nid
            best_rel = str(er["rel_path"])

    adr_conflicts = co_knowledge.scan_decision_alerts(store, candidate_text=f"{title}\n{body}", now=ref_now)
    if adr_conflicts:
        recommendation = "SUPERSEDE_ADR_REQUIRED"
    elif best_sim >= 0.65:
        recommendation = "MERGE_RECOMMENDED"
    else:
        recommendation = "PROMOTE_NEW"

    src_nid: int | None = None
    if source_note_rel:
        clean_src = source_note_rel.replace("\\", "/").lstrip("/")
        srow = store.conn.execute("SELECT note_id FROM notes WHERE rel_path = ?", (clean_src,)).fetchone()
        if srow:
            src_nid = int(srow["note_id"])

    # Deduplicate against already staged identical title
    dup_staged = store.conn.execute(
        "SELECT candidate_id, evidence_count FROM distill_candidates WHERE state = 'staged' AND LOWER(proposed_title) = LOWER(?)",
        (title.strip(),),
    ).fetchone()
    if dup_staged is not None:
        cid = str(dup_staged["candidate_id"])
        new_ev = int(dup_staged["evidence_count"]) + 1
        with store.conn:
            store.conn.execute(
                "UPDATE distill_candidates SET evidence_count = ?, proposed_body = ?, similarity_score = ?, recommendation = ? WHERE candidate_id = ?",
                (new_ev, body.strip(), round(best_sim, 3), recommendation, cid),
            )
        return {
            "candidate_id": cid,
            "state": "staged",
            "evidence_count": new_ev,
            "similarity_score": round(best_sim, 3),
            "nearest_existing_rel_path": best_rel,
            "recommendation": recommendation,
        }

    cid = "DST-" + hashlib.sha256(f"{kind}:{title.strip()}:{now_iso}".encode("utf-8")).hexdigest()[:10]
    with store.conn:
        store.conn.execute(
            """
            INSERT INTO distill_candidates(
                candidate_id, source_session_id, source_note_id, candidate_kind,
                target_area_key, proposed_title, proposed_body, rationale,
                nearest_existing_id, similarity_score, recommendation, evidence_count, state, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1, 'staged', ?)
            """,
            (
                cid,
                session_id,
                src_nid,
                kind,
                co_parser.slugify_heading(area_key) if area_key else None,
                title.strip(),
                body.strip(),
                rationale,
                best_nid,
                round(best_sim, 3),
                recommendation,
                now_iso,
            ),
        )

    return {
        "candidate_id": cid,
        "state": "staged",
        "evidence_count": 1,
        "similarity_score": round(best_sim, 3),
        "nearest_existing_rel_path": best_rel,
        "recommendation": recommendation,
    }


def list_distill_candidates(store: co_store.CompanionStore, *, state_filter: str = "staged") -> list[dict[str, Any]]:
    where_sql = "" if state_filter == "all" else "WHERE dc.state = ?"
    params = () if state_filter == "all" else (state_filter,)
    rows = store.conn.execute(
        f"""
        SELECT dc.*, n.rel_path AS nearest_rel_path
        FROM distill_candidates dc
        LEFT JOIN notes n ON n.note_id = dc.nearest_existing_id
        {where_sql}
        ORDER BY dc.evidence_count DESC, dc.created_at DESC
        """,
        params,
    ).fetchall()
    return [
        {
            "candidate_id": r["candidate_id"],
            "kind": r["candidate_kind"],
            "title": r["proposed_title"],
            "body": r["proposed_body"],
            "area_key": r["target_area_key"],
            "similarity_score": float(r["similarity_score"]),
            "nearest_rel_path": r["nearest_rel_path"],
            "recommendation": r["recommendation"],
            "evidence_count": int(r["evidence_count"]),
            "state": r["state"],
            "promoted_rel_path": r["promoted_rel_path"],
            "created_at": r["created_at"],
        }
        for r in rows
    ]


def resolve_distill_candidate(
    store: co_store.CompanionStore,
    adapter: co_store.VaultAdapter,
    candidate_id: str,
    *,
    action: str,
    into_rel_path: str | None = None,
    now: dt.datetime | None = None,
) -> dict[str, Any]:
    ref_now = now or dt.datetime.now(dt.timezone.utc)
    now_iso = co_store.utc_now_iso(ref_now)
    row = store.conn.execute(
        """
        SELECT dc.*, n.rel_path AS nearest_rel_path
        FROM distill_candidates dc
        LEFT JOIN notes n ON n.note_id = dc.nearest_existing_id
        WHERE dc.candidate_id = ?
        """,
        (candidate_id,),
    ).fetchone()
    if row is None:
        raise co_store.BoundaryError(f"Distillation candidate not found: {candidate_id}")
    if str(row["state"]) != "staged":
        raise co_store.BoundaryError(f"Candidate {candidate_id} is already in state '{row['state']}'.")

    if action == "reject":
        with store.conn:
            store.conn.execute(
                "UPDATE distill_candidates SET state = 'rejected', reviewed_at = ? WHERE candidate_id = ?",
                (now_iso, candidate_id),
            )
        return {"candidate_id": candidate_id, "state": "rejected", "target_rel_path": None}

    if action not in {"approve", "merge"}:
        raise co_store.BoundaryError(f"Invalid distill action '{action}'; expected approve, merge, or reject.")

    prov_tag = f"*(Provenance: {candidate_id}" + (f", session {row['source_session_id']}" if row["source_session_id"] else "") + f", {now_iso[:10]})*"
    kind = str(row["candidate_kind"])
    slug = co_parser.slugify_heading(str(row["proposed_title"]))[:48] or candidate_id.lower()

    if action == "merge" or into_rel_path:
        dest_rel = (into_rel_path or row["nearest_rel_path"] or "").replace("\\", "/").lstrip("/")
        if not dest_rel:
            raise co_store.BoundaryError("Merge requires --into <rel_path> or a detected nearest existing note.")
        cur_txt, cur_sha = adapter.read_note_with_sha(dest_rel)
        addition = f"\n\n### {row['proposed_title']}\n{row['proposed_body']}\n{prov_tag}\n"
        adapter.replace_entire_note_locked(dest_rel, cur_sha, cur_txt.rstrip() + addition)
        new_state = "merged"
    else:
        folder = "rules" if kind == "rule" else "knowledge/concepts"
        dest_rel = f"{folder}/{slug}.md"
        if (store.vault_root / dest_rel).exists():
            dest_rel = f"{folder}/{slug}-{candidate_id[-4:].lower()}.md"
        fm = {
            "id": candidate_id,
            "kind": "fact" if kind == "concept" else "rule",
            "type": kind,
            "title": row["proposed_title"],
            "area": row["target_area_key"] or "",
            "created_at": now_iso,
        }
        body_md = f"# {row['proposed_title']}\n\n{row['proposed_body']}\n\n{prov_tag}\n"
        adapter.write_new_note(dest_rel, body_md, frontmatter=fm)
        new_state = "promoted"

    with store.conn:
        store.conn.execute(
            "UPDATE distill_candidates SET state = ?, promoted_rel_path = ?, reviewed_at = ? WHERE candidate_id = ?",
            (new_state, dest_rel, now_iso, candidate_id),
        )

    adapter.trigger_beyin_sync_if_bridged()
    store.sync_vault(now=ref_now)
    return {"candidate_id": candidate_id, "state": new_state, "target_rel_path": dest_rel}


# -----------------------------------------------------------------------------
# 12-POINT SYSTEM DOCTOR
# -----------------------------------------------------------------------------
def run_system_doctor(
    store: co_store.CompanionStore,
    adapter: co_store.VaultAdapter,
    *,
    now: dt.datetime | None = None,
) -> dict[str, Any]:
    ref_now = now or dt.datetime.now(dt.timezone.utc)
    lint_res = co_knowledge.run_vault_lint(store, now=ref_now)
    proj_diag = co_orders.compute_project_diagnostics(store, now=ref_now)

    quick_check_row = store.conn.execute("PRAGMA quick_check;").fetchone()
    sqlite_ok = bool(quick_check_row and str(quick_check_row[0]).lower() == "ok")

    comp_dir = co_store.discover_companion_dir(store.vault_root)
    scripts_dir = Path(__file__).resolve().parent
    pycache_Clean = not (scripts_dir / "__pycache__").exists()

    checks = [
        {
            "name": "vault_root_accessible",
            "status": "PASS" if store.vault_root.is_dir() else "FAIL",
            "detail": str(store.vault_root),
        },
        {
            "name": "state_isolated_outside_vault",
            "status": "PASS" if not co_store.is_within(store.state_dir, store.vault_root) else "FAIL",
            "detail": str(store.state_dir),
        },
        {
            "name": "sqlite_quick_check",
            "status": "PASS" if sqlite_ok else "FAIL",
            "detail": "ok" if sqlite_ok else "corrupt",
        },
        {
            "name": "fts5_search_engine",
            "status": "PASS" if store.has_fts5 else "WARN",
            "detail": "fts5_active" if store.has_fts5 else "python_bm25_fallback",
        },
        {
            "name": "backend_adapter_mode",
            "status": "PASS",
            "detail": adapter.mode,
        },
        {
            "name": "companion_directory_status",
            "status": "PASS" if comp_dir.is_dir() else "INFO",
            "detail": comp_dir.relative_to(store.vault_root).as_posix() if comp_dir.is_dir() else "created_on_first_session_end",
        },
        {
            "name": "bytecode_hygiene",
            "status": "PASS" if pycache_Clean else "INFO",
            "detail": "clean" if pycache_Clean else "pycache_present_from_external_compiler",
        },
        {
            "name": "task_dag_acyclicity",
            "status": "PASS" if lint_res["counts"]["dag_cycles"] == 0 else "FAIL",
            "detail": f"cycles={lint_res['counts']['dag_cycles']}",
        },
        {
            "name": "secret_redaction_gate",
            "status": "PASS" if lint_res["counts"]["secret_flagged_notes"] == 0 else "FAIL",
            "detail": f"flagged_notes={lint_res['counts']['secret_flagged_notes']}",
        },
        {
            "name": "wikilink_integrity",
            "status": "PASS" if lint_res["counts"]["broken_links"] == 0 else "WARN",
            "detail": f"broken_links={lint_res['counts']['broken_links']}",
        },
        {
            "name": "decision_ledger_health",
            "status": "PASS" if lint_res["counts"]["decision_alerts"] == 0 else "WARN",
            "detail": f"alerts={lint_res['counts']['decision_alerts']}",
        },
        {
            "name": "focus_wip_discipline",
            "status": "PASS" if proj_diag["focus_health"]["status"] == "FOCUSED" else "WARN",
            "detail": proj_diag["focus_health"]["status"],
        },
    ]

    has_fail = any(c["status"] == "FAIL" for c in checks)
    has_warn = any(c["status"] == "WARN" for c in checks)
    overall = "BLOCKED" if has_fail else ("HEALTHY_WITH_WARNINGS" if has_warn else "VERIFIED_HEALTHY")

    return {
        "overall_status": overall,
        "checks": checks,
        "lint_counts": lint_res["counts"],
        "focus_health": proj_diag["focus_health"],
    }
