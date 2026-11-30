#!/usr/bin/env python3
"""Non-destructive Hook Installer/Uninstaller (coexisting with Beyin V3) & Weekly Retrospective Engine."""
from __future__ import annotations

import sys

sys.dont_write_bytecode = True

import datetime as dt
import json
import shutil
from pathlib import Path
from typing import Any

import co_knowledge
import co_orders
import co_store
import co_views

HOOK_MARKER = "companion_orders.py"


def _backup_if_exists(path: Path, stamp: str) -> str | None:
    if not path.is_file():
        return None
    bak = path.with_name(f"{path.name}.bak-co-{stamp}")
    shutil.copy2(path, bak)
    return str(bak)


def manage_hooks(
    vault_root: Path,
    script_path: Path,
    *,
    action: str,
    target: str = "all",
    budget_tokens: int = 1600,
    now: dt.datetime | None = None,
) -> dict[str, Any]:
    ref_now = now or dt.datetime.now(dt.timezone.utc)
    stamp = ref_now.strftime("%Y%m%d-%H%M%S")
    py_exe = Path(sys.executable).as_posix()
    script_posix = script_path.resolve().as_posix()
    vault_posix = vault_root.resolve().as_posix()

    targets = ["claude", "antigravity"] if target == "all" else [target]
    results: list[dict[str, Any]] = []

    if "claude" in targets:
        cfg_path = vault_root / ".claude" / "settings.local.json"
        cfg_path.parent.mkdir(parents=True, exist_ok=True)
        bak_path = _backup_if_exists(cfg_path, stamp)
        doc: dict[str, Any] = {}
        if cfg_path.is_file():
            try:
                loaded = json.loads(cfg_path.read_text(encoding="utf-8"))
                if isinstance(loaded, dict):
                    doc = loaded
            except json.JSONDecodeError:
                doc = {}

        hooks_obj = doc.setdefault("hooks", {})
        for ev_name, cli_ev in (("SessionStart", "session-start"), ("UserPromptSubmit", "user-prompt")):
            existing_list = hooks_obj.get(ev_name)
            if not isinstance(existing_list, list):
                existing_list = []
            # Remove prior companion-orders entries while preserving beyin-v3 and user entries
            filtered = [
                entry
                for entry in existing_list
                if HOOK_MARKER not in json.dumps(entry)
            ]
            if action == "install":
                cmd_str = f'"{py_exe}" "{script_posix}" --vault "{vault_posix}" hook {cli_ev} --target claude --budget-tokens {int(budget_tokens)}'
                filtered.append({"hooks": [{"type": "command", "command": cmd_str}]})
            if filtered:
                hooks_obj[ev_name] = filtered
            else:
                hooks_obj.pop(ev_name, None)

        cfg_path.write_text(json.dumps(doc, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        results.append({"target": "claude", "config_path": str(cfg_path), "backup_path": bak_path, "action": action})

    if "antigravity" in targets:
        ag_path = vault_root / ".agents" / "hooks.json"
        ag_path.parent.mkdir(parents=True, exist_ok=True)
        bak_path = _backup_if_exists(ag_path, stamp)
        ag_doc: dict[str, Any] = {}
        if ag_path.is_file():
            try:
                loaded = json.loads(ag_path.read_text(encoding="utf-8"))
                if isinstance(loaded, dict):
                    ag_doc = loaded
            except json.JSONDecodeError:
                ag_doc = {}

        hooks_map = ag_doc.setdefault("hooks", {})
        pre_list = hooks_map.get("PreInvocation")
        if not isinstance(pre_list, list):
            pre_list = []
        filtered_pre = [e for e in pre_list if HOOK_MARKER not in json.dumps(e)]
        if action == "install":
            cmd_str = f'"{py_exe}" "{script_posix}" --vault "{vault_posix}" hook session-start --target antigravity --budget-tokens {int(budget_tokens)}'
            filtered_pre.append({"name": "companion-orders-brief", "command": cmd_str})
        if filtered_pre:
            hooks_map["PreInvocation"] = filtered_pre
        else:
            hooks_map.pop("PreInvocation", None)

        ag_path.write_text(json.dumps(ag_doc, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        results.append({"target": "antigravity", "config_path": str(ag_path), "backup_path": bak_path, "action": action})

    return {"action": action, "targets": results}


def generate_retrospective(
    store: co_store.CompanionStore,
    *,
    window_days: int = 7,
    now: dt.datetime | None = None,
) -> dict[str, Any]:
    ref_now = now or dt.datetime.now(dt.timezone.utc)
    if ref_now.tzinfo is None:
        ref_now = ref_now.replace(tzinfo=dt.timezone.utc)
    cutoff_iso = co_store.utc_now_iso(ref_now - dt.timedelta(days=max(1, window_days)))

    stats = co_views.compute_telemetry_stats(store, window_days=window_days, now=ref_now)
    proj_diag = co_orders.compute_project_diagnostics(store, now=ref_now)
    alerts = co_knowledge.scan_decision_alerts(store, now=ref_now)
    graph_ov = co_knowledge.get_graph_overview(store, top_n=5)

    completed_rows = store.conn.execute(
        """
        SELECT t.task_id, t.clean_text, t.priority, t.project_key, t.completed_at, n.rel_path
        FROM tasks t
        JOIN notes n ON n.note_id = t.note_id
        WHERE t.state = 'done' AND t.completed_at IS NOT NULL AND t.completed_at >= ? AND n.is_private = 0
        ORDER BY t.completed_at DESC
        LIMIT 25
        """,
        (cutoff_iso,),
    ).fetchall()

    falsified_rows = store.conn.execute(
        """
        SELECT decision_id, title, chosen_option, recorded_at
        FROM decision_revisions
        WHERE superseded_at IS NULL AND status = 'falsified' AND recorded_at >= ?
        """,
        (cutoff_iso,),
    ).fetchall()

    at_risk_projects = [
        p
        for p in proj_diag["projects"]
        if p["diagnosis"] in {"BIKESHEDDING", "SCOPE_CREEP", "NEGLECTED_COMMITMENT", "BLOCKED"}
    ]

    md_lines = [
        f"# Brain Retrospective ({window_days}-Day Window)",
        "",
        f"- **Focus Health:** `{proj_diag['focus_health']['status']}` (Entropy: {proj_diag['focus_health']['focus_entropy']})",
        f"- **Say-Do Commitment Ratio:** `{stats['sessions']['say_do_ratio'] if stats['sessions']['say_do_ratio'] is not None else 'n/a'}` ({stats['sessions']['completed_committed_orders']}/{stats['sessions']['committed_orders']})",
        f"- **Task Velocity:** `{stats['tasks']['completed_in_window']}` closed vs `{stats['tasks']['created_in_window']}` added (Net Burn: `{stats['tasks']['net_burn']}`)",
        "",
        "## Completed Deliverables",
    ]
    if completed_rows:
        for r in completed_rows[:10]:
            md_lines.append(f"- [{r['priority']}] {r['clean_text']} (`{r['project_key'] or 'general'}`)")
    else:
        md_lines.append("- *(No tasks marked done in this window.)*")

    if at_risk_projects:
        md_lines.extend(["", "## Friction & Anti-Pattern Warnings"])
        for p in at_risk_projects:
            md_lines.append(
                f"- **{p['project_key']}** → `{p['diagnosis']}` (Momentum={p['momentum']}, Staleness={p['staleness']}, Creep={p['scope_creep_14d']})"
            )

    if falsified_rows or alerts:
        md_lines.extend(["", "## Decision & Assumption Drift"])
        for fr in falsified_rows:
            md_lines.append(f"- **[FALSIFIED]** {fr['decision_id']} — {fr['title']} (was: {fr['chosen_option']})")
        for al in alerts[:5]:
            md_lines.append(f"- **[{al['alert_type']}]** {al['decision_id']} — {al['title']}")

    if graph_ov["blind_spots"]:
        md_lines.extend(["", "## Highest-Leverage Blind Spots for Next Sprint"])
        for bs in graph_ov["blind_spots"][:3]:
            md_lines.append(f"- `[[{bs['title']}]]` (inbound refs={bs['in_degree']}, score={bs['blind_spot_score']})")

    return {
        "window_days": window_days,
        "stats": stats,
        "completed_tasks": [dict(r) for r in completed_rows],
        "falsified_decisions": [dict(r) for r in falsified_rows],
        "at_risk_projects": at_risk_projects,
        "top_blind_spots": graph_ov["blind_spots"][:5],
        "markdown_report": "\n".join(md_lines),
    }
