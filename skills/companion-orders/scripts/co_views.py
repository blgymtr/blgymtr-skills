#!/usr/bin/env python3
"""Inbox Triage Router, Non-Destructive MOC Generator, JSON Canvas 1.0 Exporter, and Telemetry Stats."""
from __future__ import annotations

import sys

sys.dont_write_bytecode = True

import collections
import datetime as dt
import json
import re
from pathlib import Path
from typing import Any

import co_knowledge
import co_orders
import co_parser
import co_store

MOC_START_MARKER = "<!-- companion-orders:moc:start -->"
MOC_END_MARKER = "<!-- companion-orders:moc:end -->"


def run_inbox_triage(
    store: co_store.CompanionStore,
    *,
    now: dt.datetime | None = None,
) -> dict[str, Any]:
    ref_now = now or dt.datetime.now(dt.timezone.utc)
    if ref_now.tzinfo is None:
        ref_now = ref_now.replace(tzinfo=dt.timezone.utc)

    co_knowledge.compute_graph_metrics(store, now=ref_now)

    # Identify inbox / unsorted notes
    note_rows = store.conn.execute(
        """
        SELECT n.note_id, n.rel_path, n.title, n.note_type, n.project_key, n.area_key,
               n.shingles_json, n.word_count, COALESCE(gm.in_degree, 0) AS in_deg
        FROM notes n
        LEFT JOIN graph_metrics gm ON gm.note_id = n.note_id
        WHERE n.is_private = 0
        ORDER BY n.updated_at DESC
        """
    ).fetchall()

    inbox_notes: list[dict[str, Any]] = []
    organized_notes: list[dict[str, Any]] = []

    for r in note_rows:
        rel = str(r["rel_path"])
        parts = [co_parser.fold_text(p) for p in rel.split("/") if p]
        stem_f = co_parser.fold_text(Path(rel).stem)
        if stem_f in co_knowledge.META_EXEMPT_STEMS:
            continue
        is_explicit_inbox = any("inbox" in p or "capture" in p or "gelen" in p for p in parts[:-1])
        is_root_unlinked = len(parts) == 1 and int(r["in_deg"]) == 0 and not r["project_key"] and not r["area_key"]
        if is_explicit_inbox or is_root_unlinked:
            inbox_notes.append(dict(r))
        elif r["project_key"] or r["area_key"] or int(r["in_deg"]) > 0:
            organized_notes.append(dict(r))

    routed_items: list[dict[str, Any]] = []
    for inb in inbox_notes:
        nid = int(inb["note_id"])
        inb_shingles = frozenset(json.loads(inb["shingles_json"] or "[]"))
        bm25_hits = store.search_bm25(str(inb["title"]), limit=15, include_private=False)

        best_match: dict[str, Any] | None = None
        best_score = 0.0
        for org in organized_notes:
            oid = int(org["note_id"])
            if oid == nid:
                continue
            org_shingles = frozenset(json.loads(org["shingles_json"] or "[]"))
            j_sim = co_parser.exact_jaccard(inb_shingles, org_shingles)
            b_sim = bm25_hits.get(oid, 0.0)
            score = 0.60 * j_sim + 0.40 * b_sim
            if score > best_score:
                best_score = score
                best_match = org

        routed_items.append(
            {
                "rel_path": inb["rel_path"],
                "title": inb["title"],
                "word_count": int(inb["word_count"]),
                "suggested_project": best_match["project_key"] if best_match and best_score >= 0.08 else None,
                "suggested_area": best_match["area_key"] if best_match and best_score >= 0.08 else None,
                "suggested_hub_note": best_match["rel_path"] if best_match and best_score >= 0.08 else None,
                "routing_confidence": round(min(1.0, best_score * 1.5), 3),
            }
        )

    chronic_tasks = store.conn.execute(
        """
        SELECT t.task_id, t.clean_text, t.priority, t.defer_count, n.rel_path, t.line_no
        FROM tasks t
        JOIN notes n ON n.note_id = t.note_id
        WHERE t.state IN ('open', 'in_progress') AND t.defer_count >= 3 AND n.is_private = 0
        ORDER BY t.defer_count DESC
        """
    ).fetchall()

    stale_cutoff = co_store.utc_now_iso(ref_now - dt.timedelta(hours=24))
    stale_sessions = store.conn.execute(
        "SELECT session_id, agent_runtime, started_at, focus_project_key FROM sessions WHERE ended_at IS NULL AND started_at < ?",
        (stale_cutoff,),
    ).fetchall()

    staged_distills = co_lifecycle_staged_count(store)

    return {
        "counts": {
            "inbox_items": len(routed_items),
            "chronic_deferred_tasks": len(chronic_tasks),
            "stale_open_sessions": len(stale_sessions),
            "staged_distillations": staged_distills,
        },
        "inbox_routing": routed_items[:30],
        "chronic_deferrals": [dict(r) for r in chronic_tasks[:20]],
        "stale_sessions": [dict(r) for r in stale_sessions],
    }


