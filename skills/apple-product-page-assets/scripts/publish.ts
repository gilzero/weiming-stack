// @file: publish.ts
// @desc: apply and resume scoped listing changes
import { randomUUID } from "node:crypto";
import { closeSync, openSync, readFileSync, renameSync, unlinkSync, writeFileSync } from "node:fs";
import { resolve } from "node:path";
import {
  fetchAllResources,
  fetchResource,
  sendAscRequest,
  sha256Hex,
  type AscResource,
} from "./asc.ts";
import { inspectListingPlan } from "./assets.ts";
import {
  assertInvariant,
  buildPlacementEditRequest,
  deepEqualJson,
  hasObservedPlacementEdit,
  inventoryFingerprint,
  nextPlacementEdit,
  orderedSequenceByBucket,
  parseActivePlacements,
  placementAssetKey,
  planPlacementChanges,
  readActivePlacements,
  type ActivePlacement,
  type ListingInspection,
  type PlacementChangeSet,
  type PlacementEdit,
} from "./placements.ts";

type ReviewSummary = { id: string; platform: string; state: string; versionId?: string };
type MutationAction = "withdraw" | "apply" | "resubmit";
type OperationStep = PlacementEdit | { kind: "cancel" | "copy" | "draft" | "item" | "submit" };
type ListingSnapshot = {
  schema: 1;
  signature: string;
  target: ListingInspection["target"];
  versionId: string;
  buildId: string;
  localizationId: string;
  releaseType: string;
  originalSubmissionId?: string;
  peerSubmissions: ReviewSummary[];
  changes: PlacementChangeSet;
  previousCopy: string | null;
  desiredCopy: string | null;
  currentPlacements: ActivePlacement[];
  currentCopy: string | null;
  withdrawn: boolean;
  draftSubmissionId?: string;
  linked?: boolean;
  submitted?: boolean;
  pending?: { token: string; action: MutationAction; step: OperationStep };
};

const EDITABLE_VERSION_STATES = [
  "DEVELOPER_REJECTED",
  "PREPARE_FOR_SUBMISSION",
  "METADATA_REJECTED",
  "REJECTED",
];
const LOCKED_VERSION_STATES = ["WAITING_FOR_REVIEW", "IN_REVIEW"];
const REVIEW_SUBMISSIONS_ENDPOINT = "/v1/reviewSubmissions";

function computeInspectionSignature(inspection: ListingInspection) {
  return sha256Hex(
    Buffer.from(
      JSON.stringify([
        inspection.target,
        inspection.versionId,
        inspection.buildId,
        inspection.localizationId,
        inspection.releaseType,
        inspection.promotionalText,
        inspection.removePlacementIds,
        inspection.staged.map((stagedAsset) => [
          stagedAsset.id,
          stagedAsset.resource,
          stagedAsset.hash,
          stagedAsset.group,
          stagedAsset.placementType,
          stagedAsset.limit,
        ]),
      ]),
    ),
  );
}

function toReviewSummary(resource: AscResource): ReviewSummary {
  const versionLink = resource.relationships?.appStoreVersionForReview?.data;
  return {
    id: resource.id,
    platform: String(resource.attributes.platform),
    state: String(resource.attributes.state),
    versionId: !Array.isArray(versionLink) ? versionLink?.id : undefined,
  };
}

async function fetchOpenSubmissions(inspection: ListingInspection) {
  const resources = await fetchAllResources(
    "/v1/apps/" +
      inspection.target.appId +
      "/reviewSubmissions?include=appStoreVersionForReview&limit=200",
  );
  const openSubmissions = resources
    .map(toReviewSummary)
    .filter((submission) => submission.state !== "COMPLETE");
  const matchingPlatform = openSubmissions.filter(
    (submission) => submission.platform === inspection.target.platform,
  );
  assertInvariant(
    matchingPlatform.length <= 1,
    "Multiple open submissions on this platform. Resolve the scope manually.",
  );
  return {
    platformSubmission: matchingPlatform[0],
    peerSubmissions: openSubmissions.filter(
      (submission) => submission.platform !== inspection.target.platform,
    ),
  };
}

async function countMatchingSubmissionItems(submissionId: string, versionId: string) {
  const submissionItems = await fetchAllResources(
    REVIEW_SUBMISSIONS_ENDPOINT + "/" + submissionId + "/items?include=appStoreVersion&limit=200",
  );
  if (submissionItems.length === 0) return 0;
  const versionLink = submissionItems[0]?.relationships?.appStoreVersion?.data;
  assertInvariant(
    submissionItems.length === 1 &&
      !Array.isArray(versionLink) &&
      versionLink?.id === versionId &&
      versionLink.type === "appStoreVersions",
    "Submission includes other or unexpected review items",
  );
  return 1;
}

