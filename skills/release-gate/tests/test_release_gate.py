import importlib.util
import json
import sys
import tempfile
import unittest
from pathlib import Path


SCRIPT = Path(__file__).parents[1] / "scripts" / "release_gate.py"
SPEC = importlib.util.spec_from_file_location("release_gate", SCRIPT)
release_gate = importlib.util.module_from_spec(SPEC)
assert SPEC and SPEC.loader
sys.modules[SPEC.name] = release_gate
SPEC.loader.exec_module(release_gate)


class ReleaseGateTests(unittest.TestCase):
    def test_secret_value_is_never_returned(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            secret = "ghp_" + "ABCDEFGHIJKLMNOPQRSTUVWXYZ123456"
            (root / "bad.txt").write_text(f"TOKEN={secret}\n", encoding="utf-8")
            findings = release_gate.scan_secrets(root)
            serialized = json.dumps([release_gate.asdict(item) for item in findings])
            self.assertTrue(any(item.rule == "github-token" for item in findings))
            self.assertNotIn(secret, serialized)

    def test_real_env_file_is_a_blocker_but_example_is_allowed(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / ".env").write_text("PLACEHOLDER=true\n", encoding="utf-8")
            (root / ".env.example").write_text("TOKEN=replace-me\n", encoding="utf-8")
            findings = release_gate.scan_secrets(root)
            env_findings = [item for item in findings if item.rule == "unprotected-env-file"]
            self.assertEqual([item.path for item in env_findings], [".env"])

    def test_node_checks_are_discovered_in_stable_order(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            package = {
                "scripts": {
                    "build": "builder",
                    "test": "tester",
                    "lint": "linter",
                    "typecheck": "checker",
                }
            }
            (root / "package.json").write_text(json.dumps(package), encoding="utf-8")
            checks = release_gate.discover_checks(root)
            self.assertEqual(
                [item.name for item in checks],
                ["node:typecheck", "node:lint", "node:test", "node:build"],
            )

    def test_configured_check_resolves_current_python(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            config = {
                "checks": [
                    {
                        "name": "unit",
                        "command": ["{python}", "-m", "unittest"],
                    }
                ]
            }
            (root / ".release-gate.json").write_text(json.dumps(config), encoding="utf-8")
            checks = release_gate.configured_checks(root)
            self.assertEqual(checks[0].name, "configured:unit")
            self.assertEqual(checks[0].command[0], sys.executable)

    def test_clean_git_repo_with_passing_check_is_verified_local_only(self):
        checks = [release_gate.CheckResult("test", ["tool"], "PASS", exit_code=0)]
        local, decision = release_gate.classify(
            [],
            {"is_repository": True, "clean": True},
            checks,
            ran_checks=True,
        )
        self.assertEqual(local, "VERIFIED_LOCAL")
        self.assertEqual(decision, "HOLD_FOR_EXTERNAL_VERIFICATION")

    def test_dirty_repo_is_blocked(self):
        local, decision = release_gate.classify(
            [],
            {"is_repository": True, "clean": False},
            [],
            ran_checks=False,
        )
        self.assertEqual((local, decision), ("BLOCKED", "DO_NOT_RELEASE"))

    def test_report_path_inside_repo_is_recognized(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp).resolve()
            self.assertTrue(release_gate.is_within(root / "report.json", root))
            self.assertFalse(release_gate.is_within(root.parent / "report.json", root))


if __name__ == "__main__":
    unittest.main()
