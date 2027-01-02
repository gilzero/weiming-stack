// @file: assets.ts
// @desc: check and stage product page media
import { basename, dirname, extname, resolve } from "node:path";
import {
  fetchAllResources,
  fetchResource,
  sha256Hex,
  uploadLibraryAsset,
  type AscResource,
  type LibraryMediaAttributes,
} from "./asc.ts";
import { fetchLocalizationPlacements } from "./placements.ts";

type PlannedFileEntry = { assetId?: string; path: string; type: string; group: string };
export type Plan = {
  appId: string;
  bundleId: string;
  platform: "IOS" | "MAC_OS";
  version: string;
  build: string;
  locale: string;
  files: PlannedFileEntry[];
  promotionalText?: string;
  removePlacementIds?: string[];
};
type MediaSpecification = {
  specId: string;
  dimensions: { minWidth: number; maxWidth: number; minHeight: number; maxHeight: number };
  fileExtensions: string[];
  maxFileSize: number;
  aspectRatio?: string;
  frameRates?: { minFps: number; maxFps: number }[];
};
type AssetLibraryRules = {
  features: {
    featureId: string;
    placementPolicies: {
      placementType: string;
      groupLimits: { groupIds: string[]; maxCount: number }[];
    }[];
  }[];
  placementTypes: {
    placementTypeId: string;
    acceptsAssetCategories: string[];
    specMappings: { placementGroupId: string; specs: string[] }[];
  }[];
  imageSpecs: MediaSpecification[];
  videoSpecs: MediaSpecification[];
};
type ProbedStream = {
  codec_type: string;
  codec_name: string;
  width: number;
  height: number;
  duration: string;
  avg_frame_rate: string;
  pix_fmt: string;
};

export const PREVIEW_DURATION_RANGE_SECONDS = { min: 15, max: 30 } as const;
const MAX_PREVIEW_FPS = 30.01;
const SUPPORTED_PLACEMENT_TYPES = [
  "APP_SCREENSHOT",
  "APP_PREVIEW",
  "PRODUCT_PAGE_HEADER_ASSET",
  "APP_STORE_SEARCH_RESULTS_ASSET",
];

function probeMediaFile(filePath: string) {
  const probeProcess = Bun.spawnSync(
    [
      "ffprobe",
      "-v",
      "error",
      "-protocol_whitelist",
      "file",
      "-show_streams",
      "-of",
      "json",
      filePath,
    ],
    {
      stdout: "pipe",
      stderr: "pipe",
    },
  );
  if (probeProcess.exitCode !== 0) throw new Error("Cannot probe " + filePath);
  const probeOutput = JSON.parse(probeProcess.stdout.toString()) as { streams: ProbedStream[] };
  const videoStreams = probeOutput.streams.filter((stream) => stream.codec_type === "video");
  const primaryVideo = videoStreams[0];
  if (videoStreams.length !== 1 || !primaryVideo?.width || !primaryVideo.height)
    throw new Error("Expected one image or video stream: " + filePath);
  const [fpsNumerator, fpsDenominator] = primaryVideo.avg_frame_rate.split("/").map(Number);
  return {
    width: primaryVideo.width,
    height: primaryVideo.height,
    codec: primaryVideo.codec_name,
    pixels: primaryVideo.pix_fmt,
    fps: Number(fpsNumerator) / Number(fpsDenominator),
    seconds: Number(primaryVideo.duration),
    hasAudio: probeOutput.streams.some((stream) => stream.codec_type === "audio"),
  };
}

