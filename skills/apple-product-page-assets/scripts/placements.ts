// @file: placements.ts
// @desc: plan scoped product page placement edits
import { fetchAllResources, type AscLink } from "./asc.ts";
import type { inspectListingPlan } from "./assets.ts";

export type RawPlacementRecord = {
  id: string;
  group: unknown;
  type: unknown;
  state: unknown;
  asset: AscLink | AscLink[] | null | undefined;
};
export type ListingInspection = Awaited<ReturnType<typeof inspectListingPlan>>;
export type PlacementSlot = { group: string; type: string; asset: AscLink };
export type ActivePlacement = PlacementSlot & { id: string };
export type PlacementChangeSet = {
  initial: ActivePlacement[];
  desired: PlacementSlot[];
  limits: Record<string, number>;
};

export const placementGroupBucket = (slot: PlacementSlot) => slot.group + "/" + slot.type;
export const placementAssetKey = (slot: PlacementSlot) =>
  placementGroupBucket(slot) + "/" + slot.asset.type + "/" + slot.asset.id;
export const deepEqualJson = (left: unknown, right: unknown) =>
  JSON.stringify(left) === JSON.stringify(right);

export function assertInvariant(condition: unknown, reason: string): asserts condition {
  if (!condition) throw new Error(reason);
}

const ACTIVE_PLACEMENT_STATES = [
  "ACTIVE",
  "PARENT_PREPARE_FOR_SUBMISSION",
  "PARENT_READY_FOR_REVIEW",
  "PARENT_WAITING_FOR_REVIEW",
  "PARENT_IN_REVIEW",
  "PARENT_APPROVED",
];
const ORDERABLE_PLACEMENT_TYPES = ["APP_PREVIEW", "APP_SCREENSHOT"];

export function parseActivePlacements(
  inventory: ListingInspection["inventory"],
): ActivePlacement[] {
  const activePlacements = inventory.map((record) => {
    const { asset, id, group, type, state } = record;
    assertInvariant(
      asset &&
        !Array.isArray(asset) &&
        asset.id &&
        ["appAssetLibraryImages", "appAssetLibraryVideos"].includes(asset.type) &&
        typeof group === "string" &&
        typeof type === "string" &&
        ACTIVE_PLACEMENT_STATES.includes(String(state)),
      "Check inactive or unknown placement " + id,
    );
    return { id, group, type, asset: { type: asset.type, id: asset.id } };
  });
  assertInvariant(
    new Set(activePlacements.map(placementAssetKey)).size === activePlacements.length,
    "Duplicate placement in live inventory",
  );
  return activePlacements;
}

export async function fetchLocalizationPlacements(
  localizationId: string,
): Promise<RawPlacementRecord[]> {
  const resources = await fetchAllResources(
    "/v1/appStoreVersionLocalizations/" +
      localizationId +
      "/placements?include=image,video&sort=placementGroupPosition&limit=200",
  );
  return resources.map((placement) => ({
    id: placement.id,
    group: placement.attributes.placementGroup,
    type: placement.attributes.placementType,
    state: placement.attributes.state,
    asset: placement.relationships?.image?.data ?? placement.relationships?.video?.data,
  }));
}

export async function readActivePlacements(localizationId: string) {
  return parseActivePlacements(await fetchLocalizationPlacements(localizationId));
}

