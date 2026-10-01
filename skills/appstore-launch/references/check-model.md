# App Store launch check model

## Required for every app

- release commit recorded;
- version/build recorded;
- release archive created with intended signing identity;
- clean install and upgrade tested;
- launch, background, foreground, offline, and interrupted-network behavior tested;
- permission prompts and denial paths tested;
- privacy manifest reviewed;
- App Privacy answers reviewed against actual collection and SDK behavior;
- privacy policy and support URLs opened signed out;
- screenshots and metadata match the submitted build;
- review notes and contact path prepared.

## Accounts

If accounts exist, test sign-up/sign-in, session restoration, logout, account deletion, and deletion consequences.

## In-app purchases

If purchases exist, use the commerce-proof skill and additionally record physical-device sandbox purchase, restore, launch refresh, foreground refresh, expiry/cancellation, refund/revocation, offline behavior, and paywall/product consistency.

## Camera or microphone

Test permission allow/deny, capture/record, interruption, background/foreground, low storage, rotation where supported, representative lighting/audio conditions, and thermal/battery behavior proportional to expected use.

## Location, notifications, and user-generated content

Add capability-specific permission, denial, lifecycle, moderation, reporting, and abuse-handling checks. The bundled validator enforces a minimum matrix; current Apple requirements and application-specific risks can require more.
