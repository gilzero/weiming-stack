# Metal, Mac rendering and foveated streaming

RealityKit already renders mixed reality well. Come here only with an existing Metal engine, a renderer RealityKit cannot express, or a scene too heavy for the headset.

| Need | Use |
|---|---|
| Custom effect on one object | `ShaderGraphMaterial`, `LowLevelMesh` or `LowLevelTexture` inside RealityKit |
| Your own renderer over passthrough | `CompositorLayer` in a `.mixed` immersive space |
| Mac app rendering to a Vision Pro | `RemoteImmersiveSpace` (progressive or full, not mixed) |
| PC or cloud rendering, with native content alongside | Foveated Streaming, which also works in mixed style |

## Metal over passthrough

The system composites your colour and depth with the room, so mistakes that are invisible in full immersion show up here.

| Rule | What goes wrong otherwise |
|---|---|
| Clear colour to **0, 0, 0, 0** (full immersion uses alpha 1) | A black screen instead of the room |
| Multiply colour by alpha in the shader | Bright fringes on transparent edges |
| Reverse Z: clear depth to 0, compare `.greater` | Content hidden or sorted backwards |
| Write correct depth for every visible pixel, and 0 where alpha is 0 | Swimming when the head moves; wrong hand occlusion |
| Set `drawable.deviceAnchor` **before** `computeProjection(viewIndex:)` | Content drifts against real objects |
| Predict tracked anchors at `trackableAnchorTime` and the device at `presentationTime` | Hand-attached content lags |
| Output linear Display P3 | Wrong saturation |

