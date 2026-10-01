---
name: shipbroker-desk
description: Support dry-bulk or voyage-chartering desk work with source-dated fixture comparison, voyage and TCE estimation, unit validation, assumption tracking, negotiation preparation, and professional broker correspondence. Use for analytical preparation and draft communications. Do not use as a fixture authority, charter-party legal opinion, sanctions clearance, vessel-safety approval, or permission to send binding terms.
---

# Shipbroker Desk

Make assumptions, units, commercial sensitivities, and unresolved clauses visible before a number or message leaves the desk.

## Safety and authority boundary

- Do not represent an estimate, market rumor, AIS observation, recap draft, or fixture report as confirmed without a dated authoritative source.
- Do not send messages, offers, bids, recaps, nominations, or binding terms without explicit user authorization.
- Do not provide legal advice or interpret charter-party wording as definitive. Flag clauses for qualified maritime/legal review.
- Sanctions, ownership, insurance, class, flag, port-state, cargo legality, and counterparty checks require current authoritative sources and organizational procedures.
- Never request credentials for paid market-data platforms or expose confidential counterparties, rates, cargoes, or positions in public outputs.

## Workflow

1. Establish vessel/cargo, quantity tolerance, load/discharge range, laycan, rates/terms, commissions, port assumptions, bunker basis, duration, currency, source timestamps, and confidentiality.
2. Read [references/fixture-checklist.md](references/fixture-checklist.md). Separate confirmed facts, broker indications, market reports, and assumptions.
3. For a voyage estimate, copy [references/voyage-input.example.json](references/voyage-input.example.json), verify units, and run:

   ```powershell
   python scripts/voyage_estimate.py --input <voyage.json> --report <estimate.json>
   ```

4. Run sensitivities for freight, duration, bunker price, port cost, and cargo quantity. Do not compare TCE values built on different cost/commission conventions without reconciliation.
5. Draft communications with subject status explicit: `INDICATION`, `FIRM`, `SUBJECTS`, `RECAP DRAFT`, or `FOR DISCUSSION ONLY`.
6. Before any external action, list unresolved commercial, operational, sanctions, and legal items and obtain user authorization.

## Required output

Show currency and units, source dates, assumptions, gross freight, commissions, bunker cost, port/canal/other costs, voyage duration, net voyage result, TCE estimate, sensitivities, exclusions, and unresolved clauses.