def co_lifecycle_staged_count(store: co_store.CompanionStore) -> int:
    row = store.conn.execute("SELECT COUNT(*) AS cnt FROM distill_candidates WHERE state = 'staged'").fetchone()
    return int(row["cnt"]) if row else 0


def generate_moc_atlas(
    store: co_store.CompanionStore,
    adapter: co_store.VaultAdapter,
    *,
    scope: str = "all",
    write_note: bool = False,
    target_rel_path: str | None = None,
    now: dt.datetime | None = None,
) -> dict[str, Any]:
    ref_now = now or dt.datetime.now(dt.timezone.utc)
    now_iso = co_store.utc_now_iso(ref_now)
    co_knowledge.compute_graph_metrics(store, now=ref_now)

    clean_scope = scope.strip()
    where_sql = "WHERE n.is_private = 0"
    params: list[Any] = []
    title_label = "Vault Master Atlas"

    if clean_scope.lower() != "all":
        if clean_scope.isdigit():
            where_sql += " AND gm.cluster_id = ?"
            params.append(int(clean_scope))
            title_label = f"Cluster {clean_scope} Map of Content"
        else:
            slug = co_parser.slugify_heading(clean_scope)
            where_sql += " AND (n.project_key = ? OR n.area_key = ?)"
            params.extend([slug, slug])
            title_label = f"{clean_scope} Map of Content"

    hub_rows = store.conn.execute(
        f"""
        SELECT n.rel_path, n.title, n.note_type, COALESCE(gm.graph_score, 0.0) AS g_score,
               COALESCE(gm.in_degree, 0) AS in_deg
        FROM notes n
        LEFT JOIN graph_metrics gm ON gm.note_id = n.note_id
        {where_sql}
        ORDER BY g_score DESC, in_deg DESC, n.rel_path ASC
        LIMIT 25
        """,
        tuple(params),
    ).fetchall()

    slug_filter = None if clean_scope.lower() == "all" or clean_scope.isdigit() else co_parser.slugify_heading(clean_scope)
    orders_res = co_orders.rank_executive_orders(
        store,
        now=ref_now,
        project_filter=slug_filter,
        include_blocked=False,
        limit=8,
    )
    decisions = co_knowledge.list_decisions(store, status_filter="active", now=ref_now)
    if slug_filter:
        decisions = [d for d in decisions if d["project_key"] == slug_filter or d["area_key"] == slug_filter]

    blind_rows = store.conn.execute(
        """
        SELECT COALESCE(n.title, gm.phantom_title) AS title, n.rel_path, gm.in_degree, gm.blind_spot_score
        FROM graph_metrics gm
        LEFT JOIN notes n ON n.note_id = gm.note_id
        WHERE gm.blind_spot_score > 0 AND (n.is_private IS NULL OR n.is_private = 0)
        ORDER BY gm.blind_spot_score DESC
        LIMIT 6
        """
    ).fetchall()

    md_lines = [
        MOC_START_MARKER,
        f"*Auto-synthesized by `companion-orders` at {now_iso[:16]}Z — prose outside markers is preserved.*",
        "",
        "## Core Hubs & Notes",
    ]
    if hub_rows:
        for r in hub_rows:
            rel_no_ext = str(r["rel_path"])[:-3] if str(r["rel_path"]).endswith(".md") else str(r["rel_path"])
            md_lines.append(
                f"- [[{rel_no_ext}|{r['title']}]] (`{r['note_type']}`, score={float(r['g_score']):.2f}, backlinks={int(r['in_deg'])})"
            )
    else:
        md_lines.append("- *(No matching public notes in scope.)*")

    if decisions:
        md_lines.extend(["", "## Active Decisions (ADRs)"])
        for d in decisions[:8]:
            md_lines.append(f"- **{d['decision_id']}** — {d['title']}: *{d['chosen_option']}* (review: {d['review_at'] or 'n/a'})")

    if orders_res["orders"]:
        md_lines.extend(["", "## Top Open Orders"])
        for o in orders_res["orders"][:6]:
            md_lines.append(f"- [{o['priority_raw']} | score={o['score']}] {o['text']} (`{o['task_id']}`)")

    if blind_rows:
        md_lines.extend(["", "## Structural Blind Spots (High-Leverage Missing/Thin Concepts)"])
        for b in blind_rows:
            status_lbl = "missing" if b["rel_path"] is None else f"stub:{b['rel_path']}"
            md_lines.append(f"- [[{b['title']}]] ({status_lbl}, refs={int(b['in_degree'])}, score={float(b['blind_spot_score']):.2f})")

    md_lines.append(MOC_END_MARKER)
    generated_block = "\n".join(md_lines)

    written_path: str | None = None
    if write_note:
        slug_name = "vault-atlas" if clean_scope.lower() == "all" else co_parser.slugify_heading(clean_scope)
        dest_rel = (target_rel_path or f"moc/{slug_name}-moc.md").replace("\\", "/").lstrip("/")
        dest_full = store.vault_root / dest_rel
        if dest_full.exists():
            cur_text, cur_sha = adapter.read_note_with_sha(dest_rel)
            if MOC_START_MARKER in cur_text and MOC_END_MARKER in cur_text:
                pattern = re.compile(
                    re.escape(MOC_START_MARKER) + r".*?" + re.escape(MOC_END_MARKER),
                    re.DOTALL,
                )
                updated_text = pattern.sub(lambda _: generated_block, cur_text, count=1)
            else:
                sep = "\n\n" if not cur_text.endswith("\n") else "\n"
                updated_text = f"{cur_text}{sep}{generated_block}\n"
            adapter.replace_entire_note_locked(dest_rel, cur_sha, updated_text)
        else:
            doc_text = f"# {title_label}\n\n{generated_block}\n"
            adapter.write_new_note(dest_rel, doc_text)
        adapter.trigger_beyin_sync_if_bridged()
        store.sync_vault(now=ref_now)
        written_path = dest_rel

    return {
        "scope": clean_scope,
        "hub_count": len(hub_rows),
        "written_rel_path": written_path,
        "markdown": generated_block,
    }