<!-- check: xros -->
```swift
import ARKit
@preconcurrency import CompositorServices
import Metal
import QuartzCore
import SwiftUI

struct MixedConfiguration: CompositorLayerConfiguration {
    func makeConfiguration(capabilities: LayerRenderer.Capabilities, configuration: inout LayerRenderer.Configuration) {
        let foveated = capabilities.supportsFoveation
        let layouts = capabilities.supportedLayouts(options: foveated ? [.foveationEnabled] : [])
        configuration.isFoveationEnabled = foveated
        configuration.layout = layouts.contains(.layered) ? .layered : .dedicated
        configuration.colorFormat = .rgba16Float
        configuration.depthFormat = .depth32Float
    }
}

struct MetalSpace: SwiftUI.Scene {
    let report: @MainActor @Sendable (String?) -> Void

    var body: some SwiftUI.Scene {
        ImmersiveSpace(id: "metal") {
            CompositorLayer(configuration: MixedConfiguration()) { [report] renderer in
                Task { @MainActor in
                    guard WorldTrackingProvider.isSupported else {
                        report("World tracking is unavailable.")
                        return
                    }
                    let session = ARKitSession()
                    let world = WorldTrackingProvider()
                    do {
                        try await session.run([world])
                    } catch {
                        report(error.localizedDescription)
                        return
                    }
                    let thread = Thread {
                        defer { session.stop() }
                        guard let engine = MixedRenderer(renderer, world: world, report: report) else {
                            Task { @MainActor in report("Couldn’t create a Metal queue.") }
                            return
                        }
                        engine.loop()
                    }
                    thread.name = "Render"
                    thread.start()
                }
            }
        }
        .immersionStyle(selection: .constant(.mixed), in: .mixed)
        .upperLimbVisibility(.automatic)
    }
}

final class MixedRenderer {
    private let layer: LayerRenderer
    private let queue: any MTLCommandQueue
    private let world: WorldTrackingProvider
    private let report: @MainActor @Sendable (String?) -> Void
    private var hadPose: Bool?

    init?(_ layer: LayerRenderer, world: WorldTrackingProvider,
          report: @escaping @MainActor @Sendable (String?) -> Void) {
        guard let queue = layer.device.makeCommandQueue() else { return nil }
        (self.layer, self.queue) = (layer, queue)
        self.world = world
        self.report = report
    }

    func loop() {
        while true {
            switch layer.state {
            case .paused: layer.waitUntilRunning()
            case .running: autoreleasepool { drawFrame() }
            case .invalidated: return
            @unknown default: return
            }
        }
    }

    private func drawFrame() {
        guard let frame = layer.queryNextFrame(), let timing = frame.predictTiming() else { return }
        frame.startUpdate()
        // Simulation that does not depend on poses.
        frame.endUpdate()

        LayerRenderer.Clock().wait(until: timing.optimalInputTime)

        frame.startSubmission()
        let drawables = frame.queryDrawables()
        guard !drawables.isEmpty else { return }      // cancelled: the frame is no longer valid to touch
        defer { frame.endSubmission() }
        for drawable in drawables {
            guard let commands = queue.makeCommandBuffer() else { continue }
            let time = LayerRenderer.Clock.Instant.epoch.duration(to: drawable.frameTiming.presentationTime)
            let prediction = world.state == .running ? world.queryDeviceAnchor(atTimestamp: time.seconds) : nil
            let device = prediction?.isTracked == true ? prediction : nil
            drawable.deviceAnchor = device
            let hasPose = device != nil
            if hadPose != hasPose {
                hadPose = hasPose
                Task { @MainActor [report] in report(hasPose ? nil : "Waiting for tracking. You can exit and retry.") }
            }

            for index in drawable.colorTextures.indices {      // one texture when layered, one per eye otherwise
                let pass = MTLRenderPassDescriptor()
                pass.colorAttachments[0].texture = drawable.colorTextures[index]
                pass.colorAttachments[0].loadAction = .clear
                pass.colorAttachments[0].storeAction = .store
                pass.colorAttachments[0].clearColor = MTLClearColor(red: 0, green: 0, blue: 0, alpha: 0)
                pass.depthAttachment.texture = drawable.depthTextures[index]
                pass.depthAttachment.loadAction = .clear
                pass.depthAttachment.storeAction = .store
                pass.depthAttachment.clearDepth = 0
                if drawable.rasterizationRateMaps.indices.contains(index) {
                    pass.rasterizationRateMap = drawable.rasterizationRateMaps[index]
                }

                let eyes = drawable.views.indices.filter { drawable.views[$0].textureMap.textureIndex == index }
                if layer.configuration.layout == .layered { pass.renderTargetArrayLength = eyes.count }
                guard let encoder = commands.makeRenderCommandEncoder(descriptor: pass) else { continue }
                if let device {
                    let viewProjections = eyes.map { eye in
                        let originFromEye = device.originFromAnchorTransform * drawable.views[eye].transform
                        return drawable.computeProjection(viewIndex: eye) * originFromEye.inverse
                    }
                    draw(viewProjections, with: encoder)
                }
                encoder.endEncoding()
            }
            drawable.encodePresent(commandBuffer: commands)
            commands.commit()
        }
    }

    private func draw(_ viewProjections: [simd_float4x4], with encoder: any MTLRenderCommandEncoder) {}
}

extension Duration {
    var seconds: TimeInterval { TimeInterval(components.seconds) + TimeInterval(components.attoseconds) * 1e-18 }
}
```

