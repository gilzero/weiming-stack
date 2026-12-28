# RoomPlan on iPhone and iPad

Use RoomPlan for the shape and contents of a room. It estimates walls, openings and categories of furniture. For a photorealistic model of one item, use [Object Capture](assets.md#object-capture). For placing a virtual chair on a floor, [ARKit plane detection](arkit-ios.md#place-content-with-raycasts) needs less hardware and no room scan.

## Choose the capture path

The iOS 27.3 SDK exposes single-room capture from iOS 16 and structures from iOS 17. Check the target with `scripts/sdk_lookup.py --module RoomPlan RoomCaptureSession StructureBuilder`.

| Need | Use | Where the result arrives |
| --- | --- | --- |
| Guided scan with Apple's camera view, directions and 3D preview | [RoomCaptureView](https://developer.apple.com/documentation/roomplan/roomcaptureview) and `RoomCaptureViewDelegate` | `captureView(didPresent:error:)` receives a processed `CapturedRoom` |
| Custom renderer, live measurements or deferred processing | `RoomCaptureSession` and `RoomCaptureSessionDelegate` | `captureSession(_:didEndWith:error:)` receives raw `CapturedRoomData` for `RoomBuilder` |
| Several connected rooms | One continuous AR coordinate system and `StructureBuilder` | `capturedStructure(from:)` combines the processed rooms |

For clearance checks and manual corrections, see [what a room scan can establish](applied-mr.md#furniture-and-room-design).

## Before starting

- Gate creation on [RoomCaptureSession.isSupported](https://developer.apple.com/documentation/roomplan/roomcapturesession/issupported). Capture needs a LiDAR Scanner. Keep viewing saved plans, importing files or entering measurements available on unsupported devices.
- Set [NSCameraUsageDescription](https://developer.apple.com/documentation/bundleresources/information-property-list/nscamerausagedescription) in the **capturing target**. For example, “Use the camera to measure walls and create your floor plan.” Start when the person chooses Scan. On denial, offer Settings and the fallback.
- Tell people what gets saved, where it goes and how to delete it. A layout can reveal private details. Let them review a scan before sharing it.
- Keep one view or session per active scan. Retain its delegate because the SDK declares the reference weak. In SwiftUI, create the view once and issue start and stop from explicit actions. Repeated starts during updates can lose work.

## Guided capture on iOS 16 and later

Create the view after checking support, attach it to the screen, then call `begin` when the screen is ready. Bind Done to `finish`. Keep the view and delegate alive through processing.

<!-- check: ios -->
```swift
import RoomPlan

@MainActor
func makeScanner(delegate: any RoomCaptureViewDelegate) -> RoomCaptureView? {
    guard RoomCaptureSession.isSupported else { return nil }
    let scanner = RoomCaptureView(frame: .zero)
    scanner.delegate = delegate
    return scanner
}

@MainActor
func begin(_ scanner: RoomCaptureView) {
    var configuration = RoomCaptureSession.Configuration()
    configuration.isCoachingEnabled = true
    scanner.captureSession.run(configuration: configuration)
}

@MainActor
func finish(_ scanner: RoomCaptureView) {
    scanner.captureSession.stop()
}
```

The [view delegate](https://developer.apple.com/documentation/roomplan/roomcaptureviewdelegate) controls how the scan finishes.

1. In `captureView(shouldPresent:error:)`, handle any error and return `false` on failure or cancellation. Return `true` to let the view process and preview the result.
2. In `captureView(didPresent:error:)`, check the error again. Keep the processed room when the person accepts the preview. If they retry, clear the old preview and start a fresh capture.
3. For custom processing, retain the raw data from the first callback, return `false` and run the builder below yourself. Use one processing path so the app never saves two copies of a scan.

## Custom capture and export

For a custom camera interface on iOS 16, set the delegate on a retained `RoomCaptureSession` before calling `run(configuration:)`. Use `captureSession(_:didUpdate:)` for provisional measurements and `captureSession(_:didProvide:)` for coaching. For example, translate `.slowDown` and `.turnOnLight` into short, accessible instructions. Call `stop()` once when finished.

Check the error in `captureSession(_:didEndWith:error:)` before passing [raw results](https://developer.apple.com/documentation/roomplan/capturedroomdata) to this iOS 16 helper. Propagate processing and export errors to the screen. Retain the processed room so a failed write can be retried without rescanning.

<!-- check: ios -->
```swift
import Foundation
import RoomPlan

func processRoom(_ data: CapturedRoomData) async throws -> CapturedRoom {
    let builder = RoomBuilder(options: [.beautifyObjects])
    return try await builder.capturedRoom(from: data)
}

func exportRoom(_ room: CapturedRoom, to destination: URL) throws {
    try room.export(to: destination, exportOptions: .mesh)
}
```

- For an editable floor plan, persist the Codable `CapturedRoom`. Read `walls`, `doors`, `windows`, `openings` and `objects`. Use each element's `dimensions` and `transform` together. Flag low `confidence` for review and allow manual corrections.
- On iOS 17, `floors` and [polygonCorners](https://developer.apple.com/documentation/roomplan/capturedroom/surface/polygoncorners) describe irregular outlines. Transform each local corner into room space before projecting onto the horizontal plane. A bounding rectangle overestimates an L-shaped room.
- For sharing, choose a fresh writable file URL such as `Room-01.usdz`. [Apple's export notes](https://developer.apple.com/documentation/roomplan/capturedroom/export%28to%3Ametadataurl%3Amodelprovider%3Aexportoptions%3A%29) warn against names starting with digits before iOS 17.4. Use `.mesh` for triangles, `.parametric` for scaled primitives or `.model` with a `ModelProvider` on iOS 17 for replacement furniture. Use `metadataURL` to retain a separate mapping. Keep synchronous export off the UI thread for large scans.
- Check the exported file with `scripts/usdz_report.py` and compare it with the accepted scan in [Quick Look](assets.md#ar-quick-look). Verify dimensions, openings and placement against known measurements on a device.

## Multiple rooms on iOS 17 and later

Follow Apple's [multiroom capture workflow](https://developer.apple.com/documentation/roomplan/scanning-the-rooms-of-a-single-structure). Each room needs a compatible world coordinate system. Joining unrelated scans can put two rooms on top of one another.

1. Keep the same `ARSession`. Call `stop(pauseARSession: false)` between rooms and process each result. Move between adjacent rooms while tracking continues. Reuse the capture session or pass its `arSession` to `RoomCaptureSession(arSession:)` or `RoomCaptureView(frame:arSession:)`.
2. To continue on a later visit, save an `ARWorldMap` alongside the accepted rooms while tracking is stable. A USDZ export alone cannot relocalize the device. When resuming, [restore the world map](arkit-ios.md#persistence-and-sharing) and confirm relocalization before scanning the next room. If alignment cannot be recovered, preserve the individual rooms and offer to rescan.
3. Use `stop(pauseARSession: true)` at the final stop. If the person cancels between rooms, pause the retained AR session. Wait for the last processed room before merging.

<!-- check: ios -->
```swift
import Foundation
import RoomPlan

func exportStructure(_ rooms: [CapturedRoom], to destination: URL) async throws {
    let builder = StructureBuilder(options: [.beautifyObjects])
    let structure = try await builder.capturedStructure(from: rooms)
    try structure.export(to: destination, exportOptions: .mesh)
}
```

## Recovery and device checks

- For `.worldTrackingFailure`, guide the person back to a well-lit area with recognizable detail. For `.deviceTooHot`, stop capture and wait for cooling. For `.exceedSceneSizeLimit`, try smaller sections. An `.invalidARConfiguration` calls for a configuration review.
- If [StructureBuilder](https://developer.apple.com/documentation/roomplan/structurebuilder/capturedstructure%28from%3A%29) reports `.invalidRoomLocation`, check coordinate continuity. Preserve successful room scans on merge failure.
- On cancellation, stop active capture and ignore late callbacks from that scan. On dismissal, release the retained delegate after any pending result has been handled.
- On real LiDAR hardware, test permission denial, poor lighting, cancellation, interruptions, retries, adjoining doorways across rooms and reopening exports. Test the fallback separately on a device without LiDAR. Type-checking cannot verify geometry or tracking.
