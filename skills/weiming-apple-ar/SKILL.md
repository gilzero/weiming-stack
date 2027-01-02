---
name: weiming-apple-ar
description: Plan, build, debug, review or modernize augmented reality on iPhone and iPad and spatial apps on Apple Vision Pro. Use for ARKit tracking and placement, RealityKit and RealityView, visionOS windows, volumes and immersive spaces, SceneKit migration, AR Quick Look product previews in apps or Safari, USDZ validation and compression, Reality Composer Pro, RoomPlan scans and multiroom floor plans, or Object Capture. Check API availability against Xcode. Excludes general computer vision, spatial audio alone, WebXR, Unity, Unreal, ARCore and cross-platform frameworks.
metadata:
  version: 1.1.0
---

# Apple AR

Build AR and spatial features on Apple platforms that track reliably, look anchored, and treat the person holding the device well.

Two things make this area easy to get wrong:

- **The APIs move every year and most published sample code is old.** RealityKit gained a SwiftUI view, async loading and dozens of components between iOS 18 and 27, and ARKit changed its camera math and object tracking in iOS 27. Code recalled from memory often compiles and is still years out of date, or uses names that never shipped. The installed SDK is the authority, so look names up instead of recalling them.
- **AR fails on experience before it fails on code.** People don't know where to point the phone, content drifts, the device overheats. Design and assets carry as much weight as the Swift.

Facts in this skill were checked against Xcode 27.3 (27C47) and the iOS, visionOS and macOS 27.3 SDKs on 2026-12-24. On a newer Xcode, recheck anything version-specific with the lookup script before relying on it.

## Workflow

