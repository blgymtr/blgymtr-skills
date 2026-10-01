#!/usr/bin/env python3
"""Validate a redacted App Store launch evidence matrix."""

from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import time
from pathlib import Path
from typing import Any, Sequence


BASE = {
    "release_archive_signed",
    "clean_install",
    "upgrade_install",
    "cold_launch",
    "background_foreground",
    "offline_behavior",
    "network_interruption",
    "permission_denial_paths",
    "privacy_manifest_reviewed",
    "app_privacy_answers_reviewed",
    "privacy_policy_url_opened_signed_out",
    "support_url_opened_signed_out",
    "screenshots_match_build",
    "metadata_matches_build",
    "review_notes_prepared",
}
ACCOUNT = {"account_signup_signin", "session_restoration", "logout", "account_deletion"}
IAP = {
    "physical_device_sandbox_purchase",
    "restore_purchases",
    "purchase_launch_refresh",
    "purchase_foreground_refresh",
    "purchase_expiry_or_cancel",
    "purchase_refund_or_revoke",
    "purchase_offline_behavior",
    "paywall_products_match_store",
}
CAMERA = {"camera_permission_allow_deny", "camera_capture", "camera_interruption", "camera_low_storage", "camera_representative_lighting", "camera_thermal_check"}
MICROPHONE = {"microphone_permission_allow_deny", "microphone_recording", "audio_interruption"}
LOCATION = {"location_permission_allow_deny", "location_accuracy_lifecycle"}
NOTIFICATIONS = {"notification_permission_allow_deny", "notification_deeplink"}
UGC = {"ugc_report", "ugc_block", "ugc_moderation", "ugc_abuse_contact"}
CAPABILITY_CHECKS = {
    "accounts": ACCOUNT,
    "in_app_purchases": IAP,
    "camera": CAMERA,
    "microphone": MICROPHONE,
    "location": LOCATION,
    "notifications": NOTIFICATIONS,
    "user_generated_content": UGC,
}
FORBIDDEN_KEYS = re.compile(r"(?:^|_)(?:secret|token|password|private_key|receipt|api_key|recovery_code)(?:$|_)", re.IGNORECASE)
VALID_STATUSES = {"PASS", "FAIL", "NOT_RUN", "BLOCKED"}


def parse_time(value: Any) -> dt.datetime | None:
    if not isinstance(value, str):
        return None
    try:
        parsed = dt.datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    return parsed.astimezone(dt.timezone.utc) if parsed.tzinfo else None


def sensitive_fields(value: Any, path: str = "$") -> list[dict[str, str]]:
    findings: list[dict[str, str]] = []
    if isinstance(value, dict):
        for key, child in value.items():
            child_path = f"{path}.{key}"
            if FORBIDDEN_KEYS.search(str(key)):
                findings.append({"path": child_path, "rule": "forbidden-sensitive-field"})
            findings.extend(sensitive_fields(child, child_path))
    elif isinstance(value, list):
        for index, child in enumerate(value):
            findings.extend(sensitive_fields(child, f"{path}[{index}]"))
    return findings


def required_checks(capabilities: dict[str, bool]) -> set[str]:
    checks = set(BASE)
    for capability, additions in CAPABILITY_CHECKS.items():
        if capabilities.get(capability) is True:
            checks.update(additions)
    return checks


