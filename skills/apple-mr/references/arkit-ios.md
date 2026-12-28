# ARKit on iPhone and iPad

ARKit supplies tracking and scene understanding. RealityKit draws. On iOS the two meet in `RealityView` through `SpatialTrackingSession`, or in `ARView`. Entities, loading and materials are in [realitykit.md](realitykit.md).

Availability below was read from the iOS 27.3 SDK. Confirm with `scripts/sdk_lookup.py NAME` before relying on any of it.

## Contents

- [RealityView or ARView](#realityview-or-arview)
- [A complete placement screen](#a-complete-placement-screen)
- [ARView](#arview)
- [Pick a configuration](#pick-a-configuration)
- [Gate every optional feature](#gate-every-optional-feature)
- [Run, pause and recover](#run-pause-and-recover)
- [Place content with raycasts](#place-content-with-raycasts)
- [Scene understanding](#scene-understanding)
- [Images and objects](#images-and-objects)
- [Persistence and sharing](#persistence-and-sharing)
- [What iOS 26 and 27 changed](#what-ios-26-and-27-changed)
- [Privacy and review](#privacy-and-review)

## RealityView or ARView

| | `RealityView` | `ARView` |
| --- | --- | --- |
| Platforms | iOS 18, macOS 15, visionOS 1, tvOS 26 | iOS 13, macOS 10.15; not on visionOS |
| UI framework | SwiftUI | UIKit or AppKit, wrapped for SwiftUI |
| Camera feed on iOS | `content.camera = .spatialTracking` | `cameraMode: .ar` |
| ARKit session | `SpatialTrackingSession` configures it; on iOS you can pass your own | `arView.session`, fully yours |
| Gestures | SwiftUI gestures targeted to entities | `installGestures`, UIKit recognizers |
| Shares code with visionOS | Yes | No |

Use `RealityView` for new SwiftUI work, and whenever the same scene code should also run on visionOS.

On iOS, `RealityView` no longer means giving up the `ARSession`. `tracking.run(_:session:arConfiguration:)` (iOS 18) runs RealityKit on an `ARSession` and `ARConfiguration` that the app owns, so delegate callbacks, raw `ARFrame` data, world maps, collaboration and `ARCoachingOverlayView` all remain available. `Configuration.arConfiguration()` returns the ARKit configuration RealityKit would have used, as a starting point. Two things to know:

- The app manages and runs that `ARSession` itself. Apple's documentation gives no order for the two `run` calls and has no sample of this with `RealityView`, so confirm on a device early that the camera feed appears.
- Both APIs are missing from the iOS Simulator SDK, so a Simulator build fails unless the calls sit inside `#if !targetEnvironment(simulator)`.

Keep `ARView` for an existing UIKit screen, `installGestures`, `renderCallbacks`, or a target below iOS 18. Test transitions between virtual and spatial cameras on a device. See Apple's [session overview](https://developer.apple.com/documentation/realitykit/spatialtrackingsession/) and [custom AR session overload](https://developer.apple.com/documentation/realitykit/spatialtrackingsession/run%28_%3Asession%3Aarconfiguration%3A%29).

## A complete placement screen

This is the whole of tap to place, drag to move, twist to turn, for one object on the floor. Start from it and add the app's own guidance, error states and accessibility.

<!-- check: ios -->
```swift
import ARKit
import RealityKit
import SwiftUI

struct PlacementView: View {
    @State private var tracking = SpatialTrackingSession()
    @State private var floor = AnchorEntity(
        .plane(.horizontal, classification: ARPlaneAnchor.isClassificationSupported ? .floor : .any, minimumBounds: [0.3, 0.3]))
    @State private var chair = Entity()
    @State private var camera: RealityViewCameraContent?
    @State private var grabOffset: SIMD3<Float>?
    @State private var yaw: Float = 0
    @State private var twistStart: Float?
    @State private var loadProblem: String?
    @State private var trackingProblem: String?
    @State private var ready = false

    var body: some View {
        RealityView { content in
            content.camera = .spatialTracking
            content.add(floor)      // only supplies the floor's height
            content.add(chair)      // lives in world space, so it holds still when ARKit refines the plane
            chair.isEnabled = false
            camera = content
            ready = false
            loadProblem = nil
            do {
                let model = try await Entity(named: "chair")
                chair.addChild(model)
                let bounds = model.visualBounds(relativeTo: chair, excludeInactive: false)
                guard !bounds.isEmpty else {
                    loadProblem = "This chair has no visible geometry."
                    return
                }
                chair.components.set(GroundingShadowComponent(castsShadow: true))
                chair.components.set(InputTargetComponent())
                chair.components.set(CollisionComponent(shapes: [.generateBox(size: bounds.extents).offsetBy(translation: bounds.center)]))
                ready = true
            } catch {
                loadProblem = "Couldn’t load the chair. \(error.localizedDescription)"
            }
        }
        .overlay {
            if let problem = trackingProblem ?? loadProblem {
                Text(problem).padding().background(.regularMaterial)
            }
        }
        .gesture(SpatialTapGesture().onEnded { tap in
            guard ready, trackingProblem == nil, !chair.isEnabled, let point = floorPoint(under: tap.location) else { return }
            chair.position = point
            chair.isEnabled = true
        })
        .simultaneousGesture(DragGesture().targetedToEntity(chair)
            .onChanged { drag in
                guard twistStart == nil, let point = floorPoint(under: drag.location) else { return }
                let offset = grabOffset ?? chair.position - point      // keeps the touched spot under the finger
                grabOffset = offset
                chair.position = point + offset
            }
            .onEnded { _ in grabOffset = nil })
        .simultaneousGesture(RotateGesture()
            .onChanged { twist in
                guard chair.isEnabled, ready else { return }
                let start = twistStart ?? yaw
                twistStart = start
                yaw = start - Float(twist.rotation.radians)            // clockwise on screen is negative about +Y
                chair.orientation = simd_quatf(angle: yaw, axis: [0, 1, 0])
            }
            .onEnded { _ in (twistStart, grabOffset) = (nil, nil) })
        .task { await startTracking() }
        .onDisappear { Task { await tracking.stop() } }
    }

    private func startTracking() async {
        let configuration = SpatialTrackingSession.Configuration(tracking: [.plane], sceneUnderstanding: [.occlusion, .shadow])
        trackingProblem = nil
        guard let unavailable = await tracking.run(configuration) else { return }
        if unavailable.missingCameraAuthorization == true {
            trackingProblem = "Allow camera access in Settings to place the chair."
        } else if unavailable.anchor.contains(.plane) {
            trackingProblem = "Floor placement isn’t available on this device."
        }
        // unavailable.sceneUnderstanding is not empty without LiDAR: occlusion is missing, placement still works
    }

    /// Where the line of sight through a screen point meets the floor, or nil before the floor is found.
    private func floorPoint(under location: CGPoint) -> SIMD3<Float>? {
        guard floor.isAnchored, let ray = camera?.ray(through: location, in: .local, to: .scene), ray.direction.y < 0 else { return nil }
        let distance = (floor.position(relativeTo: nil).y - ray.origin.y) / ray.direction.y
        return distance > 0 ? ray.origin + ray.direction * distance : nil
    }
}
```

- `RealityViewCameraContent` converts between screen and scene: `ray(through:in:to:)`, `project(point:to:)`, `entity(at:in:)` and `hitTest(point:in:query:mask:)`. Together with a plane anchor they replace an ARKit raycast for placing on one surface. Use a real ARKit raycast when content can go on any surface the person points at.
- Changing an entity does not refresh SwiftUI. Mirror anything the interface shows, such as "placed", in `@State`.
- Still to add before shipping: a prompt while `floor.isAnchored` is false, a non-AR fallback and retry controls, an `AccessibilityComponent`, and buttons that do what the gestures do.
- The `make` closure runs once and is `async`, so load assets in it. The `update` closure runs when SwiftUI state it reads changes; keep it cheap and never create entities there without checking they don't already exist.
- `run` returns the capabilities it could not provide instead of throwing. Read the result, because a silent `nil` plane anchor is otherwise the only symptom.
- iOS anchor capabilities: `.plane`, `.image`, `.object`, `.world`, `.face`, `.body`, `.camera`. Scene understanding: `.occlusion`, `.shadow`, `.collision`, `.physics`.
- Keep the session in `@State` or a model object. If it is deallocated, tracking stops.
- If the app never runs a session, RealityKit on iOS runs a default one with every capability on, which costs more than most screens need. Run your own with only the capabilities in use.
- `AnchorStateEvents` (OS 26: `DidAnchor`, `DidFailToAnchor`, `WillUnanchor`) report when an entity gains or loses its anchor, and `ARKitAnchorComponent` (iOS 26, visionOS 26) exposes the ARKit anchor behind it, such as the plane's extent. Both need a running `SpatialTrackingSession`. They describe RealityKit entities, not every anchor ARKit finds.

## ARView

<!-- check: ios -->
```swift
import ARKit
import RealityKit

@MainActor
func cameraView(configuration: ARWorldTrackingConfiguration) -> ARView? {
    guard ARWorldTrackingConfiguration.isSupported else { return nil }
    let view = ARView(frame: .zero, cameraMode: .ar, automaticallyConfigureSession: false)
    if !configuration.sceneReconstruction.isEmpty {
        view.environment.sceneUnderstanding.options = [.occlusion, .receivesLighting]
    }
    view.session.run(configuration)
    return view
}
```

- Pass `automaticallyConfigureSession: false` when supplying a configuration. Otherwise `ARView` reconfigures the session as anchors are added and overrides yours.
- Wrap it in `UIViewRepresentable`, pause the session in `dismantleUIView`, and hold the coordinator as the session delegate.
- `renderOptions` switches off effects one by one (`.disableMotionBlur`, `.disableDepthOfField`, `.disableGroundingShadows`, `.disablePersonOcclusion`, `.disableCameraGrain`, `.disableHDR`). This is the first lever when frames drop.
- `debugOptions` draws feature points, anchor origins, the scene mesh, physics shapes and statistics. Compile them out of release builds.
- `cameraMode: .nonAR` gives the same scene with a virtual camera, which is how to offer a non-AR fallback and run in the simulator.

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

<!-- check: ios -->
```swift
import ARKit

func placementConfiguration() -> ARWorldTrackingConfiguration? {
    guard ARWorldTrackingConfiguration.isSupported else { return nil }
    let configuration = ARWorldTrackingConfiguration()
    configuration.planeDetection = [.horizontal, .vertical]
    configuration.environmentTexturing = .automatic
    if ARWorldTrackingConfiguration.supportsSceneReconstruction(.mesh) {       // LiDAR only
        configuration.sceneReconstruction = .mesh
    }
    if ARWorldTrackingConfiguration.supportsFrameSemantics(.personSegmentationWithDepth) {
        configuration.frameSemantics.insert(.personSegmentationWithDepth)
    }
    return configuration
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

<!-- check: ios -->
```swift
import ARKit
import RealityKit

@MainActor
func place(_ item: Entity, at point: CGPoint, in view: ARView) -> AnchorEntity? {
    guard let hit = view.raycast(from: point, allowing: .estimatedPlane, alignment: .horizontal).first else {
        return nil
    }
    let anchor = AnchorEntity(world: hit.worldTransform)
    anchor.addChild(item)
    view.scene.addAnchor(anchor)
    return anchor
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

For a trained `.referenceobject` in an iOS 27 app, choose one mode per item. Handle an unsupported configuration or a thrown load error before starting the session.

<!-- check: ios -->
```swift
import ARKit

func objectConfiguration(at url: URL, moving: Bool) throws -> ARWorldTrackingConfiguration? {
    guard ARWorldTrackingConfiguration.isSupported else { return nil }
    let object = try ARReferenceObject(archiveURL: url)
    let configuration = ARWorldTrackingConfiguration()
    if moving { configuration.trackingObjects = [object] }
    else { configuration.detectionObjects = [object] }
    return configuration
}
```

Use the anchor identifier to update one visualization per instance. Clear that visualization on removal. For a tool that also runs on Vision Pro, reuse the trained asset and keep separate session code. See [training and equipment overlays](applied-mr.md#training-and-equipment-overlays).

## Persistence and sharing

- Save the map and anchors with `session.getCurrentWorldMap` and restore with `configuration.initialWorldMap`. Prefer `.mapped` for the highest reliability. [Apple documents `.extending`](https://developer.apple.com/documentation/arkit/arframe/worldmappingstatus-swift.enum/extending) as usable for areas already explored. Ask people to return to a previously mapped viewpoint, wait for relocalization and offer a reset.
- Name anchors (`ARAnchor(name:transform:)`) so restored content can be matched to them.
- With `isCollaborationEnabled`, send the collaboration data emitted by the session delegate over the app's transport. Decode it securely and feed it to the receiving session with `update(with:)`. Exchange item metadata separately and wait for the receiving device to localize. For a mixed iOS and visionOS pair, see [marker alignment](applied-mr.md#align-an-iphone-and-a-vision-pro).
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
