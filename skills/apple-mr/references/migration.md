# Outdated patterns and their replacements

Most AR sample code online predates RealityKit's SwiftUI and async APIs, so it is easy to write code that compiles and is still years out of date. Use this table when reviewing existing AR code or before reusing a remembered pattern. `scripts/audit_scan.py PROJECT_DIR` finds most of the left-hand column in a project.

Versions were read from the 27.3 SDKs. A deprecation produces a compiler warning only once the deployment target reaches the version that deprecated the API, so an app supporting older systems can carry these silently.

## ARKit on iOS

| Outdated | Since | Use instead |
| --- | --- | --- |
| `hitTest(_:types:)`, `ARHitTestResult` | iOS 14 | `raycast(from:allowing:alignment:)`, `ARSession.raycast(_:)`, `trackedRaycast` |
| `ARPlaneAnchor.extent` | iOS 16 | `planeExtent` (`width`, `height`, `rotationOnYAxis`). Not a rename: with a deployment target of iOS 16 or later ARKit stops rotating the anchor, so apply `rotationOnYAxis` to anything drawn from the extent |
| `displayTransform(for:viewportSize:)`, `projectionMatrix(for:viewportSize:zNear:zFar:)`, `viewMatrix(for:)`, `projectPoint(_:orientation:viewportSize:)`, `unprojectPoint(_:ontoPlane:orientation:viewportSize:)` | iOS 27 | The `viewRotationAngle:` variants, with `session.viewRotationAngle` |
| `ARObjectScanningConfiguration`, `createReferenceObject(transform:center:extent:)`, `referenceObjects(inGroupNamed:)`, `ARReferenceObject.export`, merge and transform methods | iOS 27 | `.referenceobject` files trained in Create ML, loaded with `ARReferenceObject(archiveURL:)` |
| Reading `UIInterfaceOrientation` or `UIDevice.orientation` to orient AR content | iOS 27 | `session.viewRotationAngle`, which follows the window, including resizable and multi-window layouts |
| Starting a session with no capability checks | always wrong | `isSupported`, `supportsSceneReconstruction`, `supportsFrameSemantics` |

## RealityKit

| Outdated | Since | Use instead |
| --- | --- | --- |
| `Entity.loadAsync`, `loadModelAsync`, `loadAnchorAsync`, `LoadRequest`, Combine sinks | iOS 18 | Match the original hierarchy when moving to async initializers. See [loading on iOS 17 and 18](realitykit.md#12-loading-cloning-and-hierarchy) |
| `TextureResource.loadAsync`, `EnvironmentResource.loadAsync`, `AudioFileResource.loadAsync` | iOS 18 | Their async initializers |
| `Entity.load`, `loadModel`, `loadAnchor`, `TextureResource.load` on the main actor | `noasync` | The async initializers, with a placeholder while loading |
| `Entity.accessibilityLabel` and related string properties | iOS 17 | `AccessibilityComponent`, with localized `label` and `value` |
| `AudioPlaybackController` set-ups through `AudioFileResource.loadAsync(inputMode:loadingStrategy:shouldLoop:)` | iOS 18 | `AudioFileResource(named:configuration:)` with `SpatialAudioComponent`, `AmbientAudioComponent` or `ChannelAudioComponent` |
| `PhysicsSimulationEvents.WillSimulate.simulationEntity` and `PhysicsSimulationEvents.DidSimulate.simulationEntity` | iOS 26 | `simulationRootEntity` |
| Subclassing `Entity` with `HasModel`, `HasCollision`, `HasPhysics` to add behavior | style | Plain entities with components, and a `System` for per-frame logic |
| `ARView` wrapped in `UIViewRepresentable` for a simple placement screen | style, iOS 18 | `RealityView` with `content.camera = .spatialTracking`. `ARView` remains right when the app needs the `ARSession` |
| Experience files from the old Reality Composer app (`.rcproject`, generated `Experience.loadBox()`) | Xcode 15 | USDZ or a Reality Composer Pro package, loaded with `Entity(named:in:)` |
| `CustomMaterial` in code meant to run on visionOS | unavailable there | `ShaderGraphMaterial` |

## SceneKit and SpriteKit

Use Apple's [SceneKit migration sample](https://developer.apple.com/documentation/realitykit/bringing-your-scenekit-projects-to-realitykit) to compare equivalent implementations.

SceneKit is in maintenance. Apple announced at WWDC 2025 that it is deprecated across platforms as of the OS 26 releases: existing apps keep working and it gets critical fixes only. The 27.3 headers carry no deprecation attribute on its classes, so the compiler stays quiet, and only Apple's documentation and that announcement record the status. The documentation marks `ARSCNView` deprecated as of iOS 26; `ARSKView` is not marked on iOS.

- Do not start AR work on `ARSCNView` or `ARSKView`. Neither exists as an AR renderer on visionOS.
- For an existing SceneKit app, migrate when it next needs real feature work. Convert assets first: `xcrun scntool --convert scene.scn --format usdz --output scene.usdz`, then check the result with `scripts/usdz_report.py`. Always pass `--output`; without it the tool overwrites the source file. Materials with shader modifiers and SceneKit particle systems do not convert and must be rebuilt as `ShaderGraphMaterial` and `ParticleEmitterComponent`.
- Map concepts instead of translating line by line: `SCNNode` to `Entity`, node properties to components, `SCNAction` to entity actions and animation, `renderer(_:updateAtTime:)` to a `System`, `SCNPhysicsBody` to `PhysicsBodyComponent`, `ARSCNViewDelegate` node callbacks to `AnchorEntity` or `ARSessionDelegate`.

## visionOS

| Outdated | Since | Use instead |
| --- | --- | --- |
| `PlaneAnchor.Classification`, `planeAnchor.classification` | visionOS 26 | `SurfaceClassification`, `surfaceClassification` |
| `MeshAnchor.MeshClassification`, `roomAnchor.geometries(of:)` | visionOS 26 | `SurfaceClassification`, `geometries(classifiedAs:)` |
| `CameraFrameProvider` sample `pixelBuffer` | visionOS 26 | `buffer` |
| `stationaryObjectTrackingRate`, `movingObjectTrackingRate` | visionOS 27 | `ReferenceObject.Configuration.highFrameRateTrackingEnabled` |
| Hand-rolled drag, rotate and scale gestures on entities | style, visionOS 26 | `ManipulationComponent` |
| Porting an iOS AR screen as-is (camera view, coaching overlay, screen-space buttons) | never worked | Windows, volumes and an immersive space; see [cross-platform.md](cross-platform.md) |

## Reviewing AR code

Read for these in order; the first ones break the experience and the last ones only age it.

1. **Missing permission strings and unchecked capabilities.** These crash or silently do nothing on some devices.
2. **No handling of limited tracking, interruption, refusal or failure.** The app looks frozen and the person has no next step.
3. **Session lifetime.** A session left running off screen drains the battery; one recreated on every SwiftUI update resets tracking.
4. **Synchronous loading and per-frame allocation.** Both cause hitches, which read as tracking failures.
5. **Deprecated API** from the tables above.
6. **Design problems** that code review can see: head-locked content, text that faces away, tiny tap targets on 3D objects, no shadow under placed objects. See [design.md](design.md).
