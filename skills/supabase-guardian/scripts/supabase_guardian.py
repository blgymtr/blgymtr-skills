#!/usr/bin/env python3
"""Dependency-free static Supabase audit plus optional read-only live check."""

from __future__ import annotations

import argparse
import json
import os
import re
import time
import urllib.error
import urllib.request
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Callable, Iterable, Sequence


EXCLUDED_DIRS = {".git", "node_modules", ".next", "dist", "build", ".venv", "venv", "coverage", "__pycache__"}
TEXT_SUFFIXES = {".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs", ".json", ".toml", ".sql", ".md", ".yml", ".yaml"}
ENV_PATTERN = re.compile(r"^\.env(?:\..+)?$", re.IGNORECASE)
SAFE_ENV_SUFFIXES = (".example", ".sample", ".template")
PROJECT_REF_PATTERN = re.compile(r"^[a-z0-9]{8,64}$")


@dataclass
class Finding:
    rule: str
    path: str
    severity: str
    line: int | None = None
    subject: str | None = None


def is_within(path: Path, root: Path) -> bool:
    try:
        path.relative_to(root)
        return True
    except ValueError:
        return False


def iter_files(root: Path) -> Iterable[Path]:
    for current, dirs, files in os.walk(root, followlinks=False):
        dirs[:] = sorted(item for item in dirs if item not in EXCLUDED_DIRS)
        base = Path(current)
        for name in sorted(files):
            path = base / name
            if path.is_symlink():
                continue
            yield path


def env_file_is_risky(path: Path) -> bool:
    name = path.name.lower()
    return bool(ENV_PATTERN.match(name)) and not name.endswith(SAFE_ENV_SUFFIXES)


def text_lines(path: Path) -> list[str]:
    try:
        if path.stat().st_size > 1_000_000:
            return []
        data = path.read_bytes()
    except OSError:
        return []
    if b"\x00" in data[:8192]:
        return []
    return data.decode("utf-8", errors="replace").splitlines()


def audit_environment(root: Path) -> list[Finding]:
    findings: list[Finding] = []
    for path in iter_files(root):
        if env_file_is_risky(path):
            findings.append(Finding("unprotected-env-file", path.relative_to(root).as_posix(), "BLOCKER"))

    gitignore = root / ".gitignore"
    ignore_text = gitignore.read_text(encoding="utf-8", errors="replace") if gitignore.is_file() else ""
    if ".env" not in ignore_text:
        findings.append(Finding("env-ignore-missing", ".gitignore", "WARNING"))
    return findings


def audit_migrations(root: Path) -> tuple[list[Finding], dict[str, object]]:
    migration_dir = root / "supabase" / "migrations"
    if not migration_dir.is_dir():
        return [Finding("migrations-directory-missing", "supabase/migrations", "BLOCKER")], {"count": 0, "tables": [], "rls_tables": []}

    sql_files = sorted(migration_dir.glob("*.sql"))
    findings: list[Finding] = []
    seen_prefixes: dict[str, str] = {}
    created_tables: set[str] = set()
    rls_tables: set[str] = set()
    create_pattern = re.compile(r"\bcreate\s+table\s+(?:if\s+not\s+exists\s+)?(?:(?:public)\.)?[\"']?([a-zA-Z_][\w]*)", re.IGNORECASE)
    rls_pattern = re.compile(r"\balter\s+table\s+(?:(?:public)\.)?[\"']?([a-zA-Z_][\w]*)[\"']?\s+enable\s+row\s+level\s+security", re.IGNORECASE)

    for path in sql_files:
        prefix_match = re.match(r"^(\d+)", path.name)
        if not prefix_match:
            findings.append(Finding("migration-prefix-missing", path.relative_to(root).as_posix(), "WARNING"))
        else:
            prefix = prefix_match.group(1)
            if prefix in seen_prefixes:
                findings.append(Finding("duplicate-migration-prefix", path.relative_to(root).as_posix(), "BLOCKER", subject=prefix))
            else:
                seen_prefixes[prefix] = path.name
        sql = "\n".join(text_lines(path))
        created_tables.update(match.group(1).lower() for match in create_pattern.finditer(sql))
        rls_tables.update(match.group(1).lower() for match in rls_pattern.finditer(sql))

    for table in sorted(created_tables - rls_tables):
        findings.append(Finding("created-table-without-detected-rls", "supabase/migrations", "WARNING", subject=table))
    return findings, {"count": len(sql_files), "tables": sorted(created_tables), "rls_tables": sorted(rls_tables)}


