---
name: weiming-stack
description: Choose and route Weiming Stack skills when someone asks for the stack by name, wants a tour of its commands, asks which skill covers a task or overlap, or needs an ordered sequence across Apple, Android, WeChat, Cloudflare web, on-device AI, monetization, compliance, pre-ship sweeps, foldable, research and atlas workflows.
---

# Weiming Stack

Pick **one or two skills, never five**. Loading four skills at once dilutes attention and causes the agent to follow none of them strictly. Name the chosen skill(s), state in one line why, then load and execute.

## Route in two questions

1. **What phase is the work in?**

| Phase | Typical ask | Starting point |
| --- | --- | --- |
| Bootstrap & UI structure | "set up project.yml", "make this feel native", "adopt Liquid Glass", "adapt for foldables", "set up Workers + D1" | Bootstrap / UI skills |
| Platform capability | "add FoundationModels / Core ML", "build a Widget / Live Activity", "wire StoreKit 2 / Play Billing", "build a Vision Pro / AR / WeChat feature" | Capability skills |
| Store media, research & atlases | "refresh App Store / Play screenshots", "research with citations", "verify cafés / temples / pins" | Media / Research / Atlas skills |
| Pre-launch & release | "is this ready to ship?", "check China ICP / AIGC", "do patch release", "upload to TestFlight / Play / WeChat" | `weiming-pre-ship-sweep`, compliance, or release skills |