def build_obsidian_canvas(
    store: co_store.CompanionStore,
    adapter: co_store.VaultAdapter,
    *,
    vault_canvas_rel: str | None = None,
    now: dt.datetime | None = None,
) -> dict[str, Any]:
    """Build JSON Canvas 1.0 visual Executive Command Board."""
    ref_now = now or dt.datetime.now(dt.timezone.utc)
    co_knowledge.compute_graph_metrics(store, now=ref_now)

    ranked = co_orders.rank_executive_orders(store, now=ref_now, include_blocked=True, limit=10)
    decisions = co_knowledge.list_decisions(store, status_filter="active", now=ref_now)
    alerts = co_knowledge.scan_decision_alerts(store, now=ref_now)
    alert_by_dec = {a["decision_id"]: a for a in alerts}
    graph_ov = co_knowledge.get_graph_overview(store, top_n=6)

    nodes: list[dict[str, Any]] = []
    edges: list[dict[str, Any]] = []

    diag_colors = {
        "FLOWING": "4",             # green
        "STEADY": "3",              # yellow
        "BIKESHEDDING": "1",        # red
        "SCOPE_CREEP": "2",         # orange
        "NEGLECTED_COMMITMENT": "1",# red
        "BLOCKED": "1",
        "IDLE": "0",
    }

    # Column 1: Projects (x = 0)
    proj_node_ids: dict[str, str] = {}
    for idx, p in enumerate(ranked["project_states"][:8]):
        nid = f"proj-{p['project_key']}"
        proj_node_ids[p["project_key"]] = nid
        txt = (
            f"### Project: {p['project_key']}\n"
            f"- **Status:** `{p['diagnosis']}`\n"
            f"- **Momentum:** {p['momentum']:.2f} | **Staleness:** {p['staleness']:.2f}\n"
            f"- **Open Tasks:** {p['open_tasks']} (P0/P1: {p['high_prio_open']})"
        )
        nodes.append(
            {
                "id": nid,
                "type": "text",
                "x": 0,
                "y": idx * 170,
                "width": 340,
                "height": 140,
                "color": diag_colors.get(p["diagnosis"], "0"),
                "text": txt,
            }
        )

    # Column 2: Executive Orders & Dependency DAG (x = 430)
    order_node_ids: dict[str, str] = {}
    for idx, o in enumerate(ranked["orders"][:8]):
        nid = f"ord-{o['task_id']}"
        order_node_ids[o["task_id"]] = nid
        color = "1" if "BLOCKED" in o["flags"] else ("2" if o["priority_raw"] == "P0" else "5")
        flags_str = f"\n- **Flags:** `{', '.join(o['flags'])}`" if o["flags"] else ""
        txt = (
            f"### [{o['priority_raw']}] {o['text']}\n"
            f"- **Order Score:** {o['score']} (`{o['task_id']}`)\n"
            f"- **Source:** `{o['source']['rel_path']}:L{o['source']['line_no']}`{flags_str}"
        )
        nodes.append(
            {
                "id": nid,
                "type": "text",
                "x": 430,
                "y": idx * 170,
                "width": 380,
                "height": 140,
                "color": color,
                "text": txt,
            }
        )
        if o["project_key"] and o["project_key"] in proj_node_ids:
            edges.append(
                {
                    "id": f"edge-p-{o['task_id']}",
                    "fromNode": proj_node_ids[o["project_key"]],
                    "fromSide": "right",
                    "toNode": nid,
                    "toSide": "left",
                }
            )

    for o in ranked["orders"][:8]:
        dst_nid = order_node_ids.get(o["task_id"])
        for blk_id in o["open_blockers"]:
            src_nid = order_node_ids.get(blk_id)
            if src_nid and dst_nid:
                edges.append(
                    {
                        "id": f"edge-dep-{blk_id}-{o['task_id']}",
                        "fromNode": src_nid,
                        "fromSide": "bottom",
                        "toNode": dst_nid,
                        "toSide": "top",
                        "label": "blocks",
                    }
                )

    # Column 3: Bi-Temporal Decisions (x = 900)
    for idx, d in enumerate(decisions[:6]):
        al = alert_by_dec.get(d["decision_id"])
        color = "1" if al else "4"
        alert_line = f"\n- **ALERT:** `{al['alert_type']}`" if al else ""
        txt = (
            f"### {d['decision_id']}: {d['title']}\n"
            f"- **Chosen:** {d['chosen_option']}\n"
            f"- **Review At:** {d['review_at'] or 'n/a'}{alert_line}"
        )
        nodes.append(
            {
                "id": f"adr-{d['decision_id']}",
                "type": "text",
                "x": 900,
                "y": idx * 170,
                "width": 360,
                "height": 140,
                "color": color,
                "text": txt,
            }
        )

    # Column 4: Blind Spots (x = 1340)
    for idx, bs in enumerate(graph_ov["blind_spots"][:6]):
        txt = (
            f"### Blind Spot: [[{bs['title']}]]\n"
            f"- **Inbound Refs:** {bs['in_degree']} | **Words:** {bs['word_count']}\n"
            f"- **Leverage Score:** {bs['blind_spot_score']}"
        )
        nodes.append(
            {
                "id": f"bs-{idx}",
                "type": "text",
                "x": 1340,
                "y": idx * 155,
                "width": 330,
                "height": 125,
                "color": "6",
                "text": txt,
            }
        )

    canvas_obj = {"nodes": nodes, "edges": edges}
    written_rel: str | None = None
    if vault_canvas_rel:
        clean_rel = vault_canvas_rel.replace("\\", "/").lstrip("/")
        if not clean_rel.lower().endswith(".canvas"):
            clean_rel += ".canvas"
        serialized = json.dumps(canvas_obj, indent=2, ensure_ascii=False) + "\n"
        full_dest = store.vault_root / clean_rel
        if full_dest.exists():
            _, sha = adapter.read_note_with_sha(clean_rel)
            adapter.replace_entire_note_locked(clean_rel, sha, serialized)
        else:
            adapter.write_new_note(clean_rel, serialized)
        written_rel = clean_rel

    return {
        "node_count": len(nodes),
        "edge_count": len(edges),
        "written_canvas_rel_path": written_rel,
        "canvas": canvas_obj,
    }


