# RealityKit

RealityKit is Apple's 3D engine for AR and spatial apps, and the only one still gaining features. It runs on iOS, iPadOS, macOS, visionOS and tvOS (tvOS since 26).

Availability below was read from the 27.3 SDKs. Confirm with `scripts/sdk_lookup.py NAME` (add `--sdk xros` for visionOS) before relying on any of it.

## Contents

- [RealityView or ARView](#realityview-or-arview)
- [RealityView with the camera, iOS 18 and later](#realityview-with-the-camera-ios-18-and-later)
- [ARView](#arview)
- [Entities, components, systems](#entities-components-systems)
- [Loading](#loading)
- [Anchoring](#anchoring)
- [Input](#input)
- [Light, shadow and materials](#light-shadow-and-materials)
- [Physics](#physics)
- [What 26 and 27 added](#what-26-and-27-added)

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

Keep `ARView` for an existing UIKit screen, for `installGestures`, for `renderCallbacks`, and when the deployment target is below iOS 18. Test transitions between virtual and spatial cameras on a device. See Apple's [session overview](https://developer.apple.com/documentation/realitykit/spatialtrackingsession/) and [custom AR session overload](https://developer.apple.com/documentation/realitykit/spatialtrackingsession/run%28_%3Asession%3Aarconfiguration%3A%29).

## RealityView with the camera, iOS 18 and later

This is the whole of tap to place, drag to move, twist to turn, for one object on the floor. Start from it and add the app's own guidance, error states and accessibility.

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

    var body: some View {
        RealityView { content in
            content.camera = .spatialTracking
            content.add(floor)      // only supplies the floor's height
            content.add(chair)      // lives in world space, so it holds still when ARKit refines the plane
            chair.isEnabled = false
            camera = content
            if let model = try? await Entity(named: "chair") {
                let bounds = model.visualBounds(relativeTo: nil)
                chair.addChild(model)
                chair.components.set(GroundingShadowComponent(castsShadow: true))
                chair.components.set(InputTargetComponent())
                chair.components.set(CollisionComponent(shapes: [.generateBox(size: bounds.extents).offsetBy(translation: bounds.center)]))
            }
        }
        .gesture(SpatialTapGesture().onEnded { tap in
            guard !chair.isEnabled, let point = floorPoint(under: tap.location) else { return }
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
        guard let unavailable = await tracking.run(configuration) else { return }
        if unavailable.missingCameraAuthorization == true { /* show the way to Settings */ }
        if unavailable.anchor.contains(.plane) { /* no plane tracking here: show the non-AR view */ }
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
- Still to add before shipping: a prompt while `floor.isAnchored` is false, a camera-refused screen, a fallback when plane tracking is unavailable, a load-failure message, an `AccessibilityComponent`, and buttons that do what the gestures do.
- The `make` closure runs once and is `async`, so load assets in it. The `update` closure runs when SwiftUI state it reads changes; keep it cheap and never create entities there without checking they don't already exist.
- `run` returns the capabilities it could not provide instead of throwing. Read the result, because a silent `nil` plane anchor is otherwise the only symptom.
- iOS anchor capabilities: `.plane`, `.image`, `.object`, `.world`, `.face`, `.body`, `.camera`. Scene understanding: `.occlusion`, `.shadow`, `.collision`, `.physics`.
- Keep the session in `@State` or a model object. If it is deallocated, tracking stops.
- If the app never runs a session, RealityKit on iOS runs a default one with every capability on, which costs more than most screens need. Run your own with only the capabilities in use.
- `AnchorStateEvents` (OS 26: `DidAnchor`, `DidFailToAnchor`, `WillUnanchor`) report when an entity gains or loses its anchor, and `ARKitAnchorComponent` (iOS 26, visionOS 26) exposes the ARKit anchor behind it, such as the plane's extent. Both need a running `SpatialTrackingSession`. They describe RealityKit entities, not every anchor ARKit finds.

## ARView

```swift
let view = ARView(frame: .zero, cameraMode: .ar, automaticallyConfigureSession: false)
view.environment.sceneUnderstanding.options = [.occlusion, .receivesLighting]
view.session.run(configuration)        // see arkit-ios.md for the configuration
```

- Pass `automaticallyConfigureSession: false` when supplying a configuration. Otherwise `ARView` reconfigures the session as anchors are added and overrides yours.
- Wrap it in `UIViewRepresentable`, pause the session in `dismantleUIView`, and hold the coordinator as the session delegate.
- `renderOptions` switches off effects one by one (`.disableMotionBlur`, `.disableDepthOfField`, `.disableGroundingShadows`, `.disablePersonOcclusion`, `.disableCameraGrain`, `.disableHDR`). This is the first lever when frames drop.
- `debugOptions` draws feature points, anchor origins, the scene mesh, physics shapes and statistics. Compile them out of release builds.
- `cameraMode: .nonAR` gives the same scene with a virtual camera, which is how to offer a non-AR fallback and run in the simulator.

## Entities, components, systems

An `Entity` is a node with a transform and a set of components. Behavior comes from components (data) and systems (code that runs every frame over the entities that have certain components). Prefer this to subclassing `Entity`, because components compose and can be authored in Reality Composer Pro.

```swift
struct SpinComponent: Component { var radiansPerSecond: Float = 1 }

struct SpinSystem: System {
    static let query = EntityQuery(where: .has(SpinComponent.self))
    init(scene: RealityKit.Scene) {}

    func update(context: SceneUpdateContext) {
        for entity in context.entities(matching: Self.query, updatingSystemWhen: .rendering) {
            guard let spin = entity.components[SpinComponent.self] else { continue }
            entity.transform.rotation *= simd_quatf(angle: spin.radiansPerSecond * Float(context.deltaTime), axis: [0, 1, 0])
        }
    }
}
```

Call `SpinComponent.registerComponent()` and `SpinSystem.registerSystem()` once at launch, before any scene loads. A component that isn't registered is dropped when a Reality Composer Pro scene that uses it is loaded.

Per-frame work belongs in a system or a `SceneEvents.Update` subscription, not a timer, so it stays in step with rendering. Keep the returned subscription alive, or the callback stops.

## Loading

```swift
let model = try await ModelEntity(named: "chair")                    // flattened into one model
let scene = try await Entity(named: "Scene", in: realityKitContentBundle)   // hierarchy kept
```

[Choose the loader by the hierarchy you need](https://developer.apple.com/documentation/realitykit/loading-entities-from-a-file). The async initializers require iOS 18, macOS 15 or visionOS 1. For a cabinet with independently movable doors, preserve named parts on **both** paths. This example supports iOS 17.

```swift
import Combine
import RealityKit

enum AssetLoadError: Error { case noEntity }

@MainActor
func loadHierarchy(named name: String) async throws -> Entity {
    if #available(iOS 18, *) {
        return try await Entity(named: name)
    }
    let request = Entity.loadAsync(named: name)
    guard let root = try await request.values.first(where: { _ in true }) else {
        throw AssetLoadError.noEntity
    }
    return root
}
```

- For a **single flattened model**, pair `ModelEntity(named:)` with `Entity.loadModelAsync` on iOS 17. Flattening removes the separate parts that `findEntity(named:)` would locate.
- Avoid synchronous `Entity.load`, `loadModel` and `loadAnchor`. The SDK marks these `noasync` because they can block rendering.
- Load once and `clone(recursive: true)` for repeats. Clones share mesh and texture memory.
- Show a placeholder while loading. A 20 MB model takes visible time on first use.
- An entity loaded from a file has no collision shapes. Call `generateCollisionShapes(recursive: true)`, or author shapes in Reality Composer Pro, before expecting gestures, raycasts against entities or physics to work.

## Anchoring

`AnchorEntity` ties a subtree to something ARKit tracks.

| Target | Notes |
| --- | --- |
| `.plane(_:classification:minimumBounds:)` | Waits until a matching plane exists. Too large a `minimumBounds` never anchors in a small room |
| `.world(transform:)`, `AnchorEntity(world:)` | A fixed pose, usually from a raycast |
| `.image(group:name:)`, `.referenceImage(from:)` | Set `anchoring.trackingMode = .continuous` to follow a moving image |
| `.object(group:name:)`, `.referenceObject(from:)` | The group-and-name form is unavailable on visionOS |
| `.face`, `.body`, `.camera` | iOS only. `.camera` gives head-locked content; use it sparingly |
| `.hand(_:location:)`, `.head` | visionOS only |

Children of an unanchored `AnchorEntity` are not rendered. If content never appears, the anchor has not resolved: check the tracking capabilities, the plane size and the lighting before the model.

## Input

- An entity receives input only with both an `InputTargetComponent` and a `CollisionComponent`.
- `RealityView`: attach SwiftUI gestures with `.targetedToAnyEntity()` or `.targetedToEntity(_:)`. Since iOS 26 and visionOS 26, `GestureComponent` puts a gesture on the entity itself, so it travels with the entity.
- `ARView`: `installGestures([.translation, .rotation, .scale], for:)` gives standard one- and two-finger manipulation on an entity that has collision. For a tap, use a `UITapGestureRecognizer` with `arView.entity(at:)` or `arView.raycast`.
- visionOS 26 adds `ManipulationComponent` for system-standard grab, rotate and scale with hands. It is unavailable on iOS. See [Picking things up](visionos.md#picking-things-up) for its defaults.
- `HoverEffectComponent` highlights what the person is looking at on visionOS and what the pointer is over on iPadOS and macOS.

## Light, shadow and materials

Virtual objects look placed when they are lit like the room and touch the surface with a shadow.

- With the camera on, RealityKit lights the scene from ARKit's environment estimate. Set `environmentTexturing = .automatic` (ARView) so reflective materials show the room.
- `GroundingShadowComponent(castsShadow: true)` (iOS 18, visionOS 1) adds the contact shadow. Without one, objects appear to float.
- `ImageBasedLightComponent` plus `ImageBasedLightReceiverComponent` light chosen entities from an `EnvironmentResource`, for a consistent studio look that ignores the room.
- `PhysicallyBasedMaterial` is the default: base color, roughness, metallic, normal, ambient occlusion, emissive, clearcoat, sheen. Author materials in the asset where possible.
- `UnlitMaterial` ignores lighting, which suits UI-like markers and video. `OcclusionMaterial` hides whatever is behind it and shows the camera feed, which is how to cut a hole or mask content behind a real object by hand.
- `ShaderGraphMaterial` loads a MaterialX graph built in Reality Composer Pro and works on every RealityKit platform. `CustomMaterial` with Metal shader functions is unavailable on visionOS, so it blocks sharing code.
- `OpacityComponent` fades a whole subtree. Transparent materials sort poorly against each other; `ModelSortGroupComponent` fixes ordering when they overlap.

## Physics

- `PhysicsBodyComponent` with mode `.dynamic` (simulated), `.kinematic` (moved by code, pushes others) or `.static` (immovable), together with a `CollisionComponent`.
- Subscribe to `CollisionEvents.Began`, `.Updated` and `.Ended` for contact logic.
- The scene mesh joins the simulation when scene understanding has `.physics` and `.collision` (LiDAR). Without LiDAR, add a static plane collider at the detected plane so objects have a floor.
- Physics runs in meters and real gravity. Models authored at the wrong scale fall too fast or too slowly, so fix the asset's scale instead of tuning gravity.
- `PhysicsSimulationComponent` gives a subtree its own simulation space and gravity, which keeps physics stable inside a moved or scaled volume.

## What 26 and 27 added

OS 26, all RealityKit platforms unless noted:

- `MeshInstancesComponent`: draw many copies of one mesh in a single draw call.
- `GestureComponent`, `AttachedTransformComponent`, `ARKitAnchorComponent`, `AnchorStateEvents`.
- `Entity.observable` for reading entity state from SwiftUI with Observation.
- Custom post-processing in `RealityView` through `PostProcessEffect`, on iOS, macOS and tvOS but not visionOS.
- RealityKit on tvOS.
- visionOS only: `ManipulationComponent`, `EnvironmentBlendingComponent` (virtual content occluded by real surroundings, in a mixed or progressive immersive space only), `ImagePresentationComponent` (spatial photos and scenes), `PresentationComponent` (SwiftUI popovers and sheets from an entity), `Model3DAsset`.

OS 27, on iOS, macOS, visionOS and tvOS:

- **Rendering:** `GaussianSplatComponent`, `LevelOfDetailComponent`, `OcclusionCullingComponent`, `PhysicallyBasedDecalComponent`, `BloomComponent`, `ToneMappingComponent`, `RenderLayerComponent`, `ClippingComponent`, baked lighting with `LightmapComponent` and diffuse light probes, softer spotlight shadows and projected textures, and lit, unlit and hair lighting models on `ShaderGraphMaterial`. Gaussian splats have no file loader or capture API (the app fills the buffers), ignore scene lighting, and do not render in Simulator.
- **Simulation:** cloth (`ClothBodyComponent`, `ClothColliderComponent`, `ClothSimulationComponent`; not tvOS) and GPU compute graphs (`ComputeGraphComponent`).
- **Lighting the real room:** `SurroundingsLight` on spot and point lights makes virtual lights fall on real surfaces, on visionOS and macOS only.
- **Animation and characters:** `AnimationGraphComponent`, `SkeletonResource` with retargeting, `MeshDeformerComponent` with skinning, blend shape and subdivision deformers.
- **Behavior:** `BehaviorTreeComponent`, and navigation with `NavigationMeshComponent` and `NavigationComponent`.
- **Audio:** `ReverbMeshResource`, material absorption and scattering, `AudioPlaybackGroupController`.
- **USD:** the USDKit framework reads and edits USD stages in Swift, and `USDStageComponent` renders a stage directly.

These are new enough that names, signatures and per-platform limits should be read from the SDK and Apple's documentation, not recalled. One heading on Apple's updates page often covers APIs with different platform availability. `scripts/sdk_lookup.py --introduced 27.0 --module RealityFoundation` lists the additions, and `--module RealityFoundationCloth` the cloth API.
