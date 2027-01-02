# Pre-ship sweep lanes and verification gates

## 1. Automated lane detection (`sweep_repo.py`)

`scripts/sweep_repo.py` inspects the target repository read-only and invokes each detected sibling skill's offline verifier script with `--json`:

| Lane ID | CLI alias | Trigger signals in target repo | Bundled verifier invoked |
| --- | --- | --- | --- |
| `apple-bootstrap` | `apple` | `project.yml`, `*.xcodeproj`, `PrivacyInfo.xcprivacy`, or `.swift` files | `weiming-apple-cli-bootstrap/scripts/audit_privacy_manifest.py` |
| `apple-ai` | `apple`, `ai` | `.mlpackage`/`.mlmodel`/`.mlmodelc` or Swift referencing `FoundationModels`/`CoreML`/`Vision`/`Speech` | `weiming-apple-on-device-ai/scripts/inspect_ml_assets.py` |
| `apple-surfaces` | `apple`, `surfaces` | `.entitlements` or Swift referencing `WidgetKit`/`ActivityKit`/`AppIntents` | `weiming-apple-system-surfaces/scripts/audit_surfaces.py` |
| `android-assets` | `android` | `app/src/*/play`, `src/*/play`, or `play/listings` directories | `weiming-android-store-assets/scripts/check_play_assets.py` |
| `wechat` | `wechat` | `app.json`, `game.json`, or `project.config.json` | `weiming-wechat-release/scripts/preflight_wechat.py` |
| `worker` | `worker`, `web` | `wrangler.jsonc`, `wrangler.json`, or `wrangler.toml` | `weiming-sveltekit-cloudflare/scripts/check_worker_project.py` |
| `iap` | `iap` | `*.storekit`, `import StoreKit`, `BillingClient`, or `com.android.billingclient` | `weiming-mobile-iap/scripts/check_billing_setup.py` |
| `china` | `china` | Explicit `--china` flag or `--lanes china` | `weiming-china-app-compliance/scripts/audit_china_compliance.py` |
| `atlas` | `atlas` | Explicit `--catalog <path>` flag or `places.json` when `--lanes atlas` is requested | `weiming-place-atlas-curation/scripts/check_place_pins.py` |

## 2. Safe mechanical fixes vs. human/owning-skill handoffs

Apply directly during a fixing sweep (skip when invoked as `audit`):
- Adding `.env` and `.env.*` to `.gitignore` or replacing a placeholder-less key in `.env.example`
- Adding `ITSAppUsesNonExemptEncryption: false` after confirming only standard OS HTTPS is used
- Enabling `observability.enabled = true` in `wrangler.jsonc` or strict compiler flags in `tsconfig.json` when typecheck still passes cleanly
- Replacing trivial single-line empty `catch {}` with explicit structured logging/rethrow

Always escalate to **Needs a human** (with the owning skill named):
- Any store upload, track promotion, `wrangler deploy`, or remote D1 migration (`weiming-apple-release`, `weiming-android-release`, `weiming-wechat-release`, `weiming-sveltekit-cloudflare`)
- Deleting or rotating leaked credentials / signing files (only flag and gitignore; owner rotates keys)
- Re-architecting billing webhooks, paywall legal copy, or multi-target App Groups (`weiming-mobile-iap`, `weiming-apple-system-surfaces`)
- MIIT ICP, CAC AIGC, or MPS filing decisions and storefront availability scoping (`weiming-china-app-compliance`)
- Re-capturing screenshots or re-verifying physical venue hours/coordinates (`weiming-android-store-assets`, `weiming-apple-product-page-assets`, `weiming-place-atlas-curation`)

## 3. Platform checks that require a real device or live console

Never mark these verified from code, unit tests, or Simulator:
- **Apple:** `SystemLanguageModel.default.availability` on eligible and ineligible hardware; Apple Neural Engine latency & thermal state under continuous Vision/ML load; StoreKit Sandbox / TestFlight purchase, renewal, and Restore Purchases; APNs Live Activity push delivery; Siri phrase recognition; App Store Connect build processing and TestFlight `Internal Auto` eligibility.
- **Android:** Real-device Play Billing License Testing (purchase, acknowledgement, subscription state transitions, restore); adaptive layouts on physical tablet/foldable screens; Play Console App Signing enrollment and target track status.
- **WeChat:** Real-phone WeChat client privacy dialog behavior (`wx.requirePrivacyAuthorize`), HTTPS legal domain allowlist (`request合法域名`), MP Admin privacy contract approval status, and `msgSecCheck` / `mediaCheckAsync` server moderation.
- **Cloudflare Workers:** Live binding IDs and remote `d1_migrations` parity (`wrangler d1 migrations list --remote`), Worker secrets set via `wrangler secret put`, and live `wrangler tail` inspection after an authorized deploy.
