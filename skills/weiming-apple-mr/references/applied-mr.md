# Applied mixed reality

Start with what must stay aligned, who can see it, and how much error the task can tolerate. A convincing preview, an editable plan and a measurement require different evidence. The products below illustrate workflows. The proposed implementations are engineering choices, independent of those products' internal code.

## Furniture and room design

[IKEA Kreativ](https://www.ikea.com/us/en/customer-service/knowledge/articles/43460e1e-dd01-4fe8-86ac-74efecd7743f.html) offers photo-based design, a LiDAR room scan and a manual room builder. Give each route an explicit outcome.

| Question | Smallest useful implementation | Check before trusting it |
|---|---|---|
| How does this chair look here? | [Quick Look](assets.md#ar-quick-look) with a correctly sized model and scaling disabled | Compare the feet and seat height with a known object |
| Can I arrange several chairs? | [Interactive placement](arkit-ios.md#a-complete-placement-screen) with stable item IDs and one transform per item | Move one chair, rotate another, then reset without duplicating either |
| Will the door clear the chair? | [RoomPlan](roomplan.md) plus editable dimensions, a verified hinge and a swept door footprint | Confirm the opening, swing direction and the narrowest gap. Treat missing measurements as unknown |
| Can we revisit the design on another device? | Save the editable layout in a room-local frame. Establish that frame again on the receiving device | Verify a second landmark away from the origin before revealing the layout |

Keep catalogue dimensions and the item's scale separate from the pose. Define a room frame using a labelled corner, a chosen wall direction and gravity. Reject ambiguous corners. Map each item through that frame when reopening the plan. A room export alone cannot locate the viewer in the original room.

[Apple’s original RoomPlan study](https://machinelearning.apple.com/research/roomplan) reported 91% precision and 90% recall across 16 object categories at a 30% 3D overlap threshold. Those scores concern detection. They give no centimetre tolerance for a doorway. An [independent comparison of four scanning apps on one iPhone 13 Pro](https://www.mdpi.com/2673-7418/3/4/30) found that the software affected the resulting point clouds. Validate the actual workflow after changing devices, OS or export settings.

Plan for [glass, mirrors and poor light](https://developer.apple.com/videos/play/wwdc2022/10127/). Let people correct dimensions manually. If a proposed gap is smaller than the combined uncertainty of scan, product size and placement, show “Check with a tape measure.” Keep room data local by default and let people review what a shared layout reveals.

## Training and equipment overlays

[Apple describes KLM's Engine Shop](https://www.apple.com/newsroom/2024/04/apple-vision-pro-brings-a-new-era-of-spatial-computing-to-business/) showing repair steps on a digital engine. A training model can live in a volume. Highlight parts by stable identifiers, retain the current step outside the model and let the learner replay it. A label that must follow a **physical** part requires a different approach.

| Available reference | Approach | Failure to test |
|---|---|---|
| A fixed, distinctive print | [Image anchor](https://developer.apple.com/documentation/visionos/tracking-images-in-3d-space/) with measured print dimensions | A reprint at a different scale, glare or two identical copies |
| A distinctive rigid object with a known model | [Object tracking](arkit-visionos.md#6-object-tracking) on Vision Pro or [iOS](arkit-ios.md#images-and-objects) | A hand covering the distinctive face, rotation onto a symmetric face or a look-alike part |
| Fast motion, dim light or physical buttons | Evaluate a [tracked spatial accessory](arkit-visionos.md#7-spatial-accessories-and-game-controllers) and calibrate its mounted offset | A shifted mount, disconnection or an unsupported tracking location |
| A remote expert must see live camera pixels | Check [enterprise camera eligibility](arkit-visionos.md#enterprise-apis) before designing around video | Without access, exchange model IDs, part annotations and step changes |

[Apple's tracking comparison](https://developer.apple.com/videos/play/wwdc2026/283/) shows how the same handheld object can use a trained reference, an attached marker or dedicated hardware. Try the least invasive option that survives the expected motion. Use standard training first, then compare extended training on the same route and device. Record lost tracks, time to reacquire and thermal cost. A higher update rate alone cannot resolve symmetry.

### Draw an overlay and measure a tip

On visionOS 27, give the overlay its own parent in the active scene. Author its children in the trained model's axes and metres. Calibrate the tip offset in those same axes. For each tracked instance, use the [display-corrected pose for drawing and the metric pose for measurement](https://developer.apple.com/documentation/visionos/exploring_object_tracking_with_arkit). Here the return value is a point in the metric ancestor frame.

<!-- check: xros -->
```swift
import ARKit
import RealityKit

@MainActor
func locate(_ tool: ObjectAnchor, overlay: Entity, tipInTool: SIMD3<Float>) throws -> SIMD3<Float>? {
    guard tool.isTracked, let parent = overlay.parent else {
        overlay.isEnabled = false
        return nil
    }
    do {
        let parentFromTool = try parent.transform(from: tool.coordinateSpace(correction: .rendered))
        let originFromTool = tool.coordinateSpace(correction: .none).ancestorFromSpaceTransformFloat().matrix
        let point = originFromTool * SIMD4<Float>(tipInTool, 1)
        overlay.setTransformMatrix(parentFromTool.matrix, relativeTo: parent)
        overlay.isEnabled = true
        return SIMD3(point.x, point.y, point.z)
    } catch {
        overlay.isEnabled = false
        throw error
    }
}
```

Run this on added and updated object anchors. Keep separate overlays keyed by instance ID. On removal, pause, conversion error or permission loss, hide the affected overlay and invalidate its reading. Surface the error and keep the step list available. Never advance a procedure solely because a pose crossed a threshold.

Compare two measured points only in the same metric frame and at compatible times. Resample after a recenter. To test calibration, pivot the tool around a stationary tip. An arc traced by the measured tip suggests a bad offset or tracking error. A stable-looking overlay alone cannot establish dimensional accuracy.

## Align an iPhone and a Vision Pro

For nearby headsets use [shared world anchors](shared-experiences.md#placing-things-in-the-same-room). For iOS peers see [ARKit collaboration](arkit-ios.md#persistence-and-sharing). For a mixed pair, the following is a **prototype** with a fixed physical marker and an app-provided transport.

1. Give the marker a unique ID, a revision and a measured width. Both apps must agree on the printed face, origin, axes, metres and matrix convention. Check the reported size against the actual print using [iOS image anchors](https://developer.apple.com/documentation/arkit/arimageanchor) and [visionOS image tracking](https://developer.apple.com/documentation/visionos/tracking-images-in-3d-space/). Account for any fixed difference in the two anchor bases.
2. On each device obtain a fresh rigid transform from the canonical marker frame into that device's frame. Use the same coordinate convention for the marker and the item on each side. In the code, `aFromB` maps a column vector from B into A.
3. Send the marker-relative pose, marker identity and revision, item ID, model revision and edit sequence. Reject stale edits, unknown models, mismatched markers and invalid transforms. The receiving device supplies its own destination transform.

<!-- check: shared -->
```swift
import simd

struct MarkerPlacement {
    let markerFromItem: simd_float4x4

    init(sourceFromMarker: simd_float4x4, sourceFromItem: simd_float4x4) {
        markerFromItem = sourceFromMarker.inverse * sourceFromItem
    }

    func pose(in destinationFromMarker: simd_float4x4) -> simd_float4x4 {
        destinationFromMarker * markerFromItem
    }
}
```

4. Verify an asymmetric landmark away from the marker, then another off that axis. An origin-only test misses a reversed axis or yaw error. A 1° yaw error moves a point 2 m away by roughly 35 mm.
5. If the marker moves, tracking becomes unreliable or the local origin changes, suspend edits and reacquire. Recompute from the saved marker-relative pose. Never combine an old marker transform with a new local pose. Offer manual alignment or a separate model view if the devices cannot agree.

## Live engineering data

[Apple's Porsche example](https://www.apple.com/newsroom/2024/04/apple-vision-pro-brings-a-new-era-of-spatial-computing-to-business/) combines vehicle data, position and video. A telemetry dashboard needs no room sensing. For a live model, bind each update to the vehicle ID, model revision, timestamp and units. Align clocks before comparing streams. Buffer out-of-order updates, show data age and freeze with a stale indicator on disconnect. Test replay, dropped samples and reconnects using recorded data.

Move heavy rendering off-device only after [profiling](performance.md#find-the-bottleneck-first). Keep local input, exit controls and room alignment usable through a network stall. Choose the [rendering path](metal-and-streaming.md) based on whether people must see their surroundings.

## Field validation

The [XR Reality Check study](https://ieeexplore.ieee.org/abstract/document/11220525) ([open paper](https://arxiv.org/abs/2508.08642)) compared headset trajectories against motion capture across 16 scenarios. Its distinction between relative and absolute error matters in practice. A stable short movement can coexist with an offset after a long walk. An object tracker, a room scan and a shared anchor each need their own accuracy test.

Agree on a tolerance for the actual task before collecting data. Use independent landmarks or a calibrated reference. Reserve validation points that were never used for calibration.

| Trial | Record separately |
|---|---|
| Stationary target, then move the observer | Error from the reference and jitter around the mean |
| Walk a loop, recenter, leave and return, cold launch | Return offset, time until alignment is valid, lost and duplicate items |
| Rotate or occlude the target, vary lighting and background detail | Time without a usable pose, false matches, reacquisition time and visible jumps |
| Second device joins, disconnects and joins a different group | Per-device error against the same landmarks, disagreement between devices and unexpected carryover |
| Sustained use | Frame misses, heat, readability, task completion and any discomfort reported by the person |

For each condition record device, OS, asset revision, trial count, tracking losses, median and worst error. With enough trials also report the 95th percentile. Count failed trials separately so dropping missing poses cannot improve the apparent result. If a tolerance or a reference is absent, report observations and leave accuracy unverified.