export function planPlacementChanges(inspection: ListingInspection): PlacementChangeSet {
  const initial = parseActivePlacements(inspection.inventory);
  const limits: Record<string, number> = {};
  const requestedSlots = inspection.staged.map((stagedAsset) => {
    assertInvariant(
      stagedAsset.id && stagedAsset.ready && stagedAsset.resource && stagedAsset.limit,
      "Wait for a compatible processed asset: " + stagedAsset.name,
    );
    const slot: PlacementSlot = {
      group: stagedAsset.group,
      type: stagedAsset.placementType,
      asset: { type: stagedAsset.resource, id: stagedAsset.id },
    };
    limits[placementGroupBucket(slot)] = stagedAsset.limit;
    return slot;
  });
  assertInvariant(
    new Set(requestedSlots.map(placementAssetKey)).size === requestedSlots.length,
    "Two entries resolve to the same library asset",
  );
  const removingIds = new Set(inspection.removePlacementIds);
  for (const placementId of removingIds) {
    const obsoletePlacement = initial.find((placement) => placement.id === placementId);
    assertInvariant(
      obsoletePlacement &&
        !requestedSlots.some(
          (requested) => placementAssetKey(requested) === placementAssetKey(obsoletePlacement),
        ),
      "Unknown or still required placement " + placementId,
    );
    assertInvariant(
      requestedSlots.some((requested) => requested.type === obsoletePlacement.type),
      "Removal needs replacement media of the same type",
    );
  }
  const retainedPlacements = initial.filter(
    (placement) =>
      !removingIds.has(placement.id) &&
      !requestedSlots.some(
        (requested) => placementAssetKey(requested) === placementAssetKey(placement),
      ),
  );
  const desired: PlacementSlot[] = [
    ...requestedSlots,
    ...retainedPlacements.map(({ type, group, asset }) => ({ type, group, asset })),
  ];
  for (const [bucketName, limit] of Object.entries(limits)) {
    assertInvariant(
      desired.filter((slot) => placementGroupBucket(slot) === bucketName).length <= limit,
      "Too many placements in " + bucketName + ". Check removePlacementIds.",
    );
  }
  return { initial, desired, limits };
}

// Compare order within each media type. The API can interleave different groups.
export function orderedSequenceByBucket(slots: PlacementSlot[]) {
  return [...new Set(slots.map(placementGroupBucket))]
    .sort()
    .map((bucketName) =>
      slots.filter((slot) => placementGroupBucket(slot) === bucketName).map(placementAssetKey),
    );
}

export function inventoryFingerprint(placements: ActivePlacement[]) {
  const idByAssetKey = new Map(
    placements.map((placement) => [placementAssetKey(placement), placement.id]),
  );
  return orderedSequenceByBucket(placements).map((bucketKeys) =>
    bucketKeys.map((assetKey) => [assetKey, idByAssetKey.get(assetKey)]),
  );
}

export type PlacementEdit =
  | { kind: "add"; slot: PlacementSlot }
  | { kind: "remove"; placement: ActivePlacement }
  | { kind: "order"; group: string; ordered: ActivePlacement[] };

export function nextPlacementEdit(
  changeSet: PlacementChangeSet,
  currentPlacements: ActivePlacement[],
): PlacementEdit | undefined {
  const { initial, desired, limits } = changeSet;
  const obsoletePlacements = currentPlacements.filter(
    (current) =>
      !desired.some((wanted) => placementAssetKey(wanted) === placementAssetKey(current)),
  );
  for (const obsolete of obsoletePlacements)
    assertInvariant(
      initial.some(
        (snapshotPlacement) =>
          snapshotPlacement.id === obsolete.id &&
          placementAssetKey(snapshotPlacement) === placementAssetKey(obsolete),
      ),
      "Refusing to remove a placement outside the snapshot",
    );
  const missingSlots = desired.filter(
    (wanted) =>
      !currentPlacements.some(
        (current) => placementAssetKey(current) === placementAssetKey(wanted),
      ),
  );
  // Fill available capacity before detaching a previous placement.
  for (const slot of missingSlots) {
    const bucketName = placementGroupBucket(slot);
    const limit = limits[bucketName];
    assertInvariant(limit, "No verified capacity for " + bucketName);
    const currentBucketCount = currentPlacements.filter(
      (current) => placementGroupBucket(current) === bucketName,
    ).length;
    if (currentBucketCount < limit) return { kind: "add", slot };
  }
  const blockedSlot = missingSlots[0];
  const removablePlacement = blockedSlot
    ? obsoletePlacements.find(
        (obsolete) => placementGroupBucket(obsolete) === placementGroupBucket(blockedSlot),
      )
    : obsoletePlacements[0];
  if (removablePlacement) return { kind: "remove", placement: removablePlacement };
  assertInvariant(!blockedSlot, "No authorized placement can be removed to free capacity");
  for (const groupName of new Set(desired.map((slot) => slot.group))) {
    const currentGroup = currentPlacements.filter((current) => current.group === groupName);
    const desiredGroup = desired.filter((wanted) => wanted.group === groupName);
    if (deepEqualJson(orderedSequenceByBucket(currentGroup), orderedSequenceByBucket(desiredGroup)))
      continue;
    assertInvariant(
      currentGroup.every((placement) => ORDERABLE_PLACEMENT_TYPES.includes(placement.type)),
      "Unexpected non-orderable group " + groupName,
    );
    const ordered = ORDERABLE_PLACEMENT_TYPES.flatMap((placementType) =>
      desiredGroup
        .filter((wanted) => wanted.type === placementType)
        .map((wanted) => {
          const livePlacement = currentGroup.find(
            (current) => placementAssetKey(current) === placementAssetKey(wanted),
          );
          assertInvariant(livePlacement, "Cannot order an absent placement");
          return livePlacement;
        }),
    );
    return { kind: "order", group: groupName, ordered };
  }
  return undefined;
}

