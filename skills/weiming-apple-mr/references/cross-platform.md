# One mixed reality app on iPhone, iPad and Apple Vision Pro

Share the content and the rules. Redesign the container, the input and the permissions. An iPhone is a window held up to the room for a minute. A headset puts the app in the room for as long as the person stays.

## What to share

| Layer | Share? | Notes |
|---|---|---|
| USDZ, `.reality` and Reality Composer Pro packages | Yes | Budget for the weaker target. Use `ShaderGraphMaterial`; `CustomMaterial` does not exist on visionOS |
| Components, systems, physics, animation | Yes | RealityKit is the same engine |
| App model, networking, SharePlay messages | Yes | Exchange item IDs and poses relative to a shared anchor, never raw world poses |
| `RealityView` body | Mostly | The camera line, the scene understanding options and attachments differ |
| Surface and object anchoring | Mostly | `AnchorEntity` and `SpatialTrackingSession` exist on both |
| Raw ARKit | No | `ARSession` and `ARFrame` on iOS, `ARKitSession` and providers on visionOS. Same framework name, separate APIs |
| Gestures | Partly | SwiftUI targeted gestures work on both. `ManipulationComponent` is visionOS only |
| Scenes, controls, onboarding | No | Screen overlay on iPhone; windows, ornaments and spaces on Vision Pro |

## One RealityView, two platforms

This puts a bundled model named Board on a real table on both platforms. It compiles unchanged for iOS and visionOS 27.3.

<!-- check: shared -->
```swift
import RealityKit
import SwiftUI

struct TabletopView: View {
    @State private var tracking = SpatialTrackingSession()
    @State private var problem: String?

    var body: some View {
        RealityView { content in
            #if os(iOS)
            content.camera = .spatialTracking
            #endif
            let table = AnchorEntity(.plane(.horizontal, classification: .table, minimumBounds: [0.3, 0.3]))
            content.add(table)
            do {
                table.addChild(try await makeBoard())
            } catch {
                problem = error.localizedDescription
            }
        }
        .task { await track() }
        .onDisappear { Task { await tracking.stop() } }
        .overlay { if let problem { Text(problem) } }
    }

    private func track() async {
        #if os(visionOS)
        let configuration = SpatialTrackingSession.Configuration(tracking: [.plane], sceneUnderstanding: [.collision, .physics])
        #else
        let configuration = SpatialTrackingSession.Configuration(
            tracking: [.plane], sceneUnderstanding: [.occlusion, .shadow, .collision, .physics])
        #endif
        if let unavailable = await tracking.run(configuration), unavailable.anchor.contains(.plane) {
            problem = "Placing on a table isn’t available here."
        }
    }
}

@MainActor
func makeBoard() async throws -> Entity {
    let board = try await Entity(named: "Board")
    board.components.set(GroundingShadowComponent(castsShadow: true))
    return board
}
```

- On visionOS, present it from an `ImmersiveSpace` with `.mixed`. Anchoring to the room needs that space. In a volume, add the board directly instead, which is often the better design for a tabletop object.
- Without LiDAR on iPhone, occlusion, collision and physics come back in `unavailable.sceneUnderstanding`, and placement still works. Handle `.anchor` and `.sceneUnderstanding` separately.
- On iPhone also check `unavailable.missingCameraAuthorization` and offer a route to Settings. On visionOS the person can refuse world sensing. Neither device should end on an empty view.
- Child entities of an unresolved anchor are not drawn. Tell people what to look for while waiting.

## Permissions per target

| | iOS target | visionOS target |
|---|---|---|
| Camera view, any AR | `NSCameraUsageDescription` | Not used |
| Planes, mesh, images, objects | Covered by camera access | `NSWorldSensingUsageDescription` |
| Hand joints | Not available in ARKit; Vision framework on camera frames | `NSHandsTrackingUsageDescription` |
| Tracked stylus or controller | Not available | `NSAccessoryTrackingUsageDescription` |
| Several scenes at once | Optional | `UIApplicationSupportsMultipleScenes` = `YES` |

## Structuring the project

- Prefer one multiplatform target when the interface is close, and separate targets sharing a Swift package when it is not. Put `#if os(visionOS)` at the edges, in small functions, instead of throughout view bodies.
- Check shared files on both SDKs with `scripts/typecheck.sh --platform shared File.swift`.
- `RealityViewCameraContent` (iOS) and `RealityViewContent` (visionOS) are different types. Helpers that take an `Entity` root avoid that difference.
- Do not run the iPhone build as a compatible app and call it a port. Camera-based AR features do not work in an iPad app running on Vision Pro.

## A Mac in the picture

macOS has RealityKit, `RealityView` and `ARKitSession` with `WorldTrackingProvider` for a connected Vision Pro. It can render an immersive scene for the headset, but **not in mixed style**. See [metal-and-streaming.md](metal-and-streaming.md#rendering-on-a-mac).
