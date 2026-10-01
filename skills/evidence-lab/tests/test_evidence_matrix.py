import datetime as dt
import importlib.util
import sys
import unittest
from pathlib import Path


SCRIPT = Path(__file__).parents[1] / "scripts" / "evidence_matrix.py"
SPEC = importlib.util.spec_from_file_location("evidence_matrix", SCRIPT)
matrix = importlib.util.module_from_spec(SPEC)
assert SPEC and SPEC.loader
sys.modules[SPEC.name] = matrix
SPEC.loader.exec_module(matrix)


NOW = dt.datetime(2026, 10, 1, 12, 0, tzinfo=dt.timezone.utc)


def valid_dossier():
    return {
        "schema_version": 1,
        "topic": "Does intervention X improve outcome Y?",
        "research_cutoff_utc": "2026-10-01T00:00:00Z",
        "population": "Adults matching the reviewed trials",
        "claims": [
            {
                "claim": "Intervention X is associated with outcome Y in the reviewed population.",
                "conclusion": "PROMISING_BUT_UNCERTAIN",
                "human_outcome": True,
                "effect_summary": "Small uncertain improvement.",
                "risks": ["Adverse-event certainty is limited."],
                "interactions": ["No interaction conclusion beyond reviewed sources."],
                "sources": [
                    {
                        "type": "randomized_trial",
                        "title": "Verified trial title",
                        "url": "https://example.org/trial",
                        "publication_year": 2026,
                        "population": "Adults",
                        "sample_size": 120,
                        "endpoint": "Prespecified primary endpoint",
                        "result": "Small difference with uncertainty.",
                        "limitations": ["Short follow-up"],
                    }
                ],
            }
        ],
    }


class EvidenceMatrixTests(unittest.TestCase):
    def test_complete_dossier_is_valid(self):
        result = matrix.validate_dossier(valid_dossier(), now=NOW)
        self.assertEqual(result["status"], "VALID")

    def test_mechanistic_source_cannot_support_strong_human_conclusion(self):
        dossier = valid_dossier()
        claim = dossier["claims"][0]
        claim["conclusion"] = "SUPPORTED"
        claim["human_outcome"] = True
        claim["sources"][0]["type"] = "in_vitro"
        result = matrix.validate_dossier(dossier, now=NOW)
        rules = [item["rule"] for item in result["errors"]]
        self.assertIn("human-outcome-without-human-source", rules)
        self.assertIn("strong-conclusion-without-human-evidence", rules)

    def test_risks_and_interactions_are_required(self):
        dossier = valid_dossier()
        dossier["claims"][0]["risks"] = []
        dossier["claims"][0]["interactions"] = []
        result = matrix.validate_dossier(dossier, now=NOW)
        self.assertEqual(result["status"], "BLOCKED")
        self.assertEqual(sum(item["rule"] == "nonempty-list-required" for item in result["errors"]), 2)

    def test_stale_cutoff_requires_review(self):
        dossier = valid_dossier()
        dossier["research_cutoff_utc"] = "2026-01-01T00:00:00Z"
        result = matrix.validate_dossier(dossier, now=NOW)
        self.assertEqual(result["status"], "REVIEW_REQUIRED")
        self.assertIn("stale-research-cutoff", [item["rule"] for item in result["warnings"]])


if __name__ == "__main__":
    unittest.main()
