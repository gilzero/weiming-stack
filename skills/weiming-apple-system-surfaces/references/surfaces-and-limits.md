# WidgetKit, ActivityKit and AppIntents engineering reference (Xcode 27.3)

Verified against **Xcode 27.3 (27C47)** (`iPhoneOS27.3.sdk`) on 2027-01-02.

## 1. WidgetKit & ControlWidget

- **Timeline providers:** Prefer `AppIntentTimelineProvider` (iOS 17+) over legacy SiriKit `IntentTimelineProvider`. Use `WidgetRelevance` (`relevance() async`) to surface widgets smartly in Smart Stacks and watchOS Smart Stack.
- **Liquid Glass & tinted modes:** Always provide `.containerBackground(for: .widget)` (never draw an opaque full-bleed background that breaks Clear/Tinted Home Screen rendering). Apply `.widgetAccentedRenderingMode(.accented | .desaturated | .accentedDesaturated)` to images and symbols so they remain legible when accented.
- **Control Center (`ControlWidget`):** Implement `StaticControlConfiguration` or `AppIntentControlConfiguration` inside your widget extension bundle (`@main struct MyWidgets: WidgetBundle`). Unavailable on visionOS.
- **Memory & refresh discipline:** Widget extensions are jetsammed around **30 MB**. Never load full-resolution photos, large SQLite/CoreData dumps, or synchronous network calls inside SwiftUI `body`.

## 2. ActivityKit (Live Activities & Dynamic Island)

- **Required Info.plist key (main app):** Set `NSSupportsLiveActivities = true` (and `NSSupportsLiveActivitiesFrequentUpdates = true` only when justified for frequent sports/transit updates).
- **APNs delivery rules:**
  - Header `apns-push-type: liveactivity`
  - Header `apns-topic: <app-bundle-id>.push-type.liveactivity`
  - JSON payload (`aps.timestamp`, `aps.event` = `"start" | "update" | "end"`, `aps.content-state`, optional `aps.stale-date` / `aps.dismissal-date`) must stay **≤ 4096 bytes**. Validate serialized UTF-8 byte length before sending.
- **Token lifecycle:** Observe `Activity<MyAttributes>.pushToStartTokenUpdates` (to allow server-initiated Live Activities) and each active `activity.pushTokenUpdates` stream (to update/end running activities). Both are unavailable on watchOS (watchOS mirrors iPhone Live Activities automatically).
- **Required Dynamic Island regions:** Every Live Activity widget must implement Lock Screen view + Dynamic Island `expanded`, `compactLeading`, `compactTrailing`, and `minimal` presentations, keeping compact views concise to avoid clipping.

## 3. AppIntents & Spotlight

- **Core protocols:** `AppIntent`, `AppEntity` (`EntityQuery`), `AppShortcutsProvider`, `IndexedEntity` (iOS 18 / macOS 15 / visionOS 2+ Spotlight indexing via `CSSearchableIndex.indexAppEntities`), and `AssistantIntent` (unavailable on visionOS).
- **Shortcuts phrases:** Include `\.applicationName` in every `AppShortcut` phrase; keep at most 10 `AppShortcut` entries per app so Siri/Shortcuts discovery stays fast and predictable.
- **Deprecations:** Replace deprecated `AppShortcutParameterPresentationTitle` initializers with `init(for:summary:optionsCollections:)`.
- **App Groups & Privacy Manifest:** When extensions share files or `UserDefaults(suiteName: "group.<bundle-id>")`, ensure the exact group string appears in `com.apple.security.application-groups` in **every** participating target's `.entitlements`, and declare reason `1C8F.1` in `PrivacyInfo.xcprivacy`.
