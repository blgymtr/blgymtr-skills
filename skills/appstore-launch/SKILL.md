---
name: appstore-launch
description: Prepare and validate evidence for an iOS App Store launch across signing/archive, physical-device behavior, permissions, privacy disclosures, metadata, URLs, account lifecycle, and RevenueCat or StoreKit purchase states. Use for release-candidate readiness or submission audits. Do not use to claim readiness from Expo Go, simulator, JavaScript export, mock purchases, or unchecked metadata, and do not submit the app without explicit authorization.
---

# App Store Launch

Separate code readiness, native build readiness, physical-device evidence, commerce evidence, and App Store Connect readiness.

## Safety boundary

- Never request Apple credentials, certificates, private keys, provisioning profiles, App Store Connect API private keys, RevenueCat secret keys, recovery codes, or `.env` contents in chat.
- Consult current official Apple and provider documentation during every real submission; requirements and review behavior change.
- Do not upload a build, submit for review, change pricing, create products, or accept agreements without explicit authorization.
- Expo Go, simulator, exported JavaScript, local StoreKit files, and mocked CustomerInfo are not physical-device sandbox purchase proof.
- Do not record test-user passwords, receipts, raw purchase payloads, or personal data in evidence files.

## Workflow

1. Define capabilities in the manifest: accounts, in-app purchases, camera, microphone, location, notifications, and user-generated content.
2. Read [references/check-model.md](references/check-model.md), then create a redacted evidence file from [references/launch-manifest.example.json](references/launch-manifest.example.json).
3. Exercise every required scenario on the intended release candidate. Use a physical device where the check requires it.
4. Validate the manifest:

   ```powershell
   python scripts/appstore_gate.py --manifest <launch-evidence.json> --report <launch-report.json>
   ```

5. Resolve missing/stale evidence. Open every public URL and verify it from a signed-out browser.
6. Report `BLOCKED`, `INCOMPLETE`, or `READY_FOR_SUBMISSION_REVIEW`. The last status means the matrix is ready for a human submission decision; it does not submit or guarantee approval.

## Required output

State commit, version/build, archive/signing evidence, devices and OS versions tested, privacy and permission checks, public URLs, commerce scenarios, missing App Store Connect items, known limitations, and the final submission recommendation.
