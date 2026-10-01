import csv
import importlib.util
import sys
import tempfile
import unittest
from pathlib import Path


SCRIPT = Path(__file__).parents[1] / "scripts" / "trading_audit.py"
SPEC = importlib.util.spec_from_file_location("trading_audit", SCRIPT)
audit_module = importlib.util.module_from_spec(SPEC)
assert SPEC and SPEC.loader
sys.modules[SPEC.name] = audit_module
SPEC.loader.exec_module(audit_module)


FIELDS = ["trade_id", "closed_at", "symbol", "side", "pnl", "fees", "risk_amount", "equity_before", "journal_type", "setup", "session"]


def write_csv(path, rows):
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=FIELDS)
        writer.writeheader()
        writer.writerows(rows)


def row(trade_id, closed_at, pnl, fees=0, risk=100, equity=10_000):
    return {
        "trade_id": trade_id,
        "closed_at": closed_at,
        "symbol": "EURUSD",
        "side": "long",
        "pnl": pnl,
        "fees": fees,
        "risk_amount": risk,
        "equity_before": equity,
        "journal_type": "live",
        "setup": "breakout",
        "session": "london",
    }


class TradingAuditTests(unittest.TestCase):
    def test_metrics_include_costs_and_drawdown(self):
        trades = [
            {"net_pnl": 100.0, "r_multiple": 1.0, "risk_pct": 1.0},
            {"net_pnl": -50.0, "r_multiple": -0.5, "risk_pct": 1.0},
            {"net_pnl": -25.0, "r_multiple": -0.25, "risk_pct": 1.0},
        ]
        result = audit_module.metrics(trades)
        self.assertEqual(result["net_pnl"], 25.0)
        self.assertEqual(result["profit_factor"], round(100 / 75, 6))
        self.assertEqual(result["max_drawdown_currency"], 75.0)
        self.assertEqual(result["longest_loss_streak"], 2)

    def test_small_valid_journal_is_review_required_not_profitable_claim(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "trades.csv"
            write_csv(path, [row("1", "2026-09-01T10:00:00Z", 110, fees=10), row("2", "2026-09-02T10:00:00Z", -50)])
            result = audit_module.audit(path)
            self.assertEqual(result["status"], "REVIEW_REQUIRED")
            self.assertEqual(result["evidence_band"], "EXPLORATORY")
            self.assertEqual(result["metrics"]["net_pnl"], 50.0)

    def test_duplicate_trade_id_blocks_audit(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "trades.csv"
            write_csv(path, [row("1", "2026-09-01T10:00:00Z", 100), row("1", "2026-09-02T10:00:00Z", -50)])
            result = audit_module.audit(path)
            self.assertEqual(result["status"], "BLOCKED")
            self.assertIn("missing-or-duplicate-trade-id", [item["rule"] for item in result["errors"]])

    def test_mixed_backtest_and_live_is_flagged(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "trades.csv"
            rows = [row("1", "2026-09-01T10:00:00Z", 100), row("2", "2026-09-02T10:00:00Z", -50)]
            rows[0]["journal_type"] = "backtest"
            write_csv(path, rows)
            result = audit_module.audit(path)
            self.assertIn("mixed-journal-types", result["warnings"])


if __name__ == "__main__":
    unittest.main()
