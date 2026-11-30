#!/usr/bin/env python3
"""Unit and integration tests for companion-orders Second Brain OS."""
from __future__ import annotations

import datetime as dt
import importlib.util
import json
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT_PATH = Path(__file__).resolve().parents[1] / "scripts" / "companion_orders.py"
SPEC = importlib.util.spec_from_file_location("companion_orders", SCRIPT_PATH)
assert SPEC is not None and SPEC.loader is not None
co_cli = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = co_cli
SPEC.loader.exec_module(co_cli)

import co_lifecycle  # noqa: E402
import co_parser  # noqa: E402


class CompanionOrdersTestSuite(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.base = Path(self._tmp.name)
        self.vault = self.base / "vault"
        self.state = self.base / "external_state"
        self.vault.mkdir(parents=True, exist_ok=True)
        self.now = dt.datetime(2026, 11, 30, 12, 0, 0, tzinfo=dt.timezone.utc)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def _write_vault_file(self, rel_path: str, content: str) -> Path:
        fpath = self.vault / rel_path
        fpath.parent.mkdir(parents=True, exist_ok=True)
        fpath.write_text(content, encoding="utf-8")
        return fpath

    def _run_json(self, *args: str, now: dt.datetime | None = None, beyin_runner=None) -> tuple[int, dict]:
        code, payload = co_cli.run_cli(
            ["--vault", str(self.vault), "--state-dir", str(self.state), "--json", *args],
            now=now or self.now,
            beyin_runner=beyin_runner,
        )
        self.assertIsInstance(payload, dict)
        return code, payload  # type: ignore[return-value]

    def test_boundary_rejects_state_or_report_inside_vault(self) -> None:
        inside_state = self.vault / ".internal-state"
        code, payload = co_cli.run_cli(
            ["--vault", str(self.vault), "--state-dir", str(inside_state), "--json", "sync"],
            now=self.now,
        )
        self.assertEqual(code, 2)
        self.assertFalse(payload["ok"])

        inside_report = self.vault / "audit-report.json"
        code2, payload2 = co_cli.run_cli(
            [
                "--vault",
                str(self.vault),
                "--state-dir",
                str(self.state),
                "--report",
                str(inside_report),
                "--json",
                "sync",
            ],
            now=self.now,
        )
        self.assertEqual(code2, 2)
        self.assertFalse(payload2["ok"])
        self.assertFalse(inside_report.exists())

    def test_incremental_sync_and_rename_preserves_uid_and_defer_count(self) -> None:
        p1 = self._write_vault_file(
            "projects/alpha.md",
            "---\nproject: alpha\n---\n# Alpha Service\n- [ ] Migrate schema [id:: tsk-mig] #P1 [due:: 2026-12-02]\n",
        )
        code, sync1 = self._run_json("sync")
        self.assertEqual(code, 0)
        self.assertEqual(sync1["data"]["files_indexed"], 1)

        # Defer due date twice
        self._run_json("task", "update", "tsk-mig", "--defer", "2026-12-05")
        upd2 = self._run_json("task", "update", "tsk-mig", "--defer", "2026-12-10")[1]["data"]
        self.assertEqual(upd2["defer_count"], 2)

        # Move file to a new path without changing body
        moved_path = self.vault / "archive-active" / "alpha-renamed.md"
        moved_path.parent.mkdir(parents=True, exist_ok=True)
        p1.replace(moved_path)

        code_mv, sync_mv = self._run_json("sync")
        self.assertEqual(code_mv, 0)
        self.assertEqual(sync_mv["data"]["files_renamed"], 1)

        _, orders_res = self._run_json("orders", "list")
        mig_order = next(o for o in orders_res["data"]["orders"] if o["task_id"] == "tsk-mig")
        self.assertEqual(mig_order["defer_count"], 2)
        self.assertEqual(mig_order["source"]["rel_path"], "archive-active/alpha-renamed.md")

    def test_bilingual_turkish_and_english_stemming_and_fts_search(self) -> None:
        self.assertEqual(co_parser.stem_token(co_parser.fold_text("Kitaplarından")), "kitap")
        self.assertEqual(co_parser.stem_token(co_parser.fold_text("Kayıtlarda")), "kayit")

        self._write_vault_file(
            "knowledge/concepts/depolama.md",
            "# Dağıtık Kayıt Mimarisi\nVeritabanı kitaplarından ve sistem kayıtlarından çıkarılan ilkeler.\n",
        )
        self._run_json("sync")
        _, hook_out = co_cli.run_cli(
            [
                "--vault",
                str(self.vault),
                "--state-dir",
                str(self.state),
                "hook",
                "user-prompt",
                "--target",
                "generic",
                "--prompt",
                "kitap ve kayıt mimarisi",
            ],
            now=self.now,
        )
        self.assertIn("knowledge/concepts/depolama.md", hook_out["context_markdown"])

    def test_dag_priority_inheritance_and_cycle_detection(self) -> None:
        self._write_vault_file(
            "projects/engine.md",
            "---\nproject: engine\n---\n# Engine\n"
            "- [ ] Provision test database [id:: tsk-infra] #P2 [est:: 30m]\n"
            "- [ ] Ship production release [id:: tsk-ship] #P0 [blocked-by:: tsk-infra] [est:: 1h]\n"
            "- [ ] Write changelog [id:: tsk-docs] #P1 [est:: 1h]\n",
        )
        _, res = self._run_json("orders", "list")
        orders = res["data"]["orders"]
        # Blocked P0 (tsk-ship) must not appear in unblocked ready orders
        ready_ids = [o["task_id"] for o in orders]
        self.assertNotIn("tsk-ship", ready_ids)
        # P2 blocker (tsk-infra) inherits 0.92 * 40 = 36.8 effective weight + unlock leverage -> ranks #1!
        self.assertEqual(orders[0]["task_id"], "tsk-infra")
        self.assertIn("PRIORITY_INHERITED", orders[0]["flags"])
        self.assertEqual(orders[0]["inherited_from_task_id"], "tsk-ship")

        # Introduce a dependency cycle A <-> B and verify strict lint blocks with exit code 2
        self._write_vault_file(
            "projects/cycle.md",
            "# Cycle\n- [ ] Step A [id:: cyc-a] [blocked-by:: cyc-b]\n- [ ] Step B [id:: cyc-b] [blocked-by:: cyc-a]\n",
        )
        lint_code, lint_res = self._run_json("lint", "--strict")
        self.assertEqual(lint_code, 2)
        self.assertEqual(lint_res["data"]["counts"]["dag_cycles"], 1)

    def test_project_diagnostics_bikeshedding_and_daily_plan(self) -> None:
        pfile = self._write_vault_file(
            "projects/vaporware.md",
            "---\nproject: vaporware\ncreated: 2026-11-01T00:00:00Z\n---\n# Vaporware\n- [ ] Build core MVP #P0 [est:: 2h]\n- [ ] Secondary polish #P0 [est:: 2h]\n- [ ] Extra P0 item #P0 [est:: 2h]\n",
        )
        # Simulate 4 separate note edits across days without completing any task
        for day_offset in (10, 8, 5, 2):
            ts = self.now - dt.timedelta(days=day_offset)
            pfile.write_text(pfile.read_text(encoding="utf-8") + f"\nNotes edit {day_offset}.\n", encoding="utf-8")
            self._run_json("sync", "--full", now=ts)

        _, proj_res = self._run_json("projects", now=self.now)
        vap = next(p for p in proj_res["data"]["projects"] if p["project_key"] == "vaporware")
        self.assertEqual(vap["diagnosis"], "BIKESHEDDING")

        _, plan_res = self._run_json("orders", "plan", "--budget-hours", "5", "--max-p0", "2", now=self.now)
        self.assertEqual(plan_res["data"]["p0_scheduled"], 2)
        self.assertTrue(plan_res["data"]["overloaded"])

    def test_binary_knife_pareto_reduction_and_adr_lock(self) -> None:
        cands = json.dumps(
            [
                {"name": "SQLite Local WAL", "strategic_impact": 9, "unblock_leverage": 9, "speed_inverse_effort": 8, "reversibility": 8},
                {"name": "Lightweight JSONL", "strategic_impact": 6, "unblock_leverage": 6, "speed_inverse_effort": 9, "reversibility": 9},
                {"name": "Heavy Hosted Cluster", "strategic_impact": 5, "unblock_leverage": 4, "speed_inverse_effort": 2, "reversibility": 2},
                {"name": "Custom Binary Format", "strategic_impact": 4, "unblock_leverage": 3, "speed_inverse_effort": 1, "reversibility": 1},
            ]
        )
        code, res = self._run_json(
            "orders",
            "knife",
            "--candidates-json",
            cands,
            "--lock-decision",
            "--title",
            "Storage Engine Selection",
            "--falsify",
            "Switch if concurrent write contention exceeds 50ms p99.",
        )
        self.assertEqual(code, 0)
        data = res["data"]
        self.assertEqual(data["recommended"]["name"], "SQLite Local WAL")
        self.assertEqual(data["runner_up"]["name"], "Lightweight JSONL")
        self.assertEqual(len(data["eliminated_to_icebox"]), 2)
        self.assertIn("locked_decision", data)
        self.assertTrue(data["locked_decision"]["decision_id"].startswith("ADR-2026-"))

    def test_bitemporal_decision_lifecycle_review_due_and_contradiction_radar(self) -> None:
        _, created = self._run_json(
            "decision",
            "new",
            "--title",
            "Single Writer Queue",
            "--context",
            "Prevent lock contention",
            "--options",
            "Single Writer;Multi Writer Pool",
            "--chosen",
            "Single Writer",
            "--rationale",
            "Simpler deterministic serialization",
            "--falsify",
            "Queue latency exceeds 100ms under load",
            "--watch",
            "writer,queue,latency",
            "--review-in",
            "10d",
        )
        dec_id = created["data"]["decision_id"]

        # Add contradicting field note in Turkish & English
        self._write_vault_file(
            "notes/bench-observation.md",
            "# Benchmark\nSingle writer queue iptal edildi because latency exceeded 100ms in load tests.\n",
        )
        future_now = self.now + dt.timedelta(days=15)
        _, chk = self._run_json("decision", "check", now=future_now)
        alert_types = {a["alert_type"] for a in chk["data"]["alerts"]}
        self.assertIn("REVIEW_DUE", alert_types)
        self.assertIn("CONTRADICTION_SUSPECTED", alert_types)

        # Supersede decision -> closes v1 and appends v2
        _, rev = self._run_json(
            "decision",
            "review",
            dec_id,
            "--outcome",
            "supersede",
            "--new-chosen",
            "Partitioned Shards",
            "--reason",
            "Benchmarks falsified single writer at high concurrency.",
            now=future_now,
        )
        self.assertEqual(rev["data"]["previous_version"], 1)
        self.assertEqual(rev["data"]["new_version"], 2)

        _, hist = self._run_json("decision", "list", "--history", now=future_now)
        versions = [d for d in hist["data"]["decisions"] if d["decision_id"] == dec_id]
        self.assertEqual(len(versions), 2)
        self.assertIsNotNone(versions[0]["superseded_at"])
        self.assertIsNone(versions[1]["superseded_at"])
        self.assertEqual(versions[1]["chosen_option"], "Partitioned Shards")

    def test_graph_pagerank_blindspots_and_minhash_duplicates(self) -> None:
        self._write_vault_file(
            "projects/p1.md",
            "# Alpha\nUses [[consensus-raft]] and [[phantom-cache-layer]].\n",
        )
        self._write_vault_file(
            "areas/arch.md",
            "# Architecture\nDepends on [[phantom-cache-layer]] and [[typo-consensuss]].\n",
        )
        self._write_vault_file(
            "knowledge/consensus-raft.md",
            "# Consensus Raft\n" + ("Deterministic state machine replication protocol across cluster nodes. " * 20),
        )
        # Near-duplicate pair
        dup_body = "Idempotent retry queues require deterministic deduplication keys across distributed workers and storage engines."
        self._write_vault_file("notes/retry-a.md", f"# Retry A\n{dup_body}\nExtra line one.\n")
        self._write_vault_file("notes/retry-b.md", f"# Retry B\n{dup_body}\nExtra line two.\n")

        _, gov = self._run_json("graph", "overview")
        blind_titles = [b["title"] for b in gov["data"]["blind_spots"]]
        self.assertIn("phantom-cache-layer", blind_titles)

        _, lint_res = self._run_json("lint")
        self.assertGreaterEqual(lint_res["data"]["counts"]["near_duplicates"], 1)
        broken_targets = {b["raw_target"]: b["suggested_target"] for b in lint_res["data"]["broken_links"]}
        self.assertIn("phantom-cache-layer", broken_targets)
        self.assertEqual(broken_targets.get("typo-consensuss"), "consensus-raft")

    def test_spaced_resurfacing_ebbinghaus_and_cooldown(self) -> None:
        import os

        old_ts = self.now - dt.timedelta(days=35)
        wal_file = self._write_vault_file(
            "knowledge/wal-tuning.md",
            "# WAL Checkpointing\nOptimize SQLite write-ahead log frames and fsync boundaries [[projects/db-core]].\n",
        )
        os.utime(wal_file, (old_ts.timestamp(), old_ts.timestamp()))
        self._run_json("sync", "--full", now=old_ts)

        self._write_vault_file(
            "projects/db-core.md",
            "---\nproject: db-core\n---\n# DB Core\n- [ ] Tune SQLite WAL checkpoint frames #P0\n",
        )
        _, res1 = self._run_json("resurface", "--mark-shown", now=self.now)
        surfaced_paths = [r["rel_path"] for r in res1["data"]["resurfaced"]]
        self.assertIn("knowledge/wal-tuning.md", surfaced_paths)

        # Immediate second call within 7-day cooldown must suppress already-shown note
        _, res2 = self._run_json("resurface", now=self.now + dt.timedelta(days=1))
        surfaced_paths_2 = [r["rel_path"] for r in res2["data"]["resurfaced"]]
        self.assertNotIn("knowledge/wal-tuning.md", surfaced_paths_2)

    def test_session_non_destructive_compaction_and_distillation(self) -> None:
        self._write_vault_file(
            "knowledge/concepts/locking.md",
            "# Atomic File Locking\nAlways acquire an exclusive OS lockfile and verify SHA-256 before replacing notes on disk.\n",
        )
        self._run_json("sync")

        # Stage a near-duplicate rule -> expects MERGE_RECOMMENDED
        _, stg_dup = self._run_json(
            "distill",
            "stage",
            "--kind",
            "concept",
            "--title",
            "Locking Files Atomically",
            "--body",
            "Always acquire an exclusive OS lockfile and verify SHA-256 before replacing notes on disk.",
        )
        self.assertEqual(stg_dup["data"]["recommendation"], "MERGE_RECOMMENDED")

        # Stage a novel rule and approve it
        _, stg_new = self._run_json(
            "distill",
            "stage",
            "--kind",
            "rule",
            "--title",
            "Bounded Hook Budgets",
            "--body",
            "Never inject unbounded context into agent session hooks.",
        )
        self.assertEqual(stg_new["data"]["recommendation"], "PROMOTE_NEW")
        cid = stg_new["data"]["candidate_id"]
        _, app = self._run_json("distill", "approve", cid)
        self.assertEqual(app["data"]["state"], "promoted")
        self.assertTrue((self.vault / app["data"]["target_rel_path"]).is_file())

        # Run multiple large session ends to trigger >3000 char non-destructive archival compaction
        for idx in range(4):
            long_summary = f"Completed milestone batch {idx}: " + ("verified deterministic state transitions " * 25)
            _, send = self._run_json(
                "session",
                "end",
                "--summary",
                long_summary,
                "--next-step",
                f"Proceed to phase {idx + 1}",
                now=self.now + dt.timedelta(hours=idx),
            )
        self.assertTrue((self.vault / "Companion" / "Last-Session.md").is_file())
        self.assertTrue((self.vault / "Companion" / "Archive" / "Last-Session-2026-11.md").is_file())

    def test_hook_token_budget_strict_cap_and_fail_open(self) -> None:
        for i in range(10):
            self._write_vault_file(
                f"projects/proj-{i}.md",
                f"---\nproject: proj-{i}\n---\n# Project {i}\n- [ ] Execute heavy task {i} with detailed description #P0\n",
            )
        self._run_json("sync")

        for target in ("claude", "antigravity", "generic"):
            code, payload = co_cli.run_cli(
                [
                    "--vault",
                    str(self.vault),
                    "--state-dir",
                    str(self.state),
                    "hook",
                    "session-start",
                    "--target",
                    target,
                    "--budget-tokens",
                    "220",
                ],
                now=self.now,
            )
            self.assertEqual(code, 0)
            if target == "claude":
                txt = payload["hookSpecificOutput"]["additionalContext"]
            elif target == "antigravity":
                txt = payload["injectSteps"][0]["ephemeralMessage"]
            else:
                txt = payload["context_markdown"]
            self.assertLessEqual(co_lifecycle.estimate_tokens(txt), 220)

        # Fail-open check on non-existent vault path
        missing_code, _ = co_cli.run_cli(
            ["--vault", str(self.base / "does-not-exist"), "hook", "session-start", "--target", "claude"],
            now=self.now,
        )
        self.assertEqual(missing_code, 0)

    def test_privacy_gate_and_redacted_secret_protection(self) -> None:
        self._write_vault_file(
            "private/medical-record.md",
            "# Confidential Record\nUniqueSecretKeywordAlphaBravo should never appear in search or orders.\n- [ ] Private task #P0\n",
        )
        self._write_vault_file(
            "notes/secret-leak.md",
            f"# Config\nToken: {'ghp_' + ('A' * 36)}\n",
        )
        self._run_json("sync")

        _, brief = self._run_json("brief")
        serialized_brief = json.dumps(brief)
        self.assertNotIn("UniqueSecretKeywordAlphaBravo", serialized_brief)
        self.assertNotIn("ghp_", serialized_brief)

        doc_code, doc_res = self._run_json("doctor")
        self.assertEqual(doc_code, 2)
        self.assertEqual(doc_res["data"]["overall_status"], "BLOCKED")
        self.assertNotIn("ghp_", json.dumps(doc_res))

        # Attempting to add a task containing a credential must be blocked before writing
        bad_code, _ = self._run_json("task", "add", "--text", f"Rotate {'sk-' + ('Z' * 32)}")
        self.assertEqual(bad_code, 2)

    def test_beyin_bridge_delegation(self) -> None:
        # Simulate presence of beyin.py + .beyin-runtime.json
        self._write_vault_file("beyin.py", "# mock\n")
        self._write_vault_file(".beyin-runtime.json", '{"state": "external", "schema": 1}\n')

        calls: list[list[str]] = []

        def fake_beyin_runner(args: list[str], stdin_payload: str | None) -> tuple[int, dict]:
            calls.append(args)
            if args[:1] == ["note-create"] and stdin_payload:
                body = json.loads(stdin_payload)
                dest = self.vault / body["source"]
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_text(body["content"], encoding="utf-8")
                return 0, {"status": "created"}
            if args[:1] == ["sync"]:
                return 0, {"status": "succeeded"}
            return 1, {}

        code, res = self._run_json(
            "task",
            "add",
            "--text",
            "Verify bridge delegation",
            "--prio",
            "P1",
            beyin_runner=fake_beyin_runner,
        )
        self.assertEqual(code, 0)
        self.assertEqual(res["backend_mode"], "beyin-bridge")
        self.assertTrue(any(c[:1] == ["note-create"] for c in calls))
        self.assertTrue(any(c[:1] == ["sync"] for c in calls))

    def test_triage_moc_canvas_and_stats_engines(self) -> None:
        self._write_vault_file(
            "projects/search-core.md",
            "---\nproject: search-core\narea: platform\n---\n# Search Core\n"
            "Deterministic lexical BM25 indexing and write-ahead log compaction.\n"
            "- [ ] Implement token stemmer [id:: tsk-stem] #P0 [est:: 45m]\n"
            "- [ ] Benchmark query latency [id:: tsk-bench] #P1 [blocked-by:: tsk-stem]\n",
        )
        self._write_vault_file(
            "100-Inbox/quick-bm25-idea.md",
            "# Quick BM25 Compaction Note\nIdeas on deterministic lexical BM25 indexing and write-ahead log compaction.\n",
        )

        # 1. Triage routes inbox item to 'search-core'
        t_code, t_res = self._run_json("triage")
        self.assertEqual(t_code, 0)
        self.assertEqual(t_res["data"]["counts"]["inbox_items"], 1)
        routed = t_res["data"]["inbox_routing"][0]
        self.assertEqual(routed["suggested_project"], "search-core")

        # 2. MOC writes fenced block and preserves human prose on subsequent updates
        moc_path = self.vault / "moc" / "search-core-moc.md"
        moc_path.parent.mkdir(parents=True, exist_ok=True)
        moc_path.write_text("# Search Core Atlas\n\nHuman introduction paragraph that must survive.\n", encoding="utf-8")
        m_code, m_res = self._run_json("moc", "--scope", "search-core", "--write")
        self.assertEqual(m_code, 0)
        self.assertEqual(m_res["data"]["written_rel_path"], "moc/search-core-moc.md")
        moc_content = moc_path.read_text(encoding="utf-8")
        self.assertIn("Human introduction paragraph that must survive.", moc_content)
        self.assertIn("<!-- companion-orders:moc:start -->", moc_content)

        # 3. Obsidian JSON Canvas 1.0 export includes project & DAG blocker edge
        c_code, c_res = self._run_json("canvas", "--write-canvas", "dashboards/command.canvas")
        self.assertEqual(c_code, 0)
        self.assertTrue((self.vault / "dashboards" / "command.canvas").is_file())
        self.assertGreaterEqual(c_res["data"]["node_count"], 2)
        edge_labels = [e.get("label") for e in c_res["data"]["canvas"]["edges"]]
        self.assertIn("blocks", edge_labels)

        # 4. Session Say-Do commitment tracking & Telemetry Stats
        _, s_start = self._run_json("session", "start", "--focus", "search-core")
        sid = s_start["data"]["session_id"]
        self.assertIn("tsk-stem", s_start["data"]["committed_order_ids"])
        self._run_json("task", "update", "tsk-stem", "--state", "done")
        self._run_json(
            "session",
            "end",
            "--session-id",
            sid,
            "--summary",
            "Completed token stemmer",
            "--next-step",
            "Run latency benchmark",
        )

        st_code, st_res = self._run_json("stats", "--days", "14")
        self.assertEqual(st_code, 0)
        self.assertEqual(st_res["data"]["sessions"]["say_do_ratio"], 1.0)
        self.assertGreaterEqual(st_res["data"]["tasks"]["completed_in_window"], 1)

    def test_cockpit_html_export_privacy_and_vault_boundary(self) -> None:
        self._write_vault_file("projects/core.md", "---\nproject: core\n---\n# Core\n- [ ] Build graph UI #P0\n")
        self._write_vault_file("private/secret-note.md", "# Private\nTopSecretCockpitString99\n")

        # Exporting inside vault must be blocked
        bad_code, _ = self._run_json("cockpit", "--export-html", str(self.vault / "inside.html"))
        self.assertEqual(bad_code, 2)

        # Exporting outside vault succeeds and excludes private data
        out_html = self.base / "cockpit_snapshot.html"
        ok_code, ok_res = self._run_json("cockpit", "--export-html", str(out_html))
        self.assertEqual(ok_code, 0)
        self.assertTrue(out_html.is_file())
        html_text = out_html.read_text(encoding="utf-8")
        self.assertIn("Brain Control Cockpit", html_text)
        self.assertNotIn("TopSecretCockpitString99", html_text)
        self.assertGreaterEqual(ok_res["data"]["graph_nodes"], 1)

    def test_hook_installer_coexists_with_existing_hooks_and_retro(self) -> None:
        # Seed pre-existing beyin-v3 hook entries
        claude_cfg = self.vault / ".claude" / "settings.local.json"
        claude_cfg.parent.mkdir(parents=True, exist_ok=True)
        claude_cfg.write_text(
            json.dumps({"hooks": {"SessionStart": [{"hooks": [{"type": "command", "command": "python beyin_v3_hook.py"}]}]}}),
            encoding="utf-8",
        )
        ag_cfg = self.vault / ".agents" / "hooks.json"
        ag_cfg.parent.mkdir(parents=True, exist_ok=True)
        ag_cfg.write_text(
            json.dumps({"hooks": {"PreInvocation": [{"name": "beyin-v3", "command": "python beyin_v3_hook.py"}]}}),
            encoding="utf-8",
        )

        i_code, _ = self._run_json("install-hooks", "--target", "all")
        self.assertEqual(i_code, 0)
        installed_claude = claude_cfg.read_text(encoding="utf-8")
        self.assertIn("beyin_v3_hook.py", installed_claude)
        self.assertIn("companion_orders.py", installed_claude)

        # Uninstall removes only companion_orders.py, preserving beyin_v3_hook.py
        u_code, _ = self._run_json("uninstall-hooks", "--target", "all")
        self.assertEqual(u_code, 0)
        after_uninstall = claude_cfg.read_text(encoding="utf-8")
        self.assertIn("beyin_v3_hook.py", after_uninstall)
        self.assertNotIn("companion_orders.py", after_uninstall)

        # Verify retro command
        r_code, r_res = self._run_json("retro", "--days", "7")
        self.assertEqual(r_code, 0)
        self.assertIn("Brain Retrospective", r_res["data"]["markdown_report"])


if __name__ == "__main__":
    unittest.main()
