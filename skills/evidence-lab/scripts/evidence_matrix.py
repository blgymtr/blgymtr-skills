#!/usr/bin/env python3
"""Validate the completeness and causal boundaries of a health evidence dossier."""

from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import time
from pathlib import Path
from typing import Any, Sequence
from urllib.parse import urlparse


SOURCE_TYPES = {
    "guideline",
    "regulator_assessment",
    "systematic_review",
    "meta_analysis",
    "randomized_trial",
    "controlled_human_study",
    "observational_human_study",
    "case_report",
    "animal_study",
    "in_vitro",
    "mechanistic_review",
}
HUMAN_TYPES = {
    "guideline",
    "regulator_assessment",
    "systematic_review",
    "meta_analysis",
    "randomized_trial",
    "controlled_human_study",
    "observational_human_study",
    "case_report",
}
STRONG_CONCLUSIONS = {"SUPPORTED", "NOT_SUPPORTED", "EVIDENCE_OF_HARM"}
CONCLUSIONS = STRONG_CONCLUSIONS | {"PROMISING_BUT_UNCERTAIN", "MECHANISTIC_ONLY", "INSUFFICIENT_EVIDENCE"}
CERTAINTY_WORDS = re.compile(r"\b(proves?|guarantees?|cures?|reverses?|prevents?|eliminates?)\b", re.IGNORECASE)


def parse_utc(value: Any) -> dt.datetime | None:
    if not isinstance(value, str):
        return None
    try:
        parsed = dt.datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        return None
    return parsed.astimezone(dt.timezone.utc)


def valid_url(value: Any) -> bool:
    if not isinstance(value, str):
        return False
    parsed = urlparse(value)
    return parsed.scheme == "https" and bool(parsed.netloc)


def validate_source(source: Any, path: str, current_year: int) -> list[dict[str, str]]:
    issues: list[dict[str, str]] = []
    if not isinstance(source, dict):
        return [{"path": path, "rule": "source-must-be-object"}]
    source_type = source.get("type")
    if source_type not in SOURCE_TYPES:
        issues.append({"path": f"{path}.type", "rule": "invalid-source-type"})
    for field in ("title", "population", "endpoint", "result"):
        if not isinstance(source.get(field), str) or not source[field].strip():
            issues.append({"path": f"{path}.{field}", "rule": "missing-field"})
    if not valid_url(source.get("url")):
        issues.append({"path": f"{path}.url", "rule": "invalid-direct-https-url"})
    year = source.get("publication_year")
    if not isinstance(year, int) or year < 1900 or year > current_year + 1:
        issues.append({"path": f"{path}.publication_year", "rule": "invalid-publication-year"})
    limitations = source.get("limitations")
    if not isinstance(limitations, list) or not limitations or not all(isinstance(item, str) and item.strip() for item in limitations):
        issues.append({"path": f"{path}.limitations", "rule": "missing-limitations"})
    sample_size = source.get("sample_size")
    if source_type in HUMAN_TYPES and source_type not in {"guideline", "regulator_assessment"}:
        if sample_size is not None and (not isinstance(sample_size, int) or sample_size < 1):
            issues.append({"path": f"{path}.sample_size", "rule": "invalid-sample-size"})
    return issues


