# Blending virtual and real

What makes mixed reality convincing is agreement between the two worlds about depth, light, contact and people. Work through those four in order. Depth errors break the illusion first.

Declarations and samples were checked against the 27.3 SDKs. The behaviour comes from Apple's documentation, linked at the end. Appearance still needs a device.

## Contents

- [What each platform can do](#what-each-platform-can-do)
- [Depth: real things in front of virtual ones](#depth-real-things-in-front-of-virtual-ones)
- [Contact: the room as a physics surface](#contact-the-room-as-a-physics-surface)
- [Light and shadow](#light-and-shadow)
- [People and hands](#people-and-hands)
- [Changing how the room looks](#changing-how-the-room-looks)
- [Converting coordinates](#converting-coordinates)

## What each platform can do

| Need | Apple Vision Pro | iPhone and iPad |
|---|---|---|
| Real objects hide virtual ones | `EnvironmentBlendingComponent`, or a room mesh with `OcclusionMaterial` | `.occlusion` scene understanding (LiDAR) |
| People hide virtual objects | Hands and arms through `upperLimbVisibility` | `.personSegmentationWithDepth` |
| Virtual objects collide with the room | `SpatialTrackingSession` with `.collision` and `.physics`, or mesh anchors | The same two options (LiDAR), or a static collider on a detected plane |
| Virtual shadow on a real surface | `GroundingShadowComponent` | `GroundingShadowComponent`, `.shadow` (LiDAR) |
| Virtual light on real surfaces | `SurroundingsLight` (27) | Not available |
| Room light on virtual objects | Automatic | Automatic; `environmentTexturing` with `ARView` |
| Dim or tint the room | `preferredSurroundingsEffect` | Not available |

On visionOS, `.occlusion` and `.shadow` are marked unavailable in `SpatialTrackingSession.Configuration.SceneUnderstandingCapability`. Code shared with iOS needs a branch there.

## Depth: real things in front of virtual ones

```swift
import ARKit
import RealityKit
import SwiftUI
```

```swift
@MainActor
func hideBehindRealObjects(_ entity: Entity) {
    entity.components.set(EnvironmentBlendingComponent(preferredBlendingMode: .occluded(by: .surroundings)))
}
```

`EnvironmentBlendingComponent` is the short route and needs no permission or ARKit session. Know its limits before choosing it:

- It works in a `.mixed` or `.progressive` immersive space only. In a window, a volume or `.full` it does nothing. In `.progressive` it applies to entities outside the portal.
- The entity then behaves like part of the passthrough, so it **always draws behind every virtual entity that lacks the component**. Give it to everything that can overlap, or to nothing in that group.
- It receives no input while it is behind a real object.
- It covers the entity's descendants. A child's own component overrides the parent's.
- It suits static surroundings. Moving people and pets do not hide the entity.
- After re-enabling an entity, allow a few frames for the occlusion map before it fades in.

Choose a **room mesh with `OcclusionMaterial`** when virtual objects must sort correctly among themselves as well as with the room, or when the same mesh also serves physics. The cost is world-sensing permission, a Full Space, and edges that follow a coarse mesh, so thin objects such as chair legs are missed.

```swift
@MainActor
@Observable
final class RoomMesh {
    enum Failure: Error { case unsupported, denied }
    let root = Entity()
    private var chunks: [UUID: Entity] = [:]

    func run() async throws {
        guard SceneReconstructionProvider.isSupported else { throw Failure.unsupported }
        let session = ARKitSession()
        let status = await session.requestAuthorization(for: SceneReconstructionProvider.requiredAuthorizations)
        guard status.values.allSatisfy({ $0 == .allowed }) else { throw Failure.denied }
        let provider = SceneReconstructionProvider()
        try await session.run([provider])
        defer { session.stop() }

        for await update in provider.anchorUpdates {
            let anchor = update.anchor
            guard update.event != .removed else {
                chunks.removeValue(forKey: anchor.id)?.removeFromParent()
                continue
            }
            let shape = try await ShapeResource.generateStaticMesh(from: anchor)
            let mesh = try await MeshResource(from: anchor)
            let chunk = chunks[anchor.id] ?? Entity()
            chunk.components.set(ModelComponent(mesh: mesh, materials: [OcclusionMaterial()]))
            chunk.components.set(CollisionComponent(shapes: [shape], isStatic: true))
            chunk.components.set(PhysicsBodyComponent(mode: .static))
            chunk.setTransformMatrix(anchor.originFromAnchorTransform, relativeTo: nil)
            if chunk.parent == nil { root.addChild(chunk) }
            chunks[anchor.id] = chunk
        }
    }
}
```

- Create it in the immersive view, add `root` to the `RealityView` content, and call `try await roomMesh.run()` from the view's `.task`. Leaving the space cancels the task and stops the session. Show a fallback on `Failure`.
- `generateStaticMesh(from:)` awaits, so updates are handled one at a time here. If the mesh lags during a first scan, process only the newest anchor per ID.
- Pass every provider that must stay alive in **one** `run` call. See [arkit-visionos.md](arkit-visionos.md#2-manage-the-session).

## Contact: the room as a physics surface

If the room only needs to stop or bounce objects, skip the mesh code. `SpatialTrackingSession` with `sceneUnderstanding: [.collision, .physics]` supplies the colliders. The tracker in [cross-platform.md](cross-platform.md#one-realityview-two-platforms) shows it on both platforms.

- Give falling objects a floor even before the mesh arrives: a static box collider at the detected floor plane, or at y = 0 in an immersive space, where the origin is on the floor.
- Delete or reset dynamic bodies that fall below the floor. The room mesh has holes.
- Snap to a surface once on release. Re-parenting an object to a refining plane every update makes it slide.

## Light and shadow

- Add `GroundingShadowComponent(castsShadow: true)` to anything meant to rest on a surface. A missing contact shadow reads as floating, even with perfect tracking.
- Real light already falls on virtual objects. Add your own image-based light only in `.full`, or for a deliberate studio look, because it stops the object from matching the room.
- `SurroundingsLight` (visionOS 27, macOS 27) sends virtual light the other way, onto real surfaces and the immersive environment. It is a marker added next to a spot or point light:

```swift
@MainActor
func lampLightingTheRoom() -> Entity {
    let lamp = Entity()
    lamp.components.set(SpotLightComponent(color: .white, intensity: 4_000, innerAngleInDegrees: 20, outerAngleInDegrees: 40, attenuationRadius: 1.5))
    lamp.components.set(SpotLightComponent.SurroundingsLight())
    return lamp
}
```

Its cost follows the number of pixels it touches, per light. Set `attenuationRadius` and the outer angle deliberately, since the default radius is often larger than needed. Reduce or remove it when `ProcessInfo.thermalState` reaches `.serious`.

## People and hands

- visionOS draws the person's hands over or behind your content with `.upperLimbVisibility(_:)` on the immersive space. `.automatic` uses depth, `.visible` keeps hands on top, `.hidden` suits drawn virtual hands only. If hand tracking drops out, fade the virtual hands and show the real ones.
- For content attached to a hand, use `AnchorEntity(.hand(...))`. Attached content usually covers the hand, so keep it off the fingers people use to pinch.
- On iPhone, check `supportsFrameSemantics(.personSegmentationWithDepth)` first. It is among the most expensive options.
- Do not try to identify bystanders or read the passthrough image. On visionOS the camera needs an enterprise licence.

## Changing how the room looks

`preferredSurroundingsEffect(_:)` on the immersive view tints passthrough with `.dark`, `.semiDark`, `.ultraDark`, `.systemDark`, `.dim(intensity:)` or `.colorMultiply(_:)`. It is a preference the system can decline. Use it to focus attention, keep it subtle, and animate back to `nil` when the moment ends.

Choose the smallest change that does the job:

1. Leave the room alone (`.mixed`).
2. Dim it.
3. Open a portal inside it: `PortalComponent` with a `WorldComponent` root, plus `PortalCrossingComponent` for objects that come through. A portal works in a window or volume too.
4. Let the person dial it away (`.progressive`).
5. Replace it (`.full`), only when the room would contradict the content.

## Converting coordinates

Three spaces meet in mixed reality code: SwiftUI's points with y down, RealityKit's metres with y up, and ARKit's origin. Offsets that look like tracking faults are often a missed conversion.

```swift
@MainActor
func pose(of anchor: PlaneAnchor, in root: Entity) throws -> Transform {
    Transform(matrix: simd_float4x4(try root.transform(from: anchor.coordinateSpace(correction: .rendered))))
}
```

- Anchors, device poses and hand joints conform to `ARKitCoordinateSpaceProviding` (visionOS 27). `.rendered` includes the display correction that keeps content visually aligned with the object. Use `.none` for measuring real distances.
- `originFromAnchorTransform` with `setTransformMatrix(_:relativeTo: nil)` is right in an immersive space whose origin has not been moved. In a volume, or a shared space with `immersiveSpaceDisplacement`, convert through coordinate spaces as above.
- In SwiftUI gestures use `value.convert(value.location3D, from: .local, to: parent)` and assign the result in that same parent.
- Recentering with the Digital Crown moves the world origin. Anchors get updates; poses you cached do not. Handle `.onWorldRecenter`.

## Sources

[EnvironmentBlendingComponent](https://developer.apple.com/documentation/realitykit/environmentblendingcomponent), [SurroundingsLight](https://developer.apple.com/documentation/realitykit/spotlightcomponent/surroundingslight), [ARKit updates](https://developer.apple.com/documentation/updates/arkit), [visionOS 27 overview](https://developer.apple.com/videos/play/wwdc2026/287/)
