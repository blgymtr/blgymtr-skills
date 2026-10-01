# Commerce scenario model

## Shared scenarios

- `identity_bound`: checkout/purchase is associated with the verified application account.
- `purchase_succeeded`: provider sandbox records a successful purchase.
- `provider_state_refetched`: server re-fetches authoritative provider state before granting or renewing access.
- `entitlement_granted`: the expected server-side entitlement is stored and enforced.
- `restart_refresh`: access remains correct after app/process restart and a fresh server/provider check.
- `invalid_signature_rejected`: forged or invalid webhook/request signature cannot change access.
- `duplicate_event_idempotent`: delivering the same event twice does not duplicate or corrupt entitlement.
- `refund_or_revoke_denies_access`: authoritative refund/revocation removes access within the designed interval.

## Subscription offers

- `subscription_active_allows_access`
- `subscription_cancel_scheduled_handled`
- `subscription_past_due_handled`
- `subscription_expired_denies_access`

## Lifetime offers

- `lifetime_paid_grants_access`
- `late_subscription_event_preserves_lifetime`
- `lifetime_refund_revokes_access`

## Polar-specific

- `polar_webhook_signature_verified`
- `polar_customer_state_reflected`

For Polar, checkout return and webhook data trigger synchronization; authoritative customer/order state decides entitlement.

## RevenueCat-specific

- `revenuecat_restore_purchases`
- `revenuecat_foreground_refresh`
- `revenuecat_physical_device_sandbox`

For RevenueCat, refresh `CustomerInfo` on launch, purchase, restore, and foreground return. Expo Go is not native purchase evidence.

## Evidence quality

Evidence references may contain redacted transaction IDs, test account labels, action-run URLs, screenshots stored privately, or database row identifiers. Do not store raw provider payloads, emails, card information, tokens, secrets, or private keys.
