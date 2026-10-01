#!/usr/bin/env python3
"""Dependency-free voyage result and TCE estimator with explicit units."""

from __future__ import annotations

import argparse
import json
import math
import time
from pathlib import Path
from typing import Any, Sequence


NUMERIC_FIELDS = {
    "cargo_tonnes",
    "freight_per_tonne",
    "commission_percent",
    "sea_days",
    "port_days",
    "bunker_consumption_mt_per_sea_day",
    "bunker_consumption_mt_per_port_day",
    "bunker_price_per_mt",
    "port_costs",
    "canal_costs",
    "other_voyage_costs",
}


def number(value: Any) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    converted = float(value)
    return converted if math.isfinite(converted) else None


def estimate(data: Any) -> dict[str, Any]:
    errors: list[dict[str, str]] = []
    warnings: list[str] = []
    if not isinstance(data, dict):
        return {"status": "BLOCKED", "errors": [{"field": "$", "rule": "input-must-be-object"}], "warnings": []}
    currency = data.get("currency")
    if not isinstance(currency, str) or len(currency.strip()) != 3:
        errors.append({"field": "currency", "rule": "three-letter-currency-required"})
    values: dict[str, float] = {}
    for field in NUMERIC_FIELDS:
        parsed = number(data.get(field))
        if parsed is None or parsed < 0:
            errors.append({"field": field, "rule": "nonnegative-finite-number-required"})
        else:
            values[field] = parsed
    if values.get("cargo_tonnes", 0) <= 0:
        errors.append({"field": "cargo_tonnes", "rule": "must-be-positive"})
    if values.get("sea_days", 0) + values.get("port_days", 0) <= 0:
        errors.append({"field": "duration", "rule": "total-days-must-be-positive"})
    if values.get("commission_percent", 0) > 20:
        warnings.append("unusually-high-commission-review-units")
    assumptions = data.get("assumptions")
    if not isinstance(assumptions, list) or not assumptions or not all(isinstance(item, str) and item.strip() for item in assumptions):
        errors.append({"field": "assumptions", "rule": "nonempty-assumption-list-required"})
    if errors:
        return {"status": "BLOCKED", "errors": errors, "warnings": warnings}

    gross_freight = values["cargo_tonnes"] * values["freight_per_tonne"]
    commission = gross_freight * values["commission_percent"] / 100
    bunker_mt = (
        values["sea_days"] * values["bunker_consumption_mt_per_sea_day"]
        + values["port_days"] * values["bunker_consumption_mt_per_port_day"]
    )
    bunker_cost = bunker_mt * values["bunker_price_per_mt"]
    voyage_costs = bunker_cost + values["port_costs"] + values["canal_costs"] + values["other_voyage_costs"]
    net_voyage_result = gross_freight - commission - voyage_costs
    total_days = values["sea_days"] + values["port_days"]
    tce = net_voyage_result / total_days
    return {
        "status": "ESTIMATE_READY_FOR_REVIEW" if not warnings else "REVIEW_REQUIRED",
        "currency": currency.upper(),
        "units": {"cargo": "metric tonnes", "duration": "days", "tce": f"{currency.upper()}/day"},
        "gross_freight": round(gross_freight, 2),
        "commission": round(commission, 2),
        "bunker_consumption_mt": round(bunker_mt, 3),
        "bunker_cost": round(bunker_cost, 2),
        "port_costs": round(values["port_costs"], 2),
        "canal_costs": round(values["canal_costs"], 2),
        "other_voyage_costs": round(values["other_voyage_costs"], 2),
        "total_voyage_costs_excluding_commission": round(voyage_costs, 2),
        "net_voyage_result": round(net_voyage_result, 2),
        "total_days": round(total_days, 3),
        "tce_per_day": round(tce, 2),
        "assumptions": assumptions,
        "errors": errors,
        "warnings": warnings,
        "boundary": "Commercial estimate only; distances, costs, clauses, sanctions, safety and counterparty authority require current verification.",
    }


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Calculate a reviewable voyage/TCE estimate.")
    parser.add_argument("--input", required=True)
    parser.add_argument("--report")
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> int:
    args = parse_args(argv)
    try:
        data = json.loads(Path(args.input).expanduser().resolve().read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        print(json.dumps({"error": f"Could not read voyage input: {type(error).__name__}"}))
        return 2
    result = estimate(data)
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
