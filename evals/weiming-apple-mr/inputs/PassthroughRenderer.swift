import ARKit
import CompositorServices
import Metal
import SwiftUI

struct HologramSpace: SwiftUI.Scene {
    var body: some SwiftUI.Scene {
        ImmersiveSpace(id: "hologram") {
            CompositorLayer { renderer in
                let thread = Thread { HologramRenderer(renderer).loop() }
                thread.start()
            }
        }
        .immersionStyle(selection: .constant(.mixed), in: .mixed)
    }
}

final class HologramRenderer {
    let layer: LayerRenderer
    let queue: MTLCommandQueue
    let session = ARKitSession()
    let world = WorldTrackingProvider()

    init(_ layer: LayerRenderer) {
        self.layer = layer
        queue = layer.device.makeCommandQueue()!
    }

    func loop() {
        Task { [session, world] in try await session.run([world]) }
        while layer.state != .invalidated {
            if layer.state == .paused { layer.waitUntilRunning(); continue }
            guard let frame = layer.queryNextFrame() else { continue }
            frame.startUpdate()
            frame.endUpdate()
            frame.startSubmission()
            guard let drawable = frame.queryDrawable(), let commands = queue.makeCommandBuffer() else { continue }
            let device = world.queryDeviceAnchor(atTimestamp: CACurrentMediaTime())
            let origin = device?.originFromAnchorTransform ?? matrix_identity_float4x4
            let matrices = drawable.views.indices.map { i in
                drawable.computeProjection(viewIndex: i) * (origin * drawable.views[i].transform).inverse
            }
            drawable.deviceAnchor = device

            let pass = MTLRenderPassDescriptor()
            pass.colorAttachments[0].texture = drawable.colorTextures[0]
            pass.colorAttachments[0].loadAction = .clear
            pass.colorAttachments[0].clearColor = MTLClearColor(red: 0, green: 0, blue: 0, alpha: 1)
            pass.colorAttachments[0].storeAction = .store
            pass.depthAttachment.texture = drawable.depthTextures[0]
            pass.depthAttachment.loadAction = .clear
            pass.depthAttachment.clearDepth = 1
            pass.depthAttachment.storeAction = .dontCare
            pass.renderTargetArrayLength = drawable.views.count
            let encoder = commands.makeRenderCommandEncoder(descriptor: pass)!
            encodeHologram(matrices, encoder)
            encoder.endEncoding()
            drawable.encodePresent(commandBuffer: commands)
            commands.commit()
            frame.endSubmission()
        }
    }

    // fragment returns float4(color.rgb, alpha); depth compare is .less
    func encodeHologram(_ matrices: [simd_float4x4], _ encoder: MTLRenderCommandEncoder) {}
}
