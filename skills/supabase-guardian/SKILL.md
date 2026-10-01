---
name: supabase-guardian
description: Audit and safely health-check a Supabase-backed repository by distinguishing local from hosted configuration, inspecting migration and RLS signals, checking credential hygiene, and optionally issuing one read-only live query. Use for Supabase readiness, migration reviews, paused-project prevention, or hosted-connection checks. Do not use to request secrets in chat, modify schemas, push migrations, resume paused projects, or claim full production readiness from a health query.
---

# Supabase Guardian

Protect the boundary between local configuration, hosted state, and live claims.

## Safety boundary

- Never ask for or display an access token, service-role key, database password, connection string, JWT, or `.env` content.
- The optional live check reads `SUPABASE_PROJECT_REF` and `SUPABASE_ACCESS_TOKEN` only from the process environment and sends one fixed `SELECT` with `read_only: true`.
- Do not accept arbitrary SQL.
- Do not run `db push`, migrations, resets, seed scripts, project pause/resume, or destructive database commands without separate explicit authorization.
- A successful health query proves connectivity at that moment. It does not prove RLS correctness, migrations, auth, storage, Edge Functions, webhooks, billing, backups, or application behavior.

## Workflow

1. Run the static audit first, with the report outside the audited repository:

   ```powershell
   python scripts/supabase_guardian.py --repo <repository-path> --report <outside-repo-report.json>
   ```

2. Resolve blockers without requesting credential values. Static RLS findings are heuristics; verify them against intended public tables and live policies before changing SQL.
3. If the user wants a live health check, instruct them to set the two environment variables locally. Never ask them to paste values into chat. Then run:

   ```powershell
   python scripts/supabase_guardian.py --repo <repository-path> --live-check --report <outside-repo-report.json>
   ```

4. If the project is paused, direct the user to Supabase Dashboard > project > **Resume project**. SQL cannot wake a paused database.
5. Report static status and live status separately. Read [references/verification-boundaries.md](references/verification-boundaries.md) before recommending a migration or release.

## Required output

State the repository/commit, `.env` hygiene, migration ordering, likely RLS gaps, local URL references, client-side secret-variable references, whether a live query actually ran, and all unverified Supabase components.
