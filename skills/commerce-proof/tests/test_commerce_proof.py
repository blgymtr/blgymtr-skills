import datetime as dt
import importlib.util
import json
import sys
import unittest
from pathlib import Path


SCRIPT = Path(__file__).parents[1] / "scripts" / "commerce_proof.py"
SPEC = importlib.util.spec_from_file_location("commerce_proof", SCRIPT)
proof = importlib.util.module_from_spec(SPEC)
assert SPEC and SPEC.loader
sys.modules[SPEC.name] = proof
SPEC.loader.exec_module(proof)


NOW = dt.datetime(2026, 10, 1, 12, 0, tzinfo=dt.timezone.utc)


def complete_manifest(provider="polar", offers=None):
    offers = offers or {"subscription", "lifetime"}
    required = proof.required_scenarios(provider, set(offers))
    return {
        "schema_version": 1,
        "provider": provider,
        "environment": "sandbox",
        "offers": sorted(offers),
        "app_commit": "abcdef1234567890",
        "scenarios": [
            {
                "id": scenario,
                "status": "PASS",
                "tested_at_utc": "2026-10-01T11:00:00Z",
                "evidence_ref": f"sandbox-run/{index}",
            }
            for index, scenario in enumerate(sorted(required), start=1)
        ],
    }


class CommerceProofTests(unittest.TestCase):
    def test_complete_polar_matrix_is_proven(self):
        result = proof.validate_manifest(complete_manifest(), now=NOW)
        self.assertEqual(result["status"], "PROVEN")
        self.assertEqual(result["passed_required_count"], result["required_count"])

    def test_complete_revenuecat_matrix_is_proven(self):
        result = proof.validate_manifest(complete_manifest("revenuecat", {"lifetime"}), now=NOW)
        self.assertEqual(result["status"], "PROVEN")

    def test_missing_refund_scenario_is_incomplete(self):
        manifest = complete_manifest()
        manifest["scenarios"] = [item for item in manifest["scenarios"] if item["id"] != "lifetime_refund_revokes_access"]
        result = proof.validate_manifest(manifest, now=NOW)
        self.assertEqual(result["status"], "INCOMPLETE")
        self.assertIn("lifetime_refund_revokes_access", result["missing_scenarios"])

    def test_sensitive_fields_block_manifest_without_returning_value(self):
        manifest = complete_manifest()
        sensitive_value = "sk_" + "live_ABCDEFGHIJKLMNOPQRSTUVWXYZ"
        manifest["api_token"] = sensitive_value
        result = proof.validate_manifest(manifest, now=NOW)
        self.assertEqual(result["status"], "BLOCKED")
        self.assertNotIn(sensitive_value, json.dumps(result))

    def test_checkout_only_is_not_proof(self):
        manifest = complete_manifest()
        manifest["scenarios"] = [item for item in manifest["scenarios"] if item["id"] == "purchase_succeeded"]
        result = proof.validate_manifest(manifest, now=NOW)
        self.assertEqual(result["status"], "INCOMPLETE")
        self.assertGreater(len(result["missing_scenarios"]), 5)


if __name__ == "__main__":
    unittest.main()