- Connect `report` to visible status in the control window. Keep an exit available and dismiss the space on startup failure. Start a fresh session on retry. During temporary pose loss, present the cleared transparent frame and skip drawing world content. [The compositor needs the predicted device pose](https://developer.apple.com/documentation/compositorservices/layerrenderer/drawable/deviceanchor) for display-time correction.
- `draw` is where the engine encodes its work. With a layered texture, use vertex amplification or instancing to reach both eyes, and set one viewport per view from `textureMap.viewport`.
- Query the anchor as late as possible. The wait for `optimalInputTime` is what keeps the pose fresh.
- `queryDrawables()` can return two drawables during high-quality recording. Handle all of them. An empty array means the frame was cancelled, so do not call `endSubmission()` or anything else on it. `queryDrawable()` is deprecated.
- Limit frames in flight with a semaphore before sharing dynamic buffers with the GPU.
- `.automatic` upper limb visibility reads your depth, so a hand passes behind content only when depth is right.
- Real-object occlusion and physics are yours to do. Draw the `SceneReconstructionProvider` mesh to depth only, before the content, with colour writes off.
- Look-based highlights come from tracking areas: configure `trackingAreasFormat`, call `drawable.addTrackingArea(identifier:)`, add `.automatic` hover, and render its value. Never average that texture in an MSAA resolve. `SpatialEventCollection.Event.trackingAreaIdentifier` then says what was pinched.
- To launch straight into the space, set `UIApplicationPreferredDefaultSceneSessionRole` to `CPSceneSessionRoleImmersiveSpaceApplication`. A window first is usually kinder.
- Apple's general Metal article says a `CompositorLayer` space is always full. That predates mixed support in visionOS 2. Follow the passthrough session below.

## Rendering on a Mac

`RemoteImmersiveSpace` (macOS 26) shows a Mac app's `CompositorLayer` on a Vision Pro. **`.mixed` is unavailable on macOS in the 27.3 SDK**, although the overview page for `RemoteImmersiveSpace` still describes it as the default. For Mac-driven content in the real room, build a visionOS client, or use streaming.

<!-- check: macosx -->
```swift
import ARKit
import CompositorServices
import SwiftUI

struct RemoteStage: Scene {
    @State private var style: any ImmersionStyle = .progressive

    var body: some Scene {
        RemoteImmersiveSpace(id: "stage") { StageContent() }
            .immersionStyle(selection: $style, in: .progressive, .full)
    }
}

struct StageContent: CompositorContent {
    @Environment(\.remoteDeviceIdentifier) private var device

    var body: some CompositorContent {
        CompositorLayer { renderer in
            guard let device else { return }
            startRendering(renderer, tracking: ARKitSession(device: device))
        }
    }
}

struct OpenStageButton: View {
    @Environment(\.supportsRemoteScenes) private var supportsRemoteScenes
    @Environment(\.openImmersiveSpace) private var open

    var body: some View {
        Button("Show on Vision Pro") { Task { await open(id: "stage") } }
            .disabled(!supportsRemoteScenes)
    }
}

@MainActor func startRendering(_ renderer: LayerRenderer, tracking: ARKitSession) {}
```

Pass the `remoteDeviceIdentifier` to `ARKitSession(device:)`, or world tracking has no headset to follow. The identifier changes between launches. The person accepts the connection on the headset.

## Foveated Streaming

`FoveatedStreaming` (visionOS 26.4) shows frames from a local PC or a server and spends detail where the person is looking. The app never receives the gaze. Endpoints use NVIDIA CloudXR, or a provider app extension since 27.0. Native RealityKit content can sit in the same space, for example a cockpit drawn on the device over a streamed landscape.

<!-- check: xros -->
```swift
import FoveatedStreaming
import RealityKit
import SwiftUI

@main
struct SimulatorApp: App {
    @State private var session = FoveatedStreamingSession()

    var body: some SwiftUI.Scene {
        Window("Simulator", id: "main") { ConnectView(session: session) }
        ImmersiveSpace(foveatedStreaming: session) {
            RealityView { content in content.add(Entity()) }
        }
        .immersionStyle(selection: .constant(.mixed), in: .mixed)
    }
}

struct ConnectView: View {
    let session: FoveatedStreamingSession
    @Environment(\.openImmersiveSpace) private var open
    @Environment(\.dismissImmersiveSpace) private var dismiss
    @State private var problem: String?

    var body: some View {
        Button("Connect") {
            session.immersivePresentationBehaviors = .automatic(open, dismiss)
            Task {
                do { try await session.connect() } catch { problem = error.localizedDescription }
            }
        }
        if let problem { Text(problem) }
    }
}
```

- The app needs the Foveated Streaming Session entitlement, added under Signing & Capabilities.
- `connect()` uses system discovery. Use `.local(ipAddress:port:)` or `.remote(...)` for a known endpoint.
- 27.0 added `requestedInputCapabilities`, `requestAuthorization(for:)` and `immersiveSpaceFromRemoteSpaceTransform`, which replaces the `...SceneTransform` name. 27.3 added `.remote(_:signalingHeaders:)` with a URL, and `connect` with a `configuration` dictionary.
- Watch `status`. Handle pause and disconnect with `foveatedStreamingPauseSheet(session:)` and a way back to the window.
- Send commands over message channels, not video-side tricks. Keep anything that must feel attached to the room, such as menus and hand tools, rendered on the device.

## Sources

[Render Metal with passthrough](https://developer.apple.com/videos/play/wwdc2024/10092/), [What's new in Metal rendering for immersive apps](https://developer.apple.com/videos/play/wwdc2025/294/), [RemoteImmersiveSpace](https://developer.apple.com/documentation/swiftui/remoteimmersivespace), [Foveated Streaming](https://developer.apple.com/documentation/foveatedstreaming)
