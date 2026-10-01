#!/usr/bin/env python3
"""Dependency-free descriptive audit of a redacted closed-trade CSV."""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import json
import math
import statistics
import time
from collections import defaultdict
from pathlib import Path
from typing import Any, Sequence


REQUIRED = {"trade_id", "closed_at", "symbol", "side", "pnl", "fees", "risk_amount", "equity_before", "journal_type"}
JOURNAL_TYPES = {"backtest", "forward", "paper", "live"}
SIDES = {"long", "short"}


def parse_time(value: str) -> dt.datetime | None:
    try:
        parsed = dt.datetime.fromisoformat(value.replace("Z", "+00:00"))
    except (ValueError, AttributeError):
        return None
    if parsed.tzinfo is None:
        return None
    return parsed.astimezone(dt.timezone.utc)


def parse_number(value: str) -> float | None:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def load_trades(path: Path) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[str]]:
    errors: list[dict[str, Any]] = []
    warnings: list[str] = []
    trades: list[dict[str, Any]] = []
    try:
        handle = path.open("r", encoding="utf-8-sig", newline="")
    except OSError as error:
        return [], [{"row": None, "rule": f"file-read-failed:{type(error).__name__}"}], []
    with handle:
        reader = csv.DictReader(handle)
        fields = set(reader.fieldnames or [])
        missing = sorted(REQUIRED - fields)
        if missing:
            return [], [{"row": 1, "rule": "missing-columns", "fields": missing}], []
        seen_ids: set[str] = set()
        journal_types: set[str] = set()
        for row_number, row in enumerate(reader, start=2):
            trade_id = (row.get("trade_id") or "").strip()
            if not trade_id or trade_id in seen_ids:
                errors.append({"row": row_number, "rule": "missing-or-duplicate-trade-id"})
                continue
            seen_ids.add(trade_id)
            closed_at = parse_time((row.get("closed_at") or "").strip())
            if closed_at is None:
                errors.append({"row": row_number, "rule": "invalid-closed-at"})
                continue
            side = (row.get("side") or "").strip().lower()
            journal_type = (row.get("journal_type") or "").strip().lower()
            if side not in SIDES:
                errors.append({"row": row_number, "rule": "invalid-side"})
                continue
            if journal_type not in JOURNAL_TYPES:
                errors.append({"row": row_number, "rule": "invalid-journal-type"})
                continue
            numbers = {name: parse_number(row.get(name, "")) for name in ("pnl", "fees", "risk_amount", "equity_before")}
            if any(value is None for value in numbers.values()):
                errors.append({"row": row_number, "rule": "invalid-number"})
                continue
            if numbers["fees"] < 0:
                errors.append({"row": row_number, "rule": "fees-must-be-nonnegative"})
                continue
            if numbers["risk_amount"] <= 0 or numbers["equity_before"] <= 0:
                errors.append({"row": row_number, "rule": "risk-and-equity-must-be-positive"})
                continue
            net = numbers["pnl"] - numbers["fees"]
            trade = {
                "trade_id": trade_id,
                "closed_at": closed_at,
                "symbol": (row.get("symbol") or "").strip().upper(),
                "side": side,
                "journal_type": journal_type,
                "setup": (row.get("setup") or "unlabelled").strip() or "unlabelled",
                "session": (row.get("session") or "unlabelled").strip() or "unlabelled",
                "net_pnl": net,
                "r_multiple": net / numbers["risk_amount"],
                "risk_pct": 100 * numbers["risk_amount"] / numbers["equity_before"],
            }
            trades.append(trade)
            journal_types.add(journal_type)
        if len(journal_types) > 1:
            warnings.append("mixed-journal-types")
    trades.sort(key=lambda item: (item["closed_at"], item["trade_id"]))
    return trades, errors, warnings


def streaks(values: list[float]) -> tuple[int, int]:
    longest_win = longest_loss = current_win = current_loss = 0
    for value in values:
        if value > 0:
            current_win += 1
            current_loss = 0
        elif value < 0:
            current_loss += 1
            current_win = 0
        else:
            current_win = current_loss = 0
        longest_win = max(longest_win, current_win)
        longest_loss = max(longest_loss, current_loss)
    return longest_win, longest_loss


