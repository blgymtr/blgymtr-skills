import datetime as dt
import importlib.util
import sys
import unittest
from pathlib import Path


SCRIPT = Path(__file__).parents[1] / "scripts" / "appstore_gate.py"
SPEC = importlib.util.spec_from_file_location("appstore_gate", SCRIPT)
gate = importlib.util.module_from_spec(SPEC)
assert SPEC and SPEC.loader
sys.modules[SPEC.name] = gate
SPEC.loader.exec_module(gate)


NOW = dt.datetime(2026, 10, 1, 12, 0, tzinfo=dt.timezone.utc)


def complete_manifest(capabilities=None):
    capabilities = capabilities or {name: False for name in gate.CAPABILITY_CHECKS}
    required = gate.required_checks(capabilities)
    return {
        "schema_version": 1,
        "app_commit": "abcdef1234567890",
        "version": "1.0.0",
        "build": "1",
        "capabilities": capabilities,
        "checks": [
            {
                "id": check_id,
                "status": "PASS",
                "tested_at_utc": "2026-10-01T11:00:00Z",
                "evidence_ref": f"private-evidence/{index}",
                "device": "iPhone test device",
                "os_version": "iOS test version",
            }
            for index, check_id in enumerate(sorted(required), start=1)
        ],
    }


class AppStoreGateTests(unittest.TestCase):
    def test_base_complete_manifest_is_ready_for_review(self):
        result = gate.validate(complete_manifest(), now=NOW)
        self.assertEqual(result["status"], "READY_FOR_SUBMISSION_REVIEW")

    def test_iap_and_camera_add_required_checks(self):
        capabilities = {name: False for name in gate.CAPABILITY_CHECKS}
        capabilities["in_app_purchases"] = True
        capabilities["camera"] = True
        result = gate.validate(complete_manifest(capabilities), now=NOW)
        self.assertEqual(result["status"], "READY_FOR_SUBMISSION_REVIEW")
        self.assertGreater(result["required_count"], len(gate.BASE))

    def test_missing_restore_is_incomplete(self):
        capabilities = {name: False for name in gate.CAPABILITY_CHECKS}
        capabilities["in_app_purchases"] = True
        manifest = complete_manifest(capabilities)
        manifest["checks"] = [item for item in manifest["checks"] if item["id"] != "restore_purchases"]
        result = gate.validate(manifest, now=NOW)
        self.assertEqual(result["status"], "INCOMPLETE")
        self.assertIn("restore_purchases", result["missing_checks"])

    def test_physical_device_check_requires_device_and_os(self):
        capabilities = {name: False for name in gate.CAPABILITY_CHECKS}
        capabilities["in_app_purchases"] = True
        manifest = complete_manifest(capabilities)
        item = next(row for row in manifest["checks"] if row["id"] == "physical_device_sandbox_purchase")
        item["device"] = None
        item["os_version"] = None
        result = gate.validate(manifest, now=NOW)
        self.assertEqual(result["status"], "BLOCKED")


if __name__ == "__main__":
    unittest.main()
