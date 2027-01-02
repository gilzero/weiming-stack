# Apple CLI bootstrap specification and PrivacyInfo reference

## 1. XcodeGen `project.yml` skeleton

```yaml
name: ExampleApp
options:
  bundleIdPrefix: com.example
  deploymentTarget:
    iOS: "27.0"
settings:
  base:
    DEVELOPMENT_TEAM: <TEAM_ID>
    CODE_SIGN_STYLE: Automatic
    MARKETING_VERSION: "1.0.0"
    CURRENT_PROJECT_VERSION: "1"
    SWIFT_VERSION: "6.0"
targets:
  ExampleApp:
    type: application
    platform: iOS
    sources:
      - path: Sources/App
      - path: Resources/PrivacyInfo.xcprivacy
        buildPhase: resources
    info:
      path: Sources/App/Info.plist
      properties:
        ITSAppUsesNonExemptEncryption: false
    settings:
      base:
        PRODUCT_BUNDLE_IDENTIFIER: com.example.ExampleApp
  ExampleAppTests:
    type: bundle.unit-test
    platform: iOS
    sources:
      - path: Tests
    dependencies:
      - target: ExampleApp
    settings:
      base:
        PRODUCT_BUNDLE_IDENTIFIER: com.example.ExampleApp.tests
```

Run `xcodegen generate` after every `project.yml` edit. Never edit `project.pbxproj` manually.

## 2. `scripts/ExportOptions.plist`

```xml
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>method</key>
  <string>app-store-connect</string>
  <key>signingStyle</key>
  <string>automatic</string>
  <key>teamID</key>
  <string>TEAM_ID_PLACEHOLDER</string>
</dict>
</plist>
```

Keep `destination` omitted in the checked-in template when using `appship` (which injects `destination: upload` onto a runtime copy during `appship release`).

## 3. `PrivacyInfo.xcprivacy` Required Reason API codes (checked 2027-01-02)

Missing declarations trigger **ITMS-91053** upload rejections; declaring unused categories also fails validation. Include only categories called by your app target (third-party SDKs must bundle their own `PrivacyInfo.xcprivacy`):

| Category (`NSPrivacyAccessedAPIType`) | Common APIs | Primary App Reason Code | Scope / Restriction |
| --- | --- | --- | --- |
| `NSPrivacyAccessedAPICategoryUserDefaults` | `UserDefaults`, `@AppStorage` | `CA92.1` | Info accessible only to the app itself (`1C8F.1` when shared via App Group with extensions) |
| `NSPrivacyAccessedAPICategoryFileTimestamp` | `.creationDate`, `.contentModificationDateKey`, `stat()`, `fstat()` | `C617.1` | Timestamps/metadata inside the app, App Group, or CloudKit container |
| `NSPrivacyAccessedAPICategorySystemBootTime` | `ProcessInfo.systemUptime`, `mach_absolute_time()` | `35F9.1` | Measuring elapsed time between in-app events; never send raw boot time off-device |
| `NSPrivacyAccessedAPICategoryDiskSpace` | `.volumeAvailableCapacityKey`, `statfs()` | `E174.1` | Checking disk space before writes or cleanup; must visibly affect app behavior |
| `NSPrivacyAccessedAPICategoryActiveKeyboards` | `UITextInputMode.activeInputModes` | `54BD.1` | Customizing text-input UI; data must never leave the device |

## 4. `Makefile` targets

Standardize four independently runnable targets:

- `make qc`: runs `swiftformat --lint`, `swiftlint --strict`, `xcodegen generate`, and `xcodebuild test` (or `build`).
- `make asc-status`: read-only `appship status`.
- `make release`: `appship release` (archive + TestFlight upload; never submits to App Review).
- `make ship`: `appship ship` (upload + App Review submission; run only on explicit submission authorization).