Scale this to the request. A question about one API needs steps 3 and 4. A new feature needs all of them. For existing AR code, start with [Reviewing and modernizing](#reviewing-and-modernizing).

### 1. Frame the experience

Settle these before choosing an API, from the project and the request, asking only when the answer changes the design:

- What does the person see and do, in one sentence?
- Which devices and which minimum OS? Read the deployment target from the project; it decides which APIs are allowed.
- Is AR the point of the app, or one feature? An optional feature needs a non-AR path for unsupported devices and for people who decline the camera.
- Does it need LiDAR for scene meshes, RoomPlan or guided Object Capture? For face and body tracking, check the configuration on the device. See [hardware requirements](references/arkit-ios.md#pick-a-configuration).

### 2. Choose the lightest technology that does the job

Less custom AR code means less to tune and test. Go down this table and stop at the first row that fits.

| The need | Use |
| --- | --- |
| See one model in the room: move, rotate, share | **AR Quick Look**: `QLPreviewController` in an app, `<a rel="ar">` on the web. No AR code |
| A custom AR screen in SwiftUI, iOS 18 or later: place, move and turn objects, occlusion, anchored labels | **`RealityView`** with `content.camera = .spatialTracking` and a `SpatialTrackingSession`. [realitykit.md](references/realitykit.md#realityview-with-the-camera-ios-18-and-later) has a working screen to start from |
| Direct use of the ARKit session: raycasts onto any surface, frames, world maps, collaboration, handheld object tracking, the system coaching overlay | **`ARView`** wrapped for SwiftUI, the long-proven route. `RealityView` can also run on your own `ARSession` (iOS 18), which is worth it for code shared with visionOS, but Apple has no sample of it, so check the camera feed on a device first |
| An existing UIKit AR screen, a target below iOS 18, or `renderCallbacks` | **`ARView`** |
| Your own Metal renderer | `ARSession` and `ARFrame` directly |
| A floor plan or 3D model of one or more rooms | [RoomPlan](references/roomplan.md) for measured layouts and categorized furniture |
| A 3D model of a real object | **Object Capture** |
| 3D content with no camera | `RealityView` with a virtual camera |
| Apple Vision Pro | A window or volume with `RealityView` first; an `ImmersiveSpace` when content must surround the person; `ARKitSession` providers only when the app needs the data itself |

Do not start new AR work on SceneKit (`ARSCNView`). Apple put SceneKit in maintenance with the OS 26 releases and it has no AR renderer on visionOS.

### 3. Check the SDK before writing API calls

Check the toolchain once, then choose the relevant lookup for each unfamiliar API.

```bash
xcodebuild -version
python3 scripts/sdk_lookup.py SpatialTrackingSession trackingObjects   # declaration and availability
python3 scripts/sdk_lookup.py --sdk xros ManipulationComponent         # visionOS SDK
python3 scripts/sdk_lookup.py 'Entity.init(named:in:)' ARPlaneAnchor.isClassificationSupported
python3 scripts/sdk_lookup.py --introduced 27.0 --module RealityFoundation
python3 scripts/sdk_lookup.py --deprecated --since 26
```

Run scripts from this skill's folder or with its full path. A miss is inconclusive. The search covers selected modules and can miss inherited members, imported names and overloads. Check the SDK's header or Swift interface, then type-check a minimal use against the target SDK and deployment version. Check enclosing availability too. If Xcode is unavailable, cite Apple's documentation and say what remains unverified.

### 4. Build

Read the reference for the platform before writing code:

- iPhone and iPad tracking, configurations, raycasts, persistence: [references/arkit-ios.md](references/arkit-ios.md)
- Rendering, entities, loading, anchoring, gestures, physics: [references/realitykit.md](references/realitykit.md)
- Apple Vision Pro: [references/visionos.md](references/visionos.md)
- Scanning interiors, combining rooms and exporting floor plans: [references/roomplan.md](references/roomplan.md)

Write the smallest screen that does what was asked and handles the points below. Two or three files are usually enough; extra layers, options and test rigs nobody asked for only add to what the user must review.

Apply the checks relevant to the selected platform and capabilities.

- **Gate every optional capability.** Check `isSupported`, `supportsSceneReconstruction`, `supportsFrameSemantics` and the returned unavailable capabilities, and keep a fallback. An unsupported option throws at run time on someone else's hardware.
- **Declare usage strings per target.** iOS camera access, including RoomPlan, requires `NSCameraUsageDescription`. On visionOS match the [permissions](references/visionos.md#authorization) to the data requested.
- **Ask for the camera when the person chooses AR,** not at launch, and give refusal somewhere to go.
- **Load asynchronously.** Preserve the hierarchy with `try await Entity(named:)` on iOS 18 or `Entity.loadAsync` on iOS 17. See [loading](references/realitykit.md#loading) for flattened models.
- **Place where the person's line of sight meets the surface,** with an ARKit raycast or `RealityViewCameraContent.ray(through:in:to:)`, and respond to the first tap. ARKit hit-testing has been deprecated since iOS 14.
- **Handle the session's bad moments:** limited tracking, interruption, relocalization and failure each need a message and a way out.
- **Pause when off screen,** and keep one session alive across SwiftUI updates instead of recreating it.
- **Give entities accessibility information,** and buttons that do what the gestures do. 3D content is invisible to VoiceOver until it has an `AccessibilityComponent`.

### 5. Design the experience

Apply [references/design.md](references/design.md) while building, not afterward. It covers coaching, placement feedback, plain-language messages, gestures, comfort and safety, visionOS spacing and immersion, and accessibility, and ends with a checklist to run on a device. When the request is about design alone, this is the main reference.

### 6. Check the assets

A model decides how the feature looks and performs. Before building around one:

```bash
python3 scripts/usdz_report.py path/to/model.usdz
```

It prints file size, triangles, texture sizes, scale and up-axis, and the result of Apple's `usdchecker --arkit`. Compare with the budgets in [references/assets.md](references/assets.md), which also covers AR Quick Look options, Reality Composer Pro, Object Capture and the USD command-line tools. `scripts/usdz_shrink.py IN.usdz OUT.usdz` caps texture sizes and repacks an oversized model. Report a failing or oversized asset to the user with the specific fix; do not silently work around it.

### 7. Verify

- Build with `xcodebuild` for the real destination. A clean build is the minimum, not proof. When there is no project, only code to hand over, a type-check against the SDK is enough; do not build scratch apps, simulators or UI test rigs unless asked, since none of them can exercise tracking.
- AR needs a device. The iOS Simulator has no camera and ARKit does not track in it, and its SDK lacks a few device-only APIs, so build for both destinations. State exactly what was verified (compiled, unit-tested, run in Simulator without tracking) and what still needs a device, so the user does not assume more.
- For frame rate, heat and test strategy, see [references/performance.md](references/performance.md).

## Reviewing and modernizing

For "review my AR code", "update this for iOS 27" or "why does this drift, vanish, overheat or crash":

```bash
python3 scripts/audit_scan.py path/to/project
# For shared code, isolate each target with paths relative to the project
python3 scripts/audit_scan.py MyApp --platform visionos --sources Shared --sources Headset --plist Headset/Info.plist
```

The scan is read-only and lists deprecated calls, ungated capabilities, missing usage strings, sessions restarted by SwiftUI updates or never paused, missing coaching and interruption handling, and leftover debug options, each with file and line. Treat it as a list of leads: read the code around each hit, because a pattern match cannot tell whether a guard sits elsewhere. For a reported symptom, go from what the person sees to the likely cause with [references/troubleshooting.md](references/troubleshooting.md). For old API, [references/migration.md](references/migration.md) has the replacement and the order in which to fix things.

Two points that catch people:

- A deprecation warns only when the deployment target has reached the deprecating version. An app that supports iOS 26 compiles iOS 27 deprecations silently, so the absence of warnings proves nothing.
- A replacement introduced in iOS 27 cannot simply replace the old call in an app that still supports iOS 26. Keep both behind `if #available`.

Change behavior only where asked. When modernizing, keep the feature working the same way and list anything that needs a device to confirm.

## Reporting back

Finish with what the user needs to act on:

- The approach chosen and why a lighter one did not fit.
- What was checked against the SDK, and what was built or run.
- What still needs testing on a device, and what to look for.
- Asset problems found, with numbers.
- Anything taken from Apple's documentation that is new enough to deserve a second look.

## Resources

| File | Read it when |
| --- | --- |
| [references/arkit-ios.md](references/arkit-ios.md) | Choosing a configuration, raycasting, scene understanding, images and objects, world maps, iOS 26 and 27 changes |
| [references/realitykit.md](references/realitykit.md) | `RealityView` or `ARView`, entities and systems, loading, anchoring, gestures, materials, physics, OS 26 and 27 additions |
| [references/visionos.md](references/visionos.md) | Windows, volumes, immersive spaces, ARKit data providers, authorization |
| [references/roomplan.md](references/roomplan.md) | Guided and custom room capture, multiroom alignment, export and recovery |
| [references/design.md](references/design.md) | Any user-facing AR or spatial work; Apple's guidelines condensed, with a device checklist |
| [references/assets.md](references/assets.md) | USDZ requirements and budgets, AR Quick Look, Reality Composer Pro, Object Capture, USD tools |
| [references/performance.md](references/performance.md) | Frame rate, heat, profiling, and how to test AR |
| [references/migration.md](references/migration.md) | Outdated API and its replacement; reviewing existing AR code |
| [references/troubleshooting.md](references/troubleshooting.md) | Content that jumps, drifts, floats, vanishes or never appears; crashes, freezes and heat |
| `scripts/sdk_lookup.py` | Confirming a name, signature or availability in the installed SDK |
| `scripts/audit_scan.py` | Scanning a project for outdated or risky AR code |
| `scripts/usdz_report.py` | Measuring and validating a USDZ file |
| `scripts/usdz_shrink.py` | Reducing an oversized USDZ by capping and re-encoding its textures |