async function fetchPromotionalText(localizationId: string) {
  const promotionalText = (
    await fetchResource("/v1/appStoreVersionLocalizations/" + localizationId)
  ).attributes.promotionalText;
  assertInvariant(
    promotionalText === null || typeof promotionalText === "string",
    "Cannot read original promotional text",
  );
  return promotionalText;
}

async function verifyTargetVersionState(savedSnapshot: ListingSnapshot) {
  const versionEndpoint = "/v1/appStoreVersions/" + savedSnapshot.versionId;
  const [versionResource, buildResource] = await Promise.all([
    fetchResource(versionEndpoint),
    fetchResource(versionEndpoint + "/build"),
  ]);
  assertInvariant(
    versionResource.attributes.platform === savedSnapshot.target.platform &&
      versionResource.attributes.versionString === savedSnapshot.target.version &&
      versionResource.attributes.releaseType === savedSnapshot.releaseType &&
      buildResource.id === savedSnapshot.buildId &&
      buildResource.attributes.version === savedSnapshot.target.build &&
      buildResource.attributes.processingState === "VALID",
    "Version, release mode or build changed",
  );
  return String(versionResource.attributes.appVersionState);
}

function assertStagedAssetsReady(inspection: ListingInspection) {
  assertInvariant(
    inspection.staged.length > 0 && inspection.staged.every((stagedAsset) => stagedAsset.ready),
    "Check processing state and compatibility for all assets",
  );
  assertInvariant(
    inspection.buildId &&
      inspection.localizationId &&
      inspection.versionId &&
      typeof inspection.releaseType === "string",
    "Incomplete target identity",
  );
}

function buildInitialSnapshot(
  inspection: ListingInspection,
  platformSubmission: ReviewSummary | undefined,
  peerSubmissions: ReviewSummary[],
  liveCopy: string | null,
): ListingSnapshot {
  assertStagedAssetsReady(inspection);
  if (platformSubmission)
    assertInvariant(
      platformSubmission.state === "WAITING_FOR_REVIEW" &&
        platformSubmission.versionId === inspection.versionId &&
        inspection.versionState === platformSubmission.state,
      "Only a matching waiting submission can be withdrawn",
    );
  else
    assertInvariant(
      EDITABLE_VERSION_STATES.includes(String(inspection.versionState)),
      "Version is not editable",
    );
  const changes = planPlacementChanges(inspection);
  return {
    schema: 1,
    signature: computeInspectionSignature(inspection),
    target: inspection.target,
    versionId: inspection.versionId,
    buildId: inspection.buildId,
    localizationId: inspection.localizationId,
    releaseType: String(inspection.releaseType),
    originalSubmissionId: platformSubmission?.id,
    peerSubmissions,
    changes,
    previousCopy: liveCopy,
    desiredCopy: inspection.promotionalText ?? liveCopy,
    currentPlacements: changes.initial,
    currentCopy: liveCopy,
    withdrawn: false,
  };
}

function formatOperationSummary(
  savedSnapshot: ListingSnapshot,
  platformSubmission: ReviewSummary | undefined,
  peerSubmissions: ReviewSummary[],
  inspection: ListingInspection,
  liveCopy: string | null,
) {
  const originalPlacements = savedSnapshot.changes.initial;
  const desiredSlots = savedSnapshot.changes.desired;
  const livePlacements = parseActivePlacements(inspection.inventory);
  return {
    target: savedSnapshot.target,
    versionId: savedSnapshot.versionId,
    buildId: savedSnapshot.buildId,
    localeId: savedSnapshot.localizationId,
    releaseType: savedSnapshot.releaseType,
    versionState: inspection.versionState,
    originalSubmission: savedSnapshot.originalSubmissionId,
    submission: platformSubmission ?? null,
    otherPlatforms: peerSubmissions,
    otherSubmissionIdsUnchanged: deepEqualJson(
      savedSnapshot.peerSubmissions.map((peer) => peer.id).sort(),
      peerSubmissions.map((peer) => peer.id).sort(),
    ),
    additions: desiredSlots
      .filter(
        (desired) =>
          !originalPlacements.some(
            (original) => placementAssetKey(original) === placementAssetKey(desired),
          ),
      )
      .map(placementAssetKey),
    removals: originalPlacements
      .filter(
        (original) =>
          !desiredSlots.some(
            (desired) => placementAssetKey(desired) === placementAssetKey(original),
          ),
      )
      .map((original) => original.id),
    desiredOrder: orderedSequenceByBucket(desiredSlots),
    desiredOrderMatches: deepEqualJson(
      orderedSequenceByBucket(desiredSlots),
      orderedSequenceByBucket(livePlacements),
    ),
    copyChanged: savedSnapshot.previousCopy !== savedSnapshot.desiredCopy,
    copyMatches: savedSnapshot.desiredCopy === liveCopy,
    inventoryMatchesReceipt: deepEqualJson(
      inventoryFingerprint(savedSnapshot.currentPlacements),
      inventoryFingerprint(livePlacements),
    ),
    pending: savedSnapshot.pending ?? null,
    withdrawn: savedSnapshot.withdrawn,
    submitted: savedSnapshot.submitted ?? false,
    allAssetsReady: inspection.staged.every((stagedAsset) => stagedAsset.ready),
    placements: livePlacements.map((placement) => ({
      id: placement.id,
      media: placementAssetKey(placement),
    })),
  };
}