def validate(data: Any, now: dt.datetime | None = None, max_age_days: int = 30) -> dict[str, Any]:
    now = now or dt.datetime.now(dt.timezone.utc)
    errors = sensitive_fields(data)
    warnings: list[dict[str, str]] = []
    if not isinstance(data, dict):
        return {"status": "BLOCKED", "errors": [{"path": "$", "rule": "manifest-must-be-object"}], "warnings": [], "missing_checks": []}
    commit = data.get("app_commit")
    if not isinstance(commit, str) or not re.fullmatch(r"[0-9a-fA-F]{7,64}", commit):
        errors.append({"path": "$.app_commit", "rule": "invalid-or-placeholder-commit"})
    for field in ("version", "build"):
        if not isinstance(data.get(field), str) or not data[field].strip():
            errors.append({"path": f"$.{field}", "rule": "missing-field"})
    capabilities_value = data.get("capabilities")
    capabilities = capabilities_value if isinstance(capabilities_value, dict) else {}
    for name in CAPABILITY_CHECKS:
        if not isinstance(capabilities.get(name), bool):
            errors.append({"path": f"$.capabilities.{name}", "rule": "boolean-required"})
    required = required_checks(capabilities)
    checks_value = data.get("checks")
    checks = checks_value if isinstance(checks_value, list) else []
    if not isinstance(checks_value, list):
        errors.append({"path": "$.checks", "rule": "checks-must-be-list"})
    indexed: dict[str, dict[str, Any]] = {}
    duplicates: set[str] = set()
    for index, item in enumerate(checks):
        path = f"$.checks[{index}]"
        if not isinstance(item, dict):
            errors.append({"path": path, "rule": "check-must-be-object"})
            continue
        check_id = item.get("id")
        if not isinstance(check_id, str) or not check_id:
            errors.append({"path": f"{path}.id", "rule": "invalid-check-id"})
            continue
        if check_id in indexed:
            duplicates.add(check_id)
        indexed[check_id] = item
        status = item.get("status")
        if status not in VALID_STATUSES:
            errors.append({"path": f"{path}.status", "rule": "invalid-status"})
        if status == "PASS":
            tested = parse_time(item.get("tested_at_utc"))
            if tested is None:
                errors.append({"path": f"{path}.tested_at_utc", "rule": "valid-utc-time-required"})
            elif tested > now + dt.timedelta(minutes=5):
                errors.append({"path": f"{path}.tested_at_utc", "rule": "future-evidence-time"})
            elif now - tested > dt.timedelta(days=max_age_days):
                warnings.append({"path": f"{path}.tested_at_utc", "rule": "stale-evidence"})
            if not isinstance(item.get("evidence_ref"), str) or not item["evidence_ref"].strip():
                errors.append({"path": f"{path}.evidence_ref", "rule": "evidence-reference-required"})
            if check_id.startswith(("physical_device_", "camera_", "microphone_")):
                if not isinstance(item.get("device"), str) or not item["device"].strip():
                    errors.append({"path": f"{path}.device", "rule": "physical-device-required"})
                if not isinstance(item.get("os_version"), str) or not item["os_version"].strip():
                    errors.append({"path": f"{path}.os_version", "rule": "os-version-required"})
    for duplicate in sorted(duplicates):
        errors.append({"path": "$.checks", "rule": f"duplicate-check:{duplicate}"})
    missing = sorted(required - set(indexed))
    incomplete = sorted(item for item in required & set(indexed) if indexed[item].get("status") != "PASS")
    if errors:
        status = "BLOCKED"
    elif missing or incomplete or warnings:
        status = "INCOMPLETE"
    else:
        status = "READY_FOR_SUBMISSION_REVIEW"
    return {
        "status": status,
        "required_count": len(required),
        "passed_required_count": len(required) - len(missing) - len(incomplete),
        "missing_checks": missing,
        "incomplete_checks": incomplete,
        "errors": errors,
        "warnings": warnings,
        "boundary": "Evidence matrix only; no upload, submission, approval guarantee, or release authorization.",
    }


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Validate App Store launch evidence.")
    parser.add_argument("--manifest", required=True)
    parser.add_argument("--report")
    parser.add_argument("--max-age-days", type=int, default=30)
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> int:
    args = parse_args(argv)
    path = Path(args.manifest).expanduser().resolve()
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        print(json.dumps({"error": f"Could not read manifest: {type(error).__name__}"}))
        return 2
    result = validate(data, max_age_days=args.max_age_days)
    result["schema_version"] = 1
    result["generated_at_utc"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    output = json.dumps(result, indent=2, sort_keys=True)
    if args.report:
        report_path = Path(args.report).expanduser().resolve()
        report_path.parent.mkdir(parents=True, exist_ok=True)
        report_path.write_text(output + "\n", encoding="utf-8")
    print(output)
    return 0 if result["status"] == "READY_FOR_SUBMISSION_REVIEW" else 2


if __name__ == "__main__":
    raise SystemExit(main())
