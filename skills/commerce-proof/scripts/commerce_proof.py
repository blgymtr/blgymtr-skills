#!/usr/bin/env python3
"""Validate a non-secret commerce evidence matrix."""

from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import time
from pathlib import Path
from typing import Any, Sequence


COMMON = {
    "identity_bound",
    "purchase_succeeded",
    "provider_state_refetched",
    "entitlement_granted",
    "restart_refresh",
    "invalid_signature_rejected",
    "duplicate_event_idempotent",
    "refund_or_revoke_denies_access",
}
SUBSCRIPTION = {
    "subscription_active_allows_access",
    "subscription_cancel_scheduled_handled",
    "subscription_past_due_handled",
    "subscription_expired_denies_access",
}
LIFETIME = {
    "lifetime_paid_grants_access",
    "late_subscription_event_preserves_lifetime",
    "lifetime_refund_revokes_access",
}
PROVIDER = {
    "polar": {"polar_webhook_signature_verified", "polar_customer_state_reflected"},
    "revenuecat": {"revenuecat_restore_purchases", "revenuecat_foreground_refresh", "revenuecat_physical_device_sandbox"},
}
FORBIDDEN_KEYS = re.compile(
    r"(?:^|_)(?:secret|token|password|private_key|service_role|authorization|card_number|cvv|api_key)(?:$|_)",
    re.IGNORECASE,
)
SECRET_VALUES = (
    re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH |DSA )?PRIVATE KEY-----"),
    re.compile(r"\bgh[pousr]_[A-Za-z0-9]{20,}\b"),
    re.compile(r"\bgithub_pat_[A-Za-z0-9_]{20,}\b"),
    re.compile(r"\bsb_secret_[A-Za-z0-9_-]{16,}\b"),
    re.compile(r"\bsbp_[A-Za-z0-9]{20,}\b"),
    re.compile(r"\bsk_(?:live|test)_[A-Za-z0-9]{16,}\b"),
)
VALID_STATUSES = {"PASS", "FAIL", "NOT_RUN", "BLOCKED"}


def parse_time(value: Any) -> dt.datetime | None:
    if not isinstance(value, str) or not value:
        return None
    try:
        parsed = dt.datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        return None
    return parsed.astimezone(dt.timezone.utc)


def scan_for_secrets(value: Any, path: str = "$") -> list[dict[str, str]]:
    findings: list[dict[str, str]] = []
    if isinstance(value, dict):
        for key, child in value.items():
            child_path = f"{path}.{key}"
            if FORBIDDEN_KEYS.search(str(key)):
                findings.append({"path": child_path, "rule": "forbidden-sensitive-field"})
            findings.extend(scan_for_secrets(child, child_path))
    elif isinstance(value, list):
        for index, child in enumerate(value):
            findings.extend(scan_for_secrets(child, f"{path}[{index}]"))
    elif isinstance(value, str):
        for pattern in SECRET_VALUES:
            if pattern.search(value):
                findings.append({"path": path, "rule": "credential-shaped-value"})
                break
    return findings


def required_scenarios(provider: str, offers: set[str]) -> set[str]:
    required = set(COMMON)
    required.update(PROVIDER.get(provider, set()))
    if "subscription" in offers:
        required.update(SUBSCRIPTION)
    if "lifetime" in offers:
        required.update(LIFETIME)
    return required


