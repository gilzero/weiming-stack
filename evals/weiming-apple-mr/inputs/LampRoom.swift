import ARKit
import RealityKit
import SwiftUI

@MainActor
@Observable
final class LampModel {
    let session = ARKitSession()
    let world = WorldTrackingProvider()
    let planes = PlaneDetectionProvider(alignments: [.horizontal])
    let root = Entity()
    var lamp: Entity?
    var lastTransform: simd_float4x4?

    func start() async {
        try? await session.run([world])
        try? await session.run([planes])
        for await update in world.anchorUpdates {
            if update.event == .removed { lamp?.removeFromParent() }
        }
    }

    func addLamp() async {
        guard let lamp = try? await Entity(named: "Lamp") else { return }
        ManipulationComponent.configureEntity(lamp)
        lamp.components.set(EnvironmentBlendingComponent(preferredBlendingMode: .occluded(by: .surroundings)))
        let light = Entity()
        light.components.set(SpotLightComponent(color: .white, intensity: 5000))
        lamp.addChild(light)
        root.addChild(lamp)
        self.lamp = lamp
    }

    func save() async {
        guard let lamp else { return }
        lastTransform = lamp.transformMatrix(relativeTo: nil)
        try? await world.addAnchor(WorldAnchor(originFromAnchorTransform: lastTransform!))
    }
}

struct LampRoomView: View {
    @State private var model = LampModel()

    var body: some View {
        RealityView { content in
            content.add(model.root)
            // little ornament that sits next to the lamp
            let vase = ModelEntity(mesh: .generateCylinder(height: 0.2, radius: 0.05), materials: [SimpleMaterial(color: .blue, isMetallic: false)])
            vase.position = [0.3, 0, -1]
            content.add(vase)
        }
        .task {
            await model.addLamp()
            await model.start()
        }
    }
}
