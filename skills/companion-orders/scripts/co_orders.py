#!/usr/bin/env python3
"""Executive Orders Engine: DAG Priority Inheritance, Momentum/Staleness, Knapsack Planner, and Binary Knife.

Domain-agnostic mathematical prioritization with zero hardcoded personal categories.
"""
from __future__ import annotations

import sys

sys.dont_write_bytecode = True

import collections
import datetime as dt
import hashlib
import json
import math
import re
from pathlib import Path
from typing import Any

import co_parser
import co_store

BASE_PRIORITY_WEIGHTS: dict[str, float] = {
    "P0": 40.0,
    "P1": 25.0,
    "P2": 12.0,
    "P3": 4.0,
}


def detect_task_cycles(edges: list[tuple[str, str]]) -> list[list[str]]:
    """Find Strongly Connected Components (cycles) in blocker -> blocked graph via Tarjan SCC."""
    adj: dict[str, list[str]] = collections.defaultdict(list)
    nodes: set[str] = set()
    for u, v in edges:
        adj[u].append(v)
        nodes.add(u)
        nodes.add(v)

    index_counter = 0
    indices: dict[str, int] = {}
    lowlink: dict[str, int] = {}
    stack: list[str] = []
    on_stack: set[str] = set()
    cycles: list[list[str]] = []

    def strongconnect(node: str) -> None:
        nonlocal index_counter
        indices[node] = index_counter
        lowlink[node] = index_counter
        index_counter += 1
        stack.append(node)
        on_stack.add(node)

        for succ in adj.get(node, ()):
            if succ not in indices:
                strongconnect(succ)
                lowlink[node] = min(lowlink[node], lowlink[succ])
            elif succ in on_stack:
                lowlink[node] = min(lowlink[node], indices[succ])

        if lowlink[node] == indices[node]:
            scc: list[str] = []
            while True:
                w = stack.pop()
                on_stack.discard(w)
                scc.append(w)
                if w == node:
                    break
            if len(scc) > 1:
                scc.reverse()
                cycles.append(scc)
            elif len(scc) == 1 and scc[0] in adj.get(scc[0], ()):
                cycles.append(scc)

    for n in sorted(nodes):
        if n not in indices:
            strongconnect(n)
    return cycles


