# Evidence model

Use the narrowest status supported by observable evidence.

## VERIFIED_LOCAL

The behavior was exercised on the current machine against local fixtures, emulators, mocks, or local services. Record the command, exit status, commit, and artifact when applicable.

Local evidence does not prove:

- hosted credentials or production configuration;
- provider API access;
- webhook delivery from the public internet;
- real payment, refund, cancellation, or entitlement revocation;
- physical-device behavior;
- store review, code signing, notarization, DNS, or deployment.

## VERIFIED_LIVE

The exact external path was exercised against the intended sandbox or production environment. Record the environment, UTC timestamp, non-secret transaction/request identifier, and observable outcome.

Never include credentials, full payment details, personal data, or complete provider payloads in the report.

## NOT_VERIFIED

The capability may be implemented but was not exercised with sufficient evidence. Missing credentials, unavailable hardware, an unconfigured provider, or an unrun test belongs here.

## BLOCKED

A known condition prevents trustworthy validation or release. Examples include a detected secret, failed test, dirty release worktree, missing signing identity, paused database, unavailable device, or inconsistent billing configuration.

## Decisions

- `DO_NOT_RELEASE`: a blocking failure or credential exposure exists.
- `HOLD_FOR_EXTERNAL_VERIFICATION`: local checks pass, but a release-critical external path remains unverified.
- `READY_FOR_LOCAL_HANDOFF`: local checks and packaging evidence pass; the artifact is suitable for another tester, not a public launch claim.
- `READY_FOR_RELEASE`: all required local and live checks have direct evidence and the user has authorized release. The deterministic script never grants this state automatically.
