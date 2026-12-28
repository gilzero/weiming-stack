# ARKit on iPhone and iPad

ARKit supplies tracking and scene understanding. RealityKit draws. On iOS the two meet in `ARView`, or in `RealityView` through `SpatialTrackingSession`; see [realitykit.md](realitykit.md) for the choice.

Availability below was read from the iOS 27.3 SDK. Confirm with `scripts/sdk_lookup.py NAME` before relying on any of it.

## Contents

- [Pick a configuration](#pick-a-configuration)
- [Gate every optional feature](#gate-every-optional-feature)
- [Run, pause and recover](#run-pause-and-recover)
- [Place content with raycasts](#place-content-with-raycasts)
- [Scene understanding](#scene-understanding)
- [Images and objects](#images-and-objects)
- [Persistence and sharing](#persistence-and-sharing)
- [What iOS 26 and 27 changed](#what-ios-26-and-27-changed)
- [Privacy and review](#privacy-and-review)

## Pick a configuration

A session runs one configuration at a time. Pick by what the content must stick to.

| Content sticks to | Configuration | Since | Needs |
| --- | --- | --- | --- |
| Surfaces and positions in the room | `ARWorldTrackingConfiguration` | iOS 11 | Rear camera |
| The user's face | `ARFaceTrackingConfiguration` | iOS 11 | [Apple Neural Engine from iOS 14](https://developer.apple.com/documentation/arkit/arfacetrackingconfiguration), TrueDepth required on earlier systems |
| Known flat images, nothing else | `ARImageTrackingConfiguration` | iOS 12 | Rear camera |
| A person's body | `ARBodyTrackingConfiguration` | iOS 13 | A12 or later |
| A latitude and longitude | `ARGeoTrackingConfiguration` | iOS 14 | A12 or later with GPS, in a covered area |
| Device position only, no camera image | `ARPositionalTrackingConfiguration` | iOS 13 | Rear camera |
| Device rotation only | `AROrientationTrackingConfiguration` | iOS 11 | Avoid: content drifts as the person moves |

World tracking covers most apps, and it also detects images (`detectionImages`), objects (`detectionObjects`, `trackingObjects`), faces from the front camera (`userFaceTrackingEnabled`) and App Clip Codes (`appClipCodeTrackingEnabled`). Reach for a narrower configuration only when the app needs nothing else: image tracking, for example, follows moving images more smoothly because it skips world mapping.

## Gate every optional feature

Hardware varies, and several options raise an exception or silently do nothing when unsupported. Check, then enable, and always keep a path that works on a base iPhone. In the iOS Simulator every check below returns `false`, world tracking included, so the app shows its unsupported-device path there.

```swift
let configuration = ARWorldTrackingConfiguration()
configuration.planeDetection = [.horizontal, .vertical]
configuration.environmentTexturing = .automatic
if ARWorldTrackingConfiguration.supportsSceneReconstruction(.mesh) {       // LiDAR only
    configuration.sceneReconstruction = .mesh
}
if ARWorldTrackingConfiguration.supportsFrameSemantics(.personSegmentationWithDepth) {
    configuration.frameSemantics.insert(.personSegmentationWithDepth)
}
```

| Feature | Check |
| --- | --- |
| Any configuration | `Configuration.isSupported` |
| Scene mesh | `supportsSceneReconstruction(.mesh)` or `.meshWithClassification` |
| `sceneDepth`, `smoothedSceneDepth`, person segmentation, `bodyDetection` | `supportsFrameSemantics(_:)` |
| Front and back cameras together | `supportsUserFaceTracking` |
| Geotracking | `isSupported`, then `checkAvailability`, which is false outside covered areas |
| 4K video | `recommendedVideoFormatFor4KResolution` is `nil` when unavailable |

LiDAR is on Pro iPhones and iPad Pro. Without it there is no scene mesh and no `sceneDepth`, so occlusion by furniture and instant plane detection are missing. Design the experience to work with planes alone and treat LiDAR as an upgrade.

## Run, pause and recover

- Call `session.run(configuration)` when the AR view appears and `session.pause()` when it goes away. A running session keeps the camera and motion sensors on, which costs battery and heat.
- Pass `[.resetTracking, .removeExistingAnchors]` only when starting over on purpose. Running a new configuration without them keeps the existing map and anchors.
- Watch `session(_:cameraDidChangeTrackingState:)`. `.limited` carries a reason (`.initializing`, `.relocalizing`, `.excessiveMotion`, `.insufficientFeatures`), and each reason has a different thing to tell the person: wait, return to where you were, slow down, find a brighter or more detailed surface.
- Handle `sessionWasInterrupted` and `sessionInterruptionEnded`. The phone has usually moved in between, so content is out of place until ARKit recognizes the room again. By default it tries for a few seconds and then restarts the session, losing the old positions. Return `true` from `sessionShouldAttemptRelocalization` to give the person longer. It then stays in `.relocalizing` indefinitely if the person does not return to the spot, so hide the content, ask them to go back, and offer Start Over, which runs the session with `.resetTracking`. `ARCoachingOverlayView` provides most of this.
- Handle `session(_:didFailWithError:)`. `ARError.Code.cameraUnauthorized` needs a route to Settings; `.worldTrackingFailed` and `.sensorFailed` need a restart.
- `ARCoachingOverlayView` shows the system's standard guidance while tracking initializes or relocalizes, and hides itself when ready. Set its `session` and a `goal` (`.horizontalPlane`, `.verticalPlane`, `.anyPlane`, `.tracking`, `.geoTracking`).

## Place content with raycasts

Hit-testing (`hitTest(_:types:)`, `ARHitTestResult`) has been deprecated since iOS 14. Raycast instead.

```swift
if let hit = arView.raycast(from: point, allowing: .estimatedPlane, alignment: .horizontal).first {
    arView.scene.addAnchor(AnchorEntity(world: hit.worldTransform))
}
```

| Target | Use when |
| --- | --- |
| `.estimatedPlane` | Placement should work at once, before a plane is confirmed. Good default for a first tap |
| `.existingPlaneGeometry` | Content must sit inside a detected plane's real outline |
| `.existingPlaneInfinite` | Dragging content across a plane it is already on |

`session.trackedRaycast(_:updateHandler:)` keeps refining a result as ARKit learns the surface; use it when early placement looks slightly off. Call `stopTracking()` when the object is settled.

`ARView.hitTest(_:query:mask:)` is something else: it finds entities with collision shapes under a screen point, and it is current.

For a plane's size use `planeExtent` (iOS 16) and apply its `rotationOnYAxis`. The older `extent` is deprecated.

## Scene understanding

| Need | API | Requires |
| --- | --- | --- |
| Virtual objects hidden behind real ones | `arView.environment.sceneUnderstanding.options.insert(.occlusion)` | LiDAR mesh |
| Real surfaces that catch virtual shadows and light | `.receivesLighting` | LiDAR mesh |
| Virtual objects that collide with the room | `.physics`, `.collision` | LiDAR mesh |
| People in front of virtual objects | `.personSegmentationWithDepth` frame semantic | A12 or later |
| Per-pixel distance | `frame.sceneDepth`, `frame.smoothedSceneDepth` | LiDAR |
| Reflections of the room on shiny objects | `environmentTexturing = .automatic` | None |
| Surface type (floor, wall, table, seat) | `ARPlaneAnchor.classification`, `.meshWithClassification` | A12 or later; mesh needs LiDAR |

Scene reconstruction and person segmentation are the most expensive options. Turn on only what the experience shows.

## Images and objects

- **Images.** Add `ARReferenceImage` values with an accurate `physicalWidth`; a wrong width puts content at the wrong depth. Set `maximumNumberOfTrackedImages` to follow moving images; ARKit tracks at most four at once, however many it can detect. High-contrast, detailed, non-reflective images work; logos on flat color and glossy prints do not.
- **Objects, iOS 27 and later.** Train a `.referenceobject` file from a true-to-scale USDZ of the object, in the Create ML app or with `xcrun createml objecttracker --source Drill.usdz --output Drill.referenceobject` (for something handled, add `--all-angles`, because the default assumes an upright object, and `-m extended`, which takes several times longer; `--objects-to-avoid` separates look-alikes), or reuse one from a visionOS app. Load it with `ARReferenceObject(archiveURL:)`. Put mostly stationary objects in `detectionObjects`, and moving or handheld ones in `trackingObjects`, which follows them at the camera's frame rate and costs noticeably more power. The anchor outlives the object leaving view, so hide attached content when `ARObjectAnchor.isTracked` is false. Apple documents a limit of ten `.referenceobject` files per session. No API reports whether a device supports object tracking, so test on the oldest one you support. Add the file to the target as a plain resource, not to an asset catalog AR group, which is for the old format.
- **Objects, older format.** `.arobject` files still load but work only in `detectionObjects`, and one session cannot mix the two formats. The scanning workflow that produced them (`ARObjectScanningConfiguration`, `createReferenceObject`, `referenceObjects(inGroupNamed:)`) is deprecated in iOS 27.

## Persistence and sharing

- Save the map and anchors with `session.getCurrentWorldMap` and restore with `configuration.initialWorldMap`. Prefer `.mapped` for the highest reliability. [Apple documents `.extending`](https://developer.apple.com/documentation/arkit/arframe/worldmappingstatus-swift.enum/extending) as usable for areas already explored. Ask people to return to a previously mapped viewpoint, wait for relocalization and offer a reset.
- Name anchors (`ARAnchor(name:transform:)`) so restored content can be matched to them.
- `isCollaborationEnabled` shares anchors live between nearby devices over a transport the app provides, such as `MultipeerConnectivityService` in RealityKit.
- `ARGeoAnchor` pins content to a coordinate. Altitude is the weakest part of the fix; prefer anchoring to the ground at that coordinate.

## What iOS 26 and 27 changed

iOS 27:

- **View rotation replaces interface orientation.** `displayTransform(for:viewportSize:)`, `projectionMatrix(for:viewportSize:zNear:zFar:)`, `viewMatrix(for:)`, `projectPoint(_:orientation:viewportSize:)` and `unprojectPoint(_:ontoPlane:orientation:viewportSize:)` are deprecated. Each has a `viewRotationAngle:` variant. Read the angle from `session.viewRotationAngle`, which is `nil` until the session's `viewLayer` is on screen; `ARView`, `RealityView`, `ARSCNView` and `ARSKView` set that layer themselves, and a custom renderer must set it. `session(_:didChangeViewRotationAngle:)` reports changes. This matters only to code that does its own camera math, such as a Metal renderer or a 2D overlay.
- **Object tracking** as described above: `trackingObjects`, the `.referenceobject` format, `ARObjectAnchor.isTracked`, `ARReferenceObject.usdzFile`.
- `ARFaceTrackingConfiguration.isEnvironmentTexturingEnabled` and `ARFrame.metadataObjects`.

iOS 26:

- `captureHighResolutionFrame(using:)` takes `AVCapturePhotoSettings`; `ARVideoFormat` gained `defaultPhotoSettings` and `defaultColorSpace`.

Deprecation warnings appear only once the deployment target reaches the version that deprecated the API. An app that still supports iOS 26 compiles the old camera math silently, so use `scripts/audit_scan.py` to find it. The replacements exist only on iOS 27, so such an app needs both paths behind `if #available(iOS 27, *)` until it drops iOS 26.

## Privacy and review

- `NSCameraUsageDescription` is required. Without it the app is terminated when the session starts. Write the reason in the user's terms.
- Geotracking also needs a location usage description.
- Request camera access at the moment the person chooses the AR feature, not at launch, and handle refusal with a non-AR path or a link to Settings.
- An app that uses face tracking must say in its privacy policy how face data is used, and must not use it for advertising or tracking. Check the current App Store Review Guidelines before shipping a face feature.
- Add `arkit` to `UIRequiredDeviceCapabilities` only when the app is useless without AR, because it hides the app from other devices.

## Sources

- [Apple's support and permission checks](https://developer.apple.com/documentation/arkit/verifying-device-support-and-user-permission)
- [Using a reference object on iOS](https://developer.apple.com/documentation/visionos/using-a-reference-object-with-arkit-in-ios) and [WWDC26 object tracking](https://developer.apple.com/videos/play/wwdc2026/283/)
- [Saving and loading world data](https://developer.apple.com/documentation/arkit/saving-and-loading-world-data) and [creating a collaborative session](https://developer.apple.com/documentation/arkit/creating-a-collaborative-session)