def compute_project_diagnostics(
    store: co_store.CompanionStore,
    *,
    now: dt.datetime | None = None,
) -> dict[str, Any]:
    ref_now = now or dt.datetime.now(dt.timezone.utc)
    if ref_now.tzinfo is None:
        ref_now = ref_now.replace(tzinfo=dt.timezone.utc)

    cadence_days = float(store.config.get("default_cadence_days", 7))
    wip_limit = int(store.config.get("wip_limit", 3))

    proj_notes = store.conn.execute(
        """
        SELECT project_key, area_key, status, MIN(created_at) AS first_created, MAX(updated_at) AS last_updated
        FROM notes
        WHERE project_key IS NOT NULL AND project_key != ''
        GROUP BY project_key
        """
    ).fetchall()

    projects: dict[str, dict[str, Any]] = {}
    for r in proj_notes:
        pk = str(r["project_key"])
        projects[pk] = {
            "project_key": pk,
            "area_key": r["area_key"],
            "declared_status": r["status"] or "active",
            "first_created": r["first_created"],
            "last_updated": r["last_updated"],
        }

    task_rows = store.conn.execute(
        "SELECT task_id, project_key, area_key, state, priority, first_seen_at, completed_at FROM tasks WHERE project_key IS NOT NULL AND project_key != ''"
    ).fetchall()
    for tr in task_rows:
        pk = str(tr["project_key"])
        if pk not in projects:
            projects[pk] = {
                "project_key": pk,
                "area_key": tr["area_key"],
                "declared_status": "active",
                "first_created": tr["first_seen_at"],
                "last_updated": tr["completed_at"] or tr["first_seen_at"],
            }

    open_blockers_by_task: dict[str, int] = collections.Counter()
    dep_rows = store.conn.execute(
        """
        SELECT td.blocked_task_id, b.state AS blocker_state
        FROM task_dependencies td
        LEFT JOIN tasks b ON b.task_id = td.blocker_task_id
        """
    ).fetchall()
    for dr in dep_rows:
        b_state = dr["blocker_state"]
        if b_state not in {"done", "cancelled"}:
            open_blockers_by_task[str(dr["blocked_task_id"])] += 1

    cutoff_14d = ref_now - dt.timedelta(days=14)
    mu = math.log(2.0) / 5.0
    event_weights = {
        "task_completed": 1.0,
        "decision_logged": 0.7,
        "note_edited": 0.25,
        "task_created": 0.15,
        "task_reopened": -0.1,
    }

    touch_counts_14d: dict[str, int] = collections.Counter()
    project_states: list[dict[str, Any]] = []

    for pk in sorted(projects.keys()):
        pinfo = projects[pk]
        if pinfo["declared_status"] in {"archived", "done", "cancelled"}:
            continue

        p_tasks = [t for t in task_rows if str(t["project_key"]) == pk]
        open_tasks = [t for t in p_tasks if str(t["state"]) in {"open", "in_progress", "blocked"}]
        high_prio_open = [t for t in open_tasks if str(t["priority"]) in {"P0", "P1"}]
        ready_open = [
            t
            for t in open_tasks
            if str(t["state"]) != "blocked" and open_blockers_by_task.get(str(t["task_id"]), 0) == 0
        ]

        ev_rows = store.conn.execute(
            "SELECT event_type, occurred_at FROM project_events WHERE project_key = ? ORDER BY occurred_at DESC",
            (pk,),
        ).fetchall()

        impulse = 0.0
        last_output_dt: dt.datetime | None = None
        added_14d = 0
        reopened_14d = 0
        completed_14d = 0
        note_edits_14d = 0

        for ev in ev_rows:
            ev_dt = co_store.parse_iso_datetime(ev["occurred_at"])
            if ev_dt is None:
                continue
            delta_days = max(0.0, (ref_now - ev_dt).total_seconds() / 86400.0)
            ev_type = str(ev["event_type"])
            w = event_weights.get(ev_type, 0.1)
            if delta_days <= 45.0:
                impulse += max(0.0, w) * math.exp(-mu * delta_days)

            if ev_type in {"task_completed", "decision_logged"} and last_output_dt is None:
                last_output_dt = ev_dt

            if ev_dt >= cutoff_14d:
                touch_counts_14d[pk] += 1
                if ev_type == "task_created":
                    added_14d += 1
                elif ev_type == "task_reopened":
                    reopened_14d += 1
                elif ev_type == "task_completed":
                    completed_14d += 1
                elif ev_type == "note_edited":
                    note_edits_14d += 1

        # Also check task completed_at timestamps directly
        for t in p_tasks:
            if str(t["state"]) == "done" and t["completed_at"]:
                cdt = co_store.parse_iso_datetime(t["completed_at"])
                if cdt and (last_output_dt is None or cdt > last_output_dt):
                    last_output_dt = cdt

        anchor_dt = last_output_dt or co_store.parse_iso_datetime(pinfo["first_created"]) or ref_now
        days_since_output = max(0.0, (ref_now - anchor_dt).total_seconds() / 86400.0)

        momentum = 1.0 - math.exp(-impulse / 2.5)
        staleness = 1.0 - math.exp(-math.log(2.0) * ((days_since_output / max(1.0, cadence_days)) ** 2))
        scr_14 = (added_14d + 0.5 * reopened_14d) / max(1, completed_14d)

        if open_tasks and not ready_open:
            diagnosis = "BLOCKED"
            alignment = 0.3
        elif scr_14 > 2.0 and len(open_tasks) >= 5:
            diagnosis = "SCOPE_CREEP"
            alignment = 0.55
        elif note_edits_14d >= 4 and completed_14d == 0 and len(open_tasks) >= 1 and staleness >= 0.45:
            diagnosis = "BIKESHEDDING"
            alignment = 0.65
        elif high_prio_open and staleness >= 0.70:
            diagnosis = "NEGLECTED_COMMITMENT"
            alignment = staleness
        elif momentum >= 0.40 and staleness < 0.50:
            diagnosis = "FLOWING"
            alignment = min(1.0, 0.80 + 0.20 * momentum)
        elif open_tasks:
            diagnosis = "STEADY"
            alignment = 0.60 + 0.20 * momentum
        else:
            diagnosis = "IDLE"
            alignment = 0.20

        project_states.append(
            {
                "project_key": pk,
                "area_key": pinfo["area_key"],
                "diagnosis": diagnosis,
                "momentum": round(momentum, 4),
                "staleness": round(staleness, 4),
                "days_since_output": round(days_since_output, 1),
                "scope_creep_14d": round(scr_14, 2),
                "open_tasks": len(open_tasks),
                "high_prio_open": len(high_prio_open),
                "completed_14d": completed_14d,
                "alignment_score": round(alignment, 4),
            }
        )

    # Rank active projects (those with open tasks or recent activity) for WIP ordering
    active_projs = [p for p in project_states if p["open_tasks"] > 0 or p["momentum"] >= 0.25]
    active_projs.sort(
        key=lambda p: (1 if p["high_prio_open"] > 0 else 0, p["momentum"], -p["staleness"]),
        reverse=True,
    )
    for rank_idx, p in enumerate(active_projs, start=1):
        p["wip_rank"] = rank_idx

    # Compute normalized Shannon Focus Entropy over 14d project touches
    total_touches = sum(touch_counts_14d.values())
    k_touched = len(touch_counts_14d)
    if k_touched <= 1 or total_touches == 0:
        entropy = 0.0
    else:
        raw_h = -sum((cnt / total_touches) * math.log(cnt / total_touches) for cnt in touch_counts_14d.values() if cnt > 0)
        entropy = raw_h / math.log(k_touched)

    focus_status = "FOCUSED"
    if len(active_projs) > wip_limit and entropy > 0.82:
        focus_status = "CONTEXT_THRASHING"
    elif len(active_projs) > wip_limit:
        focus_status = "WIP_OVERLOAD"

    return {
        "focus_health": {
            "active_projects_count": len(active_projs),
            "wip_limit": wip_limit,
            "focus_entropy": round(entropy, 4),
            "status": focus_status,
        },
        "projects": project_states,
    }


