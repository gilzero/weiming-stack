// @file: DecorARView.swift
// @desc: ARView wrapper that places decor
import ARKit
import Combine
import RealityKit
import SwiftUI

struct DecorARView: UIViewRepresentable {
    let product: Product
    let showsInfo: Bool
    @Binding var placedCount: Int

    func makeCoordinator() -> Coordinator { Coordinator(parent: self) }

    func makeUIView(context: Context) -> ARView {
        let view = ARView(frame: .zero)
        view.debugOptions = [.showSceneUnderstanding, .showStatistics]
        view.environment.sceneUnderstanding.options = [.occlusion, .physics, .collision, .receivesLighting]
        view.addGestureRecognizer(UITapGestureRecognizer(target: context.coordinator, action: #selector(Coordinator.tapped)))
        context.coordinator.view = view
        context.coordinator.startReticle()
        return view
    }

    func updateUIView(_ view: ARView, context: Context) {
        context.coordinator.parent = self
        let configuration = ARWorldTrackingConfiguration()
        configuration.planeDetection = [.horizontal, .vertical]
        configuration.environmentTexturing = .automatic
        configuration.sceneReconstruction = .meshWithClassification
        configuration.frameSemantics = [.personSegmentationWithDepth, .smoothedSceneDepth]
        view.session.run(configuration, options: [.resetTracking, .removeExistingAnchors])
    }

    @MainActor
    final class Coordinator: NSObject {
        var parent: DecorARView
        var view: ARView!
        private var updates: Cancellable?
        private var reticle: AnchorEntity?

        init(parent: DecorARView) { self.parent = parent }

        func startReticle() {
            updates = view.scene.subscribe(to: SceneEvents.Update.self) { _ in
                self.moveReticle()
            }
        }

        private func moveReticle() {
            reticle?.removeFromParent()
            let center = CGPoint(x: view.bounds.midX, y: view.bounds.midY)
            guard let hit = view.raycast(from: center, allowing: .estimatedPlane, alignment: .any).first else { return }
            let anchor = AnchorEntity(world: hit.worldTransform)
            anchor.addChild(ModelEntity(mesh: .generatePlane(width: 0.12, depth: 0.12, cornerRadius: 0.06),
                                        materials: [UnlitMaterial(color: .white.withAlphaComponent(0.6))]))
            view.scene.addAnchor(anchor)
            reticle = anchor
        }

        @objc func tapped(_ recognizer: UITapGestureRecognizer) {
            guard let hit = view.raycast(from: recognizer.location(in: view), allowing: .existingPlaneInfinite, alignment: .any).first
            else { return }
            let model = try! Entity.loadModel(named: parent.product.id)
            model.generateCollisionShapes(recursive: true)
            let anchor = AnchorEntity(world: hit.worldTransform)
            anchor.addChild(model)
            view.scene.addAnchor(anchor)
            parent.placedCount += 1
        }
    }
}