async function inspectLocalFile(
  fileEntry: PlannedFileEntry,
  planDirectory: string,
  plan: Plan,
  rules?: AssetLibraryRules,
) {
  const { group, type } = fileEntry;
  const resolvedPath = resolve(planDirectory, fileEntry.path);
  const extension = extname(resolvedPath).toLowerCase();
  const isMovie = type === "APP_PREVIEW";
  const isCreativeAsset = SUPPORTED_PLACEMENT_TYPES.slice(2).includes(type);
  const category = isCreativeAsset ? "CREATIVE_ASSETS" : "APP_SCREENSHOTS_AND_PREVIEWS";
  if (
    !SUPPORTED_PLACEMENT_TYPES.includes(type) ||
    !group ||
    !(isMovie ? [".mp4", ".mov", ".m4v"] : [".png", ".jpg", ".jpeg"]).includes(extension)
  )
    throw new Error("Unsupported placement or extension: " + fileEntry.path);
  if (
    plan.platform === "MAC_OS"
      ? group !== "MAC_PROFILE" || isCreativeAsset
      : isCreativeAsset
        ? group !== "DEFAULT_PROFILE"
        : !/^IP(HONE|AD)_/.test(group)
  )
    throw new Error("Placement group does not match platform: " + group);
  if (
    fileEntry.assetId !== undefined &&
    (typeof fileEntry.assetId !== "string" || !fileEntry.assetId.trim())
  )
    throw new Error("Invalid asset ID for " + fileEntry.path);
  const mediaInfo = probeMediaFile(resolvedPath);
  if (
    isMovie &&
    !(
      mediaInfo.seconds >= PREVIEW_DURATION_RANGE_SECONDS.min &&
      mediaInfo.seconds <= PREVIEW_DURATION_RANGE_SECONDS.max &&
      mediaInfo.fps > 0 &&
      mediaInfo.fps <= MAX_PREVIEW_FPS &&
      mediaInfo.hasAudio &&
      mediaInfo.codec === "h264"
    )
  )
    throw new Error(
      "Expected a 15–30s H.264 preview at up to 30 fps with an audio track: " + resolvedPath,
    );
  if (
    !isMovie &&
    (!["png", "mjpeg"].includes(mediaInfo.codec) ||
      /^(rgba|argb|bgra|abgr|yuva|ya|pal8)/.test(mediaInfo.pixels))
  )
    throw new Error("Use an opaque RGB PNG or JPEG: " + resolvedPath);
  const byteSize = Bun.file(resolvedPath).size;
  const placementRule = rules?.placementTypes.find((entry) => entry.placementTypeId === type);
  const allowedSpecIds = placementRule?.specMappings.find(
    (mapping) => mapping.placementGroupId === group,
  )?.specs;
  const matchingSpecIds = (isMovie ? rules?.videoSpecs : rules?.imageSpecs)
    ?.filter((spec) => {
      const bounds = spec.dimensions;
      if (
        spec.aspectRatio &&
        (bounds.minWidth !== bounds.maxWidth || bounds.minHeight !== bounds.maxHeight)
      ) {
        const [aspectWidth, aspectHeight] = spec.aspectRatio.split(":").map(Number);
        if (
          !aspectWidth ||
          !aspectHeight ||
          Math.abs((mediaInfo.width * aspectHeight) / aspectWidth - mediaInfo.height) > 1
        )
          return false;
      }
      return (
        allowedSpecIds?.includes(spec.specId) &&
        spec.fileExtensions.includes(extension) &&
        byteSize <= spec.maxFileSize &&
        mediaInfo.width >= bounds.minWidth &&
        mediaInfo.width <= bounds.maxWidth &&
        mediaInfo.height >= bounds.minHeight &&
        mediaInfo.height <= bounds.maxHeight &&
        (!isMovie ||
          !spec.frameRates ||
          spec.frameRates.some(
            (rate) => mediaInfo.fps >= rate.minFps - 0.01 && mediaInfo.fps <= rate.maxFps + 0.01,
          ))
      );
    })
    .map((spec) => spec.specId);
  if (
    rules &&
    (!matchingSpecIds?.length || !placementRule?.acceptsAssetCategories.includes(category))
  )
    throw new Error("Placement specifications do not match " + fileEntry.path + " for " + group);
  const contentHash = sha256Hex(await Bun.file(resolvedPath).bytes());
  const safeStem = basename(resolvedPath, extname(resolvedPath))
    .replace(/[^A-Za-z0-9_-]/g, "-")
    .slice(0, 45);
  return {
    path: resolvedPath,
    assetId: fileEntry.assetId,
    hash: contentHash,
    size: byteSize,
    category,
    name: safeStem + "-" + contentHash.slice(0, 16) + extension,
    group,
    type,
    matches: matchingSpecIds,
    movie: isMovie,
    width: mediaInfo.width,
    height: mediaInfo.height,
    seconds: isMovie ? mediaInfo.seconds : undefined,
  };
}