def rank_executive_orders(
    store: co_store.CompanionStore,
    *,
    now: dt.datetime | None = None,
    area_filter: str | None = None,
    project_filter: str | None = None,
    include_blocked: bool = False,
    limit: int = 15,
) -> dict[str, Any]:
    ref_now = now or dt.datetime.now(dt.timezone.utc)
    if ref_now.tzinfo is None:
        ref_now = ref_now.replace(tzinfo=dt.timezone.utc)
    today = ref_now.date()

    gamma = float(store.config.get("priority_inheritance_gamma", 0.92))
    wip_limit = int(store.config.get("wip_limit", 3))

    proj_diag = compute_project_diagnostics(store, now=ref_now)
    proj_map = {p["project_key"]: p for p in proj_diag["projects"]}

    all_tasks_rows = store.conn.execute(
        """
        SELECT t.*, n.rel_path, n.is_private
        FROM tasks t
        JOIN notes n ON n.note_id = t.note_id
        WHERE n.is_private = 0
        """
    ).fetchall()
    tasks_by_id = {str(r["task_id"]): dict(r) for r in all_tasks_rows}

    dep_rows = store.conn.execute("SELECT blocker_task_id, blocked_task_id FROM task_dependencies").fetchall()
    raw_edges: list[tuple[str, str]] = []
    blockers_of: dict[str, set[str]] = collections.defaultdict(set)
    blocked_by_me: dict[str, set[str]] = collections.defaultdict(set)

    for dr in dep_rows:
        b_id = str(dr["blocker_task_id"])
        u_id = str(dr["blocked_task_id"])
        raw_edges.append((b_id, u_id))
        b_task = tasks_by_id.get(b_id)
        # An unknown external task ID or an open task still blocks u_id
        if b_task is None or str(b_task["state"]) not in {"done", "cancelled"}:
            blockers_of[u_id].add(b_id)
            blocked_by_me[b_id].add(u_id)

    cycles = detect_task_cycles(raw_edges)
    cycle_nodes = {nid for cyc in cycles for nid in cyc}

    # Priority Inheritance fixed-point relaxation over DAG (bounded iterations guard cycles)
    open_ids = [
        tid
        for tid, row in tasks_by_id.items()
        if str(row["state"]) in {"open", "in_progress", "blocked"}
    ]
    w_eff: dict[str, float] = {
        tid: BASE_PRIORITY_WEIGHTS.get(str(tasks_by_id[tid]["priority"]), 12.0) for tid in open_ids
    }
    inherited_from: dict[str, str | None] = {tid: None for tid in open_ids}

    for _ in range(min(len(open_ids) + 1, 32)):
        changed = False
        for tid in open_ids:
            if tid in cycle_nodes:
                continue
            for downstream_id in blocked_by_me.get(tid, ()):
                if downstream_id not in w_eff or downstream_id in cycle_nodes:
                    continue
                cand_w = round(gamma * w_eff[downstream_id], 4)
                if cand_w > w_eff[tid] + 1e-6:
                    w_eff[tid] = cand_w
                    inherited_from[tid] = inherited_from.get(downstream_id) or downstream_id
                    changed = True
        if not changed:
            break

    def downstream_reachable(start_id: str) -> set[str]:
        visited: set[str] = set()
        queue = collections.deque(blocked_by_me.get(start_id, ()))
        while queue:
            curr = queue.popleft()
            if curr in visited or curr == start_id:
                continue
            if curr in w_eff:
                visited.add(curr)
                queue.extend(blocked_by_me.get(curr, ()))
        return visited

    scored_orders: list[dict[str, Any]] = []
    for tid in open_ids:
        t = tasks_by_id[tid]
        pk = t["project_key"]
        ak = t["area_key"]
        if area_filter and ak != co_parser.slugify_heading(area_filter):
            continue
        if project_filter and pk != co_parser.slugify_heading(project_filter):
            continue

        open_blockers = sorted(blockers_of.get(tid, set()))
        is_blocked = bool(open_blockers) or str(t["state"]) == "blocked" or tid in cycle_nodes
        if is_blocked and not include_blocked:
            continue

        sole_unblocks = [
            uid for uid in blocked_by_me.get(tid, ()) if uid in w_eff and len(blockers_of.get(uid, ())) == 1
        ]
        reach = downstream_reachable(tid)
        l_unblock = 8.0 * len(sole_unblocks) + 4.0 * math.log(1.0 + len(reach))

        due_date = co_store.parse_iso_date(t["due_at"])
        u_due = 0.0
        days_until_due: int | None = None
        if due_date is not None:
            days_until_due = (due_date - today).days
            if days_until_due >= 0:
                u_due = 25.0 / (1.0 + math.exp(0.75 * (days_until_due - 3.0)))
            else:
                u_due = 25.0 + min(15.0, 4.0 * math.log(1.0 + abs(days_until_due)))

        p_meta = proj_map.get(pk) if pk else None
        a_proj = float(p_meta["alignment_score"]) if p_meta else 0.50
        wip_rank = int(p_meta.get("wip_rank", 1)) if p_meta else 1
        wip_penalty = 18.0 * (wip_rank - wip_limit) if wip_rank > wip_limit else 0.0

        est_min = t["est_minutes"]
        est_hours = (float(est_min) / 60.0) if est_min else 1.0
        e_roi = 0.75 + (0.25 / math.sqrt(max(0.25, est_hours)))

        raw_sum = w_eff[tid] + l_unblock + u_due + (10.0 * a_proj) - wip_penalty
        final_score = 0.0 if is_blocked else max(0.1, raw_sum * e_roi)

        flags: list[str] = []
        if inherited_from[tid]:
            flags.append("PRIORITY_INHERITED")
        if days_until_due is not None and days_until_due < 0:
            flags.append("OVERDUE")
        if int(t["defer_count"]) >= 3:
            flags.append("KILL_OR_COMMIT")
        if est_min and int(est_min) > 240:
            flags.append("SPLIT_REQUIRED")
        if wip_penalty > 0:
            flags.append("WIP_OVERFLOW")
        if tid in cycle_nodes:
            flags.append("DAG_CYCLE_MEMBER")
        elif is_blocked:
            flags.append("BLOCKED")

        scored_orders.append(
            {
                "task_id": tid,
                "text": t["clean_text"],
                "state": t["state"],
                "priority_raw": t["priority"],
                "priority_effective_weight": round(w_eff[tid], 2),
                "inherited_from_task_id": inherited_from[tid],
                "project_key": pk,
                "area_key": ak,
                "score": round(final_score, 2),
                "score_breakdown": {
                    "w_eff": round(w_eff[tid], 2),
                    "unblock_leverage": round(l_unblock, 2),
                    "due_urgency": round(u_due, 2),
                    "project_alignment": round(10.0 * a_proj, 2),
                    "wip_penalty": round(wip_penalty, 2),
                    "effort_roi_multiplier": round(e_roi, 3),
                },
                "unblocks_count": len(sole_unblocks),
                "open_blockers": open_blockers,
                "flags": flags,
                "defer_count": int(t["defer_count"]),
                "est_minutes": int(est_min) if est_min else None,
                "due_at": t["due_at"],
                "source": {
                    "rel_path": t["rel_path"],
                    "line_no": int(t["line_no"]),
                },
            }
        )

    scored_orders.sort(
        key=lambda item: (
            0 if "BLOCKED" in item["flags"] or "DAG_CYCLE_MEMBER" in item["flags"] else 1,
            item["score"],
            item["priority_effective_weight"],
            -item["source"]["line_no"],
        ),
        reverse=True,
    )
    for idx, item in enumerate(scored_orders[:limit], start=1):
        item["rank"] = idx

    return {
        "focus_health": proj_diag["focus_health"],
        "project_states": proj_diag["projects"],
        "dag_cycles": cycles,
        "orders": scored_orders[:limit],
        "total_ready_count": sum(1 for x in scored_orders if "BLOCKED" not in x["flags"] and "DAG_CYCLE_MEMBER" not in x["flags"]),
    }


