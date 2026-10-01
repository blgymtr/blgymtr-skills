#!/usr/bin/env python3
"""Dependency-free repository release preflight.

The scanner never prints matching secret values. It can optionally execute a small,
reviewable set of project-provided verification commands.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import time
from dataclasses import dataclass, asdict
from pathlib import Path
from typing import Iterable, Sequence


EXCLUDED_DIRS = {
    ".git",
    ".hg",
    ".svn",
    ".next",
    ".nuxt",
    ".expo",
    ".venv",
    "venv",
    "node_modules",
    "dist",
    "build",
    "coverage",
    "DerivedData",
    "__pycache__",
}
MAX_TEXT_BYTES = 2_000_000
SENSITIVE_ENV_NAMES = re.compile(
    r"^\.env(?:\..+)?$",
    re.IGNORECASE,
)
SAFE_ENV_SUFFIXES = (".example", ".sample", ".template")


@dataclass(frozen=True)
class SecretRule:
    name: str
    pattern: re.Pattern[str]


SECRET_RULES = (
    SecretRule(
        "private-key",
        re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH |DSA )?PRIVATE KEY-----"),
    ),
    SecretRule("github-token", re.compile(r"\bgh[pousr]_[A-Za-z0-9]{20,}\b")),
    SecretRule("github-fine-grained-token", re.compile(r"\bgithub_pat_[A-Za-z0-9_]{20,}\b")),
    SecretRule("aws-access-key", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    SecretRule("supabase-secret-key", re.compile(r"\bsb_secret_[A-Za-z0-9_-]{16,}\b")),
    SecretRule("supabase-access-token", re.compile(r"\bsbp_[A-Za-z0-9]{20,}\b")),
    SecretRule("stripe-live-secret", re.compile(r"\bsk_live_[A-Za-z0-9]{16,}\b")),
    SecretRule("google-api-key", re.compile(r"\bAIza[0-9A-Za-z_-]{30,}\b")),
    SecretRule(
        "credentialed-postgres-url",
        re.compile(r"postgres(?:ql)?://[^\s:/]+:[^\s@/]+@[^\s]+", re.IGNORECASE),
    ),
)


@dataclass
class Finding:
    rule: str
    path: str
    line: int | None
    severity: str = "BLOCKER"


@dataclass
class CheckResult:
    name: str
    command: list[str]
    status: str
    exit_code: int | None = None
    duration_seconds: float | None = None
    note: str | None = None


def relative(path: Path, root: Path) -> str:
    return path.relative_to(root).as_posix()


def is_within(path: Path, root: Path) -> bool:
    try:
        path.relative_to(root)
        return True
    except ValueError:
        return False


def iter_candidate_files(root: Path) -> Iterable[Path]:
    for current_root, dirs, files in os.walk(root, followlinks=False):
        dirs[:] = sorted(d for d in dirs if d not in EXCLUDED_DIRS)
        base = Path(current_root)
        for filename in sorted(files):
            path = base / filename
            try:
                if path.is_symlink() or path.stat().st_size > MAX_TEXT_BYTES:
                    continue
            except OSError:
                continue
            yield path


def looks_binary(data: bytes) -> bool:
    return b"\x00" in data[:8192]


def sensitive_env_file(path: Path) -> bool:
    name = path.name.lower()
    return bool(SENSITIVE_ENV_NAMES.match(name)) and not name.endswith(SAFE_ENV_SUFFIXES)


def scan_secrets(root: Path) -> list[Finding]:
    findings: list[Finding] = []
    for path in iter_candidate_files(root):
        rel = relative(path, root)
        if sensitive_env_file(path):
            findings.append(Finding("unprotected-env-file", rel, None))
        try:
            data = path.read_bytes()
        except OSError:
            continue
        if looks_binary(data):
            continue
        text = data.decode("utf-8", errors="replace")
        for line_number, line in enumerate(text.splitlines(), start=1):
            for rule in SECRET_RULES:
                if rule.pattern.search(line):
                    findings.append(Finding(rule.name, rel, line_number))
    return findings


def run_capture(command: Sequence[str], cwd: Path, timeout: int = 20) -> subprocess.CompletedProcess[str] | None:
    try:
        return subprocess.run(
            list(command),
            cwd=cwd,
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=timeout,
            check=False,
        )
    except (FileNotFoundError, subprocess.TimeoutExpired, OSError):
        return None


def git_metadata(root: Path) -> dict[str, object]:
    inside = run_capture(["git", "rev-parse", "--is-inside-work-tree"], root)
    if inside is None or inside.returncode != 0 or inside.stdout.strip() != "true":
        return {"is_repository": False, "clean": False, "branch": None, "commit": None}

    status = run_capture(["git", "status", "--porcelain"], root)
    branch = run_capture(["git", "branch", "--show-current"], root)
    commit = run_capture(["git", "rev-parse", "HEAD"], root)
    return {
        "is_repository": True,
        "clean": status is not None and status.returncode == 0 and not status.stdout.strip(),
        "branch": branch.stdout.strip() if branch and branch.returncode == 0 else None,
        "commit": commit.stdout.strip() if commit and commit.returncode == 0 else None,
    }


def load_package_json(root: Path) -> dict[str, object] | None:
    path = root / "package.json"
    if not path.is_file():
        return None
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    return value if isinstance(value, dict) else None


def node_runner(root: Path) -> str:
    if (root / "pnpm-lock.yaml").is_file():
        return "pnpm"
    if (root / "yarn.lock").is_file():
        return "yarn"
    if (root / "bun.lock").is_file() or (root / "bun.lockb").is_file():
        return "bun"
    return "npm"


def configured_checks(root: Path) -> list[CheckResult]:
    path = root / ".release-gate.json"
    if not path.is_file():
        return []
    try:
        config = json.loads(path.read_text(encoding="utf-8"))
        raw_checks = config.get("checks", [])
        if not isinstance(raw_checks, list):
            raise ValueError("checks must be a list")
        checks: list[CheckResult] = []
        for index, raw in enumerate(raw_checks):
            if not isinstance(raw, dict):
                raise ValueError(f"check {index} must be an object")
            name = raw.get("name")
            command = raw.get("command")
            if not isinstance(name, str) or not name.strip():
                raise ValueError(f"check {index} has no valid name")
            if not isinstance(command, list) or not command or not all(isinstance(part, str) and part for part in command):
                raise ValueError(f"check {index} has no valid command array")
            resolved = [sys.executable if part == "{python}" else part for part in command]
            checks.append(CheckResult(f"configured:{name}", resolved, "NOT_RUN"))
        return checks
    except (OSError, json.JSONDecodeError, ValueError) as error:
        return [
            CheckResult(
                "configured:manifest",
                ["<invalid-config>"],
                "BLOCKED",
                note=f"Invalid .release-gate.json: {error}",
            )
        ]


def discover_checks(root: Path) -> list[CheckResult]:
    checks: list[CheckResult] = configured_checks(root)
    package = load_package_json(root)
    if package:
        scripts = package.get("scripts", {})
        scripts = scripts if isinstance(scripts, dict) else {}
        runner = node_runner(root)
        for name in ("typecheck", "lint", "test", "build"):
            if name in scripts:
                command = [runner, "run", name]
                checks.append(CheckResult(f"node:{name}", command, "NOT_RUN"))

    pyproject = root / "pyproject.toml"
    requirements = root / "requirements.txt"
    if pyproject.is_file() or requirements.is_file():
        text = ""
        if pyproject.is_file():
            text = pyproject.read_text(encoding="utf-8", errors="replace").lower()
        if "ruff" in text:
            checks.append(CheckResult("python:ruff", [sys.executable, "-m", "ruff", "check", "."], "NOT_RUN"))
        if "pytest" in text or (root / "pytest.ini").is_file() or (root / "tests").is_dir():
            checks.append(CheckResult("python:pytest", [sys.executable, "-m", "pytest"], "NOT_RUN"))

    dotnet_targets = sorted(root.glob("*.sln")) or sorted(root.glob("*.csproj"))
    if dotnet_targets:
        target = dotnet_targets[0].name
        checks.append(CheckResult("dotnet:test", ["dotnet", "test", target, "--configuration", "Release"], "NOT_RUN"))
        checks.append(CheckResult("dotnet:build", ["dotnet", "build", target, "--configuration", "Release", "--no-restore"], "NOT_RUN"))

    return checks


def execute_checks(checks: list[CheckResult], root: Path, timeout: int) -> None:
    for check in checks:
        if check.status != "NOT_RUN":
            continue
        if shutil.which(check.command[0]) is None and Path(check.command[0]).name == check.command[0]:
            check.status = "BLOCKED"
            check.note = "Required executable is not available."
            continue
        started = time.monotonic()
        try:
            completed = subprocess.run(
                check.command,
                cwd=root,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=timeout,
                check=False,
            )
        except subprocess.TimeoutExpired:
            check.status = "FAIL"
            check.note = f"Timed out after {timeout} seconds."
            check.duration_seconds = round(time.monotonic() - started, 3)
            continue
        except OSError as error:
            check.status = "BLOCKED"
            check.note = f"Could not start command: {type(error).__name__}."
            check.duration_seconds = round(time.monotonic() - started, 3)
            continue
        check.exit_code = completed.returncode
        check.duration_seconds = round(time.monotonic() - started, 3)
        check.status = "PASS" if completed.returncode == 0 else "FAIL"


def classify(findings: list[Finding], git: dict[str, object], checks: list[CheckResult], ran_checks: bool) -> tuple[str, str]:
    if findings or any(check.status in {"FAIL", "BLOCKED"} for check in checks):
        return "BLOCKED", "DO_NOT_RELEASE"
    if not git.get("is_repository") or not git.get("clean"):
        return "BLOCKED", "DO_NOT_RELEASE"
    if not ran_checks or not checks or any(check.status != "PASS" for check in checks):
        return "NOT_VERIFIED", "DO_NOT_RELEASE"
    return "VERIFIED_LOCAL", "HOLD_FOR_EXTERNAL_VERIFICATION"


def markdown_report(report: dict[str, object]) -> str:
    git = report["git"]
    lines = [
        "# Release Gate Report",
        "",
        f"- Repository: `{report['repository']}`",
        f"- Generated (UTC): `{report['generated_at_utc']}`",
        f"- Commit: `{git.get('commit') or 'unavailable'}`",
        f"- Branch: `{git.get('branch') or 'unavailable'}`",
        f"- Local status: **{report['local_status']}**",
        f"- External status: **{report['external_status']}**",
        f"- Decision: **{report['decision']}**",
        "",
        "## Secret scan",
        "",
    ]
    findings = report["secret_findings"]
    if findings:
        for finding in findings:
            location = f"{finding['path']}:{finding['line']}" if finding["line"] else finding["path"]
            lines.append(f"- BLOCKER `{finding['rule']}` at `{location}` (value redacted)")
    else:
        lines.append("- PASS — no high-confidence credential pattern found.")
    lines.extend(["", "## Checks", ""])
    checks = report["checks"]
    if not checks:
        lines.append("- No supported deterministic checks were discovered.")
    else:
        for check in checks:
            command = " ".join(check["command"])
            lines.append(f"- **{check['status']}** `{check['name']}` — `{command}`")
    lines.extend([
        "",
        "## External verification",
        "",
        "- NOT_VERIFIED — the deterministic script does not exercise payments, providers, devices, stores, deployment, DNS, or other live systems.",
        "",
    ])
    return "\n".join(lines)


def build_report(root: Path, run_checks: bool, timeout: int) -> dict[str, object]:
    findings = scan_secrets(root)
    git = git_metadata(root)
    checks = discover_checks(root)
    if run_checks and not findings:
        execute_checks(checks, root, timeout)
    local_status, decision = classify(findings, git, checks, run_checks and not findings)
    return {
        "schema_version": 1,
        "repository": str(root),
        "generated_at_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "git": git,
        "secret_scan": "FAIL" if findings else "PASS",
        "secret_findings": [asdict(finding) for finding in findings],
        "checks": [asdict(check) for check in checks],
        "local_status": local_status,
        "external_status": "NOT_VERIFIED",
        "decision": decision,
    }


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Evidence-based local release preflight.")
    parser.add_argument("--repo", default=".", help="Repository to inspect.")
    parser.add_argument("--report", help="Write JSON here and Markdown beside it.")
    parser.add_argument("--run-checks", action="store_true", help="Run discovered local verification commands.")
    parser.add_argument("--timeout", type=int, default=900, help="Per-command timeout in seconds.")
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> int:
    args = parse_args(argv)
    root = Path(args.repo).expanduser().resolve()
    if not root.is_dir():
        print(json.dumps({"error": "Repository path is not a directory."}))
        return 2
    if args.timeout < 1 or args.timeout > 7200:
        print(json.dumps({"error": "Timeout must be between 1 and 7200 seconds."}))
        return 2

    report_path = Path(args.report).expanduser().resolve() if args.report else None
    if report_path and is_within(report_path, root):
        print(json.dumps({"error": "Report path must be outside the repository being audited."}))
        return 2

    report = build_report(root, args.run_checks, args.timeout)
    serialized = json.dumps(report, indent=2, sort_keys=True)
    if report_path:
        report_path.parent.mkdir(parents=True, exist_ok=True)
        report_path.write_text(serialized + "\n", encoding="utf-8")
        report_path.with_suffix(".md").write_text(markdown_report(report), encoding="utf-8")
    print(serialized)
    return 2 if report["local_status"] == "BLOCKED" else 0


if __name__ == "__main__":
    raise SystemExit(main())
