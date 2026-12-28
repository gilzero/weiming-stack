# RealityKit for mixed reality

The same engine runs on visionOS, iOS, iPadOS, macOS and tvOS. Unless a line says otherwise it applies to visionOS and iOS 27.3. For the iPhone camera screen see [arkit-ios.md](arkit-ios.md#a-complete-placement-screen); for occlusion and light from the room see [blending.md](blending.md).

Checked against the 27.3 SDKs. Sources include [SwiftUI and RealityKit](https://developer.apple.com/videos/play/wwdc2025/274/), [advances in RealityKit](https://developer.apple.com/videos/play/wwdc2026/279/), [Reality Composer Pro](https://developer.apple.com/videos/play/wwdc2026/393/) and [Apple’s rendering guidance](https://developer.apple.com/documentation/visionos/reducing-the-rendering-cost-of-realitykit-content-on-visionos).

## Contents

1. `RealityView`
2. Entities, components and systems
3. Input on entities
4. Picking things up: `ManipulationComponent`
5. SwiftUI inside the scene: attachments and presentations
6. Observing and animating entities
7. Anchors and the real world
8. Physics and collision shapes
9. Materials, Reality Composer Pro and assets
10. Performance
11. Rendering features and constraints
12. Loading, cloning and hierarchy
13. Materials and light
14. Accessibility
15. What 26 and 27 added

## 1. `RealityView`

```swift
import ARKit
import RealityKit
import SwiftUI

struct PlantVolume: View {
    let showsPlant: Bool
    @State private var plant: Entity?
    @State private var loadError: String?

    var body: some View {
        RealityView { content in
            do {
                let entity = try await Entity(named: "Plant", in: .main)
                entity.isEnabled = showsPlant
                content.add(entity)
                plant = entity
            } catch {
                loadError = error.localizedDescription
            }
        } update: { [plant] _ in
            plant?.isEnabled = showsPlant
        }
        .overlay {
            if let loadError { Text(loadError) }
        }
    }
}
```

- `make` runs once and is `async`. Load assets there with the async initialisers. The synchronous loaders block the main actor and drop frames.
- `update` reconciles SwiftUI state with scene content. It can run repeatedly, so keep it cheap and idempotent. In the example, `[plant]` captures the current entity for each update closure.
- This sample assumes Plant is bundled with the app. For packaged scenes, pass `realityKitContentBundle` from the Reality Composer Pro Swift package in the Xcode template (`import RealityKitContent`). It is a package symbol, so it will not appear in an SDK lookup.
- In a volume, the origin is the centre of the volume. In an immersive space, the origin is on the floor near the person's feet, with y up and negative z forward.
- `.realityViewLayoutBehavior(.fixedSize)` makes the view wrap the content's bounds, measured once after `make`. Other options are `.flexible` and `.centered`.

## 2. Entities, components and systems

Behaviour lives in components (data) and systems (logic that runs each frame over matching entities).

```swift
struct SpinComponent: Component {
    var radiansPerSecond: Float = 1
}

struct SpinSystem: System {
    static let query = EntityQuery(where: .has(SpinComponent.self))

    init(scene: RealityKit.Scene) {}

    func update(context: SceneUpdateContext) {
        for entity in context.entities(matching: Self.query, updatingSystemWhen: .rendering) {
            guard let spin = entity.components[SpinComponent.self] else { continue }
            let angle = spin.radiansPerSecond * Float(context.deltaTime)
            entity.transform.rotation *= simd_quatf(angle: angle, axis: [0, 1, 0])
        }
    }
}
```

Call `SpinComponent.registerComponent()` and `SpinSystem.registerSystem()` once in the app initialiser before loading the first scene.

A custom component that is never registered is silently dropped when a Reality Composer Pro scene loads. Prefer a system to a timer or `onChange` loop for per-frame work, and make the system do nothing when there is nothing to do.

## 3. Input on entities

For a targeted gesture, put `InputTargetComponent` on the interactive entity and collision shapes on it or its children. Check for disabled input on descendants and for shapes on unrelated siblings. Add hover feedback so people can discover the target.

[Visual bounds](https://developer.apple.com/documentation/realitykit/hastransform/visualbounds(recursive:relativeto:excludeinactive:)) measured relative to `nil` are in world space. A [box collider](https://developer.apple.com/documentation/realitykit/shaperesource/generatebox(size:)) starts at the local origin. Measure relative to its owner and offset by the bounds centre to handle scaled or off-centre assets.

```swift
@MainActor
func makeTappable(_ entity: Entity) throws {
    enum MissingGeometry: Error { case emptyBounds }
    let bounds = entity.visualBounds(relativeTo: entity)
    guard !bounds.isEmpty else { throw MissingGeometry.emptyBounds }
    let box = ShapeResource.generateBox(size: bounds.extents)
        .offsetBy(translation: bounds.center)
    entity.components.set(CollisionComponent(shapes: [box]))
    entity.components.set(InputTargetComponent())
    entity.components.set(HoverEffectComponent())
}
```

Use a thicker shape for flat content. Preserve existing physics colliders and filters when they already fit. A single box across separated parts also hits the empty space between them. Use per-part shapes when selection must be precise.

Choose a targeted gesture on the view for shared handling or a `GestureComponent` for an individual entity. Avoid a strong reference cycle when an entity retains its own gesture.

```swift
struct PickableModel: View {
    let entity: Entity
    let select: (Entity) -> Void

    var body: some View {
        RealityView { content in content.add(entity) }
            .gesture(TapGesture().targetedToAnyEntity().onEnded { select($0.entity) })
    }
}

@MainActor
func installTap(on entity: Entity, select: @escaping (Entity) -> Void) {
    let tap = TapGesture().onEnded { [weak entity] in
        if let entity { select(entity) }
    }
    entity.components.set(GestureComponent(tap))
}
```

- Both examples assume an input target and a collision shape. Use one gesture path per action.
- Convert gesture locations to the entity parent's space before assigning `position`, or use `setPosition(_:relativeTo:)` with the corresponding reference. Preserve the initial grab offset to prevent jumps.
- When small movements are ignored, test a lower `minimumDistance` on the targeted `DragGesture`. [Apple's 3D painting sample](https://developer.apple.com/documentation/visionos/creating-a-painting-space-in-visionos) uses zero for immediate input. If taps and drags compete, tune a positive threshold on the device.

## 4. Picking things up: `ManipulationComponent`

```swift
@MainActor
func makeMovable(_ entity: Entity) {
    ManipulationComponent.configureEntity(entity)
    var manipulation = ManipulationComponent()
    manipulation.releaseBehavior = .stay
    entity.components.set(manipulation)
}
```

- `configureEntity(_:hoverEffect:allowedInputTypes:collisionShapes:)` adds the manipulation, input target, collision and hover effect components in one call. It **replaces** any input target, collision and hover components already on the entity, and builds a bounding-box shape from the model's mesh when you pass none.
- By default a released entity animates back to where it started. Set `releaseBehavior = .stay` to leave it where it was dropped.
- Subscribe to `ManipulationEvents` (`WillBegin`, `DidUpdateTransform`, `WillRelease`, `WillEnd`, `DidHandOff`) to react.
- Prefer this to hand-written drag, rotate and scale gestures. It handles both hands, hand-offs and inertia the way the rest of the system does.

## 5. SwiftUI inside the scene: attachments and presentations

Put a SwiftUI view on an entity directly.

```swift
@MainActor
func attachLabel(to plant: Entity) {
    let label = Entity()
    label.components.set(ViewAttachmentComponent(rootView: Text("Fern").padding().glassBackgroundEffect()))
    label.components.set(BillboardComponent())
    label.position = [0, 0.3, 0]
    plant.addChild(label)
}
```

- `BillboardComponent` keeps the view facing the person. Text placed in space should usually billboard, or it is read at an angle.
- `PresentationComponent` shows a popover or other presentation anchored to an entity.
- Creating and destroying attachments every frame is expensive. Create them once and toggle `isEnabled`.

## 6. Observing and animating entities

Read `entity.observable` in SwiftUI to follow changes. Write from a gesture or system. Avoid a cycle where `update` reads a property through observation and writes it back. If updating it there is necessary, compare the new and existing values first.

```swift
struct PlantHeight: View {
    let plant: Entity

    var body: some View {
        Button {
            Entity.animate(.spring) {
                plant.position.y += 0.2
            }
        } label: {
            Text("Height: \(plant.observable.position.y, format: .number.precision(.fractionLength(2)))")
        }
    }
}
```

Inside `RealityView` closures the equivalent is `content.animate { }`. Supported built-in components include transform, model, audio and light.

## 7. Anchors and the real world

Use `AnchorEntity(.plane(.horizontal, classification: .table, minimumBounds: [0.3, 0.3]))` for a tabletop or `AnchorEntity(.hand(.left, location: .palm), trackingMode: .continuous)` for a palm.

- Targets: `.world(transform:)`, `.head`, `.hand(_:location:)`, `.plane(_:classification:minimumBounds:)`, `.image(group:name:)`, `.referenceObject(from:)`, `.accessory(from:location:)`.
- Tracking modes: `.once`, `.continuous`, and `.predicted` (lower latency, can overshoot on fast motion).
- System anchoring can place content without exposing the underlying pose. To read transforms, keep a `SpatialTrackingSession` alive for the feature's lifetime. Check the [provider and permission matrix](arkit-visionos.md) first.

```swift
@MainActor
func roomTrackingConfiguration() -> SpatialTrackingSession.Configuration {
    SpatialTrackingSession.Configuration(
        tracking: [.plane, .hand],
        sceneUnderstanding: [.collision, .physics]
    )
}
```

Run `let unavailable = await session.run(roomTrackingConfiguration())`. Disable dependent features for unavailable capabilities and stop tracking when leaving the space.

- `sceneUnderstanding: [.collision, .physics]` lets the real room's mesh collide with your entities, so a ball can bounce off a real table. On visionOS only `.collision` and `.physics` take effect.
- Subscribe to `AnchorStateEvents.DidAnchor` and read `entity.components[ARKitAnchorComponent.self]?.anchor`, casting to `PlaneAnchor` or another ARKit type for details such as extent.
- Parent content under the `AnchorEntity`. Copying its transform to another entity lags a frame.
- If anchor updates stop when another feature starts, check the [active ARKit providers](arkit-visionos.md).
- `EnvironmentBlendingComponent` lets static real objects hide an entity. Moving people and pets do not hide it, and such entities draw behind other virtual content.

## 8. Physics and collision shapes

- Pick the simplest shape that fits: box, sphere or capsule. `generateCollisionShapes(recursive:static:)` can produce a complex mesh-fitting shape that costs more than it is worth, and many colliders added only for tapping add up.
- Pass `static: true` for things that never move.
- A dynamic body needs both `PhysicsBodyComponent` and `CollisionComponent`.
- On `PhysicsSimulationEvents.WillSimulate` and `.DidSimulate`, handle the optional `simulationRootEntity`.

## 9. Materials, Reality Composer Pro and assets

- `PhysicallyBasedMaterial` is efficient for small, fully opaque content. For large or transparent content the environment lighting is expensive; consider `UnlitMaterial` with lighting painted into the texture.
- Author custom shaders in Reality Composer Pro's Shader Graph and load them:

```swift
@MainActor
func glowMaterial(in bundle: Bundle) async throws -> ShaderGraphMaterial {
    try await ShaderGraphMaterial(named: "/Root/Glow", from: "Materials.usda", in: bundle)
}
```

- Assets are USD (`.usdz`, `.usda`, `.usdc`). Keep them in the Reality Composer Pro package (`.rkassets`), which Xcode compiles to an optimised `.reality` file.
- Use Reality Composer Pro to author animation graphs, behaviour trees and navigation meshes. Their runtime components include `AnimationGraphComponent`, `BehaviorTreeComponent` and `NavigationMeshComponent`.
- Use `MeshInstancesComponent` with `LowLevelInstanceData` to draw many instances of a mesh. All instances cull as one entity, so split large fields into several.

## 10. Performance

Apple's general guidance for RealityKit content:

| | Shared Space | Full Space |
|---|---|---|
| Draw calls | under 250 | under 500 |
| Triangles and vertices | under 250,000 | under 500,000 |

Use these as starting points. Profile the actual scene on a headset, including texture memory, entity count and physics.

- One draw call per mesh part. Merge parts that share a material. Keep parts that are far apart separate, because a partly visible part renders in full while a fully hidden one is skipped.
- Create entities ahead of time and toggle `isEnabled`. Each creation or removal is encoded by the app and decoded by the render server.
- Remove `GroundingShadowComponent` where the shadow adds nothing.
- Profile with the **RealityKit Trace** template in Instruments on a device. Watch Entity Commits and Custom RealityKit Systems.
- Use `LevelOfDetailComponent.addByCameraDistance(to:levels:)` or `addByScreenArea(to:levels:)`, and watch `ProcessInfo.thermalStateDidChangeNotification`. When the state is `.serious` or `.critical`, make level-of-detail thresholds more aggressive or lower shadow quality.

## 11. Rendering features and constraints

| Feature | Types | Catch |
|---|---|---|
| Soft spotlight shadows | `SpotLightComponent.Shadow` `lightSize`, `quality` | `quality` must be `.medium` or `.high`; with `.low` the shadow stays hard whatever `lightSize` is |
| Simulated room acoustics | `ReverbComponent`, `ReverbMeshResource` | Active only in `.progressive` or `.full` spaces; elsewhere the real room's acoustics apply |
| Gaussian splats | `GaussianSplatResource`, `GaussianSplatComponent` | No file loader: parse PLY or USD yourself and supply buffers. Does not render in the simulator |
| Pathfinding | `NavigationMeshResource`, `NavigationComponent`, `NavigationController` | |
| Level of detail | `LevelOfDetailComponent` | |
| Mesh deformation | `MeshDeformerComponent`, `SkinningDeformer`, `BlendShapeDeformer` | |
| Decals, bloom, tone mapping | `PhysicallyBasedDecalComponent`, `BloomComponent`, `ToneMappingComponent` | |
| Baked lighting | `LightmapComponent`, `DiffuseLightProbeGroupComponent` | |

An app can use up to eight shadow-casting directional and spot lights. Check shadow quality and light size together.

```swift
@MainActor
func addSpotlight(to lamp: Entity) {
    lamp.components.set(SpotLightComponent())
    var shadow = SpotLightComponent.Shadow()
    shadow.quality = .medium
    shadow.lightSize = 0.3
    lamp.components.set(shadow)
}
```

- [ReverbComponent](https://developer.apple.com/documentation/realitykit/reverbcomponent) blends with the real room as progressive immersion changes. Check the current style and the Digital Crown setting before debugging the mesh.
- [Apple’s Gaussian splat sample](https://developer.apple.com/documentation/visionos/rendering-gaussian-splats-with-realitykit) shows the buffer path. Decode the file's actual layout into `GaussianSplatResource.BufferDescriptor` values and construct a `GaussianSplatResource.BufferResource`. Check the exporter’s conventions for rotation and spherical harmonics. Match `scaleActivation` and `opacityActivation` to the stored data. Log scales and logit opacities need exponential and sigmoid activation respectively. Avoid applying each transform twice.

## 12. Loading, cloning and hierarchy

Preserve the hierarchy when parts must move or be found by name:

- `try await Entity(named:in:)` keeps named parts for `findEntity(named:)`. `ModelEntity(named:)` flattens the file into one model.
- Synchronous `Entity.load` and `loadModel` block rendering, which freezes the camera view on iPhone and drops frames on Vision Pro.
- Load once and `clone(recursive: true)` for repeats. Clones share mesh and texture memory. Loading the file again does not.
- A file has no collision shapes until you add them or author them in Reality Composer Pro.
- For an app that still supports iOS 17, use `Entity.loadAsync` there, since the async initialisers need iOS 18.

## 13. Materials and light

Virtual objects look placed when they are lit like the room and touch the surface with a shadow.

- With the camera on, RealityKit lights the scene from ARKit's environment estimate. Set `environmentTexturing = .automatic` (ARView) so reflective materials show the room.
- `GroundingShadowComponent(castsShadow: true)` (iOS 18, visionOS 1) adds the contact shadow. Without one, objects appear to float.
- `ImageBasedLightComponent` plus `ImageBasedLightReceiverComponent` light chosen entities from an `EnvironmentResource`, for a consistent studio look that ignores the room.
- `PhysicallyBasedMaterial` is the default: base color, roughness, metallic, normal, ambient occlusion, emissive, clearcoat, sheen. Author materials in the asset where possible.
- `UnlitMaterial` ignores lighting, which suits UI-like markers and video. `OcclusionMaterial` hides whatever is behind it and shows the camera feed, which is how to cut a hole or mask content behind a real object by hand.
- `ShaderGraphMaterial` loads a MaterialX graph built in Reality Composer Pro and works on every RealityKit platform. `CustomMaterial` with Metal shader functions is unavailable on visionOS, so it blocks sharing code.
- `OpacityComponent` fades a whole subtree. Transparent materials sort poorly against each other; `ModelSortGroupComponent` fixes ordering when they overlap.

## 14. Accessibility

Entities carry no accessibility information by default, so an unlabelled scene is invisible to VoiceOver.

```swift
@MainActor
func describe(_ entity: Entity, label: LocalizedStringResource) {
    var accessibility = AccessibilityComponent()
    accessibility.isAccessibilityElement = true
    accessibility.label = label
    accessibility.traits = .button
    accessibility.systemActions = [.activate]
    entity.components.set(accessibility)
}
```

Subscribe to `AccessibilityEvents.Activate` to run the same action as the gesture. Offer buttons for move, rotate and delete, because precise gestures are not available to everyone.

## 15. What 26 and 27 added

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