def plan_daily_schedule(
    store: co_store.CompanionStore,
    *,
    budget_hours: float = 6.0,
    max_p0: int = 2,
    now: dt.datetime | None = None,
) -> dict[str, Any]:
    budget_minutes = max(30, int(round(budget_hours * 60)))
    ranked = rank_executive_orders(store, now=now, include_blocked=False, limit=100)
    candidates = ranked["orders"]

    scheduled: list[dict[str, Any]] = []
    deferred_overflow: list[dict[str, Any]] = []
    used_minutes = 0
    p0_count = 0

    for item in candidates:
        est = item["est_minutes"] if item["est_minutes"] is not None else 60
        is_p0 = item["priority_raw"] == "P0" or item["priority_effective_weight"] >= 36.0
        if is_p0 and p0_count >= max_p0:
            deferred_overflow.append({**item, "overflow_reason": "MAX_P0_CAP_REACHED"})
            continue
        if used_minutes + est <= budget_minutes:
            used_minutes += est
            if is_p0:
                p0_count += 1
            scheduled.append({**item, "allocated_minutes": est})
        else:
            deferred_overflow.append({**item, "overflow_reason": "TIME_BUDGET_EXCEEDED"})

    return {
        "budget_minutes": budget_minutes,
        "allocated_minutes": used_minutes,
        "utilization_ratio": round(used_minutes / budget_minutes, 3),
        "p0_scheduled": p0_count,
        "max_p0_cap": max_p0,
        "overloaded": any(x["priority_raw"] == "P0" for x in deferred_overflow),
        "scheduled_orders": scheduled,
        "overflow_candidates": deferred_overflow[:10],
    }


