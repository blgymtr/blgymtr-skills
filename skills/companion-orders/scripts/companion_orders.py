#!/usr/bin/env python3
"""Deterministic Second Brain Operating System & Executive Companion CLI (`companion-orders`).

Operates on any Markdown/Obsidian vault with zero external runtime dependencies, external
SQLite+FTS5 indexing, DAG priority inheritance, bi-temporal ADR decision tracking, graph
centrality/blind-spot analysis, Ebbinghaus resurfacing, and optional Avenox Beyin V3 bridging.

Boundary: Local mathematical prioritization and structural graph audits verify vault topology
and local state consistency; they do not verify factual accuracy of external claims.
"""
from __future__ import annotations

import sys

sys.dont_write_bytecode = True

from pathlib import Path

_SCRIPTS_DIR = str(Path(__file__).resolve().parent)
if _SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, _SCRIPTS_DIR)

import argparse
import datetime as dt
import io
import json
from typing import Any, Callable, Mapping, Sequence

import co_cockpit
import co_hooks_retro
import co_knowledge
import co_lifecycle
import co_orders
import co_store
import co_views

BOUNDARY_STATEMENT = (
    "Local analytical index only: priority scores, graph centrality, contradiction alerts, "
    "and resurfacing metrics reflect vault structure and timestamps, not external ground truth."
)


def _ensure_utf8_stdio() -> None:
    if sys.platform == "win32":
        if hasattr(sys.stdout, "buffer") and getattr(sys.stdout, "encoding", "").lower() != "utf-8":
            sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
        if hasattr(sys.stderr, "buffer") and getattr(sys.stderr, "encoding", "").lower() != "utf-8":
            sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding="utf-8", errors="replace")


def _split_list_arg(raw: str | None) -> list[str]:
    if not raw:
        return []
    return [item.strip() for item in raw.replace(";", ",").split(",") if item.strip()]


