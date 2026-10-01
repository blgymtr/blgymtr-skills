import importlib.util
import sys
import unittest
from pathlib import Path


SCRIPT = Path(__file__).parents[1] / "scripts" / "opportunity_score.py"
SPEC = importlib.util.spec_from_file_location("opportunity_score", SCRIPT)
score = importlib.util.module_from_spec(SPEC)
assert SPEC and SPEC.loader
sys.modules[SPEC.name] = score
SPEC.loader.exec_module(score)


def valid_scorecard(value=3):
    return {
        "schema_version": 1,
        "idea": "Narrow paid outcome",
        "customer": "Reachable customer",
        "job": "Painful job",
        "scores": {name: value for name in score.DIMENSIONS},
        "evidence": [
            {"dimension": name, "url": f"https://example.org/{name}", "observed_at_utc": "2026-10-01T00:00:00Z", "observation": "Direct observation"}
            for name in score.DIMENSIONS
        ],
        "kill_conditions": [],
        "next_experiment": {"hypothesis": "Customers pay", "success_threshold": "3 paid pilots", "maximum_cost": "$100", "stopping_rule": "Stop after 20 qualified contacts"},
    }


class OpportunityScoreTests(unittest.TestCase):
    def test_complete_mid_score_builds_narrow_mvp(self):
        result = score.validate(valid_scorecard(3))
        self.assertEqual(result["status"], "BUILD_NARROW_MVP")
        self.assertEqual(result["weighted_score_100"], 60.0)

    def test_kill_condition_overrides_score(self):
        data = valid_scorecard(5)
        data["kill_conditions"] = ["Required dataset cannot be licensed"]
        self.assertEqual(score.validate(data)["status"], "KILL")

    def test_high_unsupported_score_requires_cheap_test(self):
        data = valid_scorecard(5)
        data["evidence"] = []
        result = score.validate(data)
        self.assertEqual(result["status"], "EVIDENCE_BLOCKED")

    def test_missing_stopping_rule_blocks(self):
        data = valid_scorecard()
        data["next_experiment"]["stopping_rule"] = ""
        self.assertEqual(score.validate(data)["status"], "EVIDENCE_BLOCKED")


if __name__ == "__main__":
    unittest.main()