def validate_dossier(data: Any, now: dt.datetime | None = None, max_cutoff_age_days: int = 45) -> dict[str, Any]:
    now = now or dt.datetime.now(dt.timezone.utc)
    errors: list[dict[str, str]] = []
    warnings: list[dict[str, str]] = []
    if not isinstance(data, dict):
        return {"status": "BLOCKED", "errors": [{"path": "$", "rule": "dossier-must-be-object"}], "warnings": []}

    for field in ("topic", "population"):
        if not isinstance(data.get(field), str) or not data[field].strip():
            errors.append({"path": f"$.{field}", "rule": "missing-field"})
    cutoff = parse_utc(data.get("research_cutoff_utc"))
    if cutoff is None:
        errors.append({"path": "$.research_cutoff_utc", "rule": "invalid-research-cutoff"})
    elif cutoff > now + dt.timedelta(minutes=5):
        errors.append({"path": "$.research_cutoff_utc", "rule": "future-research-cutoff"})
    elif now - cutoff > dt.timedelta(days=max_cutoff_age_days):
        warnings.append({"path": "$.research_cutoff_utc", "rule": "stale-research-cutoff"})

    claims_value = data.get("claims")
    claims = claims_value if isinstance(claims_value, list) else []
    if not claims:
        errors.append({"path": "$.claims", "rule": "claims-required"})
    for claim_index, claim in enumerate(claims):
        path = f"$.claims[{claim_index}]"
        if not isinstance(claim, dict):
            errors.append({"path": path, "rule": "claim-must-be-object"})
            continue
        claim_text = claim.get("claim")
        if not isinstance(claim_text, str) or not claim_text.strip():
            errors.append({"path": f"{path}.claim", "rule": "missing-claim"})
        elif CERTAINTY_WORDS.search(claim_text):
            warnings.append({"path": f"{path}.claim", "rule": "overcertain-claim-language"})
        conclusion = claim.get("conclusion")
        if conclusion not in CONCLUSIONS:
            errors.append({"path": f"{path}.conclusion", "rule": "invalid-conclusion"})
        for field in ("effect_summary",):
            if not isinstance(claim.get(field), str) or not claim[field].strip():
                errors.append({"path": f"{path}.{field}", "rule": "missing-field"})
        for field in ("risks", "interactions"):
            value = claim.get(field)
            if not isinstance(value, list) or not value or not all(isinstance(item, str) and item.strip() for item in value):
                errors.append({"path": f"{path}.{field}", "rule": "nonempty-list-required"})
        sources_value = claim.get("sources")
        sources = sources_value if isinstance(sources_value, list) else []
        if not sources:
            errors.append({"path": f"{path}.sources", "rule": "sources-required"})
        source_types: set[str] = set()
        for source_index, source in enumerate(sources):
            source_path = f"{path}.sources[{source_index}]"
            errors.extend(validate_source(source, source_path, now.year))
            if isinstance(source, dict) and isinstance(source.get("type"), str):
                source_types.add(source["type"])
        has_human = bool(source_types & HUMAN_TYPES)
        if claim.get("human_outcome") is True and not has_human:
            errors.append({"path": f"{path}.human_outcome", "rule": "human-outcome-without-human-source"})
        if conclusion == "MECHANISTIC_ONLY" and has_human:
            warnings.append({"path": f"{path}.conclusion", "rule": "human-source-present-review-mechanistic-label"})
        if conclusion in STRONG_CONCLUSIONS and not has_human:
            errors.append({"path": f"{path}.conclusion", "rule": "strong-conclusion-without-human-evidence"})
        if conclusion == "SUPPORTED" and not source_types.intersection({"guideline", "systematic_review", "meta_analysis", "randomized_trial"}):
            warnings.append({"path": f"{path}.conclusion", "rule": "supported-without-high-level-human-evidence"})

    status = "BLOCKED" if errors else ("REVIEW_REQUIRED" if warnings else "VALID")
    return {
        "status": status,
        "claim_count": len(claims),
        "errors": errors,
        "warnings": warnings,
        "boundary": "Completeness validation only; every citation and interpretation still requires source verification.",
    }


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Validate a health evidence dossier.")
    parser.add_argument("--input", required=True)
    parser.add_argument("--report")
    parser.add_argument("--max-cutoff-age-days", type=int, default=45)
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> int:
    args = parse_args(argv)
    if args.max_cutoff_age_days < 1 or args.max_cutoff_age_days > 365:
        print(json.dumps({"error": "max-cutoff-age-days must be between 1 and 365"}))
        return 2
    input_path = Path(args.input).expanduser().resolve()
    try:
        data = json.loads(input_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        print(json.dumps({"error": f"Could not read dossier: {type(error).__name__}"}))
        return 2
    result = validate_dossier(data, max_cutoff_age_days=args.max_cutoff_age_days)
    result["schema_version"] = 1
    result["generated_at_utc"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    output = json.dumps(result, indent=2, sort_keys=True)
    if args.report:
        report_path = Path(args.report).expanduser().resolve()
        report_path.parent.mkdir(parents=True, exist_ok=True)
        report_path.write_text(output + "\n", encoding="utf-8")
    print(output)
    return 0 if result["status"] == "VALID" else 2


if __name__ == "__main__":
    raise SystemExit(main())
