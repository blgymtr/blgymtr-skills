# Production gotchas

Read only the sections relevant to the repository under review.

## Payments and entitlements

- A checkout success page, redirect, webhook receipt, or order object is not by itself an entitlement.
- Re-fetch provider state before granting or renewing access when refund, cancellation, chargeback, expiry, or revocation matters.
- Exercise every offer independently. A reconciled database row is not proof that each purchase path ran end to end.
- Payment and signing secrets stay server-side. Desktop and browser packages receive only public configuration.

## Supabase and hosted backends

- A local Supabase URL or stopped local stack cannot validate hosted migrations or connectivity.
- A paused project cannot be awakened by a database query; resume it through the provider dashboard first.
- Treat RLS, migrations, auth callbacks, public URLs, webhooks, and scheduled jobs as distinct checks.
- Never request or print service-role keys, database passwords, access tokens, or `.env` contents.

## Web and generated builds

- A stale process holding `.next`, build output, or a development port can make a clean source tree appear broken.
- Typecheck, lint, tests, build, runtime smoke, and public deployment are different claims.
- Synthetic/demo provider data must be labelled and cannot prove a real integration.

## Mobile and stores

- Expo Go or a simulator cannot prove native purchase, camera, signing, thermal, interruption, or physical-device behavior.
- Purchase, restore, foreground refresh, expiry, refund, and offline behavior need separate checks.
- A store-ready claim requires the intended signing and submission path, not only exported JavaScript.

## Windows desktop

- A successful compile is not a verified self-contained package, installer, shortcut, uninstaller, screen-capture path, or signed release.
- Test clean-machine installation, recovery controls, startup behavior, and stale-process cleanup separately.

## Analytics, models, and trading

- Historical features must respect both event time and information availability time.
- Provider failure is not an empty successful import.
- Reject stale prices/odds and distinguish backtest, forward test, paper trading, and real-money evidence.
- Do not call a model calibrated or profitable without an appropriate out-of-sample evaluation.

## Documents and rendered artifacts

- Text extraction does not prove visual placement.
- Render final PDFs, slides, documents, and screenshots; inspect clipping, overflow, fonts, and overlays.
- Preserve source layout when the user requested source-preserving edits.