def run_binary_knife(
    candidates: list[dict[str, Any]],
) -> dict[str, Any]:
    """Reduce 2+ competing options down to at most 2 Pareto-surviving finalists."""
    if len(candidates) < 2:
        raise co_store.BoundaryError("Binary Knife requires at least 2 candidate options.")

    weights = {
        "strategic_impact": 0.35,
        "unblock_leverage": 0.25,
        "speed_inverse_effort": 0.20,
        "reversibility": 0.20,
    }
    axes = tuple(weights.keys())

    evaluated: list[dict[str, Any]] = []
    for raw in candidates:
        name = str(raw.get("name") or "").strip()
        if not name:
            raise co_store.BoundaryError("Every Binary Knife candidate must have a non-empty 'name'.")
        scores: dict[str, float] = {}
        for ax in axes:
            val = float(raw.get(ax, 5.0))
            scores[ax] = max(0.0, min(10.0, val))
        composite = sum(scores[ax] * weights[ax] * 10.0 for ax in axes)
        evaluated.append(
            {
                "name": name,
                "scores": scores,
                "composite_score": round(composite, 2),
                "notes": str(raw.get("notes") or ""),
            }
        )

    # Pareto dominance filter
    pareto_dominated_by: dict[str, str] = {}
    for a in evaluated:
        for b in evaluated:
            if a["name"] == b["name"]:
                continue
            ge_all = all(b["scores"][ax] >= a["scores"][ax] for ax in axes)
            gt_any = any(b["scores"][ax] > a["scores"][ax] for ax in axes)
            if ge_all and gt_any:
                pareto_dominated_by[a["name"]] = b["name"]
                break

    survivors = [c for c in evaluated if c["name"] not in pareto_dominated_by]
    if len(survivors) < 2:
        # Ensure we still show runner-up comparison if 1 option strictly dominates all others
        survivors = list(evaluated)

    survivors.sort(key=lambda c: c["composite_score"], reverse=True)
    finalists = survivors[:2]
    winner, runner_up = finalists[0], finalists[1]

    eliminated: list[dict[str, Any]] = []
    finalist_names = {winner["name"], runner_up["name"]}
    for c in evaluated:
        if c["name"] not in finalist_names:
            dom = pareto_dominated_by.get(c["name"])
            eliminated.append(
                {
                    "name": c["name"],
                    "composite_score": c["composite_score"],
                    "disposition": "ICEBOX_P3",
                    "reason": f"Pareto-dominated by '{dom}'" if dom else "Outscored by top 2 finalists",
                }
            )

    axis_deltas = {
        ax: round(winner["scores"][ax] - runner_up["scores"][ax], 2) for ax in axes
    }
    return {
        "conclusion_label": "CLEAR_WINNER" if (winner["composite_score"] - runner_up["composite_score"]) >= 8.0 else "CLOSE_CALL_COMMIT_ONE",
        "recommended": winner,
        "runner_up": runner_up,
        "score_margin": round(winner["composite_score"] - runner_up["composite_score"], 2),
        "head_to_head_delta": axis_deltas,
        "eliminated_to_icebox": eliminated,
    }


