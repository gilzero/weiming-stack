# Performance, heat and testing

AR runs the camera, tracking, scene understanding and a renderer at once, so it heats a device faster than almost anything else an app does. A hot device throttles, the frame rate drops, and tracking looks broken. Budget for it from the start and measure on hardware.

Apple's figures below were read on 2026-12-24.

## Contents

- [Targets](#targets)
- [Find the bottleneck first](#find-the-bottleneck-first)
- [Reduce the work](#reduce-the-work)
- [Heat and adaptive quality](#heat-and-adaptive-quality)
- [Testing](#testing)
- [Sources](#sources)

## Targets

| | iPhone and iPad | Apple Vision Pro |
| --- | --- | --- |
| Frame rate | 60 fps; 16.6 ms each for the main thread, render thread and GPU | 90 fps, drawn by the system's render server |
| Under thermal pressure | The system throttles the app | The render server may halve its rate, so every frame reads as missed |
| Geometry | No published limit; see [assets.md](assets.md#budgets) | Under 250k triangles in the Shared Space, 500k in a Full Space; about 100k in view is safe |
| Draw calls | No published limit | Under 250 in the Shared Space, 500 in a Full Space |

## Find the bottleneck first

Guessing wastes time, because CPU, GPU and thermal problems have different fixes.

- **Quick read on iOS with `ARView`:** `arView.debugOptions.insert(.showStatistics)` overlays frame rate, main and render thread times, and memory. If main-thread time is over 16.6 ms the app is CPU bound. If it is under and the frame rate still falls short, it is GPU bound.
- **Instruments:** profile with the RealityKit Trace template (Product > Profile). It shows frames that met, nearly missed, or missed their deadline, and names the costly stage: render encoding, GPU work, entity commits, custom systems, physics, particles. Add the Thermal State instrument to tell throttling from content cost.
- **visionOS specifics:** the metrics cover every running app, so profile with nothing else open, and only on a device; Simulator timings mean nothing.
- **Custom materials:** profile a shader graph alone with the Metal System Trace template before building on it.
- **Structure problems:** Xcode's RealityKit debugger shows the live entity hierarchy and components, which finds duplicated or forgotten entities quickly.

Remove debug overlays and debug options before shipping; `scripts/audit_scan.py` flags leftovers.

## Reduce the work

Tracking and scene understanding:

- Turn on only what the screen uses. Scene reconstruction, people occlusion, environment texturing and high-resolution capture each cost continuously.
- Pause the session when the AR view is off screen, and stop detecting planes once content is placed if the experience no longer needs new surfaces.
- Limit active reference images (Apple suggests 100 or fewer) and tracked images.

Scene:

- Load once, then clone. `entity.clone(recursive: true)` shares mesh and material resources; loading the same file twice does not.
- Load asynchronously and preload what the next step needs. A synchronous load on the main thread freezes the camera feed.
- Create entities ahead of time and toggle `isEnabled` instead of creating and destroying them per frame. On visionOS every change is encoded and sent to the render server.
- Keep the hierarchy shallow and merge static parts that share a material.
- Custom systems should do nothing on frames where nothing changed. Query only the components they need.
- Use `MeshInstancesComponent` (OS 26) for many copies of one mesh, and `LevelOfDetailComponent` (OS 27) to swap in simpler models with distance or screen size.

Rendering:

- Transparency is the usual GPU cost: each overlapping transparent layer is shaded again. Prefer opaque geometry and keep transparent areas small.
- Each extra light and shadow adds fragment work. One grounding shadow usually sells placement better than several dynamic lights; turn grounding shadows off for content that does not need them.
- Physically based materials are best for smaller opaque objects. For large surfaces and environments, Apple recommends unlit materials with lighting baked into textures.
- Depth of field and motion blur are expensive. With `ARView`, disable them through `renderOptions` on slower devices, and lower `contentScaleFactor` as a last resort.
- Keep textures within the budgets in [assets.md](assets.md#budgets). Texture memory, not triangle count, is the usual cause of memory warnings.

## Heat and adaptive quality

Read the current state before subscribing, as required by [Apple's notification documentation](https://developer.apple.com/documentation/foundation/processinfo/thermalstatedidchangenotification). Applying it immediately also covers a device that was already hot when the view opened. This SwiftUI example uses the app's quality controls.

<!-- check: shared -->
```swift
import SwiftUI

struct ThermalQuality: ViewModifier {
    let setReduced: @MainActor (Bool) -> Void

    func body(content: Content) -> some View {
        content.task {
            @MainActor func applyThermalState() {
                switch ProcessInfo.processInfo.thermalState {
                case .serious, .critical: setReduced(true)
                default: setReduced(false)
                }
            }
            applyThermalState()
            let changes = NotificationCenter.default.notifications(named: ProcessInfo.thermalStateDidChangeNotification)
            for await _ in changes.map({ _ in () }) {
                applyThermalState()
            }
        }
    }
}
```

- Reduce in steps: optional effects first, then shadow quality and level of detail, then scene understanding features, then resolution.
- Long sessions matter more than peak load. Test ten continuous minutes, not thirty seconds.
- Low Power Mode and a warm case change the result; test both.

## Testing

- **A device is required.** The iOS Simulator has no camera and ARKit does not track in it, so only non-AR logic and layout can be checked there. Say so plainly instead of claiming an AR screen was verified in Simulator.
- **Separate the logic.** Keep placement rules, state machines and math out of the view so they run in unit tests. Coaching states, permission paths and error messages can then be tested without a camera.
- **Give the feature a non-AR mode.** A `RealityView` with a virtual camera, or an orbit viewer, lets content, materials and interaction be checked in Simulator and previews, and doubles as the fallback for unsupported devices and declined camera access.
- **Recorded sessions.** Record a session in the Reality Composer app on an iPhone or iPad, add the file to the project, and choose it under scheme > Run > Options > ARKit > Replay data. The app then runs on the recording instead of the camera, which makes a tracking scenario repeatable on a device.
- **visionOS Simulator** offers simulated rooms and works for windows, volumes, immersive spaces and system gestures. Only `WorldTrackingProvider` is supported there, and it gives the device pose but cannot save a `WorldAnchor`, so test hands, planes, images, scene reconstruction and persistence on a device.
- **Vary the room.** Test in dim light, on a blank table or white wall, on glossy floors, outdoors, and in a small room. Most field failures come from the environment, not the code.
- **Walk the failure paths:** camera permission declined, camera covered, app backgrounded mid-session, a phone call, and moving to another room. Each should end with a clear message and a way to recover.
- **Accessibility:** run the screen with VoiceOver and with Reduce Motion on.

## Sources

- [Analyzing the performance of your visionOS app](https://developer.apple.com/documentation/visionos/analyzing-the-performance-of-your-visionos-app)
- [Reducing the rendering cost of RealityKit content on visionOS](https://developer.apple.com/documentation/visionos/reducing-the-rendering-cost-of-realitykit-content-on-visionos)
- [Improving the performance of a RealityKit app](https://developer.apple.com/documentation/realitykit/improving-the-performance-of-a-realitykit-app)
- [Reducing GPU utilization in your RealityKit app](https://developer.apple.com/documentation/realitykit/reducing-gpu-utilization-in-your-realitykit-app)
- [Optimize your 3D assets for spatial computing (WWDC24)](https://developer.apple.com/videos/play/wwdc2024/10186/)
