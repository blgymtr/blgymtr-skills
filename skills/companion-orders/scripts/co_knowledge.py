#!/usr/bin/env python3
"""Knowledge Graph Intelligence, Bi-Temporal ADR Decision Ledger, Vault Linter, and Spaced Resurfacing."""
from __future__ import annotations

import sys

sys.dont_write_bytecode = True

import collections
import datetime as dt
import difflib
import json
import math
import re
from pathlib import Path
from typing import Any

import co_orders
import co_parser
import co_store

NEGATION_OR_REVERSAL_TERMS: frozenset[str] = frozenset(
    {
        "never",
        "avoid",
        "deprecated",
        "abandon",
        "abandoned",
        "reject",
        "rejected",
        "falsified",
        "failed",
        "exceeded",
        "violated",
        "broken",
        "replace",
        "replaced",
        "iptal",
        "vazgec",
        "vazgecil",
        "yasak",
        "asla",
        "terk",
        "basarisiz",
        "asti",
        "ihlal",
        "reddedil",
    }
)

META_EXEMPT_STEMS: frozenset[str] = frozenset(
    {
        "agents",
        "claude",
        "readme",
        "license",
        "security",
        "core",
        "soul",
        "kurallar",
        "rules",
        "last-session",
        "threads",
        "journal",
        "index",
    }
)


def _parse_relative_days(spec: str | None, base_date: dt.date) -> str | None:
    if not spec:
        return None
    s = spec.strip()
    m_rel = re.fullmatch(r"\+?(\d+)\s*d(?:ays?)?", s, re.IGNORECASE)
    if m_rel:
        return (base_date + dt.timedelta(days=int(m_rel.group(1)))).isoformat()
    parsed = co_store.parse_iso_date(s)
    if parsed:
        return parsed.isoformat()
    raise co_store.BoundaryError(f"Invalid review date '{spec}'; expected YYYY-MM-DD or <N>d (e.g. 30d).")


