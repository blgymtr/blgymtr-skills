#!/usr/bin/env python3
"""Validate and calculate an evidence-backed opportunity scorecard."""

from __future__ import annotations

import argparse
import json
import time
from pathlib import Path
from typing import Any, Sequence
from urllib.parse import urlparse


DIMENSIONS = {
    "pain_urgency": 0.18,
    "willingness_to_pay": 0.18,
    "distribution_access": 0.18,
    "differentiation": 0.10,
    "retention_potential": 0.10,
    "founder_advantage": 0.08,
    "build_feasibility": 0.10,
    "platform_legal_safety": 0.08,
}


def direct_https(value: Any) -> bool:
    if not isinstance(value, str):
        return False
    parsed = urlparse(value)
    return parsed.scheme == "https" and bool(parsed.netloc)


def validate(data: Any) -> dict[str, Any]:
    errors: list[dict[str, str]] = []
    warnings: list[dict[str, str]] = []
    if not isinstance(data, dict):
        return {"status": "EVIDENCE_BLOCKED", "errors": [{"path": "$", "rule": "scorecard-must-be-object"}], "warnings": []}
    for field in ("idea", "customer", "job"):
        if not isinstance(data.get(field), str) or not data[field].strip():
            errors.append({"path": f"$.{field}", "rule": "missing-field"})
    scores_value = data.get("scores")
    scores = scores_value if isinstance(scores_value, dict) else {}
    for dimension in DIMENSIONS:
        value = scores.get(dimension)
        if not isinstance(value, (int, float)) or isinstance(value, bool) or value < 0 or value > 5:
            errors.append({"path": f"$.scores.{dimension}", "rule": "score-must-be-0-to-5"})
    evidence_value = data.get("evidence")
    evidence = evidence_value if isinstance(evidence_value, list) else []
    evidence_counts = {dimension: 0 for dimension in DIMENSIONS}
    if not evidence:
        errors.append({"path": "$.evidence", "rule": "evidence-required"})
    for index, item in enumerate(evidence):
        path = f"$.evidence[{index}]"
        if not isinstance(item, dict):
            errors.append({"path": path, "rule": "evidence-must-be-object"})
            continue
        dimension = item.get("dimension")
        if dimension not in DIMENSIONS:
            errors.append({"path": f"{path}.dimension", "rule": "invalid-dimension"})
        else:
            evidence_counts[dimension] += 1
        if not direct_https(item.get("url")):
            errors.append({"path": f"{path}.url", "rule": "direct-https-source-required"})
        for field in ("observed_at_utc", "observation"):
            if not isinstance(item.get(field), str) or not item[field].strip():
                errors.append({"path": f"{path}.{field}", "rule": "missing-field"})
    for dimension, score in scores.items():
        if dimension in DIMENSIONS and isinstance(score, (int, float)) and score >= 3 and evidence_counts[dimension] == 0:
            warnings.append({"path": f"$.scores.{dimension}", "rule": "high-score-without-evidence"})
    experiment = data.get("next_experiment")
    if not isinstance(experiment, dict):
        errors.append({"path": "$.next_experiment", "rule": "next-experiment-required"})
    else:
        for field in ("hypothesis", "success_threshold", "maximum_cost", "stopping_rule"):
            if not isinstance(experiment.get(field), str) or not experiment[field].strip():
                errors.append({"path": f"$.next_experiment.{field}", "rule": "missing-field"})
    kills_value = data.get("kill_conditions")
    kills = kills_value if isinstance(kills_value, list) else []
    if not isinstance(kills_value, list):
        errors.append({"path": "$.kill_conditions", "rule": "kill-conditions-must-be-list"})
    weighted = sum(float(scores.get(name, 0)) * weight for name, weight in DIMENSIONS.items()) if not errors else 0.0
    score_100 = round(weighted / 5 * 100, 2)
    if errors:
        decision = "EVIDENCE_BLOCKED"
    elif kills:
        decision = "KILL"
    elif warnings or score_100 < 55:
        decision = "TEST_CHEAPLY"
    elif score_100 < 75:
        decision = "BUILD_NARROW_MVP"
    else:
        decision = "BUILD_NARROW_MVP"
        warnings.append({"path": "$.scores", "rule": "high-score-still-requires-market-test"})
    return {
        "status": decision,
        "weighted_score_100": score_100,
        "evidence_counts": evidence_counts,
        "errors": errors,
        "warnings": warnings,
        "kill_conditions": kills,
        "boundary": "Structured screening only; source verification and real customer experiments remain required.",
    }


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Validate an evidence-backed idea scorecard.")
    parser.add_argument("--input", required=True)
    parser.add_argument("--report")
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> int:
    args = parse_args(argv)
    try:
        data = json.loads(Path(args.input).expanduser().resolve().read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        print(json.dumps({"error": f"Could not read scorecard: {type(error).__name__}"}))
        return 2
    result = validate(data)
    result["schema_version"] = 1
    result["generated_at_utc"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    output = json.dumps(result, indent=2, sort_keys=True)
    if args.report:
        report_path = Path(args.report).expanduser().resolve()
        report_path.parent.mkdir(parents=True, exist_ok=True)
        report_path.write_text(output + "\n", encoding="utf-8")
    print(output)
    return 2 if result["status"] == "EVIDENCE_BLOCKED" else 0


if __name__ == "__main__":
    raise SystemExit(main())