def _split_semi_arg(raw: str | None) -> list[str]:
    if not raw:
        return []
    return [item.strip() for item in raw.split(";") if item.strip()]


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="companion_orders.py",
        description="Domain-agnostic Second Brain OS, DAG Order Engine, Decision Ledger, and Knowledge Graph CLI.",
    )
    parser.add_argument("--vault", help="Path to Markdown/Obsidian vault root (auto-discovered if omitted).")
    parser.add_argument("--state-dir", help="External state directory outside the vault.")
    parser.add_argument(
        "--backend",
        choices=["auto", "standalone", "beyin-bridge"],
        default="auto",
        help="Storage mutation backend (default: auto).",
    )
    parser.add_argument("--json", action="store_true", help="Emit deterministic JSON envelope to stdout.")
    parser.add_argument("--report", help="Write deterministic JSON envelope to a file outside the vault.")

    sub = parser.add_subparsers(dest="command")

    # 1. sync
    p_sync = sub.add_parser("sync", help="Run incremental or full SHA-256 + rename-aware vault sync.")
    p_sync.add_argument("--full", action="store_true", help="Force full re-parse and graph rebuild.")

    # 2. brief
    p_brief = sub.add_parser("brief", help="Generate executive command briefing across projects, orders, and ADRs.")
    p_brief.add_argument("--top", type=int, default=5, help="Max top orders to display.")
    p_brief.add_argument("--area", help="Filter orders by area slug.")
    p_brief.add_argument("--project", help="Filter orders by project slug.")

    # 3. orders
    p_orders = sub.add_parser("orders", help="Rank tasks via DAG Priority Inheritance, plan day, or run Binary Knife.")
    orders_sub = p_orders.add_subparsers(dest="orders_cmd")

    p_olist = orders_sub.add_parser("list", help="List scored tasks with priority-inheritance breakdown.")
    p_olist.add_argument("--limit", type=int, default=12)
    p_olist.add_argument("--area")
    p_olist.add_argument("--project")
    p_olist.add_argument("--include-blocked", action="store_true")

    p_oplan = orders_sub.add_parser("plan", help="Pack daily schedule within time budget and P0 cap.")
    p_oplan.add_argument("--budget-hours", type=float, default=6.0)
    p_oplan.add_argument("--max-p0", type=int, default=2)

    p_oknife = orders_sub.add_parser("knife", help="Binary Knife Pareto reducer cutting 2+ options down to top 2.")
    p_oknife.add_argument("--candidates", help="Semicolon-separated option names ('Option A;Option B;Option C').")
    p_oknife.add_argument("--candidates-json", help="JSON string or path to JSON array of candidate score objects.")
    p_oknife.add_argument("--lock-decision", action="store_true", help="Record winner directly into ADR Decision Ledger.")
    p_oknife.add_argument("--title", default="Binary Knife Selection")
    p_oknife.add_argument("--context", default="Structured multi-option reduction via Binary Knife.")
    p_oknife.add_argument("--falsify", default="Revisit if top option misses milestone within 14 days.")

    # 4. task
    p_task = sub.add_parser("task", help="Add, update, or list vault tasks.")
    task_sub = p_task.add_subparsers(dest="task_cmd")

    p_tlist = task_sub.add_parser("list", help="List tasks ranked by executive order score.")
    p_tlist.add_argument("--limit", type=int, default=20)
    p_tlist.add_argument("--project")
    p_tlist.add_argument("--include-blocked", action="store_true")

    p_tadd = task_sub.add_parser("add", help="Atomically append a structured task to a vault note.")
    p_tadd.add_argument("--text", required=True)
    p_tadd.add_argument("--prio", default="P2", choices=["P0", "P1", "P2", "P3", "p0", "p1", "p2", "p3"])
    p_tadd.add_argument("--project")
    p_tadd.add_argument("--area")
    p_tadd.add_argument("--due", help="ISO date YYYY-MM-DD")
    p_tadd.add_argument("--est", help="Estimated duration (e.g. 45m, 2h)")
    p_tadd.add_argument("--blocked-by", help="Comma-separated blocker task IDs")
    p_tadd.add_argument("--note", help="Target relative Markdown path (default: tasks/inbox-tasks.md)")

    p_tupd = task_sub.add_parser("update", help="Atomically update task state, priority, or due date.")
    p_tupd.add_argument("task_id")
    p_tupd.add_argument("--state", choices=["open", "in_progress", "blocked", "done", "cancelled"])
    p_tupd.add_argument("--prio", choices=["P0", "P1", "P2", "P3", "p0", "p1", "p2", "p3"])
    p_tupd.add_argument("--defer", help="New deferred ISO due date YYYY-MM-DD")

    # 5. projects
    p_proj = sub.add_parser("projects", help="Inspect dynamically discovered projects, momentum, staleness, and scope creep.")
    p_proj.add_argument("--sort", choices=["momentum", "staleness", "creep"], default="momentum")

    # 6. decision
    p_dec = sub.add_parser("decision", help="Manage bi-temporal ADR Decision & Hypothesis Ledger.")
    dec_sub = p_dec.add_subparsers(dest="decision_cmd")

    p_dnew = dec_sub.add_parser("new", help="Create a bi-temporal ADR decision with falsification criteria.")
    p_dnew.add_argument("--title", required=True)
    p_dnew.add_argument("--context", required=True)
    p_dnew.add_argument("--options", help="Semicolon-separated alternatives ('Option A;Option B')")
    p_dnew.add_argument("--chosen", required=True)
    p_dnew.add_argument("--rationale", required=True)
    p_dnew.add_argument("--falsify", required=True, help="Explicit measurable invalidation trigger.")
    p_dnew.add_argument("--assumptions", help="Semicolon-separated assumptions.")
    p_dnew.add_argument("--watch", help="Comma-separated watch terms for contradiction radar.")
    p_dnew.add_argument("--review-in", default="30d", help="Review horizon (e.g. 30d or YYYY-MM-DD).")
    p_dnew.add_argument("--impact", choices=["critical", "high", "medium", "low"], default="medium")
    p_dnew.add_argument("--project")
    p_dnew.add_argument("--area")
    p_dnew.add_argument("--confidence", type=float, default=0.75)
    p_dnew.add_argument("--id", dest="decision_id")
    p_dnew.add_argument("--no-note", action="store_true", help="Record in SQLite ledger without creating Markdown ADR.")

    p_dlist = dec_sub.add_parser("list", help="List decisions or full append-only revision history.")
    p_dlist.add_argument("--status", choices=["active", "due", "all"], default="active")
    p_dlist.add_argument("--history", action="store_true", help="Include superseded bi-temporal revisions.")

    p_drev = dec_sub.add_parser("review", help="Validate, falsify, or supersede an active decision.")
    p_drev.add_argument("decision_id")
    p_drev.add_argument("--outcome", required=True, choices=["validate", "falsify", "supersede"])
    p_drev.add_argument("--reason", required=True)
    p_drev.add_argument("--next-review", default="30d")
    p_drev.add_argument("--new-chosen")
    p_drev.add_argument("--new-falsify")

    p_dchk = dec_sub.add_parser("check", help="Scan vault or candidate text for overdue reviews and ADR contradictions.")
    p_dchk.add_argument("--note", help="Relative Markdown path to check.")
    p_dchk.add_argument("--text", help="Raw text to check against active ADRs.")

    # 7. graph
    p_graph = sub.add_parser("graph", help="Analyze vault PageRank, HITS hubs/authorities, clusters, and blind spots.")
    graph_sub = p_graph.add_subparsers(dest="graph_cmd")

    p_gov = graph_sub.add_parser("overview", help="Compute and display knowledge graph centrality and clusters.")
    p_gov.add_argument("--top", type=int, default=12)
    p_gov.add_argument("--cluster", type=int)

    p_gnbr = graph_sub.add_parser("neighbors", help="Inspect backlinks, outbound links, and 2-hop proximity neighbors.")
    p_gnbr.add_argument("target")

    # 8. lint
    p_lint = sub.add_parser("lint", help="Audit broken wikilinks, orphans, blind spots, MinHash duplicates, DAG cycles, and secrets.")
    p_lint.add_argument("--checks", help="Comma-separated subset of checks.")
    p_lint.add_argument("--strict", action="store_true", help="Exit with code 2 on broken links, cycles, secrets, or high-severity alerts.")

    # 9. resurface
    p_res = sub.add_parser("resurface", help="Surface forgotten high-value notes via BM25 + 2-hop PPR x Ebbinghaus curve.")
    p_res.add_argument("--query")
    p_res.add_argument("--project")
    p_res.add_argument("--limit", type=int, default=3)
    p_res.add_argument("--mark-shown", action="store_true")

    # 10. session
    p_sess = sub.add_parser("session", help="Start or close a tracked working session.")
    sess_sub = p_sess.add_subparsers(dest="session_cmd")

    p_sstart = sess_sub.add_parser("start", help="Open session, commit top orders, and emit briefing.")
    p_sstart.add_argument("--agent", default="generic", choices=["generic", "claude", "codex", "antigravity", "cli"])
    p_sstart.add_argument("--focus", help="Focus project slug.")

    p_send = sess_sub.add_parser("end", help="Close session, non-destructively prepend Last-Session card, and stage learnings.")
    p_send.add_argument("--summary", required=True)
    p_send.add_argument("--next-step", required=True)
    p_send.add_argument("--session-id")
    p_send.add_argument("--tag", default="session")
    p_send.add_argument("--learn", help="Semicolon-separated learning candidates to stage.")

    # 11. hook
    p_hook = sub.add_parser("hook", help="Emit strictly token-budgeted context payload for agent lifecycle hooks.")
    p_hook.add_argument("event", choices=["session-start", "user-prompt", "pre-compact", "session-end"])
    p_hook.add_argument("--target", default="generic", choices=["generic", "claude", "codex", "antigravity"])
    p_hook.add_argument("--budget-tokens", type=int, default=1800)
    p_hook.add_argument("--prompt", help="Current user prompt for BM25 relevance injection.")

    # 12. distill
    p_dist = sub.add_parser("distill", help="Two-stage learning distillation quarantine (stage, list, approve, merge, reject).")
    dist_sub = p_dist.add_subparsers(dest="distill_cmd")

    p_dstg = dist_sub.add_parser("stage", help="Stage a rule or concept candidate with deduplication check.")
    p_dstg.add_argument("--kind", required=True, choices=["rule", "concept"])
    p_dstg.add_argument("--title", required=True)
    p_dstg.add_argument("--body", required=True)
    p_dstg.add_argument("--area")
    p_dstg.add_argument("--rationale")
    p_dstg.add_argument("--source-note")

    p_dlst = dist_sub.add_parser("list", help="List distillation candidates.")
    p_dlst.add_argument("--state", default="staged", choices=["staged", "promoted", "merged", "rejected", "all"])

    p_dapp = dist_sub.add_parser("approve", help="Promote staged candidate into a new rule/concept note.")
    p_dapp.add_argument("candidate_id")

    p_dmrg = dist_sub.add_parser("merge", help="Merge staged candidate into an existing rule/concept note.")
    p_dmrg.add_argument("candidate_id")
    p_dmrg.add_argument("--into", help="Relative path of target note.")

    p_drej = dist_sub.add_parser("reject", help="Reject a staged candidate.")
    p_drej.add_argument("candidate_id")

    # 13. doctor
    sub.add_parser("doctor", help="Run 12-point integrity, isolation, DAG, and privacy audit.")

    # 14. triage
    sub.add_parser("triage", help="Route unsorted Inbox captures, flag chronic deferrals, and check stale sessions.")

    # 15. moc
    p_moc = sub.add_parser("moc", help="Synthesize non-destructive Map of Content (MOC) for a project, area, cluster, or vault.")
    p_moc.add_argument("--scope", default="all", help="Project/area slug, cluster integer ID, or 'all'.")
    p_moc.add_argument("--write", action="store_true", help="Write/update fenced MOC block inside moc/<slug>-moc.md.")
    p_moc.add_argument("--note", help="Custom relative Markdown path for --write.")

    # 16. canvas
    p_canv = sub.add_parser("canvas", help="Generate Obsidian JSON Canvas 1.0 visual Executive Command Board.")
    p_canv.add_argument("--write-canvas", help="Optional relative .canvas path inside vault (e.g. dashboards/command.canvas).")

    # 17. stats
    p_stats = sub.add_parser("stats", help="Compute Say-Do commitment ratio, task velocity, ADR calibration, and graph density.")
    p_stats.add_argument("--days", type=int, default=14, help="Telemetry lookback window in days (default: 14).")

    # 18. cockpit
    p_cockpit = sub.add_parser("cockpit", help="Launch 127.0.0.1 interactive graphical Brain Control Cockpit or export standalone HTML.")
    p_cockpit.add_argument("--port", type=int, default=8765, help="Localhost port (default: 8765).")
    p_cockpit.add_argument("--open", action="store_true", help="Open default browser automatically.")
    p_cockpit.add_argument("--export-html", help="Export standalone interactive HTML dashboard outside the vault instead of serving.")

    # 19. install-hooks & uninstall-hooks
    p_ihook = sub.add_parser("install-hooks", help="Non-destructively install bounded context hooks (backs up existing settings).")
    p_ihook.add_argument("--target", default="all", choices=["claude", "antigravity", "all"])
    p_ihook.add_argument("--budget-tokens", type=int, default=1600)

    p_uhook = sub.add_parser("uninstall-hooks", help="Cleanly remove companion-orders hook entries without touching other hooks.")
    p_uhook.add_argument("--target", default="all", choices=["claude", "antigravity", "all"])

    # 20. retro
    p_retro = sub.add_parser("retro", help="Synthesize evidence-backed weekly retrospective across tasks, ADRs, and graph.")
    p_retro.add_argument("--days", type=int, default=7)

    return parser