export async function runAssetsCommand(args: string[]) {
  const [mode, planPath, extraArg, ...remainingArgs] = args;
  if (
    !mode ||
    !planPath ||
    !["check", "inspect", "upload"].includes(mode) ||
    remainingArgs.length ||
    (mode === "inspect" && extraArg)
  )
    throw new Error("Usage: assets.ts check PLAN [REF.json] | inspect PLAN | upload PLAN APP_ID");
  const planDirectory = dirname(resolve(planPath));
  const plan = (await Bun.file(planPath).json()) as Plan;
  if (
    !plan ||
    !["IOS", "MAC_OS"].includes(plan.platform) ||
    !Array.isArray(plan.files) ||
    !plan.files.length
  )
    throw new Error("Expected platform IOS or MAC_OS and at least one media file");
  if (
    plan.files.some(
      (entry) =>
        !entry ||
        ![entry.path, entry.type, entry.group].every(
          (field) => typeof field === "string" && field.trim().length > 0,
        ),
    )
  )
    throw new Error("Every media file needs a path, type and group");
  if (
    plan.removePlacementIds !== undefined &&
    (!Array.isArray(plan.removePlacementIds) ||
      plan.removePlacementIds.some((id) => typeof id !== "string" || !id.trim()) ||
      new Set(plan.removePlacementIds).size !== plan.removePlacementIds.length)
  )
    throw new Error("Specify unique placement IDs to remove");
  const { platform, appId, bundleId, version, build, locale } = plan;
  if (
    mode !== "check" &&
    (![appId, bundleId, version, build, locale].every(
      (value) => typeof value === "string" && value.trim().length,
    ) ||
      !/^\d+$/.test(appId))
  )
    throw new Error("Provide exact string target values");
  if (mode === "upload" && extraArg !== appId)
    throw new Error("Supply the intended app ID as the last argument");
  let promotionalCopy: string | undefined;
  if (plan.promotionalText) {
    promotionalCopy = (await Bun.file(resolve(planDirectory, plan.promotionalText)).text()).trim();
    if (!promotionalCopy || Array.from(promotionalCopy).length > 170)
      throw new Error("Promotional text must contain 1–170 characters");
  }
  const referencePayload =
    mode === "check"
      ? extraArg
        ? ((await Bun.file(extraArg).json()) as
            | AscResource<AssetLibraryRules>[]
            | { data?: AscResource<AssetLibraryRules>[] })
        : undefined
      : await fetchAllResources<AssetLibraryRules>("/v1/appAssetLibraryRefData");
  const rules: AssetLibraryRules | undefined = (
    Array.isArray(referencePayload) ? referencePayload[0] : referencePayload?.data?.[0]
  )?.attributes;
  if ((extraArg || mode !== "check") && !rules) throw new Error("Missing Apple reference data");
  const checkedFiles: Awaited<ReturnType<typeof inspectLocalFile>>[] = [];
  const placementPolicies = rules?.features.find(
    (feature) => feature.featureId === "APP_STORE_VERSIONS",
  )?.placementPolicies;
  for (const fileEntry of plan.files) {
    const inspectedFile = await inspectLocalFile(fileEntry, planDirectory, plan, rules);
    const sameGroupFiles = checkedFiles.filter(
      (existing) => existing.type === fileEntry.type && existing.group === fileEntry.group,
    );
    const groupLimit = placementPolicies
      ?.find((policy) => policy.placementType === fileEntry.type)
      ?.groupLimits.find((limitRule) => limitRule.groupIds.includes(fileEntry.group))?.maxCount;
    if (rules && groupLimit === undefined)
      throw new Error("No placement policy for " + fileEntry.group);
    const effectiveLimit =
      groupLimit ??
      (inspectedFile.movie ? 3 : inspectedFile.type === "APP_SCREENSHOT" ? 10 : 1);
    if (sameGroupFiles.length >= effectiveLimit)
      throw new Error("Too many assets in " + fileEntry.group);
    if (sameGroupFiles.some((existing) => existing.hash === inspectedFile.hash))
      throw new Error("Duplicate in " + fileEntry.group + ": " + fileEntry.path);
    checkedFiles.push(inspectedFile);
  }
  const target = { appId, bundleId, platform, version, build, locale };
  const localReport = {
    target,
    checkedAgainstReference: Boolean(rules),
    promotionalCharacters:
      promotionalCopy === undefined ? undefined : Array.from(promotionalCopy).length,
    files: checkedFiles,
  };
  if (mode === "check") return localReport;
  const appResource = await fetchResource("/v1/apps/" + appId);
  if (appResource.attributes.bundleId !== bundleId)
    throw new Error("Bundle ID does not match app ID");
  const matchingVersions = (
    await fetchAllResources(
      "/v1/apps/" + appId + "/appStoreVersions?filter[platform]=" + platform + "&limit=200",
    )
  ).filter(
    (candidate) =>
      candidate.attributes.versionString === version && candidate.attributes.platform === platform,
  );
  const appVersion = matchingVersions[0];
  if (matchingVersions.length !== 1 || !appVersion)
    throw new Error("Expected exactly one matching app version");
  const versionEndpoint = "/v1/appStoreVersions/" + appVersion.id;
  const attachedBuild = await fetchResource(versionEndpoint + "/build");
  if (
    attachedBuild.attributes.version !== build ||
    attachedBuild.attributes.processingState !== "VALID"
  )
    throw new Error("Unexpected attached build or processing state");
  const matchingLocalizations = (
    await fetchAllResources(versionEndpoint + "/appStoreVersionLocalizations")
  ).filter((candidate) => candidate.attributes.locale === locale);
  const versionLocalization = matchingLocalizations[0];
  if (!versionLocalization || matchingLocalizations.length !== 1)
    throw new Error("Expected one existing version localization");
  const assetLibrary = await fetchResource("/v1/apps/" + appId + "/assetLibrary");
  const inventory = await fetchLocalizationPlacements(versionLocalization.id);
  const libraryAssets = (
    await Promise.all(
      ["images", "videos"].map((collection) =>
        fetchAllResources<LibraryMediaAttributes>(
          "/v1/appAssetLibraries/" + assetLibrary.id + "/" + collection + "?limit=200",
        ),
      ),
    )
  ).flat();

  // Resolve every pin, mismatch and blocked reservation before the first POST.
  const resolveLibraryAsset = (
    checkedFile: (typeof checkedFiles)[number],
  ): AscResource<LibraryMediaAttributes> | undefined => {
    const mediaKind = checkedFile.movie ? "Videos" : "Images";
    const candidates = libraryAssets.filter(
      (candidate) =>
        (checkedFile.assetId
          ? candidate.id === checkedFile.assetId
          : candidate.attributes.fileName === checkedFile.name) &&
        candidate.attributes.state !== "ARCHIVED",
    );
    const matchedAsset = candidates[0];
    if (checkedFile.assetId && !matchedAsset)
      throw new Error("Pinned asset missing from this library: " + checkedFile.assetId);
    if (
      candidates.length > 1 ||
      (matchedAsset &&
        (matchedAsset.type !== "appAssetLibrary" + mediaKind ||
          matchedAsset.attributes.fileSize !== checkedFile.size ||
          (matchedAsset.attributes.specId &&
            !checkedFile.matches?.includes(matchedAsset.attributes.specId)) ||
          matchedAsset.attributes.category !== checkedFile.category))
    )
      throw new Error("Ambiguous library match for " + checkedFile.name);
    if (
      mode === "upload" &&
      matchedAsset &&
      ["FAILED", "REJECTED", "AWAITING_UPLOAD"].includes(matchedAsset.attributes.state)
    )
      throw new Error(
        "Inspect " +
          checkedFile.name +
          " in state " +
          matchedAsset.attributes.state +
          " before retrying",
      );
    return matchedAsset;
  };
  const preflightMatches = checkedFiles.map(resolveLibraryAsset);
  const staged = [];
  for (const [index, checkedFile] of checkedFiles.entries()) {
    const mediaKind = checkedFile.movie ? "Videos" : "Images";
    let libraryAsset = preflightMatches[index] ?? resolveLibraryAsset(checkedFile);
    if (!libraryAsset && mode === "upload") {
      const uploadedId = await uploadLibraryAsset(assetLibrary, mediaKind, checkedFile);
      libraryAsset = await fetchResource<LibraryMediaAttributes>(
        "/v1/appAssetLibrary" + mediaKind + "/" + uploadedId,
      );
      libraryAssets.push(libraryAsset);
    }
    const assetState = libraryAsset?.attributes.state ?? "MISSING";
    const isCompatible =
      !!libraryAsset?.attributes.specId &&
      checkedFile.matches?.includes(libraryAsset.attributes.specId);
    const isReady =
      !!isCompatible &&
      [
        "PREPARE_FOR_SUBMISSION",
        "APPROVED",
        "READY_FOR_REVIEW",
        "WAITING_FOR_REVIEW",
        "IN_REVIEW",
        "ACCEPTED",
      ].includes(assetState);
    const placementIndex = inventory
      .filter(
        (placement) =>
          placement.group === checkedFile.group && placement.type === checkedFile.type,
      )
      .findIndex(
        (placement) =>
          libraryAsset &&
          placement.asset &&
          !Array.isArray(placement.asset) &&
          placement.asset.id === libraryAsset.id,
      );
    staged.push({
      hash: checkedFile.hash,
      limit: placementPolicies
        ?.find((policy) => policy.placementType === checkedFile.type)
        ?.groupLimits.find((limitRule) => limitRule.groupIds.includes(checkedFile.group))?.maxCount,
      name: libraryAsset?.attributes.fileName ?? checkedFile.name,
      group: checkedFile.group,
      placementType: checkedFile.type,
      id: libraryAsset?.id,
      resource: libraryAsset?.type,
      state: assetState,
      compatible: isCompatible,
      ready: isReady,
      position: placementIndex < 0 ? null : placementIndex + 1,
    });
    if (mode === "upload" && ["FAILED", "REJECTED", "AWAITING_UPLOAD"].includes(assetState))
      throw new Error("Inspect " + checkedFile.name + " in state " + assetState + " before retrying");
  }
  return {
    target,
    removePlacementIds: plan.removePlacementIds ?? [],
    promotionalText: promotionalCopy,
    versionId: appVersion.id,
    versionState: appVersion.attributes.appVersionState,
    releaseType: appVersion.attributes.releaseType,
    buildId: attachedBuild.id,
    localizationId: versionLocalization.id,
    promotionalTextMatches:
      promotionalCopy === undefined
        ? undefined
        : versionLocalization.attributes.promotionalText === promotionalCopy,
    inventory,
    staged,
  };
}

export async function inspectListingPlan(planPath: string) {
  const result = await runAssetsCommand(["inspect", planPath]);
  if (!("staged" in result)) throw new Error("Missing inspection data");
  return result;
}

if (import.meta.main) {
  try {
    console.log(JSON.stringify(await runAssetsCommand(Bun.argv.slice(2)), null, 2));
  } catch (error) {
    console.error(error instanceof Error ? error.message : "Media operation failed");
    process.exitCode = 1;
  }
}