def add_task_mutation(
    store: co_store.CompanionStore,
    adapter: co_store.VaultAdapter,
    *,
    text: str,
    priority: str = "P2",
    project_key: str | None = None,
    area_key: str | None = None,
    due_at: str | None = None,
    est_raw: str | None = None,
    blocked_by: list[str] | None = None,
    target_rel_path: str | None = None,
    now: dt.datetime | None = None,
) -> dict[str, Any]:
    clean = text.strip()
    if not clean:
        raise co_store.BoundaryError("Task text cannot be empty.")
    prio = priority.upper()
    if prio not in {"P0", "P1", "P2", "P3"}:
        raise co_store.BoundaryError(f"Invalid priority '{priority}'; expected P0..P3.")

    est_min = co_parser.parse_duration_minutes(est_raw)
    task_hash = hashlib.sha256(f"{clean}:{co_store.utc_now_iso(now)}".encode("utf-8")).hexdigest()[:10]
    task_id = f"tsk-{task_hash}"

    meta_parts = [f"[id:: {task_id}]", f"#{prio}"]
    if project_key:
        meta_parts.append(f"[project:: {co_parser.slugify_heading(project_key)}]")
    if area_key:
        meta_parts.append(f"[area:: {co_parser.slugify_heading(area_key)}]")
    if due_at:
        if not co_store.parse_iso_date(due_at):
            raise co_store.BoundaryError(f"Invalid ISO date for --due: {due_at}")
        meta_parts.append(f"[due:: {due_at}]")
    if est_min:
        meta_parts.append(f"[est:: {est_min}m]")
    if blocked_by:
        meta_parts.append(f"[blocked-by:: {', '.join(blocked_by)}]")

    formatted_line = f"- [ ] {clean} {' '.join(meta_parts)}"
    rel_path = (target_rel_path or "tasks/inbox-tasks.md").replace("\\", "/").lstrip("/")

    full_target = store.vault_root / rel_path
    if full_target.exists():
        cur_text, cur_sha = adapter.read_note_with_sha(rel_path)
        sep = "" if cur_text.endswith("\n") else "\n"
        new_text = f"{cur_text}{sep}{formatted_line}\n"
        adapter.replace_entire_note_locked(rel_path, cur_sha, new_text)
    else:
        header = "# Inbox Tasks\n\n"
        adapter.write_new_note(rel_path, f"{header}{formatted_line}\n")

    adapter.trigger_beyin_sync_if_bridged()
    store.sync_vault(now=now)
    return {
        "task_id": task_id,
        "rel_path": rel_path,
        "line": formatted_line,
        "priority": prio,
    }


