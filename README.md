<p align="center"><img src="docs/assets/repo-banner.svg" alt="blgymtr-skills: Deterministic Agent Skills & Visual Second-Brain OS" width="100%"></p>

<p align="center">
  <img src="https://img.shields.io/badge/python-3.11%2B-blue" alt="Python 3.11+">
  <img src="https://img.shields.io/badge/dependencies-zero-success" alt="Zero Dependencies">
  <img src="https://img.shields.io/badge/release--gate-VERIFIED__LOCAL-0ea5e9" alt="Release Gate Verified">
  <img src="https://img.shields.io/badge/license-MIT-slate" alt="MIT License">
</p>

**Language:** English · [Türkçe](README.tr.md)

# blgymtr-skills

Agent skills built for work that must survive real repositories, credentials, payments, providers, devices, knowledge vaults, and release deadlines.

These are not prompt collections. Each skill defines a narrow operating boundary, ships deterministic zero-dependency Python helpers where they improve reliability, and records the failure modes that are easy to miss when a project merely "looks finished."

## Security first

Never paste private keys, access tokens, service-role keys, database passwords, connection strings, `.env` contents, recovery codes, or signing credentials into an agent chat. Skills in this repository redact credential values and stop before packaging when a high-confidence secret is detected. See [SECURITY.md](SECURITY.md).

---

## Featured System: [companion-orders](skills/companion-orders) — Visual Second-Brain & Brain Control OS

**Full documentation:** [English Guide](skills/companion-orders/README.md) · [Türkçe Görsel Rehber](skills/companion-orders/README.tr.md)

Most second-brain tools act as passive filing cabinets: they wait for you to search keywords while tasks block each other silently, prose edits masquerade as progress, and architectural decisions rot when assumptions break.

**`companion-orders`** turns any Markdown or Obsidian vault into an **actively controllable cognitive operating system**—combining an external SQLite WAL + FTS5 index, DAG priority inheritance, project momentum vs. Weibull staleness plots, bi-temporal ADRs, PageRank/blind-spot graph intelligence, Ebbinghaus spaced resurfacing, and a **live `127.0.0.1` Graphical Brain Control Cockpit**:

<p align="center"><img src="skills/companion-orders/docs/assets/cockpit-preview.svg" alt="companion-orders Live Brain Control Cockpit UI" width="100%"></p>

<p align="center"><img src="skills/companion-orders/docs/assets/comparison-matrix.svg" alt="Passive Second-Brain vs companion-orders Brain Control OS" width="100%"></p>

<p align="center"><img src="skills/companion-orders/docs/assets/scoring-engine.svg" alt="DAG Priority Inheritance, Momentum vs Bikeshedding, and Ebbinghaus Resurfacing" width="100%"></p>

### Launch the Brain Control Cockpit in 30 seconds

```powershell
# 1. Open the live graphical Brain Control Cockpit (127.0.0.1 only, Origin + CSRF protected)
python .\skills\companion-orders\scripts\companion_orders.py --vault C:\path\to\vault cockpit --port 8765 --open

# 2. Or run terminal executive brief, Pareto Binary Knife, and non-destructive hook installer
python .\skills\companion-orders\scripts\companion_orders.py --vault C:\path\to\vault brief
python .\skills\companion-orders\scripts\companion_orders.py --vault C:\path\to\vault install-hooks --target all
```

---

## All Skills

| Skill | What it does | Status |
| --- | --- | --- |
| [companion-orders](skills/companion-orders) | Indexes, visualizes, and controls any Markdown/Obsidian second-brain vault with a live `127.0.0.1` graphical cockpit, external SQLite+FTS5 state, DAG priority inheritance, bi-temporal ADRs, PageRank/blind-spot graph analysis, Ebbinghaus resurfacing, and optional Beyin V3 bridging. | Windows tested |
| [release-gate](skills/release-gate) | Separates local evidence from live proof, scans for credentials, checks Git state, discovers deterministic verification commands, and refuses to call an unverified project release-ready. | Windows tested |
| [supabase-guardian](skills/supabase-guardian) | Audits environment hygiene, migration ordering, RLS signals, local/hosted confusion, and can run one fixed read-only Management API health check without exposing credentials. | Windows tested |
| [commerce-proof](skills/commerce-proof) | Validates non-secret evidence for Polar or RevenueCat purchase and entitlement paths, including refund, revocation, expiry, idempotency, restore, and provider-state refresh. | Windows tested |
| [evidence-lab](skills/evidence-lab) | Builds current health, longevity, supplement, and biotechnology evidence maps without confusing mechanisms, animal work, biomarkers, or influencer claims with demonstrated human benefit. | Windows tested |
| [trading-audit](skills/trading-audit) | Audits a redacted local Forex/trading journal for costs, expectancy, R-multiples, risk concentration, drawdown, streaks, and segment behavior without producing signals. | Windows tested |
| [appstore-launch](skills/appstore-launch) | Validates signing/archive, physical-device behavior, privacy, permissions, metadata, public URLs, account lifecycle, and purchase evidence before a human App Store submission decision. | Windows tested |
| [idea-kill-test](skills/idea-kill-test) | Stress-tests App Store, Etsy, SaaS, and digital-product ideas against sourced customer pain, payment, distribution, competition, feasibility, retention, and explicit kill conditions. | Windows tested |
| [shipbroker-desk](skills/shipbroker-desk) | Supports voyage/TCE estimation, source-dated fixture comparison, assumption tracking, unit checks, negotiation preparation, and non-binding broker correspondence. | Windows tested |

## Install

Copy the complete skill directory into the skills folder used by your agent. Keep its `scripts/`, `references/`, and `tests/` directories together:

```powershell
git clone https://github.com/blgymtr/blgymtr-skills.git
Copy-Item -Recurse .\blgymtr-skills\skills\companion-orders "$env:USERPROFILE\.agents\skills\companion-orders"
```

## Release Gate quick start

```powershell
python .\skills\release-gate\scripts\release_gate.py --repo C:\path\to\project --run-checks --report C:\path\outside-project\release-gate.json
```

The script can emit `VERIFIED_LOCAL`; it deliberately cannot emit `READY_FOR_RELEASE`. Live payments, hosted services, devices, stores, deployment, DNS, and other external paths require separate evidence.

## Requirements & License

- Python 3.11+ (standard library only) and Git.
- MIT — see [LICENSE](LICENSE).