export async function runPublishCommand(args: string[]) {
  const [command, planPath, snapshotArg, confirmationId, retryToken, ...extraArgs] = args;
  assertInvariant(
    command &&
      planPath &&
      snapshotArg &&
      ["snapshot", "status", "withdraw", "apply", "resubmit"].includes(command) &&
      snapshotArg.endsWith(".snapshot.json") &&
      !extraArgs.length,
    "Usage: publish.ts snapshot|status|withdraw|apply|resubmit PLAN FILE.snapshot.json [CONFIRM_ID] [RETRY_TOKEN]",
  );
  const snapshotFilePath = resolve(snapshotArg);
  const isReadOnly = command === "snapshot" || command === "status";
  assertInvariant(
    isReadOnly ? !confirmationId : !!confirmationId,
    "Use a confirmation ID only for a requested mutation",
  );
  const stagedSnapshotPath = snapshotFilePath + "." + randomUUID();
  const lockFilePath = snapshotFilePath + ".lock";
  const lockFd = isReadOnly ? undefined : openSync(lockFilePath, "wx", 0o600);
  try {
    let inspection = await inspectListingPlan(planPath);
    let { platformSubmission, peerSubmissions } = await fetchOpenSubmissions(inspection);
    let liveCopy = await fetchPromotionalText(inspection.localizationId);
    if (command === "snapshot") {
      if (platformSubmission)
        assertInvariant(
          (await countMatchingSubmissionItems(platformSubmission.id, inspection.versionId)) === 1,
          "Cannot snapshot an empty review",
        );
      const initialSnapshot = buildInitialSnapshot(
        inspection,
        platformSubmission,
        peerSubmissions,
        liveCopy,
      );
      writeFileSync(snapshotFilePath, JSON.stringify(initialSnapshot, null, 2), {
        mode: 0o600,
        flag: "wx",
      });
      return formatOperationSummary(
        initialSnapshot,
        platformSubmission,
        peerSubmissions,
        inspection,
        liveCopy,
      );
    }
    const savedSnapshot = JSON.parse(readFileSync(snapshotFilePath, "utf8")) as ListingSnapshot;
    assertInvariant(
      savedSnapshot.schema === 1 &&
        savedSnapshot.signature === computeInspectionSignature(inspection) &&
        deepEqualJson(savedSnapshot.target, inspection.target) &&
        savedSnapshot.versionId === inspection.versionId &&
        savedSnapshot.buildId === inspection.buildId &&
        savedSnapshot.localizationId === inspection.localizationId &&
        savedSnapshot.releaseType === inspection.releaseType,
      "Plan, files, target, library IDs or release setting changed. Reconcile before continuing.",
    );
    if (command === "status")
      return formatOperationSummary(
        savedSnapshot,
        platformSubmission,
        peerSubmissions,
        inspection,
        liveCopy,
      );
    const action = command as MutationAction;
    const expectedConfirmationId =
      action === "withdraw"
        ? savedSnapshot.originalSubmissionId
        : action === "apply"
          ? savedSnapshot.localizationId
          : savedSnapshot.buildId;
    assertInvariant(
      expectedConfirmationId && confirmationId === expectedConfirmationId,
      "Wrong explicit confirmation ID for " + action,
    );
    assertInvariant(
      !savedSnapshot.pending || savedSnapshot.pending.action === action,
      "Reconcile the unfinished " + savedSnapshot.pending?.action + " command first",
    );
    assertInvariant(!retryToken || savedSnapshot.pending?.token === retryToken, "Wrong recovery token");
    assertStagedAssetsReady(inspection);
    const recomputedPlan = planPlacementChanges({
      ...inspection,
      inventory: savedSnapshot.changes.initial.map((placement) => ({
        ...placement,
        state: "ACTIVE",
      })),
    });
    assertInvariant(
      deepEqualJson(recomputedPlan, savedSnapshot.changes) &&
        (inspection.promotionalText ?? savedSnapshot.previousCopy) === savedSnapshot.desiredCopy,
      "Snapshot does not match the planned edits",
    );
    const persistSnapshot = () => {
      writeFileSync(stagedSnapshotPath, JSON.stringify(savedSnapshot, null, 2), {
        mode: 0o600,
        flag: "wx",
      });
      renameSync(stagedSnapshotPath, snapshotFilePath);
    };
    const clearPendingStep = () => {
      delete savedSnapshot.pending;
      persistSnapshot();
    };
    const recordPendingStep = (step: OperationStep) => {
      if (savedSnapshot.pending)
        assertInvariant(
          deepEqualJson(savedSnapshot.pending.step, step) &&
            retryToken === savedSnapshot.pending.token,
          "Unconfirmed operation. Read status and reconcile before explicitly retrying.",
        );
      savedSnapshot.pending = { token: randomUUID(), action, step };
      persistSnapshot();
    };
    const refreshLiveSummary = async () => {
      inspection = await inspectListingPlan(planPath);
      assertInvariant(
        savedSnapshot.signature === computeInspectionSignature(inspection),
        "Target or media changed during operation",
      );
      ({ platformSubmission, peerSubmissions } = await fetchOpenSubmissions(inspection));
      liveCopy = await fetchPromotionalText(savedSnapshot.localizationId);
      return formatOperationSummary(
        savedSnapshot,
        platformSubmission,
        peerSubmissions,
        inspection,
        liveCopy,
      );
    };
    const livePlacements = parseActivePlacements(inspection.inventory);
    const pendingStep = savedSnapshot.pending?.step;
    if (
      pendingStep &&
      "kind" in pendingStep &&
      ["add", "remove", "order"].includes(pendingStep.kind) &&
      hasObservedPlacementEdit(
        savedSnapshot.currentPlacements,
        livePlacements,
        pendingStep as PlacementEdit,
      )
    ) {
      savedSnapshot.currentPlacements = livePlacements;
      clearPendingStep();
    }
    if (savedSnapshot.pending?.step.kind === "copy" && liveCopy === savedSnapshot.desiredCopy) {
      savedSnapshot.currentCopy = liveCopy;
      clearPendingStep();
    }
    assertInvariant(
      deepEqualJson(
        inventoryFingerprint(livePlacements),
        inventoryFingerprint(savedSnapshot.currentPlacements),
      ) && liveCopy === savedSnapshot.currentCopy,
      "Unexpected remote changes. Inspect the snapshot and live inventory.",
    );
    if (action === "withdraw") {
      const submissionId = savedSnapshot.originalSubmissionId;
      assertInvariant(submissionId, "Missing original submission");
      if (savedSnapshot.withdrawn)
        return formatOperationSummary(
          savedSnapshot,
          platformSubmission,
          peerSubmissions,
          inspection,
          liveCopy,
        );
      assertInvariant(
        !savedSnapshot.draftSubmissionId && !savedSnapshot.submitted,
        "Refusing to cancel a replacement submission",
      );
      if (platformSubmission?.state === "WAITING_FOR_REVIEW") {
        assertInvariant(
          platformSubmission.id === submissionId &&
            platformSubmission.versionId === savedSnapshot.versionId &&
            (await countMatchingSubmissionItems(submissionId, savedSnapshot.versionId)) === 1 &&
            (await verifyTargetVersionState(savedSnapshot)) === "WAITING_FOR_REVIEW",
          "Original review no longer matches",
        );
        assertInvariant(
          nextPlacementEdit(savedSnapshot.changes, livePlacements) ||
            liveCopy !== savedSnapshot.desiredCopy,
          "No changes require withdrawal",
        );
        recordPendingStep({ kind: "cancel" });
        await sendAscRequest("PATCH", REVIEW_SUBMISSIONS_ENDPOINT + "/" + submissionId, {
          data: { type: "reviewSubmissions", id: submissionId, attributes: { canceled: true } },
        });
      } else
        assertInvariant(
          savedSnapshot.pending?.step.kind === "cancel",
          "Original submission changed outside this workflow",
        );
      for (let attempt = 0; attempt < 20; attempt++) {
        const { platformSubmission: activeSubmission } = await fetchOpenSubmissions(inspection);
        assertInvariant(
          !activeSubmission || activeSubmission.id === submissionId,
          "Unexpected new review",
        );
        if (
          !activeSubmission &&
          EDITABLE_VERSION_STATES.includes(await verifyTargetVersionState(savedSnapshot))
        ) {
          savedSnapshot.withdrawn = true;
          clearPendingStep();
          return refreshLiveSummary();
        }
        await Bun.sleep(3000);
      }
      throw new Error("Cancellation still pending. Inspect status before resuming withdrawal.");
    }
    assertInvariant(
      !savedSnapshot.originalSubmissionId || savedSnapshot.withdrawn,
      "The original review is still pending",
    );
    if (action === "apply") {
      assertInvariant(
        !platformSubmission && !savedSnapshot.draftSubmissionId && !savedSnapshot.submitted,
        "Applying media requires an editable version without a review draft",
      );
      const maxSteps =
        savedSnapshot.changes.initial.length + savedSnapshot.changes.desired.length * 2 + 2;
      for (let stepIndex = 0; stepIndex < maxSteps; stepIndex++) {
        assertInvariant(
          EDITABLE_VERSION_STATES.includes(await verifyTargetVersionState(savedSnapshot)),
          "Version locked during placement changes",
        );
        const beforePlacements = await readActivePlacements(savedSnapshot.localizationId);
        assertInvariant(
          deepEqualJson(
            inventoryFingerprint(beforePlacements),
            inventoryFingerprint(savedSnapshot.currentPlacements),
          ),
          "Placement changed outside this operation",
        );
        const edit = nextPlacementEdit(savedSnapshot.changes, beforePlacements);
        if (!edit) break;
        const operation = buildPlacementEditRequest(edit, savedSnapshot.localizationId);
        recordPendingStep(edit);
        await sendAscRequest(operation.method, operation.path, operation.body);
        const afterPlacements = await readActivePlacements(savedSnapshot.localizationId);
        assertInvariant(
          hasObservedPlacementEdit(beforePlacements, afterPlacements, edit),
          "Placement change is not confirmed. Inspect status and reconcile.",
        );
        savedSnapshot.currentPlacements = afterPlacements;
        clearPendingStep();
      }
      assertInvariant(
        !nextPlacementEdit(savedSnapshot.changes, savedSnapshot.currentPlacements),
        "Placement operation limit reached",
      );
      if (savedSnapshot.currentCopy !== savedSnapshot.desiredCopy) {
        assertInvariant(
          (await fetchPromotionalText(savedSnapshot.localizationId)) === savedSnapshot.currentCopy,
          "Promotional text changed during placement edits",
        );
        recordPendingStep({ kind: "copy" });
        await sendAscRequest(
          "PATCH",
          "/v1/appStoreVersionLocalizations/" + savedSnapshot.localizationId,
          {
            data: {
              type: "appStoreVersionLocalizations",
              id: savedSnapshot.localizationId,
              attributes: { promotionalText: savedSnapshot.desiredCopy },
            },
          },
        );
        assertInvariant(
          (await fetchPromotionalText(savedSnapshot.localizationId)) === savedSnapshot.desiredCopy,
          "Copy update is unconfirmed",
        );
        savedSnapshot.currentCopy = savedSnapshot.desiredCopy;
        clearPendingStep();
      }
      const verifiedResult = await refreshLiveSummary();
      assertInvariant(
        verifiedResult.inventoryMatchesReceipt &&
          verifiedResult.desiredOrderMatches &&
          verifiedResult.copyMatches &&
          verifiedResult.allAssetsReady &&
          !savedSnapshot.pending,
        "Listing verification failed",
      );
      return verifiedResult;
    }
    assertInvariant(
      savedSnapshot.originalSubmissionId && savedSnapshot.withdrawn,
      "Resubmit only supports an authorized same-build replacement",
    );
    assertInvariant(
      !nextPlacementEdit(savedSnapshot.changes, savedSnapshot.currentPlacements) &&
        liveCopy === savedSnapshot.desiredCopy,
      "Apply and verify all changes before resubmitting",
    );
    const verifyQueuedSubmission = async () => {
      const activeSubmission = (await fetchOpenSubmissions(inspection)).platformSubmission;
      assertInvariant(
        activeSubmission &&
          activeSubmission.id === savedSnapshot.draftSubmissionId &&
          activeSubmission.versionId === savedSnapshot.versionId &&
          LOCKED_VERSION_STATES.includes(activeSubmission.state) &&
          (await countMatchingSubmissionItems(activeSubmission.id, savedSnapshot.versionId)) ===
            1 &&
          LOCKED_VERSION_STATES.includes(await verifyTargetVersionState(savedSnapshot)),
        "Submission not yet confirmed. Check status.",
      );
      savedSnapshot.submitted = true;
      clearPendingStep();
      return refreshLiveSummary();
    };
    if (
      savedSnapshot.submitted ||
      (platformSubmission && LOCKED_VERSION_STATES.includes(platformSubmission.state))
    )
      return verifyQueuedSubmission();
    if (!savedSnapshot.draftSubmissionId) {
      assertInvariant(!platformSubmission, "Unexpected review draft. Inspect before continuing.");
      assertInvariant(
        EDITABLE_VERSION_STATES.includes(await verifyTargetVersionState(savedSnapshot)),
        "Version is no longer editable",
      );
      recordPendingStep({ kind: "draft" });
      const { data: createdDraft } = await sendAscRequest("POST", REVIEW_SUBMISSIONS_ENDPOINT, {
        data: {
          type: "reviewSubmissions",
          attributes: { platform: inspection.target.platform },
          relationships: { app: { data: { type: "apps", id: inspection.target.appId } } },
        },
      });
      assertInvariant(
        createdDraft && !Array.isArray(createdDraft) && createdDraft.id,
        "Draft creation is unconfirmed",
      );
      savedSnapshot.draftSubmissionId = createdDraft.id;
      clearPendingStep();
    }
    const draftId = savedSnapshot.draftSubmissionId;
    const liveDraft = (await fetchOpenSubmissions(inspection)).platformSubmission;
    assertInvariant(
      liveDraft?.id === draftId &&
        liveDraft.state === "READY_FOR_REVIEW" &&
        (!liveDraft.versionId || liveDraft.versionId === savedSnapshot.versionId),
      "Draft does not match the intended submission",
    );
    if ((await countMatchingSubmissionItems(draftId, savedSnapshot.versionId)) === 0) {
      assertInvariant(!savedSnapshot.linked, "Previously attached review item was removed");
      recordPendingStep({ kind: "item" });
      await sendAscRequest("POST", "/v1/reviewSubmissionItems", {
        data: {
          type: "reviewSubmissionItems",
          relationships: {
            reviewSubmission: { data: { type: "reviewSubmissions", id: draftId } },
            appStoreVersion: { data: { type: "appStoreVersions", id: savedSnapshot.versionId } },
          },
        },
      });
    }
    assertInvariant(
      (await countMatchingSubmissionItems(draftId, savedSnapshot.versionId)) === 1,
      "Version not linked to the draft",
    );
    if (!savedSnapshot.linked) {
      savedSnapshot.linked = true;
      clearPendingStep();
    }
    const preSubmitSummary = await refreshLiveSummary();
    assertInvariant(
      preSubmitSummary.inventoryMatchesReceipt &&
        preSubmitSummary.copyMatches &&
        preSubmitSummary.allAssetsReady &&
        preSubmitSummary.submission?.id === draftId &&
        preSubmitSummary.submission.state === "READY_FOR_REVIEW" &&
        [...EDITABLE_VERSION_STATES, "READY_FOR_REVIEW"].includes(
          await verifyTargetVersionState(savedSnapshot),
        ) &&
        (await countMatchingSubmissionItems(draftId, savedSnapshot.versionId)) === 1,
      "Draft, media or build changed before submission",
    );
    recordPendingStep({ kind: "submit" });
    await sendAscRequest("PATCH", REVIEW_SUBMISSIONS_ENDPOINT + "/" + draftId, {
      data: { type: "reviewSubmissions", id: draftId, attributes: { submitted: true } },
    });
    return verifyQueuedSubmission();
  } finally {
    if (lockFd !== undefined) {
      closeSync(lockFd);
      unlinkSync(lockFilePath);
    }
  }
}

if (import.meta.main) {
  try {
    console.log(JSON.stringify(await runPublishCommand(Bun.argv.slice(2)), null, 2));
  } catch (error) {
    console.error(error instanceof Error ? error.message : "Publishing failed");
    process.exitCode = 1;
  }
}