def audit_source(root: Path) -> list[Finding]:
    findings: list[Finding] = []
    local_patterns = ("127.0.0.1:54321", "localhost:54321")
    server_only_names = ("SUPABASE_SERVICE_ROLE_KEY", "SUPABASE_SECRET_KEY")
    for path in iter_files(root):
        if path.suffix.lower() not in TEXT_SUFFIXES:
            continue
        rel = path.relative_to(root).as_posix()
        for line_number, line in enumerate(text_lines(path), start=1):
            if any(pattern in line for pattern in local_patterns):
                findings.append(Finding("local-supabase-reference", rel, "WARNING", line_number))
            if rel.startswith(("src/", "app/", "public/")) and any(name in line for name in server_only_names):
                findings.append(Finding("server-secret-name-in-client-source", rel, "BLOCKER", line_number))
    return findings


def default_requester(url: str, headers: dict[str, str], body: bytes, timeout: int) -> tuple[int, bytes]:
    request = urllib.request.Request(url, data=body, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return response.status, response.read()
    except urllib.error.HTTPError as error:
        return error.code, error.read()


def run_live_check(
    env: dict[str, str] | os._Environ[str],
    requester: Callable[[str, dict[str, str], bytes, int], tuple[int, bytes]] = default_requester,
) -> dict[str, object]:
    project_ref = env.get("SUPABASE_PROJECT_REF", "").strip()
    token = env.get("SUPABASE_ACCESS_TOKEN", "").strip()
    if not project_ref or not token:
        return {"status": "BLOCKED", "http_status": None, "message": "Required environment variables are missing."}
    if not PROJECT_REF_PATTERN.fullmatch(project_ref):
        return {"status": "BLOCKED", "http_status": None, "message": "Project reference has an unexpected format."}

    url = f"https://api.supabase.com/v1/projects/{project_ref}/database/query"
    body = json.dumps({"query": "select 1 as ok;", "read_only": True}).encode("utf-8")
    try:
        status, response_body = requester(
            url,
            {"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
            body,
            20,
        )
    except (OSError, TimeoutError) as error:
        return {"status": "FAIL", "http_status": None, "message": f"Network request failed: {type(error).__name__}."}

    paused = status == 540 or b"paused" in response_body.lower()
    if 200 <= status < 300:
        return {"status": "PASS", "http_status": status, "message": "Read-only query executed."}
    if paused:
        return {"status": "BLOCKED", "http_status": status, "message": "Project is paused; resume it in Supabase Dashboard."}
    return {"status": "FAIL", "http_status": status, "message": "Supabase rejected the read-only query."}


def build_report(root: Path, live_check: bool, env: dict[str, str] | os._Environ[str]) -> dict[str, object]:
    findings = audit_environment(root)
    migration_findings, migrations = audit_migrations(root)
    findings.extend(migration_findings)
    findings.extend(audit_source(root))
    static_status = "BLOCKED" if any(item.severity == "BLOCKER" for item in findings) else ("WARNING" if findings else "PASS")
    live = run_live_check(env) if live_check else {"status": "NOT_RUN", "http_status": None, "message": "Live check was not requested."}
    return {
        "schema_version": 1,
        "repository": str(root),
        "generated_at_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "static_status": static_status,
        "live_check": live,
        "migrations": migrations,
        "findings": [asdict(item) for item in findings],
        "verified": ["static repository signals"] + (["one read-only Management API query"] if live.get("status") == "PASS" else []),
        "not_verified": ["hosted migration state", "RLS behavior", "Auth", "Storage", "Realtime", "Edge Functions", "webhooks", "backups", "application flows"],
    }


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Static Supabase audit and optional read-only health check.")
    parser.add_argument("--repo", default=".")
    parser.add_argument("--report")
    parser.add_argument("--live-check", action="store_true")
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> int:
    args = parse_args(argv)
    root = Path(args.repo).expanduser().resolve()
    if not root.is_dir():
        print(json.dumps({"error": "Repository path is not a directory."}))
        return 2
    report_path = Path(args.report).expanduser().resolve() if args.report else None
    if report_path and is_within(report_path, root):
        print(json.dumps({"error": "Report path must be outside the audited repository."}))
        return 2
    report = build_report(root, args.live_check, os.environ)
    output = json.dumps(report, indent=2, sort_keys=True)
    if report_path:
        report_path.parent.mkdir(parents=True, exist_ok=True)
        report_path.write_text(output + "\n", encoding="utf-8")
    print(output)
    if report["static_status"] == "BLOCKED" or report["live_check"]["status"] in {"FAIL", "BLOCKED"}:
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
