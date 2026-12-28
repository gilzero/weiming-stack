# Diagnosing mixed reality problems

Start from what the person sees, find the likely cause in the code, and confirm it before editing. Most AR bugs are lifecycle bugs in the app, not tracking faults, and several symptoms often share one cause. Run `scripts/audit_scan.py PROJECT_DIR` first; it finds many of the patterns below.

| What people see | Look for |
| --- | --- |
| Everything jumps, disappears or starts over when a button is tapped or a label changes | `session.run` inside `updateUIView` or a SwiftUI `body`, especially with `.resetTracking` or `.removeExistingAnchors`. SwiftUI calls `updateUIView` on every state change. Run the session once, when the view is made |
| Everything jumps after a call, a notification or switching apps | An interruption with no handling. ARKit resumes from its last pose although the phone has moved. See [Run, pause and recover](arkit-ios.md#run-pause-and-recover) |
| One object slides or lags as the room is scanned | Content parented to a plane whose anchor is still being refined, or placed from an `.estimatedPlane` hit and never corrected. Place in world space, and refine with a tracked raycast |
| Everything drifts slowly | Poor tracking: blank walls, dim light, fast movement, reflective floors. Log `trackingState` and `worldMappingStatus` before changing code |
| Content floats above the floor, sinks, or is off-center | The model's pivot or scale. Measure it with `scripts/usdz_report.py`; compare `visualBounds(relativeTo: nil).min.y` with zero |
| Content looks as if it slides over the floor when the camera moves | No contact shadow, or the wrong height. Add `GroundingShadowComponent` before suspecting tracking |
| Content never appears | In order: load error swallowed by `try?`, plane never found (classification or `minimumBounds` too strict), entity disabled or not added to the scene, scale off by 100, placed behind the camera |
| Taps on a model do nothing | `InputTargetComponent` or `CollisionComponent` missing on the entity or its ancestor, or the collision shape sized for another scale |
| Black screen instead of the camera | Camera permission refused, no session running, or `RealityView` left on its virtual camera |
| Crash as the screen opens, on some devices only | An unsupported `sceneReconstruction` or `frameSemantics` option, usually LiDAR assumed. Crash on every device: missing `NSCameraUsageDescription` |
| Freeze on the first tap | A synchronous load on the main actor. Load before the person can tap |
| Hot phone, frame rate falling within minutes | Entities, meshes or materials created every frame; a session still running after the screen closed; scene mesh or depth switched on and unused; debug options left on. See [performance.md](performance.md) |
| Still hot, or the camera light stays on, after leaving the screen | The session was never paused, or the view is kept alive by a closure in `scene.subscribe` that captures `self` strongly |
| Works in one app launch, gone in the next | Anchors are not saved on their own. iOS needs an `ARWorldMap`; visionOS needs a `WorldAnchor` plus the app's own record of what it holds |
| Room scan never starts, or adjacent rooms overlap after merging | Check LiDAR support and camera access in the capturing target. For merging, verify a continuous AR session or successful relocalization. See [RoomPlan recovery](roomplan.md#recovery-and-device-checks) |

## Apple Vision Pro

| What people see | Look for |
| --- | --- |
| The immersive space never opens | `UIApplicationSupportsMultipleScenes` missing from the built Info.plist, a wrong scene ID, another space still open, or an ignored `.error` result |
| No planes, mesh or hands, and no error | The app is in a window or volume, not an immersive space; the purpose string is missing; or `isSupported` is false, as it is for these in Simulator |
| One provider goes quiet when another starts | A second `run` call that left the first provider out. Pass all of them together |
| Virtual object shows through a wall or table | No occlusion. See [blending.md](blending.md#depth-real-things-in-front-of-virtual-ones) |
| Object with occlusion always sits behind other virtual objects | `EnvironmentBlendingComponent` works that way. Apply it to the whole group or use a room mesh |
| Occlusion does nothing | The scene is a window, a volume or `.full`, or the entity is inside the portal in `.progressive` |
| Object placed correctly, then offset after a while | The person recentred. Follow anchor updates and `.onWorldRecenter`; do not keep cached world poses |
| Object is offset by a constant amount | A missing conversion between SwiftUI, RealityKit and ARKit spaces. See [blending.md](blending.md#converting-coordinates) |
| World anchors vanish as soon as they are added | `SpatialTrackingSession` with `.world` running beside `ARKitSession`; or Simulator, where saving always failed |
| Released object flies back | `ManipulationComponent.releaseBehavior` left at `.reset` |
| Black background instead of the room with Metal | Clear alpha is 1, the style is `.full`, or colour is not premultiplied. See [metal-and-streaming.md](metal-and-streaming.md#metal-over-passthrough) |
| Friends nearby see the object in a different spot | A world pose was sent instead of a shared anchor ID. See [shared-experiences.md](shared-experiences.md) |

## Confirming a cause

- **Count the calls.** One log line in `session.run`, the entity factory and `deinit` shows a restart, a per-frame allocation or a leak in seconds.
- **Draw what ARKit sees.** `debugOptions` `.showAnchorOrigins`, `.showAnchorGeometry` and `.showWorldOrigin` separate "ARKit moved the anchor" from "the app moved the entity". Keep them inside `#if DEBUG`.
- **Change one thing.** Turn off scene understanding, then effects, then content, and watch which step cures it.
- **Replay a recording** so that every attempt sees the same room. See [performance.md](performance.md#testing).

Say which causes were read in the code and which are only likely. Tracking faults cannot be confirmed without a device, so give the user a short check for each.