def validate_manifest(data: Any, now: dt.datetime | None = None, max_age_days: int = 30) -> dict[str, Any]:
    now = now or dt.datetime.now(dt.timezone.utc)
    errors: list[dict[str, str]] = []
    warnings: list[dict[str, str]] = []
    if not isinstance(data, dict):
        return {"status": "BLOCKED", "errors": [{"path": "$", "rule": "manifest-must-be-object"}], "warnings": [], "missing_scenarios": []}

    errors.extend(scan_for_secrets(data))
    provider = data.get("provider")
    if provider not in PROVIDER:
        errors.append({"path": "$.provider", "rule": "unsupported-provider"})
        provider = ""
    environment = data.get("environment")
    if environment not in {"sandbox", "production"}:
        errors.append({"path": "$.environment", "rule": "invalid-environment"})
    offers_value = data.get("offers")
    offers = set(offers_value) if isinstance(offers_value, list) and all(isinstance(item, str) for item in offers_value) else set()
    if not offers or not offers.issubset({"subscription", "lifetime"}):
        errors.append({"path": "$.offers", "rule": "invalid-offers"})
    commit = data.get("app_commit")
    if not isinstance(commit, str) or not re.fullmatch(r"[0-9a-fA-F]{7,64}", commit):
        errors.append({"path": "$.app_commit", "rule": "invalid-or-placeholder-commit"})

    scenarios_value = data.get("scenarios")
    scenarios = scenarios_value if isinstance(scenarios_value, list) else []
    if not isinstance(scenarios_value, list):
        errors.append({"path": "$.scenarios", "rule": "scenarios-must-be-list"})
    indexed: dict[str, dict[str, Any]] = {}
    duplicates: set[str] = set()
    for index, scenario in enumerate(scenarios):
        if not isinstance(scenario, dict):
            errors.append({"path": f"$.scenarios[{index}]", "rule": "scenario-must-be-object"})
            continue
        scenario_id = scenario.get("id")
        if not isinstance(scenario_id, str) or not scenario_id:
            errors.append({"path": f"$.scenarios[{index}].id", "rule": "invalid-scenario-id"})
            continue
        if scenario_id in indexed:
            duplicates.add(scenario_id)
        indexed[scenario_id] = scenario
        status = scenario.get("status")
        if status not in VALID_STATUSES:
            errors.append({"path": f"$.scenarios[{index}].status", "rule": "invalid-status"})
        if status == "PASS":
            tested = parse_time(scenario.get("tested_at_utc"))
            if tested is None:
                errors.append({"path": f"$.scenarios[{index}].tested_at_utc", "rule": "missing-valid-utc-time"})
            elif tested > now + dt.timedelta(minutes=5):
                errors.append({"path": f"$.scenarios[{index}].tested_at_utc", "rule": "future-evidence-time"})
            elif now - tested > dt.timedelta(days=max_age_days):
                warnings.append({"path": f"$.scenarios[{index}].tested_at_utc", "rule": "stale-evidence"})
            evidence = scenario.get("evidence_ref")
            if not isinstance(evidence, str) or not evidence.strip():
                errors.append({"path": f"$.scenarios[{index}].evidence_ref", "rule": "missing-evidence-reference"})

    for duplicate in sorted(duplicates):
        errors.append({"path": "$.scenarios", "rule": f"duplicate-scenario:{duplicate}"})

    required = required_scenarios(provider, offers)
    missing = sorted(required - set(indexed))
    incomplete = sorted(item for item in required & set(indexed) if indexed[item].get("status") != "PASS")
    if environment == "production":
        warnings.append({"path": "$.environment", "rule": "production-evidence-requires-explicit-authorization"})

    if errors:
        status = "BLOCKED"
    elif missing or incomplete or warnings:
        status = "INCOMPLETE"
    else:
        status = "PROVEN"
    return {
        "status": status,
        "provider": provider or None,
        "environment": environment,
        "required_count": len(required),
        "passed_required_count": len(required) - len(missing) - len(incomplete),
        "missing_scenarios": missing,
        "incomplete_scenarios": incomplete,
        "errors": errors,
        "warnings": warnings,
        "boundary": "Matrix completeness only; release readiness and unrelated live systems remain separate.",
    }


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Validate commerce evidence without storing secrets.")
    parser.add_argument("--manifest", required=True)
    parser.add_argument("--report")
    parser.add_argument("--max-age-days", type=int, default=30)
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> int:
    args = parse_args(argv)
    if args.max_age_days < 1 or args.max_age_days > 365:
        print(json.dumps({"error": "max-age-days must be between 1 and 365"}))
        return 2
    manifest_path = Path(args.manifest).expanduser().resolve()
    try:
        data = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        print(json.dumps({"error": f"Could not read manifest: {type(error).__name__}"}))
        return 2
    result = validate_manifest(data, max_age_days=args.max_age_days)
    result["schema_version"] = 1
    result["generated_at_utc"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    output = json.dumps(result, indent=2, sort_keys=True)
    if args.report:
        report_path = Path(args.report).expanduser().resolve()
        report_path.parent.mkdir(parents=True, exist_ok=True)
        report_path.write_text(output + "\n", encoding="utf-8")
    print(output)
    return 0 if result["status"] == "PROVEN" else 2


if __name__ == "__main__":
    raise SystemExit(main())