def update_task_mutation(
    store: co_store.CompanionStore,
    adapter: co_store.VaultAdapter,
    task_id: str,
    *,
    new_state: str | None = None,
    new_prio: str | None = None,
    defer_due: str | None = None,
    now: dt.datetime | None = None,
) -> dict[str, Any]:
    row = store.conn.execute(
        """
        SELECT t.*, n.rel_path
        FROM tasks t
        JOIN notes n ON n.note_id = t.note_id
        WHERE t.task_id = ?
        """,
        (task_id,),
    ).fetchone()
    if row is None:
        raise co_store.BoundaryError(f"Task ID not found in index: {task_id}")

    rel_path = str(row["rel_path"])
    cur_text, cur_sha = adapter.read_note_with_sha(rel_path)

    if int(row["is_note_task"]) == 1:
        fm, body, _ = co_parser.parse_frontmatter(cur_text)
        if new_state:
            state_to_fm = {"open": "inbox", "in_progress": "active", "blocked": "blocked", "done": "done", "cancelled": "cancelled"}
            fm["status"] = state_to_fm.get(new_state, new_state)
        if new_prio:
            facts = dict(fm.get("facts")) if isinstance(fm.get("facts"), dict) else {}
            facts["priority"] = new_prio.upper()
            fm["facts"] = facts
        if defer_due:
            fm["due_at"] = defer_due
        fm["revision"] = int(fm.get("revision") or 1) + 1
        rebuilt = f"---\n{json.dumps(fm, indent=2, ensure_ascii=False)}\n---\n{body}"
        adapter.replace_entire_note_locked(rel_path, cur_sha, rebuilt)
    else:
        lines = cur_text.splitlines(keepends=True)
        idx = int(row["line_no"]) - 1
        if idx < 0 or idx >= len(lines):
            raise co_store.BoundaryError(f"Line {row['line_no']} out of range in {rel_path}")
        orig_line = lines[idx]
        ending = "\r\n" if orig_line.endswith("\r\n") else ("\n" if orig_line.endswith("\n") else "")
        line_body = orig_line.rstrip("\r\n")

        if new_state:
            mark_map = {"open": " ", "in_progress": "/", "blocked": "-", "done": "x", "cancelled": "-"}
            mark = mark_map.get(new_state, " ")
            line_body = re.sub(r"^(\s*[-*+]\s+\[)[ xX/\-bB](\])", rf"\g<1>{mark}\g<2>", line_body, count=1)

        if new_prio:
            up = new_prio.upper()
            if re.search(r"#P[0-3]\b", line_body, re.IGNORECASE):
                line_body = re.sub(r"#P[0-3]\b", f"#{up}", line_body, count=1, flags=re.IGNORECASE)
            elif re.search(r"\[prio(?:rity)?::\s*P[0-3]\s*\]", line_body, re.IGNORECASE):
                line_body = re.sub(r"\[prio(?:rity)?::\s*P[0-3]\s*\]", f"[prio:: {up}]", line_body, count=1, flags=re.IGNORECASE)
            else:
                line_body = f"{line_body} #{up}"

        if defer_due:
            if not co_store.parse_iso_date(defer_due):
                raise co_store.BoundaryError(f"Invalid ISO date: {defer_due}")
            if re.search(r"\[due(?:_at)?::\s*[^\[\]]+\]", line_body, re.IGNORECASE):
                line_body = re.sub(r"\[due(?:_at)?::\s*[^\[\]]+\]", f"[due:: {defer_due}]", line_body, count=1, flags=re.IGNORECASE)
            elif "📅" in line_body:
                line_body = re.sub(r"📅\s*\d{4}-\d{2}-\d{2}", f"📅 {defer_due}", line_body, count=1)
            else:
                line_body = f"{line_body} [due:: {defer_due}]"

        lines[idx] = line_body + ending
        adapter.replace_entire_note_locked(rel_path, cur_sha, "".join(lines))

    adapter.trigger_beyin_sync_if_bridged()
    store.sync_vault(now=now)
    updated_row = store.conn.execute("SELECT * FROM tasks WHERE task_id = ?", (task_id,)).fetchone()
    return {
        "task_id": task_id,
        "rel_path": rel_path,
        "state": updated_row["state"] if updated_row else new_state,
        "priority": updated_row["priority"] if updated_row else new_prio,
        "due_at": updated_row["due_at"] if updated_row else defer_due,
        "defer_count": int(updated_row["defer_count"]) if updated_row else 0,
    }