def metrics(trades: list[dict[str, Any]]) -> dict[str, Any]:
    pnl = [item["net_pnl"] for item in trades]
    r_values = [item["r_multiple"] for item in trades]
    wins = [value for value in pnl if value > 0]
    losses = [value for value in pnl if value < 0]
    gross_profit = sum(wins)
    gross_loss = abs(sum(losses))
    equity_curve = []
    running = 0.0
    peak = 0.0
    max_drawdown = 0.0
    for value in pnl:
        running += value
        peak = max(peak, running)
        max_drawdown = max(max_drawdown, peak - running)
        equity_curve.append(running)
    longest_win, longest_loss = streaks(pnl)
    avg_win = statistics.fmean(wins) if wins else 0.0
    avg_loss = abs(statistics.fmean(losses)) if losses else 0.0
    return {
        "trade_count": len(trades),
        "net_pnl": round(sum(pnl), 6),
        "win_rate": round(len(wins) / len(trades), 6) if trades else None,
        "average_win": round(avg_win, 6),
        "average_loss": round(avg_loss, 6),
        "payoff_ratio": round(avg_win / avg_loss, 6) if avg_loss else None,
        "profit_factor": round(gross_profit / gross_loss, 6) if gross_loss else None,
        "expectancy": round(statistics.fmean(pnl), 6) if trades else None,
        "expectancy_r": round(statistics.fmean(r_values), 6) if trades else None,
        "max_drawdown_currency": round(max_drawdown, 6),
        "max_risk_pct": round(max((item["risk_pct"] for item in trades), default=0.0), 6),
        "longest_win_streak": longest_win,
        "longest_loss_streak": longest_loss,
    }


def segment_metrics(trades: list[dict[str, Any]], field: str) -> list[dict[str, Any]]:
    groups: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for trade in trades:
        groups[str(trade[field])].append(trade)
    return [{"segment": name, **metrics(items)} for name, items in sorted(groups.items())]


def audit(path: Path) -> dict[str, Any]:
    trades, errors, warnings = load_trades(path)
    if errors:
        return {"status": "BLOCKED", "errors": errors, "warnings": warnings, "trade_count": len(trades)}
    count = len(trades)
    if count == 0:
        return {"status": "BLOCKED", "errors": [{"row": None, "rule": "no-valid-trades"}], "warnings": warnings, "trade_count": 0}
    if count < 30:
        warnings.append("exploratory-sample-under-30")
        evidence_band = "EXPLORATORY"
    elif count < 100:
        warnings.append("high-uncertainty-sample-under-100")
        evidence_band = "DESCRIPTIVE_HIGH_UNCERTAINTY"
    else:
        evidence_band = "DESCRIPTIVE"
    types = sorted({item["journal_type"] for item in trades})
    return {
        "status": "REVIEW_REQUIRED" if warnings else "VALID",
        "evidence_band": evidence_band,
        "journal_types": types,
        "date_range_utc": {"from": trades[0]["closed_at"].isoformat(), "to": trades[-1]["closed_at"].isoformat()},
        "metrics": metrics(trades),
        "segments": {
            "symbol": segment_metrics(trades, "symbol"),
            "setup": segment_metrics(trades, "setup"),
            "session": segment_metrics(trades, "session"),
        },
        "errors": errors,
        "warnings": warnings,
        "boundary": "Historical description only; no signal, execution instruction, or future-profit claim.",
    }


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Audit a redacted closed-trade CSV.")
    parser.add_argument("--input", required=True)
    parser.add_argument("--report")
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> int:
    args = parse_args(argv)
    result = audit(Path(args.input).expanduser().resolve())
    result["schema_version"] = 1
    result["generated_at_utc"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    output = json.dumps(result, indent=2, sort_keys=True)
    if args.report:
        report_path = Path(args.report).expanduser().resolve()
        report_path.parent.mkdir(parents=True, exist_ok=True)
        report_path.write_text(output + "\n", encoding="utf-8")
    print(output)
    return 2 if result["status"] == "BLOCKED" else 0


if __name__ == "__main__":
    raise SystemExit(main())