def _render_human(command_key: str, data: dict[str, Any], vault_root: Path, sync_info: dict[str, Any]) -> str:
    lines: list[str] = []
    lines.append(f"=== COMPANION-ORDERS [{command_key.upper()}] ===")
    lines.append(
        f"Vault: {vault_root} | Sync: {sync_info['duration_ms']}ms "
        f"(scanned={sync_info['files_scanned']}, indexed={sync_info['files_indexed']}, renamed={sync_info['files_renamed']})"
    )

    if command_key in {"brief", "session.start"}:
        b = data["brief"] if command_key == "session.start" else data
        if command_key == "session.start":
            lines.append(f"Session Opened: {data['session_id']} (Committed: {', '.join(data['committed_order_ids']) or 'none'})")
        fh = b["focus_health"]
        lines.append(
            f"Focus Health : {fh['status']} | Active Projects: {fh['active_projects_count']}/{fh['wip_limit']} | Entropy: {fh['focus_entropy']}"
        )
        if b["project_states"]:
            p_tags = ", ".join(f"{p['project_key']}:{p['diagnosis']}(M={p['momentum']:.2f})" for p in b["project_states"][:6])
            lines.append(f"Projects     : {p_tags}")
        lines.append("\n[TOP EXECUTIVE ORDERS]")
        if not b["orders"]:
            lines.append("  (No open unblocked tasks found in vault.)")
        for o in b["orders"]:
            fl = f" [{' | '.join(o['flags'])}]" if o["flags"] else ""
            lines.append(
                f"  {o['rank']}. [{o['priority_raw']}->eff:{o['priority_effective_weight']} | Score:{o['score']}]{fl} {o['text']}"
            )
            lines.append(f"     Source: {o['source']['rel_path']}:L{o['source']['line_no']} ({o['task_id']})")
        if b["decision_alerts"]:
            lines.append("\n[DECISION LEDGER ALERTS]")
            for a in b["decision_alerts"]:
                lines.append(f"  ! [{a['alert_type']}] {a['decision_id']} — {a['title']} (severity={a['severity']})")
        if b["resurfaced"]:
            lines.append("\n[RESURFACED MEMORY]")
            for r in b["resurfaced"]:
                lines.append(f"  * [[{r['rel_path']}]] ({r['days_since_touch']}d old, recall={r['retrievability']}) — {r['why']}")

    elif command_key == "doctor":
        lines.append(f"Overall Status: {data['overall_status']}\n")
        for chk in data["checks"]:
            mark = "PASS" if chk["status"] == "PASS" else chk["status"]
            lines.append(f"  [{mark:<4}] {chk['name']:<30} ({chk['detail']})")

    elif command_key == "lint":
        c = data["counts"]
        lines.append(
            f"Counts: broken={c['broken_links']}, orphans={c['orphans']}, blind_spots={c['blind_spots']}, "
            f"duplicates={c['near_duplicates']}, cycles={c['dag_cycles']}, adr_alerts={c['decision_alerts']}, secrets={c['secret_flagged_notes']}"
        )
        for bl in data["broken_links"][:10]:
            sug = f" -> did you mean '{bl['suggested_target']}'?" if bl["suggested_target"] else ""
            lines.append(f"  [BROKEN] {bl['src_rel_path']}:L{bl['line_no']} -> [[{bl['raw_target']}]]{sug}")
        for bs in data["blind_spots"][:5]:
            lines.append(f"  [BLIND_SPOT] {bs['title']} (in_deg={bs['in_degree']}, score={bs['blind_spot_score']})")
        for dup in data["near_duplicates"][:5]:
            lines.append(f"  [DUPLICATE] {dup['note_a']} <-> {dup['note_b']} (Jaccard={dup['jaccard_similarity']})")

    else:
        lines.append(json.dumps(data, indent=2, ensure_ascii=False, sort_keys=True))

    return "\n".join(lines)


