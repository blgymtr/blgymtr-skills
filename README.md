# blgymtr skills

Agent skills built for work that must survive real repositories, credentials, payments, providers, devices, and release deadlines.

These are not prompt collections. Each skill defines a narrow operating boundary, ships deterministic helpers where they improve reliability, and records the failure modes that are easy to miss when a project merely "looks finished."

## Security first

Never paste private keys, access tokens, service-role keys, database passwords, connection strings, `.env` contents, recovery codes, or signing credentials into an agent chat. Skills in this repository must redact credential values and stop before packaging when a high-confidence secret is detected.

See [SECURITY.md](SECURITY.md).

## Install

Copy the complete skill directory into the skills folder used by your agent. Keep its `scripts/`, `references/`, and `tests/` directories together.

```powershell
git clone https://github.com/blgymtr/blgymtr-skills.git
Copy-Item -Recurse .\blgymtr-skills\skills\release-gate "$env:USERPROFILE\.codex\skills\release-gate"
```

Installation paths differ between agent harnesses. Compatibility is claimed only after the skill has been exercised on that harness.

## Skills

| Skill | What it does | Status |
| --- | --- | --- |
| [release-gate](skills/release-gate) | Separates local evidence from live proof, scans for credentials, checks Git state, discovers deterministic verification commands, and refuses to call an unverified project release-ready. | Windows tested |
| [supabase-guardian](skills/supabase-guardian) | Audits environment hygiene, migration ordering, RLS signals, local/hosted confusion, and can run one fixed read-only Management API health check without exposing credentials. | Windows tested |
| [commerce-proof](skills/commerce-proof) | Validates non-secret evidence for Polar or RevenueCat purchase and entitlement paths, including refund, revocation, expiry, idempotency, restore, and provider-state refresh. | Windows tested |
| [evidence-lab](skills/evidence-lab) | Builds current health, longevity, supplement, and biotechnology evidence maps without confusing mechanisms, animal work, biomarkers, or influencer claims with demonstrated human benefit. | Windows tested |
| [trading-audit](skills/trading-audit) | Audits a redacted local Forex/trading journal for costs, expectancy, R-multiples, risk concentration, drawdown, streaks, and segment behavior without producing signals. | Windows tested |
| [appstore-launch](skills/appstore-launch) | Validates signing/archive, physical-device behavior, privacy, permissions, metadata, public URLs, account lifecycle, and purchase evidence before a human App Store submission decision. | Windows tested |
| [idea-kill-test](skills/idea-kill-test) | Stress-tests App Store, Etsy, SaaS, and digital-product ideas against sourced customer pain, payment, distribution, competition, feasibility, retention, and explicit kill conditions. | Windows tested |
| [shipbroker-desk](skills/shipbroker-desk) | Supports voyage/TCE estimation, source-dated fixture comparison, assumption tracking, unit checks, negotiation preparation, and non-binding broker correspondence. | Windows tested |
| [companion-orders](skills/companion-orders) | Indexes, audits, and prioritizes any Markdown or Obsidian second-brain vault with external SQLite+FTS5 state, DAG priority inheritance, bi-temporal ADR decision ledgers, PageRank/blind-spot graph analysis, and Ebbinghaus resurfacing. | Windows tested |

Future additions will be driven by repeated real workflows and demonstrated failure modes rather than catalogue size.

## Release Gate quick start

Inspect without running project commands:

```powershell
python .\skills\release-gate\scripts\release_gate.py --repo C:\path\to\project --report C:\path\outside-project\release-gate.json
```

After reviewing the detected commands, run the local verification suite:

```powershell
python .\skills\release-gate\scripts\release_gate.py --repo C:\path\to\project --run-checks --report C:\path\outside-project\release-gate.json
```

The script can emit `VERIFIED_LOCAL`; it deliberately cannot emit `READY_FOR_RELEASE`. Live payments, hosted services, devices, stores, deployment, DNS, and other external paths require separate evidence.

## Requirements

- Python 3.11+
- Git for repository-state evidence
- Project-specific runtimes only when `--run-checks` is used

The scanner itself uses only the Python standard library.

## License

MIT — see [LICENSE](LICENSE).