2. **What is the material?** Pick the single most specific row below. If two look close, resolve with [Overlaps](#overlaps) instead of loading both.

## Skill index

| What the user needs | Open this skill |
| --- | --- |
| Whole-repo pre-launch sweep across all detected platform lanes (`Ship` / `Not yet` verdict) | [weiming-pre-ship-sweep](../weiming-pre-ship-sweep/SKILL.md) |
| SwiftUI, UIKit or AppKit layout, navigation, accessibility or native interaction | [weiming-apple-hig-native](../weiming-apple-hig-native/SKILL.md) |
| A website or PWA with Apple-style behavior, HTML and CSS | [weiming-apple-hig-web](../weiming-apple-hig-web/SKILL.md) |
| An existing Apple app audited or migrated to native Liquid Glass | [weiming-apple-liquid-glass](../weiming-apple-liquid-glass/SKILL.md) |
| A task that spans hinge positions, display sizes or folded states | [weiming-fold-aware-design](../weiming-fold-aware-design/SKILL.md) |
| Camera tracking, placing an object, RoomPlan scans or USDZ previews | [weiming-apple-ar](../weiming-apple-ar/SKILL.md) |
| Room interaction, physical occlusion, passthrough rendering or shared spatial objects | [weiming-apple-mr](../weiming-apple-mr/SKILL.md) |
| A Vision Pro app's windows, volumes, input, SDK, build or device checks | [weiming-apple-visionos](../weiming-apple-visionos/SKILL.md) |
| Apple FoundationModels, Core ML, Vision pose/OCR or SpeechAnalyzer pipelines | [weiming-apple-on-device-ai](../weiming-apple-on-device-ai/SKILL.md) |
| WidgetKit, ControlWidget, Live Activities, Dynamic Island or App Intents | [weiming-apple-system-surfaces](../weiming-apple-system-surfaces/SKILL.md) |
| Bootstrapping XcodeGen, automatic signing, PrivacyInfo.xcprivacy or appship | [weiming-apple-cli-bootstrap](../weiming-apple-cli-bootstrap/SKILL.md) |
| Apple App Store screenshots, previews, promotional artwork or placements | [weiming-apple-product-page-assets](../weiming-apple-product-page-assets/SKILL.md) |
| Google Play Store feature graphics, screenshots, copy or GPP listing sync | [weiming-android-store-assets](../weiming-android-store-assets/SKILL.md) |
| Apple signing, TestFlight, appship or App Review | [weiming-apple-release](../weiming-apple-release/SKILL.md) |
| Android signing, Gradle bundles, Google Play tracks or promotion | [weiming-android-release](../weiming-android-release/SKILL.md) |
| WeChat Mini Program or Mini Game preflight, miniprogram-ci upload or rollout | [weiming-wechat-release](../weiming-wechat-release/SKILL.md) |
| StoreKit 2, Play Billing 8+, JWS/RTDN webhooks or subscription paywall review | [weiming-mobile-iap](../weiming-mobile-iap/SKILL.md) |
| Mainland China MIIT APP ICP, CAC AIGC/algorithm filing, PIPL or store compliance | [weiming-china-app-compliance](../weiming-china-app-compliance/SKILL.md) |
| SvelteKit 3 / Svelte 5, Bun + Hono, Cloudflare Workers, D1, R2 or AI Gateway | [weiming-sveltekit-cloudflare](../weiming-sveltekit-cloudflare/SKILL.md) |
| WeChat Mini Program pages, WXML, WXSS or native components | [weiming-wechat-miniprogram-native](../weiming-wechat-miniprogram-native/SKILL.md) |
| A WeChat mini game, a game.js entry point or a game engine export | [weiming-wechat-minigame](../weiming-wechat-minigame/SKILL.md) |
| A synthesis or comparison grounded in source material | [weiming-research-brief](../weiming-research-brief/SKILL.md) |
| Changes to a particular document based on new evidence | [weiming-evidence-update](../weiming-evidence-update/SKILL.md) |
| Café eligibility, branch verification, atlas updates or city coffee guides | [weiming-specialty-coffee-atlas](../weiming-specialty-coffee-atlas/SKILL.md) |
| Physical place catalogs (temples, parks, heritage sites), pins, datums or photo rights | [weiming-place-atlas-curation](../weiming-place-atlas-curation/SKILL.md) |

## Overlaps

Each pair is settled by one question—never load both just to be safe:

| If torn between | Ask | Then |
| --- | --- | --- |
| `weiming-apple-cli-bootstrap` / `weiming-apple-release` | Are you scaffolding `project.yml` / `PrivacyInfo` / QC, or shipping a build? | Scaffolding/audit → `weiming-apple-cli-bootstrap`. Uploading/submitting → `weiming-apple-release`. |
| `weiming-apple-release` / `weiming-apple-product-page-assets` | Are you shipping a binary/version or producing store screenshots/artwork? | Binary/TestFlight/Review → `weiming-apple-release`. Screenshots/videos/placements → `weiming-apple-product-page-assets`. |
| `weiming-android-release` / `weiming-android-store-assets` | Are you building/promoting an AAB or validating/staging Play listings/graphics? | AAB/tracks → `weiming-android-release`. Feature graphic/screenshots/copy → `weiming-android-store-assets`. |
| `weiming-wechat-miniprogram-native` / `weiming-wechat-minigame` / `weiming-wechat-release` | Are you building WXML UI, canvas `game.js`, or preflighting/uploading a bundle? | WXML UI → `weiming-wechat-miniprogram-native`. Canvas game → `weiming-wechat-minigame`. Sizes/CI upload/audit → `weiming-wechat-release`. |
| `weiming-apple-hig-native` / `weiming-apple-liquid-glass` / `weiming-apple-system-surfaces` | Designing native screens, modernizing legacy bars to Liquid Glass, or building extensions/widgets? | Native screens → `weiming-apple-hig-native`. Migrating an existing app → `weiming-apple-liquid-glass`. Widgets/Live Activities/AppIntents → `weiming-apple-system-surfaces`. |
| `weiming-apple-ar` / `weiming-apple-mr` / `weiming-apple-visionos` | Placing/scanning objects, room physics/occlusion over passthrough, or Vision Pro scenes/SDK? | AR placement/USDZ → `weiming-apple-ar`. Passthrough/occlusion/shared space → `weiming-apple-mr`. visionOS scenes/SDK/device → `weiming-apple-visionos`. |
| `weiming-apple-on-device-ai` / `weiming-apple-ar` or `weiming-apple-mr` | Running inference/Vision/Speech/FoundationModels, or placing 3D content in space? | Models/inference/OCR/Speech → `weiming-apple-on-device-ai`. 3D spatial placement → `weiming-apple-ar` / `weiming-apple-mr`. |
| `weiming-mobile-iap` / `weiming-china-app-compliance` | Fixing StoreKit/Play Billing/paywall 3.1.2, or clearing MIIT ICP / CAC AIGC / PIPL / game ISBN? | Billing/paywall → `weiming-mobile-iap`. Mainland regulatory gates → `weiming-china-app-compliance`. |
| `weiming-specialty-coffee-atlas` / `weiming-place-atlas-curation` | Is the catalog specifically specialty coffee cafés, or general physical places? | Specialty coffee → `weiming-specialty-coffee-atlas`. Temples/parks/heritage/museums → `weiming-place-atlas-curation`. |
| `weiming-pre-ship-sweep` / any single skill | Sweeping the whole repo before launch, or doing deep implementation/upload in one area? | Whole-repo readiness check → `weiming-pre-ship-sweep`. Deep build or authorized publish → the owning skill. |

## Stacking

Run two or three skills **in sequence**, never all in parallel:

- **New Apple app to TestFlight:** `weiming-apple-cli-bootstrap` → `weiming-apple-hig-native` (and `weiming-mobile-iap` / `weiming-apple-on-device-ai` if needed) → `weiming-pre-ship-sweep` → `weiming-apple-release`.
- **Paid AI app shipping in mainland China:** `weiming-mobile-iap` → `weiming-china-app-compliance` → `weiming-pre-ship-sweep` → platform release skill (`weiming-apple-release`, `weiming-android-release`, or `weiming-wechat-release`).
- **Launch week across platforms:** `weiming-pre-ship-sweep` once across the whole repo; take any deep item on its human list back to the owning skill, then execute each platform release independently.
- **Foldable checkout:** `weiming-fold-aware-design` first to decide which state survives folding → `weiming-apple-hig-native`, `weiming-apple-hig-web`, or `weiming-wechat-miniprogram-native` for the controls.
- **Evidence-backed document update:** `weiming-research-brief` to establish verified facts once → `weiming-evidence-update` to map minimal edits to affected passages.

## When nothing fits

Say so plainly. Weiming Stack covers Apple/Android/WeChat/Cloudflare engineering, store assets, monetization, mainland China compliance, on-device AI, spatial computing, foldables, pre-ship sweeps, and evidence-grounded research/atlases. Stretching a skill onto an unrelated domain (generic backend algorithms, unrelated desktop tooling, pure visual CSS animation taste) produces confident noise—answer normally or route to an appropriate non-stack skill instead.

Resolve relative links from this file's physical directory. If a host installed skills separately, locate the named skill in its catalog and resolve its scripts/references from its own directory. Keep the user's requested scope throughout: a review ends with findings, a local gallery ends with local files, and no sweep or inspection ever authorizes publishing.
