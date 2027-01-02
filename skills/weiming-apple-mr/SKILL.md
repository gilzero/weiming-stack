---
name: weiming-apple-mr
description: Build, debug and review native Apple mixed reality on Vision Pro, iPhone and iPad. Use for RealityKit, RealityView, ARKit, visionOS windows and volumes, immersive spaces, Metal over passthrough, Mac or streamed rendering, SharePlay, RoomPlan, Quick Look, Object Capture and USDZ. Covers placing and saving content, room physics and occlusion, lighting, hand and accessory tracking, equipment overlays, physical measurements, cross-device marker alignment, shared spaces and iOS plus visionOS code. Use for symptoms like drift, floating models, missed taps and lost anchors. Excludes Unity, Unreal, WebXR, ARCore, Meta Quest, plain 2D SwiftUI and non-spatial computer vision.
license: MIT
metadata:
  version: 1.0.0
---

# Apple mixed reality

Build experiences in which virtual things behave as if they were in the room: in the right place, behind what is in front of them, lit by the same light, and comfortable to be near.

Two habits prevent most mistakes:

- **Treat the installed SDK as the authority.** These APIs change yearly, `ARKit` names two different frameworks on iOS and visionOS, and Apple's own older articles contradict newer ones. Look up a name before using it.
- **Say what a device must still prove.** Tracking, occlusion, comfort and heat cannot be verified by a build or in Simulator.

## Target

New work uses **iOS 27.3, visionOS 27.3 and Swift 6 mode**. Call available APIs directly, without `#available` checks for older systems. For an existing project, read its deployment target first and keep it: a lower one needs availability checks, and raising it is the user's decision. Hardware, permission and tracking checks are always needed.

Facts were checked against Xcode 27.3 (27C47) in December 2026. Recheck version-specific ones on a newer Xcode.

## 1. Choose the lightest container

Identify the device and what must stay aligned with the room, a moving object or another person. Choose the lightest option that meets all constraints. For measurements, define the reference and acceptable error first.