def compute_graph_metrics(
    store: co_store.CompanionStore,
    *,
    now: dt.datetime | None = None,
) -> dict[str, Any]:
    now_iso = co_store.utc_now_iso(now)
    min_words = int(store.config.get("min_concept_words", 120))

    note_rows = store.conn.execute(
        "SELECT note_id, rel_path, title, word_count, is_private FROM notes"
    ).fetchall()
    link_rows = store.conn.execute(
        "SELECT src_note_id, dst_note_id, raw_target, edge_weight FROM links"
    ).fetchall()

    nodes: dict[str, dict[str, Any]] = {}
    for r in note_rows:
        nid = int(r["note_id"])
        key = f"note:{nid}"
        nodes[key] = {
            "node_key": key,
            "note_id": nid,
            "phantom_title": None,
            "title": str(r["title"]),
            "rel_path": str(r["rel_path"]),
            "word_count": int(r["word_count"]),
            "is_private": int(r["is_private"]),
        }

    out_edges: dict[str, dict[str, float]] = collections.defaultdict(lambda: collections.defaultdict(float))
    in_edges: dict[str, dict[str, float]] = collections.defaultdict(lambda: collections.defaultdict(float))
    undirected: dict[str, dict[str, float]] = collections.defaultdict(lambda: collections.defaultdict(float))

    for lr in link_rows:
        src_key = f"note:{int(lr['src_note_id'])}"
        if src_key not in nodes:
            continue
        if lr["dst_note_id"] is not None:
            dst_key = f"note:{int(lr['dst_note_id'])}"
        else:
            raw_t = co_parser.fold_text(str(lr["raw_target"]).strip())
            if not raw_t:
                continue
            dst_key = f"phantom:{raw_t}"
            if dst_key not in nodes:
                nodes[dst_key] = {
                    "node_key": dst_key,
                    "note_id": None,
                    "phantom_title": str(lr["raw_target"]).strip(),
                    "title": str(lr["raw_target"]).strip(),
                    "rel_path": None,
                    "word_count": 0,
                    "is_private": 0,
                }
        if src_key == dst_key:
            continue
        w = float(lr["edge_weight"])
        out_edges[src_key][dst_key] += w
        in_edges[dst_key][src_key] += w
        undirected[src_key][dst_key] += w
        undirected[dst_key][src_key] += w

    all_keys = sorted(nodes.keys())
    n_nodes = len(all_keys)
    if n_nodes == 0:
        with store.conn:
            store.conn.execute("DELETE FROM graph_metrics")
        return {"node_count": 0, "edge_count": 0, "cluster_count": 0}

    # 1. Weighted PageRank with dangling mass redistribution
    damping = 0.85
    pr: dict[str, float] = {k: 1.0 / n_nodes for k in all_keys}
    out_weight_sum = {k: sum(out_edges[k].values()) for k in all_keys}

    for _ in range(30):
        dangling_sum = sum(pr[k] for k in all_keys if out_weight_sum[k] == 0.0)
        base_val = (1.0 - damping + damping * dangling_sum) / n_nodes
        next_pr: dict[str, float] = {}
        for k in all_keys:
            acc = 0.0
            for src_k, w in in_edges.get(k, {}).items():
                acc += pr[src_k] * (w / out_weight_sum[src_k])
            next_pr[k] = base_val + damping * acc
        diff = sum(abs(next_pr[k] - pr[k]) for k in all_keys)
        pr = next_pr
        if diff < 1e-7:
            break

    # 2. Weighted HITS (Authority & Hub)
    auth: dict[str, float] = {k: 1.0 for k in all_keys}
    hub: dict[str, float] = {k: 1.0 for k in all_keys}
    for _ in range(25):
        next_auth = {
            k: sum(hub[src_k] * w for src_k, w in in_edges.get(k, {}).items()) for k in all_keys
        }
        norm_a = math.sqrt(sum(v * v for v in next_auth.values())) or 1.0
        auth = {k: v / norm_a for k, v in next_auth.items()}

        next_hub = {
            k: sum(auth[dst_k] * w for dst_k, w in out_edges.get(k, {}).items()) for k in all_keys
        }
        norm_h = math.sqrt(sum(v * v for v in next_hub.values())) or 1.0
        hub = {k: v / norm_h for k, v in next_hub.items()}

    # 3. Deterministic Weighted Label Propagation for emergent clusters
    labels: dict[str, int] = {k: idx for idx, k in enumerate(all_keys)}
    order_by_deg = sorted(all_keys, key=lambda k: (len(undirected[k]), k), reverse=True)
    for _ in range(15):
        changed = False
        for k in order_by_deg:
            nbrs = undirected.get(k)
            if not nbrs:
                continue
            scores_by_lbl: dict[int, float] = collections.defaultdict(float)
            for nb, w in nbrs.items():
                scores_by_lbl[labels[nb]] += w
            # Tie-break toward smallest integer label for determinism
            best_lbl = sorted(scores_by_lbl.items(), key=lambda kv: (-kv[1], kv[0]))[0][0]
            if best_lbl != labels[k]:
                labels[k] = best_lbl
                changed = True
        if not changed:
            break

    # Compact cluster IDs 1..C
    unique_lbls = sorted(set(labels.values()))
    lbl_remap = {old: idx + 1 for idx, old in enumerate(unique_lbls)}
    clusters = {k: lbl_remap[labels[k]] for k in all_keys}

    max_pr = max(pr.values()) or 1.0
    max_auth = max(auth.values()) or 1.0
    max_hub = max(hub.values()) or 1.0

    with store.conn:
        store.conn.execute("DELETE FROM graph_metrics")
        for k in all_keys:
            meta = nodes[k]
            in_deg = len(in_edges.get(k, {}))
            out_deg = len(out_edges.get(k, {}))
            nbr_clusters = {clusters[nb] for nb in undirected.get(k, {})}
            bridge = 1.0 - (1.0 / max(1, len(nbr_clusters))) if nbr_clusters else 0.0

            pr_hat = pr[k] / max_pr
            auth_hat = auth[k] / max_auth
            hub_hat = hub[k] / max_hub
            g_score = 0.45 * pr_hat + 0.30 * auth_hat + 0.15 * hub_hat + 0.10 * bridge

            in_clusters = {clusters[src_k] for src_k in in_edges.get(k, {})}
            wc = int(meta["word_count"])
            thin_factor = max(0.0, 1.0 - (wc / float(max(1, min_words))))
            if in_deg >= 1 and thin_factor > 0.0 and meta["is_private"] == 0:
                stem_check = co_parser.fold_text(Path(meta["rel_path"]).stem) if meta["rel_path"] else ""
                if stem_check in META_EXEMPT_STEMS:
                    blind_score = 0.0
                else:
                    blind_score = (
                        math.log(1.0 + in_deg)
                        * (1.0 + 0.5 * len(in_clusters))
                        * (1.0 + 2.0 * auth_hat)
                        * thin_factor
                    )
            else:
                blind_score = 0.0

            store.conn.execute(
                """
                INSERT INTO graph_metrics(
                    node_key, note_id, phantom_title, in_degree, out_degree,
                    pagerank, authority_score, hub_score, bridge_score, graph_score,
                    cluster_id, blind_spot_score, computed_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    k,
                    meta["note_id"],
                    meta["phantom_title"],
                    in_deg,
                    out_deg,
                    round(pr[k], 6),
                    round(auth_hat, 4),
                    round(hub_hat, 4),
                    round(bridge, 4),
                    round(g_score, 4),
                    clusters[k],
                    round(blind_score, 4),
                    now_iso,
                ),
            )

    edge_count = sum(len(dsts) for dsts in out_edges.values())
    return {
        "node_count": n_nodes,
        "edge_count": edge_count,
        "cluster_count": len(unique_lbls),
    }


def get_graph_overview(store: co_store.CompanionStore, *, top_n: int = 12, cluster_filter: int | None = None) -> dict[str, Any]:
    summary = compute_graph_metrics(store)
    where_clause = "WHERE (n.is_private IS NULL OR n.is_private = 0)"
    params: list[Any] = []
    if cluster_filter is not None:
        where_clause += " AND gm.cluster_id = ?"
        params.append(cluster_filter)

    rows = store.conn.execute(
        f"""
        SELECT gm.*, n.rel_path, n.title, n.note_type, n.word_count
        FROM graph_metrics gm
        LEFT JOIN notes n ON n.note_id = gm.note_id
        {where_clause}
        ORDER BY gm.graph_score DESC, gm.in_degree DESC
        LIMIT ?
        """,
        (*params, top_n),
    ).fetchall()

    top_nodes = [
        {
            "node_key": r["node_key"],
            "rel_path": r["rel_path"],
            "title": r["title"] or r["phantom_title"],
            "is_phantom": r["note_id"] is None,
            "in_degree": int(r["in_degree"]),
            "out_degree": int(r["out_degree"]),
            "graph_score": float(r["graph_score"]),
            "pagerank": float(r["pagerank"]),
            "authority_score": float(r["authority_score"]),
            "hub_score": float(r["hub_score"]),
            "bridge_score": float(r["bridge_score"]),
            "cluster_id": int(r["cluster_id"]),
        }
        for r in rows
    ]

    cluster_rows = store.conn.execute(
        """
        SELECT gm.cluster_id, COUNT(*) AS member_count,
               MAX(gm.graph_score) AS peak_score
        FROM graph_metrics gm
        LEFT JOIN notes n ON n.note_id = gm.note_id
        WHERE (n.is_private IS NULL OR n.is_private = 0)
        GROUP BY gm.cluster_id
        HAVING COUNT(*) >= 2
        ORDER BY member_count DESC, peak_score DESC
        LIMIT 15
        """
    ).fetchall()

    clusters_info: list[dict[str, Any]] = []
    for cr in cluster_rows:
        cid = int(cr["cluster_id"])
        hub_row = store.conn.execute(
            """
            SELECT COALESCE(n.title, gm.phantom_title) AS lead_title, n.rel_path
            FROM graph_metrics gm
            LEFT JOIN notes n ON n.note_id = gm.note_id
            WHERE gm.cluster_id = ?
            ORDER BY gm.graph_score DESC
            LIMIT 1
            """,
            (cid,),
        ).fetchone()
        clusters_info.append(
            {
                "cluster_id": cid,
                "member_count": int(cr["member_count"]),
                "lead_hub_title": hub_row["lead_title"] if hub_row else f"Cluster {cid}",
                "lead_rel_path": hub_row["rel_path"] if hub_row else None,
            }
        )

    blind_rows = store.conn.execute(
        """
        SELECT gm.node_key, COALESCE(n.title, gm.phantom_title) AS title, n.rel_path,
               gm.in_degree, COALESCE(n.word_count, 0) AS word_count, gm.blind_spot_score
        FROM graph_metrics gm
        LEFT JOIN notes n ON n.note_id = gm.note_id
        WHERE gm.blind_spot_score > 0 AND (n.is_private IS NULL OR n.is_private = 0)
        ORDER BY gm.blind_spot_score DESC
        LIMIT 10
        """
    ).fetchall()

    return {
        "summary": summary,
        "clusters": clusters_info,
        "top_nodes": top_nodes,
        "blind_spots": [dict(r) for r in blind_rows],
    }


def get_graph_neighbors(store: co_store.CompanionStore, target: str) -> dict[str, Any]:
    clean = target.strip().replace("\\", "/")
    row = store.conn.execute(
        "SELECT note_id, note_uid, rel_path, title, is_private FROM notes WHERE rel_path = ? OR note_uid = ? OR LOWER(title) = LOWER(?)",
        (clean, clean, clean),
    ).fetchone()
    if row is None and not clean.lower().endswith(".md"):
        row = store.conn.execute(
            "SELECT note_id, note_uid, rel_path, title, is_private FROM notes WHERE LOWER(rel_path) LIKE ?",
            (f"%/{clean.lower()}.md",),
        ).fetchone()
        if row is None:
            row = store.conn.execute(
                "SELECT note_id, note_uid, rel_path, title, is_private FROM notes WHERE LOWER(rel_path) = ?",
                (f"{clean.lower()}.md",),
            ).fetchone()

    if row is None:
        raise co_store.BoundaryError(f"Note not found in vault index: {target}")
    if int(row["is_private"]) == 1:
        raise co_store.BoundaryError(f"Refusing to expose graph context of private note: {row['rel_path']}")

    nid = int(row["note_id"])
    outbound = store.conn.execute(
        """
        SELECT l.raw_target, l.context_type, l.line_no, l.snippet, n.rel_path AS dst_path, n.is_private AS dst_priv
        FROM links l
        LEFT JOIN notes n ON n.note_id = l.dst_note_id
        WHERE l.src_note_id = ?
        ORDER BY l.line_no ASC
        """,
        (nid,),
    ).fetchall()

    inbound = store.conn.execute(
        """
        SELECT s.rel_path AS src_path, s.title AS src_title, l.context_type, l.line_no, l.snippet
        FROM links l
        JOIN notes s ON s.note_id = l.src_note_id
        WHERE l.dst_note_id = ? AND s.is_private = 0
        ORDER BY s.rel_path ASC, l.line_no ASC
        """,
        (nid,),
    ).fetchall()

    ppr = personalized_pagerank_2hop(store, [nid])
    ppr.pop(nid, None)
    second_hop: list[dict[str, Any]] = []
    for cand_id, sc in sorted(ppr.items(), key=lambda kv: kv[1], reverse=True)[:8]:
        nr = store.conn.execute(
            "SELECT rel_path, title, is_private FROM notes WHERE note_id = ?", (cand_id,)
        ).fetchone()
        if nr and int(nr["is_private"]) == 0:
            second_hop.append({"rel_path": nr["rel_path"], "title": nr["title"], "proximity_score": round(sc, 4)})

    return {
        "note": {"note_uid": row["note_uid"], "rel_path": row["rel_path"], "title": row["title"]},
        "inbound_backlinks": [dict(r) for r in inbound],
        "outbound_links": [
            {
                "raw_target": r["raw_target"],
                "resolved_rel_path": None if r["dst_priv"] else r["dst_path"],
                "context_type": r["context_type"],
                "line_no": int(r["line_no"]),
                "snippet": r["snippet"],
            }
            for r in outbound
        ],
        "proximity_neighbors": second_hop,
    }


def personalized_pagerank_2hop(store: co_store.CompanionStore, seed_note_ids: list[int]) -> dict[int, float]:
    if not seed_note_ids:
        return {}
    links = store.conn.execute(
        "SELECT src_note_id, dst_note_id, edge_weight FROM links WHERE dst_note_id IS NOT NULL"
    ).fetchall()
    nbrs: dict[int, dict[int, float]] = collections.defaultdict(lambda: collections.defaultdict(float))
    for r in links:
        u, v, w = int(r["src_note_id"]), int(r["dst_note_id"]), float(r["edge_weight"])
        if u != v:
            nbrs[u][v] += w
            nbrs[v][u] += w * 0.85

    scores: dict[int, float] = collections.defaultdict(float)
    inv_seed = 1.0 / len(seed_note_ids)
    for sid in seed_note_ids:
        scores[sid] += inv_seed

    # Two damped random-walk steps from seeds
    for decay in (0.60, 0.36):
        next_step: dict[int, float] = collections.defaultdict(float)
        for u, mass in list(scores.items()):
            adj = nbrs.get(u)
            if not adj:
                continue
            tot_w = sum(adj.values()) or 1.0
            for v, w in adj.items():
                next_step[v] += mass * decay * (w / tot_w)
        for v, add_m in next_step.items():
            scores[v] += add_m

    max_v = max(scores.values()) if scores else 1.0
    return {nid: val / max_v for nid, val in scores.items() if val > 0}


# -----------------------------------------------------------------------------
# BI-TEMPORAL ADR DECISION LEDGER & CONTRADICTION RADAR
# -----------------------------------------------------------------------------
def _allocate_decision_id(store: co_store.CompanionStore, year: int) -> str:
    prefix = f"ADR-{year}-"
    rows = store.conn.execute(
        "SELECT DISTINCT decision_id FROM decision_revisions WHERE decision_id LIKE ?",
        (f"{prefix}%",),
    ).fetchall()
    max_seq = 0
    for r in rows:
        tail = str(r["decision_id"])[len(prefix) :]
        if tail.isdigit():
            max_seq = max(max_seq, int(tail))
    return f"{prefix}{max_seq + 1:04d}"


def create_decision(
    store: co_store.CompanionStore,
    adapter: co_store.VaultAdapter,
    *,
    title: str,
    context_summary: str,
    options: list[str],
    chosen_option: str,
    rationale: str,
    falsification_criteria: str,
    assumptions: list[str] | None = None,
    watch_terms: list[str] | None = None,
    review_in: str | None = "30d",
    impact_tier: str = "medium",
    area_key: str | None = None,
    project_key: str | None = None,
    confidence: float = 0.75,
    write_note: bool = True,
    decision_id: str | None = None,
    now: dt.datetime | None = None,
) -> dict[str, Any]:
    ref_now = now or dt.datetime.now(dt.timezone.utc)
    if ref_now.tzinfo is None:
        ref_now = ref_now.replace(tzinfo=dt.timezone.utc)
    now_iso = co_store.utc_now_iso(ref_now)
    today = ref_now.date()

    if not title.strip() or not chosen_option.strip() or not falsification_criteria.strip():
        raise co_store.BoundaryError("Decision requires non-empty title, chosen_option, and falsification_criteria.")

    dec_id = decision_id or _allocate_decision_id(store, today.year)
    existing = store.conn.execute(
        "SELECT 1 FROM decision_revisions WHERE decision_id = ?", (dec_id,)
    ).fetchone()
    if existing is not None:
        raise co_store.BoundaryError(f"Decision ID already exists: {dec_id}; use 'decision review' to supersede/revise.")

    review_date = _parse_relative_days(review_in, today)
    clean_proj = co_parser.slugify_heading(project_key) if project_key else None
    clean_area = co_parser.slugify_heading(area_key) if area_key else None
    clean_opts = [o.strip() for o in options if o.strip()] or [chosen_option.strip()]
    clean_assump = [a.strip() for a in (assumptions or []) if a.strip()]

    auto_watch = watch_terms or []
    if not auto_watch:
        auto_watch = co_parser.tokenize_for_search(f"{title} {chosen_option}")[:8]

    rel_path: str | None = None
    note_id: int | None = None

    if write_note:
        slug = co_parser.slugify_heading(title)[:48] or "decision"
        rel_path = f"decisions/{dec_id.lower()}-{slug}.md"
        fm = {
            "id": dec_id,
            "decision_id": dec_id,
            "kind": "fact",
            "type": "decision",
            "title": title.strip(),
            "decision_status": "active",
            "impact": impact_tier,
            "project": clean_proj or "",
            "area": clean_area or "",
            "chosen": chosen_option.strip(),
            "options": clean_opts,
            "falsification_criteria": falsification_criteria.strip(),
            "watch_terms": auto_watch,
            "confidence": round(max(0.0, min(1.0, confidence)), 2),
            "review_at": review_date or "",
        }
        opts_md = "\n".join(f"- {o}" for o in clean_opts)
        assump_md = "\n".join(f"- {a}" for a in clean_assump) if clean_assump else "- None explicitly recorded."
        body_md = (
            f"# {dec_id}: {title.strip()}\n\n"
            f"## Context\n{context_summary.strip()}\n\n"
            f"## Considered Options\n{opts_md}\n\n"
            f"## Decision & Rationale\n**Chosen:** {chosen_option.strip()}\n\n{rationale.strip()}\n\n"
            f"## Assumptions\n{assump_md}\n\n"
            f"## Falsification Criteria\n{falsification_criteria.strip()}\n"
        )
        adapter.write_new_note(rel_path, body_md, frontmatter=fm)
        adapter.trigger_beyin_sync_if_bridged()
        store.sync_vault(now=ref_now)
        nrow = store.conn.execute("SELECT note_id FROM notes WHERE rel_path = ?", (rel_path,)).fetchone()
        if nrow:
            note_id = int(nrow["note_id"])

    # Ensure revision 1 is recorded with full structured metadata
    with store.conn:
        store.conn.execute("DELETE FROM decision_revisions WHERE decision_id = ? AND version_no = 1", (dec_id,))
        store.conn.execute(
            """
            INSERT INTO decision_revisions(
                decision_id, version_no, note_id, title, status, impact_tier,
                area_key, project_key, context_summary, options_json, chosen_option,
                rationale, assumptions_json, falsification_criteria, watch_terms_json,
                confidence, valid_from, review_at, recorded_at
            ) VALUES (?, 1, ?, ?, 'active', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                dec_id,
                note_id,
                title.strip(),
                impact_tier,
                clean_area,
                clean_proj,
                context_summary.strip(),
                json.dumps(clean_opts, ensure_ascii=False),
                chosen_option.strip(),
                rationale.strip(),
                json.dumps(clean_assump, ensure_ascii=False),
                falsification_criteria.strip(),
                json.dumps(auto_watch, ensure_ascii=False),
                round(max(0.0, min(1.0, confidence)), 2),
                today.isoformat(),
                review_date,
                now_iso,
            ),
        )
        if clean_proj:
            store.conn.execute(
                "INSERT INTO project_events(project_key, event_type, ref_id, occurred_at) VALUES (?, 'decision_logged', ?, ?)",
                (clean_proj, dec_id, now_iso),
            )

    return {
        "decision_id": dec_id,
        "version_no": 1,
        "status": "active",
        "chosen_option": chosen_option.strip(),
        "review_at": review_date,
        "rel_path": rel_path,
    }


