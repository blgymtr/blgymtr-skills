import importlib.util
import sys
import unittest
from pathlib import Path


SCRIPT = Path(__file__).parents[1] / "scripts" / "voyage_estimate.py"
SPEC = importlib.util.spec_from_file_location("voyage_estimate", SCRIPT)
voyage = importlib.util.module_from_spec(SPEC)
assert SPEC and SPEC.loader
sys.modules[SPEC.name] = voyage
SPEC.loader.exec_module(voyage)


def valid_input():
    return {
        "schema_version": 1,
        "currency": "USD",
        "cargo_tonnes": 50_000,
        "freight_per_tonne": 20,
        "commission_percent": 3.75,
        "sea_days": 20,
        "port_days": 5,
        "bunker_consumption_mt_per_sea_day": 25,
        "bunker_consumption_mt_per_port_day": 3,
        "bunker_price_per_mt": 650,
        "port_costs": 120_000,
        "canal_costs": 0,
        "other_voyage_costs": 25_000,
        "assumptions": ["Source-dated values required before use."],
    }


class VoyageEstimateTests(unittest.TestCase):
    def test_known_estimate(self):
        result = voyage.estimate(valid_input())
        self.assertEqual(result["status"], "ESTIMATE_READY_FOR_REVIEW")
        self.assertEqual(result["gross_freight"], 1_000_000)
        self.assertEqual(result["commission"], 37_500)
        self.assertEqual(result["bunker_consumption_mt"], 515)
        self.assertEqual(result["net_voyage_result"], 482_750)
        self.assertEqual(result["tce_per_day"], 19_310)

    def test_negative_cost_blocks(self):
        data = valid_input()
        data["port_costs"] = -1
        self.assertEqual(voyage.estimate(data)["status"], "BLOCKED")

    def test_missing_assumptions_blocks(self):
        data = valid_input()
        data["assumptions"] = []
        self.assertEqual(voyage.estimate(data)["status"], "BLOCKED")

    def test_high_commission_requires_review(self):
        data = valid_input()
        data["commission_percent"] = 25
        result = voyage.estimate(data)
        self.assertEqual(result["status"], "REVIEW_REQUIRED")


if __name__ == "__main__":
    unittest.main()
