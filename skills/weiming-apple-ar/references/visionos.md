# visionOS

On Apple Vision Pro the system draws the passthrough and owns the camera. An app adds content to a shared 3D space, and gets sensor data only inside its own immersive space and only with permission. That reverses most iOS AR habits, so port the scene code and redesign the rest.

Availability below was read from the visionOS 27.3 SDK. Confirm with `scripts/sdk_lookup.py --sdk xros NAME`.

## Contents

- [Choose a scene type](#choose-a-scene-type)
- [Immersion styles](#immersion-styles)
- [ARKit data providers](#arkit-data-providers)
- [Authorization](#authorization)
- [Often enough without ARKit](#often-enough-without-arkit)
- [What differs from iOS](#what-differs-from-ios)
- [What 26 and 27 changed](#what-26-and-27-changed)

## Choose a scene type

| Scene | What it is | Use for |
| --- | --- | --- |
| Window (`WindowGroup`) | A 2D SwiftUI plane; may hold `Model3D` or a small `RealityView` | Controls, lists, text, media. The default starting point |
| Volume (`.windowStyle(.volumetric)`) | A bounded 3D box the person can move, viewed from any side | One object or small scene that shares the room with other apps |
| Immersive space (`ImmersiveSpace`) | Unbounded content placed around the person; other apps hide | Content tied to the room or the person's hands, or a full environment |

Start in a window and let the person choose to go further. Opening an immersive space at launch, without a clear action from the person, is disorienting.

```swift
ImmersiveSpace(id: "room") { RoomView() }
    .immersionStyle(selection: $style, in: .mixed, .progressive, .full)

// from a view
switch await openImmersiveSpace(id: "room") {
case .opened: break
case .userCancelled, .error: break     // stay in the window and say why
@unknown default: break
}
```

Set `UIApplicationSupportsMultipleScenes` to `YES` under `UIApplicationSceneManifest` in Info.plist. Without it `openImmersiveSpace` returns `.error` and nothing opens. Xcode's visionOS template sets it; a hand-made project may not.

Only one immersive space is open at a time. Check the result of `openImmersiveSpace`; it can fail or be cancelled. In a file that imports both RealityKit and SwiftUI, write `some SwiftUI.Scene`, because RealityKit has a `Scene` type too and the compiler reports the name as ambiguous.

Give a volume a real-world size, such as `.defaultSize(width: 0.6, height: 0.6, depth: 0.6, in: .meters)`. Content that crosses a volume's bounds is clipped.

## Immersion styles

- `.mixed`: content joins the person's surroundings. The right default; the room stays visible and people stay oriented.
- `.progressive`: a portal that the person widens with the Digital Crown. Use it when a full environment helps but people may want to stay aware of the room.
- `.full`: the room is replaced. The system still fades in passthrough when the person moves too far or something comes close, and the app cannot switch that off.

## ARKit data providers

ARKit on visionOS is `ARKitSession` plus data providers that deliver `async` sequences of anchor updates. They deliver data only while the app presents an immersive space, so open the space before calling `run`. A window or volume in the Shared Space gets nothing.

| Provider | Gives | Since |
| --- | --- | --- |
| `WorldTrackingProvider` | Device pose, persistent `WorldAnchor`s | 1.0 |
| `HandTrackingProvider` | Hand skeleton joints | 1.0 |
| `PlaneDetectionProvider` | Planes with surface classification | 1.0 |
| `SceneReconstructionProvider` | Room mesh | 1.0 |
| `ImageTrackingProvider` | Known 2D images | 1.0 |
| `ObjectTrackingProvider` | Known 3D objects from `.referenceobject` files | 2.0 |
| `RoomTrackingProvider` | The current room's bounds and walls | 2.0 |
| `EnvironmentLightEstimationProvider` | Lighting probes | 2.0 |
| `BarcodeDetectionProvider`, `CameraFrameProvider` | Barcodes, main camera frames | 2.0, need an Apple-granted entitlement |
| `AccessoryTrackingProvider` | Tracked controllers and styluses | 26.0 |
| `SharedCoordinateSpaceProvider` | A coordinate space shared with nearby people | 26.0 |
| `CameraRegionProvider` | A stabilized view of a region of the camera feed | 26.0, entitlement |
| `VisualFidelityProvider` | Fit and field-of-view coverage checks | 27.0, requires Apple's [Visual Fidelity monitoring entitlement](https://developer.apple.com/documentation/visionos/monitoring-fit-and-field-of-view-fidelity) for enterprise apps |

```swift
guard PlaneDetectionProvider.isSupported else { return }      // false in the visionOS Simulator
let session = ARKitSession()
let planes = PlaneDetectionProvider(alignments: [.horizontal, .vertical])
let status = await session.requestAuthorization(for: PlaneDetectionProvider.requiredAuthorizations)
guard status.values.allSatisfy({ $0 == .allowed }) else { return }
try await session.run([planes])
for await update in planes.anchorUpdates {
    // update.event is .added, .updated or .removed; update.anchor carries the transform
}
```

- Keep the session and providers alive in a model object. A provider cannot be reused after its session stops; create a new one.
- Watch `session.events` for authorization changes and provider failures. People can revoke access in Settings at any time, so every ARKit-driven feature needs another way to work, especially one that takes input from hands.
- Check each provider separately, including `WorldTrackingProvider.isSupported` for persistence. If an optional provider fails its check, omit it. If a required provider fails, offer a path without that feature. In the visionOS 27.3 Simulator only `WorldTrackingProvider` reported support during testing. Use stand-in anchors for logic and a device for tracking.
- macOS 26 and later has `ARKitSession` with `WorldTrackingProvider` only, for Mac apps that render to Vision Pro through `RemoteImmersiveSpace`.

### Content that stays put between launches

`WorldAnchor` is the only anchor visionOS remembers. The system saves it, along with the map of the room, and delivers it again through `anchorUpdates` when the app next runs a `WorldTrackingProvider` in the same place. It stores a pose and an `id`, nothing else, so the app keeps its own record of which content belongs to which `id`.

```swift
// Placing: anchor first, then remember what it holds.
let anchor = WorldAnchor(originFromAnchorTransform: entity.transformMatrix(relativeTo: nil))
try await worldTracking.addAnchor(anchor)
placedItems[anchor.id] = "fern"

// Running and relaunching: one loop handles both.
for await update in worldTracking.anchorUpdates {
    switch update.event {
    case .added, .updated:
        guard let name = placedItems[update.anchor.id] else { continue }
        let entity = try await entity(for: update.anchor.id, named: name)
        entity.setTransformMatrix(update.anchor.originFromAnchorTransform, relativeTo: nil)
        entity.isEnabled = update.anchor.isTracked
    case .removed:
        hideEntity(for: update.anchor.id)      // keep the record: the app may not have asked for this
    }
}
```

- Moving content means adding a new anchor and removing the old one; `originFromAnchorTransform` is read-only.
- Keep the loop running for the life of the space. When the person recenters with the Digital Crown, every anchor's transform changes and arrives as an update.
- Remove an anchor when its content is deleted, or it comes back at the next launch with nothing to show.
- Only anchors near the person are delivered, so do not treat a missing one as deleted. After `.removed`, its position is unknown: hide the content, but keep the app's record and offer to place it again unless the app removed the anchor itself.
- `addAnchor` can throw, so tell the person when a spot was not saved. In the visionOS 27.3 Simulator it always failed with `addWorldAnchorFailed`, although `WorldTrackingProvider` runs there; saving can only be tested on a device.
- Plane anchors are not persistent. Use a detected plane to choose the spot, then save a `WorldAnchor` there.

- Do not run a `SpatialTrackingSession` with `.world` beside an `ARKitSession` that saves world anchors. Developers report each new anchor being removed as soon as it is added, and an Apple engineer's advice is to use `ARKitSession` alone for persistent anchors ([forum thread](https://developer.apple.com/forums/thread/836193), June 2026, visionOS 27 beta).

## Picking things up

`ManipulationComponent` (visionOS 26) gives an entity the system's grab, move, rotate and resize, by hand or by look and pinch.

```swift
ManipulationComponent.configureEntity(plant, collisionShapes: [box])   // also adds collision, input target and hover effect
plant.components[ManipulationComponent.self]?.releaseBehavior = .stay
plant.components[ManipulationComponent.self]?.dynamics.scalingBehavior = .none
```

- The default `releaseBehavior` is `.reset`: the object flies back to where it was picked up. Use `.stay` for anything the person is meant to put somewhere.
- Resizing is on by default. Turn it off for objects shown at real size.
- Setting the component by itself adds no collision shape or input target, so the entity cannot be picked up. Use `configureEntity`, or add them.
- `ManipulationEvents.WillBegin`, `WillRelease` and `WillEnd` arrive through `content.subscribe(to:)`. `WillEnd` comes once the object has come to rest, which is the moment to settle it on a surface and save its place.
- Offer buttons in a window that do the same, for people who cannot use the gestures.

## Authorization

- Ask each provider what it needs with `requiredAuthorizations` instead of memorizing the mapping. The types are `.worldSensing`, `.handTracking`, `.cameraAccess` (2.0) and `.accessoryTracking` (26.0).
- Add the matching usage strings to Info.plist: `NSWorldSensingUsageDescription` for plane, mesh, image, object and room data, and `NSHandsTrackingUsageDescription` for hand tracking. Without the string, authorization cannot be granted.
- `WorldTrackingProvider` needs no authorization for device pose.
- Ask when the feature starts, explain the benefit first, and keep working when refused.
- Main camera access, barcode scanning and camera regions need entitlements that Apple grants to enterprise apps. Do not design a consumer App Store feature around them; confirm the current rules in Apple's documentation first.

See Apple's [ARKit data access guide](https://developer.apple.com/documentation/visionos/setting-up-access-to-arkit-data), [enterprise APIs](https://developer.apple.com/documentation/visionos/building-spatial-experiences-for-business-apps-with-enterprise-apis/) and [world anchor persistence guide](https://developer.apple.com/documentation/visionos/tracking-points-in-world-space).

## Often enough without ARKit

Reach for a data provider last. These need no ARKit session and, for the first two, no permission prompt:

- `AnchorEntity(.plane(...))`, `AnchorEntity(.head)` and `AnchorEntity(.hand(.left, location: .palm))` anchor content for display. The app does not learn the transform unless a `SpatialTrackingSession` is running with that capability, which then asks for permission.
- System gestures (look and pinch) on entities with `InputTargetComponent` and collision shapes, through SwiftUI gestures or `ManipulationComponent`.
- `SpatialTrackingSession` when RealityKit needs the anchor transforms, with less code than ARKit and the same code on iOS. Do not combine it with saved world anchors.

## What differs from iOS

- No `ARSession`, `ARConfiguration`, `ARView`, `ARSCNView` or `ARCoachingOverlayView`. Use `RealityView`, `ARKitSession` and system UI.
- No camera feed and no `CustomMaterial`. Custom shading goes through `ShaderGraphMaterial` from Reality Composer Pro.
- `RealityView` content is `RealityViewContent`, with `attachments` for SwiftUI views in 3D. On iOS it is `RealityViewCameraContent`.
- Input is eyes and hands. The app never receives where the person is looking, only the entity they selected. Hover feedback comes from `HoverEffectComponent` and is drawn by the system outside the app's process.
- Units are meters and content appears at true scale, at a real distance. See [design.md](design.md) for comfort and placement.
- Lighting comes from the real room by default. Supply an `ImageBasedLightComponent` in a full space, where there is no room to sample.

## What 26 and 27 changed

- visionOS 26: `PlaneAnchor.Classification` and `MeshAnchor.MeshClassification` are deprecated in favor of `SurfaceClassification` (`surfaceClassification`, `geometries(classifiedAs:)`). `CameraFrameProvider` samples use `buffer` instead of `pixelBuffer`.
- visionOS 26: `ManipulationComponent`, `EnvironmentBlendingComponent`, `ImagePresentationComponent`, `PresentationComponent`, `Model3DAsset`, accessory tracking, shared coordinate spaces for nearby people.
- visionOS 27: object tracking moves its rate settings to `ReferenceObject.Configuration.highFrameRateTrackingEnabled`; `stationaryObjectTrackingRate` and `movingObjectTrackingRate` are deprecated. Anchors and hand joints conform to `ARKitCoordinateSpaceProviding`, so their poses convert through the Spatial framework's coordinate spaces.
- visionOS 27 also gets the RealityKit additions listed in [realitykit.md](realitykit.md#what-26-and-27-added).
