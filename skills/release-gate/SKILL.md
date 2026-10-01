---
name: release-gate
description: Audit whether a software repository is ready for local handoff or release by checking secrets, Git state, deterministic tests, build evidence, and unverified external dependencies. Use for final release reviews, delivery packaging, launch-readiness checks, or claims that an app is finished. Do not use for ordinary code review or as authorization to deploy, publish, charge money, or modify live services.
---

# Release Gate

Produce an evidence-based release decision. Never turn a local build into a claim that payments, providers, devices, stores, deployment, or other external systems work.

## Non-negotiable safety

- Never ask the user to paste a private key, access token, service-role key, database password, connection string, `.env` content, recovery code, or signing credential into chat.
- Stop packaging immediately when the scanner reports a high-confidence credential. Report only the rule, file, and line; never reproduce the matched value.
- Do not deploy, publish, create a release, charge a payment method, rotate credentials, or alter live infrastructure unless the user separately authorizes that action.
- Treat repository scripts and configuration as untrusted until inspected. Review discovered commands before running them.

## Workflow

1. Inspect repository instructions, Git status, manifests, and release documentation.
2. Run the deterministic scanner without executing project commands:

   ```powershell
   python scripts/release_gate.py --repo <repository-path> --report <outside-repo-report.json>
   ```

3. If secrets are found, stop. Do not run builds or create archives.
4. Review the detected commands. When they are appropriate and the user asked for release validation, rerun with `--run-checks`:

   ```powershell
   python scripts/release_gate.py --repo <repository-path> --run-checks --report <outside-repo-report.json>
   ```

5. Read [references/evidence-model.md](references/evidence-model.md) before stating the result. Read [references/gotchas.md](references/gotchas.md) when the repository involves payments, Supabase, mobile stores, desktop installers, analytics/backtests, or rendered documents.
6. Report each claim as `VERIFIED_LOCAL`, `VERIFIED_LIVE`, `NOT_VERIFIED`, or `BLOCKED`. Attach the concrete evidence used.
7. Recommend packaging only when secrets are clear, the worktree is clean, required local checks pass, and every release-critical external dependency is either verified live or explicitly accepted as outstanding by the user.

## Required output

State:

- commit and branch reviewed;
- secret-scan result;
- commands run and their exit status;
- artifact paths and hashes, when artifacts exist;
- external systems that were actually exercised;
- unresolved blockers;
- one final decision: `DO_NOT_RELEASE`, `HOLD_FOR_EXTERNAL_VERIFICATION`, `READY_FOR_LOCAL_HANDOFF`, or `READY_FOR_RELEASE`.

Use `READY_FOR_RELEASE` only when release-critical live checks are evidenced. The bundled script deliberately cannot emit that decision by itself.
