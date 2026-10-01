# Verification boundaries

## Static audit can establish

- risky `.env` files are present or absent;
- `.gitignore` contains basic environment-file protections;
- migration filenames are duplicated or unordered;
- SQL contains table creation and RLS-enabling statements;
- browser/client source references server-only variable names;
- committed source still points at common local Supabase endpoints.

Static matching cannot prove that hosted migrations were applied, every table needs RLS, policies implement the intended authorization model, or deployed code uses the reviewed commit.

## Read-only live check can establish

- the Management API accepted the configured token and project reference;
- the database executed one fixed read-only query at the recorded UTC time.

It cannot prove application credentials, anon/publishable access, RLS behavior, auth callbacks, Storage, Realtime, Edge Functions, webhooks, cron jobs, backups, performance, or billing.

## Migration boundary

Before `db push` or any hosted mutation:

1. confirm the intended organization and project reference without exposing credentials;
2. record the current migration state;
3. review SQL for destructive statements and irreversible data transformations;
4. have a tested recovery or backup plan proportional to the data risk;
5. obtain explicit authorization for the live change;
6. verify the hosted result separately from the command exit code.