| Need | Use |
|---|---|
| Show one product at real size | AR Quick Look. No AR code. [assets.md](references/assets.md#ar-quick-look) |
| **Vision Pro:** a bounded object beside other apps | Volume with `RealityView`. No permission |
| **Vision Pro:** content placed around the room | `ImmersiveSpace` in `.mixed`, with `AnchorEntity` or `SpatialTrackingSession` |
| **Vision Pro:** joints, room mesh, saved anchors | The same space plus `ARKitSession` providers |
| **Vision Pro:** replace part or all of the room | `.progressive`, then `.full` |
| **iPhone, iPad:** place and move objects | `RealityView` with `content.camera = .spatialTracking` |
| **iPhone, iPad:** raw frames, world maps, collaboration | `ARView`, or `RealityView` on your own `ARSession` |
| Both devices | Shared entities and systems, separate containers. [cross-platform.md](references/cross-platform.md) |
| Your own Metal engine, a Mac or a server renders | [metal-and-streaming.md](references/metal-and-streaming.md) |

Any immersive style, `.mixed` included, hides other apps. If the content fits in a box, a volume respects the person's workspace and needs less code. Do not start new work on SceneKit.

## 2. Read what the task needs

Usually one or two of these are enough.

| Task | Reference |
|---|---|
| Applied designs, equipment overlays, measuring a tool tip, cross-device marker alignment and field tests | [applied-mr.md](references/applied-mr.md) |
| Occlusion, room physics, light and shadow, passthrough tint, coordinate conversion | [blending.md](references/blending.md) |
| Windows, volumes, immersive spaces, launch, restoration | [scenes.md](references/scenes.md) |
| visionOS providers, permissions, hands, saved anchors, accessories, enterprise APIs | [arkit-visionos.md](references/arkit-visionos.md) |
| iPhone and iPad camera screens, configurations, raycasts, world maps | [arkit-ios.md](references/arkit-ios.md) |
| Entities, input, manipulation, attachments, loading, materials, new RealityKit features | [realitykit.md](references/realitykit.md) |
| One app for iPhone and Vision Pro | [cross-platform.md](references/cross-platform.md) |
| People sharing one space, nearby or remote | [shared-experiences.md](references/shared-experiences.md) |
| Metal over passthrough, `RemoteImmersiveSpace`, Foveated Streaming | [metal-and-streaming.md](references/metal-and-streaming.md) |
| Glass, ornaments, hover, 3D layout | [spatial-ui.md](references/spatial-ui.md) |
| Comfort, sizes, placement | [design-visionos.md](references/design-visionos.md) for Vision Pro, [design.md](references/design.md) for iPhone, iPad and accessibility |
| USDZ budgets, Quick Look, Reality Composer Pro, Object Capture | [assets.md](references/assets.md) |
| Measured rooms and floor plans | [roomplan.md](references/roomplan.md) |
| A symptom such as drift, floating or vanishing | [troubleshooting.md](references/troubleshooting.md) |
| Frame rate, heat, how to test | [performance.md](references/performance.md) |
| Reviewing or updating existing code | [review-checklist.md](references/review-checklist.md), [migration.md](references/migration.md) |
| Building, privacy, App Store | [build-and-release.md](references/build-and-release.md) |

## 3. Check names against the SDK

Resolve `scripts/` from this file's folder. Pass absolute paths to project files.

```bash
python3 scripts/sdk_lookup.py --sdk xros EnvironmentBlendingComponent   # declaration and availability
python3 scripts/sdk_lookup.py SpatialTrackingSession                    # iOS is the default
python3 scripts/sdk_lookup.py --sdk xros --introduced 27.0 --module ARKit
python3 scripts/sdk_lookup.py --sdk xros --deprecated --since 27      # use --planned separately for placeholders
scripts/typecheck.sh --platform visionos /path/View.swift               # or ios, macos, shared
```

A miss is inconclusive, because imported C names, inherited members and package code may not appear. Compile a minimal use to decide. If Xcode is missing, use Apple's documentation and say nothing was compiled.

Use `scripts/audit_scan.py PROJECT` for leads. For a specific target add `--platform ios|visionos`, repeat `--sources DIR` as needed and pass `--plist FILE` for the built Info.plist. Use `scripts/usdz_report.py MODEL` to inspect an asset and [shrink textures](references/assets.md#shrinking-a-model) into a separate output file.

## 4. Build it so the room can say no

Write the smallest feature that does what was asked, in few files, and cover these:

- **Space before sensing.** On visionOS, open the immersive space, then run providers from its content. Exceptions are tracked accessories and some entitled enterprise providers. Handle `.userCancelled` and `.error`, and reset state when the space closes by itself.
- **Ask late, and survive refusal.** Check `isSupported`, request permission when the feature starts, add the matching usage string to that target, and leave something useful when the answer is no.
- **One `run`, all providers.** A later `ARKitSession.run` stops every provider it leaves out, and stopped providers cannot be reused.
- **Persistence is two records.** `WorldAnchor` keeps a pose and an ID. The app keeps what belongs there. Hide content when tracking is lost, and do not delete it.
- **Input needs a target and a shape.** `InputTargetComponent` plus a `CollisionComponent` measured in the entity's own space, or `ManipulationComponent.configureEntity` on visionOS with `releaseBehavior = .stay` for things meant to be placed.
- **Belong to the room.** Real size in metres, contact shadow, occlusion where objects can pass behind real ones, explicit coordinate conversion.
- **Never build on gaze.** Hover is drawn by the system, and the app is not told.
- **Keep people comfortable.** Nothing locked to the head, reading content about a metre away or more, a visible exit from immersion, and buttons that do what the gestures do.
- **Load asynchronously and show failures.** A `try?` around a model load is the usual reason for an empty scene.

## 5. Verify and report

Type-check loose files, or build the real scheme when there is a project. Do not create scratch apps or test rigs nobody asked for.

Finish with the approach and why a lighter one did not fit, what compiled or ran, and **a short list of what to check on a device and what success looks like**. Separate what you read in the code from what you suspect. For reviews, list findings by severity with file and line, the effect on the person, and a fix.