def run_cli(
    argv: Sequence[str] | None = None,
    *,
    now: dt.datetime | None = None,
    env: Mapping[str, str] | None = None,
    beyin_runner: Callable[[list[str], str | None], tuple[int, dict[str, Any]]] | None = None,
) -> tuple[int, dict[str, Any] | str]:
    parser = build_parser()
    try:
        args = parser.parse_args(list(argv) if argv is not None else None)
    except SystemExit as exc:
        code = int(exc.code) if isinstance(exc.code, int) else 2
        return (0 if code == 0 else 2), ""

    cmd = args.command or "brief"
    ref_now = now or dt.datetime.now(dt.timezone.utc)
    if ref_now.tzinfo is None:
        ref_now = ref_now.replace(tzinfo=dt.timezone.utc)

    # Fail-open safety wrapper specifically for agent hooks when vault is uninitialized
    if cmd == "hook":
        try:
            vault_root = co_store.discover_vault_root(args.vault)
            state_dir = co_store.resolve_state_dir(vault_root, args.state_dir, env=env)
            store = co_store.CompanionStore(vault_root, state_dir)
            try:
                store.sync_vault(full=False, now=ref_now)
                co_knowledge.compute_graph_metrics(store, now=ref_now)
                payload = co_lifecycle.build_hook_payload(
                    store,
                    event=args.event,
                    target=args.target,
                    budget_tokens=args.budget_tokens,
                    user_prompt=args.prompt,
                    now=ref_now,
                )
            finally:
                store.close()
            return 0, payload
        except Exception:
            fallback: dict[str, Any]
            if getattr(args, "target", "generic") == "claude":
                fallback = {"continue": True}
            elif getattr(args, "target", "generic") == "antigravity":
                fallback = {"decision": "stop"} if getattr(args, "event", "") == "session-end" else {}
            else:
                fallback = {"schema_version": "2.0", "ok": False, "context_markdown": ""}
            return 0, fallback

    try:
        vault_root = co_store.discover_vault_root(args.vault)
        state_dir = co_store.resolve_state_dir(vault_root, args.state_dir, env=env)
        if args.report:
            report_path = Path(args.report).expanduser().resolve()
            if co_store.is_within(report_path, vault_root):
                raise co_store.BoundaryError(
                    f"Report path ({report_path}) must reside outside vault_root ({vault_root})."
                )
        else:
            report_path = None
    except (co_store.BoundaryError, OSError) as exc:
        err_env = {
            "schema_version": 1,
            "ok": False,
            "status": "BLOCKED",
            "error": str(exc),
            "generated_at_utc": co_store.utc_now_iso(ref_now),
            "boundary": BOUNDARY_STATEMENT,
        }
        return 2, err_env

    store = co_store.CompanionStore(vault_root, state_dir)
    adapter = co_store.VaultAdapter(vault_root, state_dir, backend=args.backend, beyin_runner=beyin_runner)
    exit_code = 0

    try:
        full_sync = bool(cmd == "sync" and getattr(args, "full", False))
        sync_res = store.sync_vault(full=full_sync, now=ref_now)
        if sync_res.files_indexed > 0 or sync_res.files_deleted > 0 or sync_res.files_renamed > 0 or full_sync:
            co_knowledge.compute_graph_metrics(store, now=ref_now)

        command_key = cmd
        data: dict[str, Any]

        if cmd == "sync":
            data = {
                "mode": sync_res.mode,
                "files_scanned": sync_res.files_scanned,
                "files_indexed": sync_res.files_indexed,
                "files_deleted": sync_res.files_deleted,
                "files_renamed": sync_res.files_renamed,
                "duration_ms": sync_res.duration_ms,
            }

        elif cmd == "brief":
            data = co_lifecycle.compose_executive_brief(
                store,
                top_n=args.top,
                area_filter=args.area,
                project_filter=args.project,
                now=ref_now,
            )

        elif cmd == "orders":
            sub_o = args.orders_cmd or "list"
            command_key = f"orders.{sub_o}"
            if sub_o == "list":
                data = co_orders.rank_executive_orders(
                    store,
                    now=ref_now,
                    area_filter=args.area,
                    project_filter=args.project,
                    include_blocked=args.include_blocked,
                    limit=args.limit,
                )
            elif sub_o == "plan":
                data = co_orders.plan_daily_schedule(
                    store,
                    budget_hours=args.budget_hours,
                    max_p0=args.max_p0,
                    now=ref_now,
                )
            elif sub_o == "knife":
                cand_objs: list[dict[str, Any]] = []
                if args.candidates_json:
                    cj_path = Path(args.candidates_json)
                    raw_json = cj_path.read_text(encoding="utf-8") if cj_path.is_file() else args.candidates_json
                    parsed_cj = json.loads(raw_json)
                    if not isinstance(parsed_cj, list):
                        raise co_store.BoundaryError("--candidates-json must parse to a JSON array of objects.")
                    cand_objs = parsed_cj
                elif args.candidates:
                    names = _split_semi_arg(args.candidates)
                    cand_objs = [
                        {"name": n, "strategic_impact": max(3.0, 8.0 - i * 0.5), "unblock_leverage": 5.0, "speed_inverse_effort": 5.0, "reversibility": 5.0}
                        for i, n in enumerate(names)
                    ]
                else:
                    raise co_store.BoundaryError("Provide --candidates or --candidates-json for Binary Knife.")

                data = co_orders.run_binary_knife(cand_objs)
                if args.lock_decision:
                    dec_res = co_knowledge.create_decision(
                        store,
                        adapter,
                        title=args.title,
                        context_summary=args.context,
                        options=[c["name"] for c in cand_objs],
                        chosen_option=data["recommended"]["name"],
                        rationale=f"Selected via Binary Knife (score={data['recommended']['composite_score']}, margin={data['score_margin']}).",
                        falsification_criteria=args.falsify,
                        now=ref_now,
                    )
                    data["locked_decision"] = dec_res
            else:
                raise co_store.BoundaryError(f"Unknown orders subcommand: {sub_o}")

        elif cmd == "task":
            sub_t = args.task_cmd or "list"
            command_key = f"task.{sub_t}"
            if sub_t == "list":
                data = co_orders.rank_executive_orders(
                    store,
                    now=ref_now,
                    project_filter=args.project,
                    include_blocked=args.include_blocked,
                    limit=args.limit,
                )
            elif sub_t == "add":
                data = co_orders.add_task_mutation(
                    store,
                    adapter,
                    text=args.text,
                    priority=args.prio,
                    project_key=args.project,
                    area_key=args.area,
                    due_at=args.due,
                    est_raw=args.est,
                    blocked_by=_split_list_arg(args.blocked_by),
                    target_rel_path=args.note,
                    now=ref_now,
                )
            elif sub_t == "update":
                data = co_orders.update_task_mutation(
                    store,
                    adapter,
                    args.task_id,
                    new_state=args.state,
                    new_prio=args.prio,
                    defer_due=args.defer,
                    now=ref_now,
                )
            else:
                raise co_store.BoundaryError(f"Unknown task subcommand: {sub_t}")

        elif cmd == "projects":
            diag = co_orders.compute_project_diagnostics(store, now=ref_now)
            sort_key = {"momentum": "momentum", "staleness": "staleness", "creep": "scope_creep_14d"}[args.sort]
            diag["projects"].sort(key=lambda p: p[sort_key], reverse=True)
            data = diag

        elif cmd == "decision":
            sub_d = args.decision_cmd or "list"
            command_key = f"decision.{sub_d}"
            if sub_d == "new":
                data = co_knowledge.create_decision(
                    store,
                    adapter,
                    title=args.title,
                    context_summary=args.context,
                    options=_split_semi_arg(args.options),
                    chosen_option=args.chosen,
                    rationale=args.rationale,
                    falsification_criteria=args.falsify,
                    assumptions=_split_semi_arg(args.assumptions),
                    watch_terms=_split_list_arg(args.watch),
                    review_in=args.review_in,
                    impact_tier=args.impact,
                    area_key=args.area,
                    project_key=args.project,
                    confidence=args.confidence,
                    write_note=not args.no_note,
                    decision_id=args.decision_id,
                    now=ref_now,
                )
            elif sub_d == "list":
                items = co_knowledge.list_decisions(
                    store,
                    status_filter=args.status,
                    include_history=args.history,
                    now=ref_now,
                )
                data = {"count": len(items), "decisions": items}
            elif sub_d == "review":
                data = co_knowledge.review_decision(
                    store,
                    adapter,
                    args.decision_id,
                    outcome=args.outcome,
                    reason=args.reason,
                    next_review=args.next_review,
                    new_chosen=args.new_chosen,
                    new_falsification=args.new_falsify,
                    now=ref_now,
                )
            elif sub_d == "check":
                alerts = co_knowledge.scan_decision_alerts(
                    store,
                    candidate_text=args.text,
                    candidate_note_rel=args.note,
                    now=ref_now,
                )
                data = {"alert_count": len(alerts), "alerts": alerts}
            else:
                raise co_store.BoundaryError(f"Unknown decision subcommand: {sub_d}")

        elif cmd == "graph":
            sub_g = args.graph_cmd or "overview"
            command_key = f"graph.{sub_g}"
            if sub_g == "overview":
                data = co_knowledge.get_graph_overview(store, top_n=args.top, cluster_filter=args.cluster)
            elif sub_g == "neighbors":
                data = co_knowledge.get_graph_neighbors(store, args.target)
            else:
                raise co_store.BoundaryError(f"Unknown graph subcommand: {sub_g}")

        elif cmd == "lint":
            chk_set = set(_split_list_arg(args.checks)) if args.checks else None
            data = co_knowledge.run_vault_lint(store, checks=chk_set, now=ref_now)
            if args.strict and data["strict_violation"]:
                exit_code = 2

        elif cmd == "resurface":
            items = co_knowledge.resurface_memories(
                store,
                query=args.query,
                project_key=args.project,
                limit=args.limit,
                mark_shown=args.mark_shown,
                now=ref_now,
            )
            data = {"count": len(items), "resurfaced": items}

        elif cmd == "session":
            sub_s = args.session_cmd or "start"
            command_key = f"session.{sub_s}"
            if sub_s == "start":
                data = co_lifecycle.start_session(
                    store,
                    agent_runtime=args.agent,
                    focus_project=args.focus,
                    now=ref_now,
                )
            elif sub_s == "end":
                data = co_lifecycle.end_session(
                    store,
                    adapter,
                    summary=args.summary,
                    next_step=args.next_step,
                    session_id=args.session_id,
                    tag=args.tag,
                    learnings=_split_semi_arg(args.learn),
                    now=ref_now,
                )
            else:
                raise co_store.BoundaryError(f"Unknown session subcommand: {sub_s}")

        elif cmd == "distill":
            sub_ds = args.distill_cmd or "list"
            command_key = f"distill.{sub_ds}"
            if sub_ds == "stage":
                data = co_lifecycle.stage_distill_candidate(
                    store,
                    kind=args.kind,
                    title=args.title,
                    body=args.body,
                    area_key=args.area,
                    rationale=args.rationale,
                    source_note_rel=args.source_note,
                    now=ref_now,
                )
            elif sub_ds == "list":
                cands = co_lifecycle.list_distill_candidates(store, state_filter=args.state)
                data = {"count": len(cands), "candidates": cands}
            elif sub_ds in {"approve", "merge", "reject"}:
                into_p = getattr(args, "into", None)
                data = co_lifecycle.resolve_distill_candidate(
                    store,
                    adapter,
                    args.candidate_id,
                    action=sub_ds,
                    into_rel_path=into_p,
                    now=ref_now,
                )
            else:
                raise co_store.BoundaryError(f"Unknown distill subcommand: {sub_ds}")

        elif cmd == "doctor":
            data = co_lifecycle.run_system_doctor(store, adapter, now=ref_now)
            if data["overall_status"] == "BLOCKED":
                exit_code = 2

        elif cmd == "triage":
            data = co_views.run_inbox_triage(store, now=ref_now)

        elif cmd == "moc":
            data = co_views.generate_moc_atlas(
                store,
                adapter,
                scope=args.scope,
                write_note=args.write,
                target_rel_path=args.note,
                now=ref_now,
            )

        elif cmd == "canvas":
            data = co_views.build_obsidian_canvas(
                store,
                adapter,
                vault_canvas_rel=args.write_canvas,
                now=ref_now,
            )

        elif cmd == "stats":
            data = co_views.compute_telemetry_stats(
                store,
                window_days=args.days,
                now=ref_now,
            )

        elif cmd == "cockpit":
            if args.export_html:
                data = co_cockpit.export_cockpit_snapshot_html(
                    store,
                    adapter,
                    Path(args.export_html),
                    now=ref_now,
                )
            else:
                store.close()
                rc = co_cockpit.serve_cockpit_http(
                    vault_root,
                    state_dir,
                    backend=args.backend,
                    port=args.port,
                    open_browser=args.open,
                )
                return rc, ""

        elif cmd in {"install-hooks", "uninstall-hooks"}:
            act = "install" if cmd == "install-hooks" else "uninstall"
            b_tok = getattr(args, "budget_tokens", 1600)
            data = co_hooks_retro.manage_hooks(
                vault_root,
                Path(__file__).resolve(),
                action=act,
                target=args.target,
                budget_tokens=b_tok,
                now=ref_now,
            )

        elif cmd == "retro":
            data = co_hooks_retro.generate_retrospective(
                store,
                window_days=args.days,
                now=ref_now,
            )

        else:
            raise co_store.BoundaryError(f"Unsupported command: {cmd}")

        sync_dict = {
            "mode": sync_res.mode,
            "files_scanned": sync_res.files_scanned,
            "files_indexed": sync_res.files_indexed,
            "files_deleted": sync_res.files_deleted,
            "files_renamed": sync_res.files_renamed,
            "duration_ms": sync_res.duration_ms,
        }
        envelope = {
            "schema_version": 1,
            "ok": exit_code == 0,
            "command": command_key,
            "backend_mode": adapter.mode,
            "generated_at_utc": co_store.utc_now_iso(ref_now),
            "vault_root": str(vault_root),
            "sync": sync_dict,
            "boundary": BOUNDARY_STATEMENT,
            "data": data,
        }

        if report_path is not None:
            report_path.parent.mkdir(parents=True, exist_ok=True)
            report_path.write_text(json.dumps(envelope, indent=2, ensure_ascii=False, sort_keys=True) + "\n", encoding="utf-8")

        if args.json:
            return exit_code, envelope
        return exit_code, _render_human(command_key, data, vault_root, sync_dict)

    except (co_store.BoundaryError, json.JSONDecodeError, FileNotFoundError) as exc:
        err_payload = {
            "schema_version": 1,
            "ok": False,
            "status": "BLOCKED",
            "error": str(exc),
            "generated_at_utc": co_store.utc_now_iso(ref_now),
            "boundary": BOUNDARY_STATEMENT,
        }
        return 2, (err_payload if args.json else f"BLOCKED: {exc}")
    finally:
        store.close()


def main(argv: Sequence[str] | None = None) -> int:
    _ensure_utf8_stdio()
    code, output = run_cli(argv)
    if isinstance(output, dict):
        print(json.dumps(output, indent=2, ensure_ascii=False, sort_keys=True))
    elif output:
        print(output)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
