---
name: commerce-proof
description: Build and validate an evidence matrix for app purchases and entitlements across Polar or RevenueCat, covering identity binding, provider-state verification, subscription and lifetime offers, webhook safety, restore, refund, revocation, expiry, and restart behavior. Use before monetized app launch or when auditing whether payment really grants and removes access correctly. Do not use as authorization to charge real money, request credentials, or treat a checkout redirect or webhook alone as entitlement proof.
---

# Commerce Proof

Prove the complete path from verified customer identity to provider payment state to server-side entitlement to application access—and back to denied access after refund, revocation, or expiry.

## Safety boundary

- Never request or record API keys, webhook secrets, signing private keys, service-role keys, card data, full provider payloads, database passwords, or `.env` contents.
- Start with provider sandbox/test mode. A production purchase or refund requires separate explicit authorization and cost acknowledgment.
- A checkout success page, return URL, webhook delivery, order row, or local database edit is not sufficient evidence of entitlement.
- Do not bypass provider verification by manually granting database access for a passing result.
- Keep card/payment data in the payment provider. Evidence files contain only non-secret references and outcomes.

## Workflow

1. Read [references/scenario-model.md](references/scenario-model.md) and select `polar` or `revenuecat`, the environment, and offer types: `subscription`, `lifetime`, or both.
2. Copy [references/evidence-manifest.example.json](references/evidence-manifest.example.json) outside the application repository. Remove offer types that do not exist; never mark an unrun scenario `PASS`.
3. Exercise each required path through the real sandbox application and provider. Record UTC time, a non-secret evidence reference, and the observed result. Do not copy raw payloads.
4. Validate the evidence file:

   ```powershell
   python scripts/commerce_proof.py --manifest <evidence.json> --report <proof-report.json>
   ```

5. Treat missing, stale, duplicated, skipped, or secret-bearing evidence as a blocker. Verify the reviewed app commit and deployed environment separately.
6. Report `PROVEN`, `INCOMPLETE`, or `BLOCKED`, plus every missing scenario. `PROVEN` means the declared matrix is complete; it does not authorize launch or prove unrelated release checks.

## Required evidence

At minimum, prove identity binding, provider-state re-fetch, entitlement grant, restart refresh, signature rejection, idempotency, and access removal. Subscription and lifetime offers have additional required scenarios. Provider-specific requirements are enforced by the script.