def compute_telemetry_stats(
    store: co_store.CompanionStore,
    *,
    window_days: int = 14,
    now: dt.datetime | None = None,
) -> dict[str, Any]:
    ref_now = now or dt.datetime.now(dt.timezone.utc)
    if ref_now.tzinfo is None:
        ref_now = ref_now.replace(tzinfo=dt.timezone.utc)
    cutoff_iso = co_store.utc_now_iso(ref_now - dt.timedelta(days=max(1, window_days)))

    co_knowledge.compute_graph_metrics(store, now=ref_now)

    # 1. Session Say-Do Ratio
    sess_rows = store.conn.execute(
        "SELECT committed_order_ids, completed_order_ids FROM sessions WHERE ended_at IS NOT NULL AND started_at >= ?",
        (cutoff_iso,),
    ).fetchall()
    tot_committed = 0
    tot_completed_committed = 0
    for sr in sess_rows:
        cm = json.loads(sr["committed_order_ids"] or "[]")
        cp = json.loads(sr["completed_order_ids"] or "[]")
        tot_committed += len(cm)
        tot_completed_committed += len(cp)
    say_do_ratio = round(tot_completed_committed / tot_committed, 3) if tot_committed > 0 else None

    # 2. Task Velocity & Priority Distribution
    created_cnt = int(
        store.conn.execute("SELECT COUNT(*) FROM tasks WHERE first_seen_at >= ?", (cutoff_iso,)).fetchone()[0]
    )
    completed_cnt = int(
        store.conn.execute(
            "SELECT COUNT(*) FROM tasks WHERE state = 'done' AND completed_at IS NOT NULL AND completed_at >= ?",
            (cutoff_iso,),
        ).fetchone()[0]
    )
    open_by_prio: dict[str, int] = {"P0": 0, "P1": 0, "P2": 0, "P3": 0}
    for r in store.conn.execute(
        "SELECT priority, COUNT(*) AS cnt FROM tasks WHERE state IN ('open', 'in_progress', 'blocked') GROUP BY priority"
    ).fetchall():
        p = str(r["priority"])
        if p in open_by_prio:
            open_by_prio[p] = int(r["cnt"])

    # 3. Decision Ledger Health
    dec_counts: dict[str, int] = collections.Counter()
    for r in store.conn.execute(
        "SELECT status, COUNT(*) AS cnt FROM decision_revisions WHERE superseded_at IS NULL GROUP BY status"
    ).fetchall():
        dec_counts[str(r["status"])] = int(r["cnt"])
    alerts = co_knowledge.scan_decision_alerts(store, now=ref_now)

    # 4. Graph Connectivity
    pub_notes = int(store.conn.execute("SELECT COUNT(*) FROM notes WHERE is_private = 0").fetchone()[0])
    total_links = int(store.conn.execute("SELECT COUNT(*) FROM links").fetchone()[0])
    resolved_links = int(store.conn.execute("SELECT COUNT(*) FROM links WHERE dst_note_id IS NOT NULL").fetchone()[0])
    orphan_cnt = int(
        store.conn.execute(
            """
            SELECT COUNT(*) FROM graph_metrics gm
            JOIN notes n ON n.note_id = gm.note_id
            WHERE gm.in_degree = 0 AND gm.out_degree = 0 AND n.is_private = 0
            """
        ).fetchone()[0]
    )

    return {
        "window_days": window_days,
        "sessions": {
            "closed_sessions": len(sess_rows),
            "committed_orders": tot_committed,
            "completed_committed_orders": tot_completed_committed,
            "say_do_ratio": say_do_ratio,
        },
        "tasks": {
            "created_in_window": created_cnt,
            "completed_in_window": completed_cnt,
            "net_burn": completed_cnt - created_cnt,
            "open_by_priority": open_by_prio,
        },
        "decisions": {
            "by_status": dict(dec_counts),
            "open_alerts": len(alerts),
        },
        "graph": {
            "public_notes": pub_notes,
            "total_wikilinks": total_links,
            "link_resolution_ratio": round(resolved_links / total_links, 3) if total_links > 0 else 1.0,
            "connected_note_ratio": round(1.0 - (orphan_cnt / max(1, pub_notes)), 3) if pub_notes > 0 else 1.0,
        },
    }