def review_decision(
    store: co_store.CompanionStore,
    adapter: co_store.VaultAdapter,
    decision_id: str,
    *,
    outcome: str,
    reason: str,
    next_review: str | None = "30d",
    new_chosen: str | None = None,
    new_falsification: str | None = None,
    now: dt.datetime | None = None,
) -> dict[str, Any]:
    ref_now = now or dt.datetime.now(dt.timezone.utc)
    if ref_now.tzinfo is None:
        ref_now = ref_now.replace(tzinfo=dt.timezone.utc)
    now_iso = co_store.utc_now_iso(ref_now)
    today = ref_now.date()

    cur = store.conn.execute(
        "SELECT * FROM decision_revisions WHERE decision_id = ? AND superseded_at IS NULL",
        (decision_id,),
    ).fetchone()
    if cur is None:
        raise co_store.BoundaryError(f"Active decision revision not found for ID: {decision_id}")

    if outcome not in {"validate", "falsify", "supersede"}:
        raise co_store.BoundaryError(f"Invalid review outcome: {outcome}")

    next_ver = int(cur["version_no"]) + 1
    if outcome == "validate":
        new_status = "active"
        chosen_val = str(cur["chosen_option"])
        falsify_val = new_falsification or str(cur["falsification_criteria"])
        rev_date = _parse_relative_days(next_review, today)
        valid_until = None
    elif outcome == "falsify":
        new_status = "falsified"
        chosen_val = str(cur["chosen_option"])
        falsify_val = str(cur["falsification_criteria"])
        rev_date = None
        valid_until = today.isoformat()
    else:
        if not new_chosen or not new_chosen.strip():
            raise co_store.BoundaryError("Outcome 'supersede' requires --new-chosen.")
        new_status = "active"
        chosen_val = new_chosen.strip()
        falsify_val = (new_falsification or str(cur["falsification_criteria"])).strip()
        rev_date = _parse_relative_days(next_review, today)
        valid_until = None

    new_rationale = f"{cur['rationale']}\n[v{next_ver} {outcome.upper()} {today.isoformat()}]: {reason.strip()}"

    with store.conn:
        # Close transaction-time window on previous revision (immutable append-only history!)
        store.conn.execute(
            "UPDATE decision_revisions SET superseded_at = ?, valid_until = COALESCE(valid_until, ?) WHERE revision_id = ?",
            (now_iso, today.isoformat() if outcome != "validate" else None, cur["revision_id"]),
        )
        store.conn.execute(
            """
            INSERT INTO decision_revisions(
                decision_id, version_no, note_id, title, status, impact_tier,
                area_key, project_key, context_summary, options_json, chosen_option,
                rationale, assumptions_json, falsification_criteria, watch_terms_json,
                confidence, valid_from, review_at, valid_until, recorded_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                decision_id,
                next_ver,
                cur["note_id"],
                cur["title"],
                new_status,
                cur["impact_tier"],
                cur["area_key"],
                cur["project_key"],
                cur["context_summary"],
                cur["options_json"],
                chosen_val,
                new_rationale,
                cur["assumptions_json"],
                falsify_val,
                cur["watch_terms_json"],
                cur["confidence"],
                today.isoformat() if outcome == "supersede" else cur["valid_from"],
                rev_date,
                valid_until,
                now_iso,
            ),
        )
        store.conn.execute(
            "UPDATE decision_alerts SET state = 'resolved' WHERE decision_id = ? AND state = 'open'",
            (decision_id,),
        )

    if cur["note_id"] is not None:
        nrow = store.conn.execute("SELECT rel_path FROM notes WHERE note_id = ?", (cur["note_id"],)).fetchone()
        if nrow and (store.vault_root / str(nrow["rel_path"])).exists():
            rel_p = str(nrow["rel_path"])
            txt, sha = adapter.read_note_with_sha(rel_p)
            fm, body, _ = co_parser.parse_frontmatter(txt)
            fm["decision_status"] = new_status
            fm["chosen"] = chosen_val
            fm["review_at"] = rev_date or ""
            log_line = f"\n\n## Revision v{next_ver} ({today.isoformat()} · {outcome.upper()})\n- **Chosen:** {chosen_val}\n- **Notes:** {reason.strip()}\n"
            rebuilt = f"---\n{json.dumps(fm, indent=2, ensure_ascii=False)}\n---\n{body.rstrip()}{log_line}"
            adapter.replace_entire_note_locked(rel_p, sha, rebuilt)
            adapter.trigger_beyin_sync_if_bridged()
            store.sync_vault(now=ref_now)

    return {
        "decision_id": decision_id,
        "previous_version": int(cur["version_no"]),
        "new_version": next_ver,
        "status": new_status,
        "chosen_option": chosen_val,
        "review_at": rev_date,
    }


def list_decisions(
    store: co_store.CompanionStore,
    *,
    status_filter: str = "active",
    include_history: bool = False,
    now: dt.datetime | None = None,
) -> list[dict[str, Any]]:
    today = (now or dt.datetime.now(dt.timezone.utc)).date()
    if include_history:
        rows = store.conn.execute(
            "SELECT * FROM decision_revisions ORDER BY decision_id ASC, version_no ASC"
        ).fetchall()
    else:
        rows = store.conn.execute(
            "SELECT * FROM decision_revisions WHERE superseded_at IS NULL ORDER BY recorded_at DESC"
        ).fetchall()

    results: list[dict[str, Any]] = []
    for r in rows:
        rev_date = co_store.parse_iso_date(r["review_at"])
        days_until = (rev_date - today).days if rev_date else None
        is_due = days_until is not None and days_until <= 0 and str(r["status"]) == "active"

        if not include_history:
            if status_filter == "active" and str(r["status"]) != "active":
                continue
            if status_filter == "due" and not is_due:
                continue

        results.append(
            {
                "decision_id": r["decision_id"],
                "version_no": int(r["version_no"]),
                "title": r["title"],
                "status": r["status"],
                "impact_tier": r["impact_tier"],
                "project_key": r["project_key"],
                "area_key": r["area_key"],
                "chosen_option": r["chosen_option"],
                "falsification_criteria": r["falsification_criteria"],
                "valid_from": r["valid_from"],
                "review_at": r["review_at"],
                "days_until_review": days_until,
                "review_due": is_due,
                "recorded_at": r["recorded_at"],
                "superseded_at": r["superseded_at"],
            }
        )
    return results


def scan_decision_alerts(
    store: co_store.CompanionStore,
    *,
    candidate_text: str | None = None,
    candidate_note_rel: str | None = None,
    now: dt.datetime | None = None,
) -> list[dict[str, Any]]:
    ref_now = now or dt.datetime.now(dt.timezone.utc)
    today = ref_now.date()
    alerts: list[dict[str, Any]] = []

    active_rows = store.conn.execute(
        "SELECT * FROM decision_revisions WHERE superseded_at IS NULL AND status = 'active'"
    ).fetchall()

    # 1. Check overdue review_at dates
    if candidate_text is None and candidate_note_rel is None:
        for r in active_rows:
            rev_d = co_store.parse_iso_date(r["review_at"])
            if rev_d is not None and rev_d <= today:
                overdue = (today - rev_d).days
                alerts.append(
                    {
                        "decision_id": r["decision_id"],
                        "title": r["title"],
                        "alert_type": "REVIEW_DUE",
                        "severity": "high" if overdue >= 7 or r["impact_tier"] == "critical" else "medium",
                        "days_overdue": overdue,
                        "falsification_criteria": r["falsification_criteria"],
                        "evidence_rel_path": None,
                        "evidence_snippet": None,
                        "score": round(min(1.0, 0.70 + 0.02 * overdue), 3),
                    }
                )

    # 2. Contradiction & Falsification Radar over vault notes or candidate text
    sources_to_scan: list[tuple[int | None, str, str]] = []
    if candidate_text is not None:
        sources_to_scan.append((None, "<inline-input>", candidate_text))
    elif candidate_note_rel is not None:
        clean_rel = candidate_note_rel.replace("\\", "/").lstrip("/")
        nr = store.conn.execute(
            "SELECT note_id, rel_path, is_private FROM notes WHERE rel_path = ?", (clean_rel,)
        ).fetchone()
        if nr and int(nr["is_private"]) == 0 and (store.vault_root / clean_rel).exists():
            raw = (store.vault_root / clean_rel).read_text(encoding="utf-8-sig", errors="replace")
            sources_to_scan.append((int(nr["note_id"]), clean_rel, raw))
    else:
        note_rows = store.conn.execute(
            "SELECT note_id, rel_path FROM notes WHERE is_private = 0 AND note_type != 'decision'"
        ).fetchall()
        for nr in note_rows:
            fpath = store.vault_root / str(nr["rel_path"])
            if fpath.is_file():
                try:
                    sources_to_scan.append((int(nr["note_id"]), str(nr["rel_path"]), fpath.read_text(encoding="utf-8-sig", errors="replace")))
                except OSError:
                    pass

    for r in active_rows:
        dec_id = str(r["decision_id"])
        dec_note_id = int(r["note_id"]) if r["note_id"] is not None else -1
        watch_raw = json.loads(r["watch_terms_json"] or "[]")
        chosen_tokens = set(co_parser.tokenize_for_search(str(r["chosen_option"])))
        falsify_tokens = set(co_parser.tokenize_for_search(str(r["falsification_criteria"])))
        watch_tokens = {co_parser.stem_token(co_parser.fold_text(w)) for w in watch_raw if str(w).strip()} | chosen_tokens
        if not watch_tokens:
            continue

        for src_nid, src_rel, raw_body in sources_to_scan:
            if src_nid is not None and src_nid == dec_note_id:
                continue
            for line in raw_body.splitlines():
                stripped = line.strip()
                if len(stripped) < 12:
                    continue
                folded_words = set(re.findall(r"[a-z0-9]+", co_parser.fold_text(stripped)))
                stemmed_words = set(co_parser.tokenize_for_search(stripped, keep_stopwords=True))

                shared_watch = stemmed_words & watch_tokens
                if not shared_watch and dec_id.lower() not in stripped.lower():
                    continue

                neg_hits = (folded_words | stemmed_words) & NEGATION_OR_REVERSAL_TERMS
                falsify_overlap = len(stemmed_words & falsify_tokens) / max(1, min(4, len(falsify_tokens)))

                if (neg_hits and (len(shared_watch) >= 1 or dec_id.lower() in stripped.lower())) or falsify_overlap >= 0.75:
                    conf_score = min(
                        0.98,
                        0.45 + 0.15 * len(shared_watch) + 0.20 * (1 if neg_hits else 0) + 0.25 * falsify_overlap,
                    )
                    if conf_score >= 0.65:
                        alerts.append(
                            {
                                "decision_id": dec_id,
                                "title": r["title"],
                                "alert_type": "CONTRADICTION_SUSPECTED",
                                "severity": "high" if conf_score >= 0.80 else "medium",
                                "days_overdue": 0,
                                "falsification_criteria": r["falsification_criteria"],
                                "evidence_rel_path": src_rel,
                                "evidence_snippet": stripped[:180],
                                "score": round(conf_score, 3),
                            }
                        )
                        break

    return alerts


# -----------------------------------------------------------------------------
# VAULT LINTER & NEAR-DUPLICATE DETECTOR
# -----------------------------------------------------------------------------
def run_vault_lint(
    store: co_store.CompanionStore,
    *,
    checks: set[str] | None = None,
    now: dt.datetime | None = None,
) -> dict[str, Any]:
    enabled = checks or {"broken", "orphans", "blindspots", "duplicates", "cycles", "contradictions", "secrets"}
    compute_graph_metrics(store, now=now)

    all_notes = store.conn.execute(
        "SELECT note_id, rel_path, title, is_private, secret_count, shingles_json, minhash_sig FROM notes"
    ).fetchall()
    stem_catalog = [Path(str(r["rel_path"])).stem for r in all_notes if int(r["is_private"]) == 0]

    # 1. Broken wikilinks with fuzzy match suggestions
    broken_links: list[dict[str, Any]] = []
    if "broken" in enabled:
        b_rows = store.conn.execute(
            """
            SELECT s.rel_path AS src_path, l.raw_target, l.line_no
            FROM links l
            JOIN notes s ON s.note_id = l.src_note_id
            WHERE l.dst_note_id IS NULL AND s.is_private = 0
            ORDER BY s.rel_path ASC, l.line_no ASC
            """
        ).fetchall()
        for br in b_rows:
            raw_t = str(br["raw_target"])
            cand = difflib.get_close_matches(Path(raw_t).name, stem_catalog, n=1, cutoff=0.55)
            broken_links.append(
                {
                    "src_rel_path": br["src_path"],
                    "line_no": int(br["line_no"]),
                    "raw_target": raw_t,
                    "suggested_target": cand[0] if cand else None,
                }
            )

    # 2. True orphans (isolated notes with 0 inbound and 0 outbound links)
    orphans: list[dict[str, Any]] = []
    if "orphans" in enabled:
        o_rows = store.conn.execute(
            """
            SELECT n.rel_path, n.title, n.word_count
            FROM graph_metrics gm
            JOIN notes n ON n.note_id = gm.note_id
            WHERE gm.in_degree = 0 AND gm.out_degree = 0 AND n.is_private = 0
            ORDER BY n.rel_path ASC
            """
        ).fetchall()
        for r in o_rows:
            stem_f = co_parser.fold_text(Path(str(r["rel_path"])).stem)
            if stem_f not in META_EXEMPT_STEMS:
                orphans.append({"rel_path": r["rel_path"], "title": r["title"], "word_count": int(r["word_count"])})

    # 3. Blind spots (high-authority missing or thin concept hubs)
    blind_spots: list[dict[str, Any]] = []
    if "blindspots" in enabled:
        bs_rows = store.conn.execute(
            """
            SELECT gm.node_key, COALESCE(n.title, gm.phantom_title) AS title, n.rel_path,
                   gm.in_degree, COALESCE(n.word_count, 0) AS word_count, gm.blind_spot_score
            FROM graph_metrics gm
            LEFT JOIN notes n ON n.note_id = gm.note_id
            WHERE gm.blind_spot_score > 0 AND (n.is_private IS NULL OR n.is_private = 0)
            ORDER BY gm.blind_spot_score DESC
            LIMIT 15
            """
        ).fetchall()
        blind_spots = [dict(r) for r in bs_rows]

    # 4. Near-Duplicates via MinHash pre-filter + exact 4-shingle Jaccard
    duplicates: list[dict[str, Any]] = []
    if "duplicates" in enabled:
        dup_thresh = float(store.config.get("duplicate_jaccard_threshold", 0.45))
        pub_notes = [r for r in all_notes if int(r["is_private"]) == 0 and r["minhash_sig"]]
        for i in range(len(pub_notes)):
            na = pub_notes[i]
            for j in range(i + 1, len(pub_notes)):
                nb = pub_notes[j]
                est_j = co_parser.estimate_minhash_jaccard(na["minhash_sig"], nb["minhash_sig"])
                if est_j < max(0.20, dup_thresh - 0.20):
                    continue
                sa = frozenset(json.loads(na["shingles_json"] or "[]"))
                sb = frozenset(json.loads(nb["shingles_json"] or "[]"))
                exact_j = co_parser.exact_jaccard(sa, sb)
                if exact_j >= dup_thresh:
                    duplicates.append(
                        {
                            "note_a": na["rel_path"],
                            "note_b": nb["rel_path"],
                            "jaccard_similarity": round(exact_j, 3),
                        }
                    )
        duplicates.sort(key=lambda d: d["jaccard_similarity"], reverse=True)

    # 5. Task DAG Cycles
    dag_cycles: list[list[str]] = []
    if "cycles" in enabled:
        dep_edges = [
            (str(r["blocker_task_id"]), str(r["blocked_task_id"]))
            for r in store.conn.execute("SELECT blocker_task_id, blocked_task_id FROM task_dependencies").fetchall()
        ]
        dag_cycles = co_orders.detect_task_cycles(dep_edges)

    # 6. Decision Alerts (Overdue reviews & Contradictions)
    decision_alerts = scan_decision_alerts(store, now=now) if "contradictions" in enabled else []

    # 7. Redacted Secret Pattern Hits
    secret_notes: list[dict[str, Any]] = []
    if "secrets" in enabled:
        for r in all_notes:
            if int(r["secret_count"]) > 0:
                secret_notes.append({"rel_path": r["rel_path"], "redacted_finding_count": int(r["secret_count"])})

    strict_failure = bool(broken_links or dag_cycles or secret_notes or any(a["severity"] == "high" for a in decision_alerts))
    return {
        "strict_violation": strict_failure,
        "counts": {
            "broken_links": len(broken_links),
            "orphans": len(orphans),
            "blind_spots": len(blind_spots),
            "near_duplicates": len(duplicates),
            "dag_cycles": len(dag_cycles),
            "decision_alerts": len(decision_alerts),
            "secret_flagged_notes": len(secret_notes),
        },
        "broken_links": broken_links[:50],
        "orphans": orphans[:50],
        "blind_spots": blind_spots,
        "near_duplicates": duplicates[:25],
        "dag_cycles": dag_cycles,
        "decision_alerts": decision_alerts,
        "secret_flagged_notes": secret_notes,
    }


# -----------------------------------------------------------------------------
# SPACED RESURFACING ENGINE (BM25 + 2-HOP PPR x EBBINGHAUS FORGETTING CURVE)
# -----------------------------------------------------------------------------
def resurface_memories(
    store: co_store.CompanionStore,
    *,
    query: str | None = None,
    project_key: str | None = None,
    limit: int = 3,
    mark_shown: bool = False,
    now: dt.datetime | None = None,
) -> list[dict[str, Any]]:
    ref_now = now or dt.datetime.now(dt.timezone.utc)
    if ref_now.tzinfo is None:
        ref_now = ref_now.replace(tzinfo=dt.timezone.utc)
    now_iso = co_store.utc_now_iso(ref_now)
    cooldown_days = float(store.config.get("resurface_cooldown_days", 7))

    compute_graph_metrics(store, now=ref_now)

    # Assemble active context seed Q
    seed_terms: list[str] = []
    seed_note_ids: list[int] = []
    seed_tags: set[str] = set()

    if query:
        seed_terms.append(query)

    proj_filter = co_parser.slugify_heading(project_key) if project_key else None
    if proj_filter:
        p_rows = store.conn.execute(
            "SELECT note_id, title FROM notes WHERE project_key = ? AND is_private = 0", (proj_filter,)
        ).fetchall()
        for r in p_rows:
            seed_note_ids.append(int(r["note_id"]))
            seed_terms.append(str(r["title"]))
    else:
        top_tasks = store.conn.execute(
            """
            SELECT t.clean_text, t.note_id
            FROM tasks t
            JOIN notes n ON n.note_id = t.note_id
            WHERE t.state IN ('open', 'in_progress') AND t.priority IN ('P0', 'P1') AND n.is_private = 0
            LIMIT 8
            """
        ).fetchall()
        for r in top_tasks:
            seed_terms.append(str(r["clean_text"]))
            seed_note_ids.append(int(r["note_id"]))

    if seed_note_ids:
        placeholders = ",".join("?" for _ in seed_note_ids)
        t_rows = store.conn.execute(
            f"SELECT DISTINCT tag FROM note_tags WHERE note_id IN ({placeholders})",
            tuple(seed_note_ids),
        ).fetchall()
        seed_tags = {str(r["tag"]) for r in t_rows}

    combined_query = " ".join(seed_terms).strip()
    bm25_map = store.search_bm25(combined_query, limit=50) if combined_query else {}
    ppr_map = personalized_pagerank_2hop(store, list(dict.fromkeys(seed_note_ids)))

    cand_rows = store.conn.execute(
        """
        SELECT n.note_id, n.note_uid, n.rel_path, n.title, n.note_type,
               n.updated_at, n.last_viewed_at, n.review_count, n.last_resurfaced_at,
               COALESCE(gm.in_degree, 0) AS in_deg, COALESCE(gm.out_degree, 0) AS out_deg,
               COALESCE(gm.graph_score, 0.0) AS graph_score
        FROM notes n
        LEFT JOIN graph_metrics gm ON gm.note_id = n.note_id
        WHERE n.is_private = 0 AND n.note_type NOT IN ('daily', 'session', 'core')
        """
    ).fetchall()

    type_weights = {
        "concept": 1.0,
        "rule": 1.0,
        "decision": 1.0,
        "project": 0.7,
        "area": 0.7,
        "note": 0.7,
        "task": 0.4,
    }

    scored: list[dict[str, Any]] = []
    for r in cand_rows:
        nid = int(r["note_id"])
        if nid in seed_note_ids and not query:
            continue

        # Anti-spam cooldown gate
        if r["last_resurfaced_at"]:
            last_res_dt = co_store.parse_iso_datetime(r["last_resurfaced_at"])
            if last_res_dt and (ref_now - last_res_dt).total_seconds() < cooldown_days * 86400.0:
                continue

        touch_str = r["last_viewed_at"] or r["updated_at"]
        touch_dt = co_store.parse_iso_datetime(touch_str) or ref_now
        delta_days = max(0.0, (ref_now - touch_dt).total_seconds() / 86400.0)
        if delta_days < 2.0:
            continue

        note_tags = {
            str(tr["tag"])
            for tr in store.conn.execute("SELECT tag FROM note_tags WHERE note_id = ?", (nid,)).fetchall()
        }
        tag_j = (len(note_tags & seed_tags) / len(note_tags | seed_tags)) if (note_tags and seed_tags) else 0.0
        bm25_s = bm25_map.get(nid, 0.0)
        ppr_s = ppr_map.get(nid, 0.0)

        relevance = 0.50 * bm25_s + 0.35 * ppr_s + 0.15 * tag_j
        if relevance <= 0.02:
            continue

        rev_cnt = int(r["review_count"])
        deg_sum = int(r["in_deg"]) + int(r["out_deg"])
        stability_days = 7.0 * ((1.6) ** min(rev_cnt, 10)) * (1.0 + 0.25 * math.log(1.0 + deg_sum))
        retrievability = math.exp(-delta_days / stability_days)
        forgetting_need = 1.0 - retrievability

        val_mult = 0.5 * float(r["graph_score"]) + 0.5 * type_weights.get(str(r["note_type"]), 0.6)
        final_score = (relevance ** 0.60) * (forgetting_need ** 0.40) * (0.50 + 0.50 * val_mult)

        reasons: list[str] = []
        if bm25_s > 0:
            reasons.append(f"BM25={bm25_s:.2f}")
        if ppr_s > 0:
            reasons.append(f"2-hop-PPR={ppr_s:.2f}")
        if tag_j > 0:
            reasons.append(f"tag-overlap={tag_j:.2f}")

        scored.append(
            {
                "note_id": nid,
                "note_uid": r["note_uid"],
                "rel_path": r["rel_path"],
                "title": r["title"],
                "score": round(final_score, 4),
                "days_since_touch": round(delta_days, 1),
                "retrievability": round(retrievability, 3),
                "relevance": round(relevance, 3),
                "why": ", ".join(reasons),
            }
        )

    scored.sort(key=lambda x: x["score"], reverse=True)
    selected = scored[:limit]

    if mark_shown and selected:
        with store.conn:
            for item in selected:
                store.conn.execute(
                    "UPDATE notes SET last_resurfaced_at = ?, review_count = review_count + 1 WHERE note_id = ?",
                    (now_iso, item["note_id"]),
                )

    for item in selected:
        item.pop("note_id", None)
    return selected
