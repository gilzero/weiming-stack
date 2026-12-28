# Sharing a mixed reality experience

Two people see the same virtual object in the same real spot only if their devices agree on a coordinate system. How to get that agreement depends on who is where.

| Who | Use |
|---|---|
| People in one room, each wearing a Vision Pro | SharePlay nearby sharing, plus shared world anchors for content tied to the room |
| Remote people with spatial Personas | SharePlay with a spatial template. Positions are relative to the shared app space, not to anyone's furniture |
| Both at once | SharePlay handles the group; share room-tied content with nearby people and give remote people a pose in the shared space |
| Business apps on their own network, without FaceTime or SharePlay | `SharedCoordinateSpaceProvider`, with the Shared Coordinate Space access entitlement |
| People with iPhones or iPads in one room | An ARKit collaborative session (`isCollaborationEnabled`), or one saved `ARWorldMap`. See [arkit-ios.md](arkit-ios.md#persistence-and-sharing) |
| iPhone and Vision Pro together | No shared ARKit map between the two. Prototype [marker-relative placement](applied-mr.md#align-an-iphone-and-a-vision-pro) |

## Before writing code

- Add the Group Activities capability. Existing SharePlay apps can be shared with people nearby without changes. A volume's Share menu works only when the app exposes an activity.
- An immersive space has no window bar, so provide a share button in the app: `ShareLink` with a `Transferable` activity, or `activity.activate()`.
- Decide what is shared (placed items, turn, selection) and what stays personal (menus, tool palettes, comfort settings).
- With several scenes open, mark the shared one with `.groupActivityAssociation(.primary(...))`.

## Placing things in the same room

This example shares additions with nearby participants. It keeps group membership in the app and observes world anchors only while the immersive space is active.

```swift
import ARKit
@preconcurrency import GroupActivities
import SwiftUI

struct RoomPlanning: GroupActivity {
    var metadata: GroupActivityMetadata {
        var metadata = GroupActivityMetadata()
        metadata.title = "Plan the room"
        metadata.type = .generic
        return metadata
    }
}

struct PlacedItem: Codable, Sendable {
    let anchorID: UUID
    let model: String
}

@MainActor
@Observable
final class SharedRoom {
    typealias Session = GroupSession<RoomPlanning>
    enum Failure: Error { case sharingUnavailable }
    private(set) var models: [UUID: String] = [:]
    private(set) var tracked: [UUID: WorldAnchor] = [:]
    private(set) var canShare = false
    private(set) var problem: String?
    private var session: Session?
    private var messenger: GroupSessionMessenger?
    private var observers: [Task<Void, Never>] = []

    var sessionKey: ObjectIdentifier? { session.map(ObjectIdentifier.init) }

    func observeSessions() async {
        defer { reset() }
        for await next in RoomPlanning.sessions() {
            reset()
            guard !Task.isCancelled else { return }
            if let coordinator = await next.systemCoordinator {
                coordinator.configuration.supportsGroupImmersiveSpace = true
                coordinator.configuration.spatialTemplatePreference = .surround
            }
            guard !Task.isCancelled else { return }
            let channel = GroupSessionMessenger(session: next, deliveryMode: .reliable)
            session = next
            messenger = channel
            observers = [
                Task {
                    for await state in next.$state.values {
                        guard session === next, !Task.isCancelled else { return }
                        if case .invalidated = state {
                            reset()
                            return
                        }
                    }
                },
                Task {
                    for await (item, context) in channel.messages(of: PlacedItem.self) {
                        guard session === next, !Task.isCancelled else { return }
                        guard context.source.isNearbyWithLocalParticipant else { continue }
                        models[item.anchorID] = item.model
                    }
                },
                Task {
                    var known = Set<Participant>()
                    for await active in next.$activeParticipants.values {
                        guard session === next, !Task.isCancelled else { return }
                        let nearby = active.filter { $0 != next.localParticipant && $0.isNearbyWithLocalParticipant }
                        let newcomers = nearby.subtracting(known)
                        known = nearby
                        guard !newcomers.isEmpty else { continue }
                        for (id, model) in models {
                            guard session === next, !Task.isCancelled else { return }
                            do {
                                try await channel.send(PlacedItem(anchorID: id, model: model), to: .only(newcomers))
                            } catch {
                                guard session === next, !Task.isCancelled else { return }
                                problem = error.localizedDescription
                            }
                        }
                    }
                }
            ]
            next.join()
        }
    }

    private func reset() {
        for observer in observers { observer.cancel() }
        observers.removeAll()
        if let session, case .joined = session.state { session.leave() }
        session = nil
        messenger = nil
        models.removeAll()
        tracked.removeAll()
        problem = nil
        canShare = false
    }

    func follow(_ world: WorldTrackingProvider) async {
        guard let group = session else { return }
        let availability = Task {
            for await value in world.worldAnchorSharingAvailability {
                guard session === group, !Task.isCancelled else { return }
                canShare = value == .available
            }
        }
        defer {
            availability.cancel()
            if session === group {
                canShare = false
                tracked.removeAll()
            }
        }
        for await update in world.anchorUpdates {
            guard session === group, !Task.isCancelled else { return }
            let anchor = update.anchor
            guard anchor.isSharedWithNearbyParticipants else { continue }
            tracked[anchor.id] = update.event != .removed && anchor.isTracked ? anchor : nil
        }
    }

    func place(_ model: String, at transform: simd_float4x4, using world: WorldTrackingProvider) async throws {
        guard let group = session, case .joined = group.state, canShare, let messenger else {
            throw Failure.sharingUnavailable
        }
        let anchor = WorldAnchor(originFromAnchorTransform: transform, sharedWithNearbyParticipants: true)
        try await world.addAnchor(anchor)
        guard session === group, case .joined = group.state, canShare else { throw Failure.sharingUnavailable }
        let recipients = group.activeParticipants.filter { $0 != group.localParticipant && $0.isNearbyWithLocalParticipant }
        models[anchor.id] = model
        if !recipients.isEmpty {
            try await messenger.send(PlacedItem(anchorID: anchor.id, model: model), to: .only(recipients))
        }
    }
}
```

- Own one `SharedRoom` and one long-lived `.task { await room.observeSessions() }` in the activity UI. Cancel it when leaving the activity. [Discard state on invalidation](https://developer.apple.com/documentation/groupactivities/joining-and-managing-a-shared-activity) and check session identity again after suspending. A previous group must never feed a new group's catch-up messages.
- Once the immersive space's provider is running, attach `.task(id: room.sessionKey) { await room.follow(world) }` to its content. This loop owns the anchor stream. If you also have private placements, route their events separately within that loop and keep their storage outside `models`.
- Render the intersection of `tracked` and `models` by ID. Reconcile on changes to either dictionary, remove stale visuals, and resolve model names against a local catalogue. A remote message must never supply an arbitrary file path. Update existing entities on recenter.
- Disable shared placement until sharing is available. Display errors from `place` and `problem`. A send failure after a successful add needs a retry with the same ID. Keep private placement an explicit separate action. For moves and deletes add a stable item ID, revision and removal record so late messages cannot revive old content.

- **`supportsGroupImmersiveSpace` must be `true`**, or each person gets a private immersive space and Personas disappear when it opens.
- Create a shared anchor only after `worldAnchorSharingAvailability` reports `.available`. The same anchor arrives in every nearby person's `anchorUpdates` **with the same `id`**. Use that as the key.
- **Shared anchors do not persist after sharing ends.** Ordinary world anchors do. To keep the layout, offer to save it, then create normal anchors at the final poses.
- Shared anchors reach nearby people only. For someone remote, send a pose relative to the shared space.
- Apple does not document whether a late joiner receives anchors shared before they arrived. Plan for a missing one: after a few seconds, have the newcomer ask, and let someone nearby create a new shared anchor at the same pose. Test it with a third device.
- Send the current state to people who join late, as above. Order conflicting edits with a counter plus the participant ID, not with clock times.
- Use `.reliable` for state and an `.unreliable` messenger for continuous motion such as dragging, with a final reliable message on release.
- Do not echo a change that came from the network, or two devices will loop.

## Respecting the people in it

- `participant.isNearbyWithLocalParticipant` separates people in the room from remote ones, for teams or for hiding a Persona-only hint. `systemCoordinator.remoteParticipantStates` gives poses for facing content toward people.
- Pick the template by activity: `.sideBySide` to look at one thing together, `.surround` for an object in the middle, `.conversational` when talk matters more than the content, `.custom` for seats and teams.
- Several headsets play sound in one room. Use `AVPlaybackCoordinator` for shared media, because small offsets are audible.
- People move around while sharing. Leave a clear walking area and do not place content that draws people into furniture or each other.

Exercise both arrival orders, loss and recovery, and replacement of a session during an add. On hardware, join a second group with different people. Verify that it starts empty and that private items never appear on another device.

## Sources

[Share visionOS experiences with nearby people](https://developer.apple.com/videos/play/wwdc2025/318/), [SharePlay for immersive spaces](https://developer.apple.com/documentation/visionos/implementing-shareplay-for-immersive-spaces-in-visionos), [SharedCoordinateSpaceProvider](https://developer.apple.com/documentation/arkit/sharedcoordinatespaceprovider)
