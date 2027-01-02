# StoreKit 2 and Google Play Billing 8+ reference

## 1. Apple StoreKit 2 & App Store Server Notifications v2

- **Never use StoreKit 1** (`SKPaymentQueue`, `SKProductsRequest`, `Bundle.main.appStoreReceiptURL`) in new code.
- **Launch listener:** Start observing `Transaction.updates` (and `Product.SubscriptionInfo.Status.updates` on iOS 18+) as soon as the app launches so renewals, Ask to Buy approvals, offer code redemptions, and revocations are processed even if the purchase screen is closed.
- **Verification & finishing:**
  1. Pattern-match `VerificationResult`: accept only `.verified(let transaction)`; reject `.unverified` and log the verification error.
  2. Persist or grant the entitlement (or deliver the signed JWS representation `result.jwsRepresentation` to your backend).
  3. Call `await transaction.finish()` only **after** entitlement delivery succeeds.
- **App Store Server Notifications v2:**
  - Notification bodies arrive as `{ "signedPayload": "<JWS>" }`.
  - Verify the JWS x5c certificate chain against the pinned Apple Root CA (G3) on your Worker/API server before trusting `notificationType`, `subtype`, `data.signedTransactionInfo`, or `data.signedRenewalInfo`.
  - Store `originalTransactionId` as the stable subscription lineage key and handle `EXPIRED`, `DID_FAIL_TO_RENEW`, `GRACE_PERIOD_EXPIRED`, `REFUND`, and `REVOKE` idempotently.

## 2. Google Play Billing Library 8+ & `subscriptionsv2`

- **Version floor:** Billing Library 7 hit end-of-life in late 2026; use **Billing Library 8+** (`com.android.billingclient:billing-ktx:8.x` or newer). Legacy `SkuDetails`, `setOldSkuPurchaseToken`, and legacy proration enums are removed.
- **Acknowledgment window:** Every initial non-consumable purchase and initial subscription signup must be acknowledged (`acknowledgePurchase` on client or server-side `purchases.subscriptions.acknowledge` / `purchases.products.acknowledge`) within **3 days**, or Google Play automatically refunds the user. Renewals do not require re-acknowledgment.
- **Consumables:** Call `consumeAsync` only after granting the consumable item on your backend so duplicate grants cannot occur on retry.
- **Server validation (`purchases.subscriptionsv2.get`):**
  - Prefer `purchases.subscriptionsv2.get` over deprecated v1 subscription endpoints. Inspect `subscriptionState` (`SUBSCRIPTION_STATE_ACTIVE`, `SUBSCRIPTION_STATE_IN_GRACE_PERIOD`, `SUBSCRIPTION_STATE_ON_HOLD`, `SUBSCRIPTION_STATE_PAUSED`, `SUBSCRIPTION_STATE_CANCELED`, `SUBSCRIPTION_STATE_EXPIRED`) and `acknowledgementState`.
  - Subscribe a Worker/HTTPS endpoint to Google Cloud Pub/Sub for **Real-Time Developer Notifications (RTDN)**, then fetch canonical truth via `purchases.subscriptionsv2.get` rather than trusting client state.

## 3. App Review Guideline 3.1.2 & Play Payments checklist

- [ ] Subscription title, billing period, exact localized price, and introductory/trial terms are clearly legible before tapping Subscribe.
- [ ] Auto-renewal and cancellation instructions are visible on the paywall.
- [ ] Working Privacy Policy and Terms of Use (or Apple Standard EULA) links appear on both the paywall and store metadata.
- [ ] Working **Restore Purchases** button is reachable on the paywall and account/settings screen.
- [ ] Free/existing functionality continues cleanly when products fail to load or the user cancels the purchase sheet.
- [ ] Sandbox / TestFlight / Google Play License Testing exercised on a real device (state explicitly what was only tested via `.storekit` local config).