export function buildPlacementEditRequest(edit: PlacementEdit, localizationId: string) {
  const localizationRelationship = {
    data: { type: "appStoreVersionLocalizations", id: localizationId },
  };
  if (edit.kind === "remove")
    return {
      method: "DELETE" as const,
      path: "/v1/appAssetLibraryPlacements/" + edit.placement.id,
      body: undefined,
    };
  if (edit.kind === "add") {
    const { asset, group, type } = edit.slot;
    const relationshipField = asset.type === "appAssetLibraryImages" ? "image" : "video";
    return {
      method: "POST" as const,
      path: "/v1/appAssetLibraryPlacements",
      body: {
        data: {
          type: "appAssetLibraryPlacements",
          attributes: { placementType: type, placementGroup: group },
          relationships: {
            [relationshipField]: { data: asset },
            appStoreVersionLocalization: localizationRelationship,
          },
        },
      },
    };
  }
  return {
    method: "POST" as const,
    path: "/v1/appAssetLibraryPlacementOrderingRequests",
    body: {
      data: {
        type: "appAssetLibraryPlacementOrderingRequests",
        attributes: { placementGroup: edit.group },
        relationships: {
          appStoreVersionLocalization: localizationRelationship,
          orderedPlacements: {
            data: edit.ordered.map((placement) => ({
              type: "appAssetLibraryPlacements",
              id: placement.id,
            })),
          },
        },
      },
    },
  };
}

// Accept only the expected one-step change, including after a lost response.
export function hasObservedPlacementEdit(
  beforePlacements: ActivePlacement[],
  afterPlacements: ActivePlacement[],
  edit: PlacementEdit,
) {
  if (edit.kind === "add") {
    const addedPlacement = afterPlacements.find(
      (placement) => placementAssetKey(placement) === placementAssetKey(edit.slot),
    );
    return (
      !!addedPlacement &&
      deepEqualJson(
        inventoryFingerprint(beforePlacements),
        inventoryFingerprint(
          afterPlacements.filter((placement) => placement.id !== addedPlacement.id),
        ),
      )
    );
  }
  if (edit.kind === "remove")
    return deepEqualJson(
      inventoryFingerprint(
        beforePlacements.filter((placement) => placement.id !== edit.placement.id),
      ),
      inventoryFingerprint(afterPlacements),
    );
  return deepEqualJson(
    inventoryFingerprint([
      ...beforePlacements.filter((placement) => placement.group !== edit.group),
      ...edit.ordered,
    ]),
    inventoryFingerprint(afterPlacements),
  );
}
