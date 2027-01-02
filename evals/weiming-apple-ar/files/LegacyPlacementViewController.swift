// @file: LegacyPlacementViewController.swift
// @desc: place and outline models in AR

import ARKit
import Combine
import RealityKit
import UIKit

final class LegacyPlacementViewController: UIViewController, ARSessionDelegate {
    private let arView = ARView(frame: .zero)
    private var loading: AnyCancellable?
    private let outline = CAShapeLayer()

    override func viewDidLoad() {
        super.viewDidLoad()
        arView.frame = view.bounds
        view.addSubview(arView)
        view.layer.addSublayer(outline)
        arView.session.delegate = self

        let configuration = ARWorldTrackingConfiguration()
        configuration.planeDetection = [.horizontal]
        configuration.sceneReconstruction = .mesh
        configuration.frameSemantics = [.personSegmentationWithDepth, .sceneDepth]
        arView.session.run(configuration)

        arView.addGestureRecognizer(UITapGestureRecognizer(target: self, action: #selector(place)))
    }

    @objc private func place(_ tap: UITapGestureRecognizer) {
        let point = tap.location(in: arView)
        guard let hit = arView.hitTest(point, types: .existingPlaneUsingExtent).first else { return }
        loading = Entity.loadModelAsync(named: "lamp").sink(receiveCompletion: { _ in }, receiveValue: { [weak self] model in
            let anchor = AnchorEntity(world: hit.worldTransform)
            anchor.addChild(model)
            self?.arView.scene.addAnchor(anchor)
        })
    }

    func session(_ session: ARSession, didUpdate frame: ARFrame) {
        guard let plane = frame.anchors.compactMap({ $0 as? ARPlaneAnchor }).first else { return }
        let orientation = view.window?.windowScene?.interfaceOrientation ?? .portrait
        let size = arView.bounds.size
        let half = plane.extent / 2
        let corners: [SIMD3<Float>] = [
            [-half.x, 0, -half.z], [half.x, 0, -half.z], [half.x, 0, half.z], [-half.x, 0, half.z],
        ]
        let path = UIBezierPath()
        for (index, corner) in corners.enumerated() {
            let world = plane.transform * SIMD4<Float>(plane.center + corner, 1)
            let screen = frame.camera.projectPoint([world.x, world.y, world.z], orientation: orientation, viewportSize: size)
            index == 0 ? path.move(to: screen) : path.addLine(to: screen)
        }
        path.close()
        outline.path = path.cgPath
        outline.strokeColor = UIColor.systemYellow.cgColor
        outline.fillColor = nil
    }
}
