import importlib.util
import json
import sys
import tempfile
import unittest
from pathlib import Path


SCRIPT = Path(__file__).parents[1] / "scripts" / "supabase_guardian.py"
SPEC = importlib.util.spec_from_file_location("supabase_guardian", SCRIPT)
guardian = importlib.util.module_from_spec(SPEC)
assert SPEC and SPEC.loader
sys.modules[SPEC.name] = guardian
SPEC.loader.exec_module(guardian)


class SupabaseGuardianTests(unittest.TestCase):
    def test_env_file_is_blocker_but_example_is_not(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / ".env").write_text("SECRET=hidden\n", encoding="utf-8")
            (root / ".env.example").write_text("SECRET=replace-me\n", encoding="utf-8")
            (root / ".gitignore").write_text(".env\n", encoding="utf-8")
            findings = guardian.audit_environment(root)
            self.assertEqual([item.rule for item in findings], ["unprotected-env-file"])

    def test_duplicate_migration_and_missing_rls_are_reported(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            migrations = root / "supabase" / "migrations"
            migrations.mkdir(parents=True)
            (migrations / "001_users.sql").write_text("create table public.users(id int);", encoding="utf-8")
            (migrations / "001_other.sql").write_text("select 1;", encoding="utf-8")
            findings, details = guardian.audit_migrations(root)
            rules = [item.rule for item in findings]
            self.assertIn("duplicate-migration-prefix", rules)
            self.assertIn("created-table-without-detected-rls", rules)
            self.assertEqual(details["tables"], ["users"])

    def test_live_check_uses_fixed_read_only_query_and_never_returns_token(self):
        captured = {}

        def requester(url, headers, body, timeout):
            captured.update(url=url, headers=headers, body=body, timeout=timeout)
            return 201, b'[{"ok":1}]'

        token = "test-token-do-not-print"
        result = guardian.run_live_check(
            {"SUPABASE_PROJECT_REF": "abcdefghijklmnopqrst", "SUPABASE_ACCESS_TOKEN": token},
            requester,
        )
        payload = json.loads(captured["body"])
        self.assertEqual(payload, {"query": "select 1 as ok;", "read_only": True})
        self.assertEqual(result["status"], "PASS")
        self.assertNotIn(token, json.dumps(result))

    def test_paused_project_is_actionable(self):
        result = guardian.run_live_check(
            {"SUPABASE_PROJECT_REF": "abcdefghijklmnopqrst", "SUPABASE_ACCESS_TOKEN": "test"},
            lambda *_: (540, b'{"message":"Project is paused"}'),
        )
        self.assertEqual(result["status"], "BLOCKED")
        self.assertIn("Dashboard", result["message"])


if __name__ == "__main__":
    unittest.main()
