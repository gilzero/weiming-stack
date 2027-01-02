#!/usr/bin/env python3
# @file: audit_scan.py
# @desc: flag outdated Apple AR code
"""List AR code in a project that is deprecated, unguarded or missing a required key. Read-only.

Usage: audit_scan.py PROJECT_DIR [--platform ios|visionos] [--sources DIR ...] [--plist FILE] [--json]

Findings come in three levels:
  FIX    deprecated API; the current SDK warns on it and names a replacement
  CHECK  a pattern that is often wrong; read the code before changing it
  NOTE   context worth knowing; no change implied

Matches are textual, so a finding is a lead to read, not a verdict. Confirm each replacement with
sdk_lookup.py before editing. Exit status: 0 when the scan ran (with or without findings), 2 on a usage error.
"""
import argparse
import json
import plistlib
import re
import sys
from pathlib import Path

SOURCE_SUFFIXES = {".swift", ".m", ".mm", ".h"}
CONFIG_NAMES = {"project.yml", "project.pbxproj", "Package.swift"}
CONFIG_SUFFIXES = {".plist", ".entitlements", ".xcconfig"}
SKIPPED_DIRS = {".git", ".build", "build", "DerivedData", "Pods", "Carthage", "node_modules", ".swiftpm", "vendor"}
MAX_LOCATIONS = 8

# (id, level, pattern, advice)
LINE_RULES = [
    ("hit-test", "FIX", r"\bhitTest\s*\([^)\n]*\btypes\s*:|\bARHitTestResult\b",
     ("Hit-testing is deprecated since iOS 14. Raycast instead: ARView.raycast(from:allowing:alignment:), "
     "ARSession.raycast(_:), or trackedRaycast for a result that refines over time.")),
    ("plane-extent", "FIX", r"\b\w*[Pp]lane\w*\.extent\b",
     "ARPlaneAnchor.extent is deprecated since iOS 16. Use planeExtent (width, height, rotationOnYAxis)."),
    ("orientation-camera-math", "FIX",
     r"\b(?:displayTransform|projectionMatrix|viewMatrix)\s*\(\s*for\s*:|\b(?:un)?projectPoint\s*\([^)\n]*\borientation\s*:",
     ("The UIInterfaceOrientation variants are deprecated in iOS 27. Use the viewRotationAngle variants with "
     "ARSession.viewRotationAngle, which stays correct as the window resizes and rotates. The replacements "
     "need iOS 27, so keep the old call behind #available while the app supports earlier systems.")),
    ("legacy-reference-object", "FIX",
     r"\bARObjectScanningConfiguration\b|\bcreateReferenceObject\s*\(|\breferenceObjects\s*\(\s*inGroupNamed\s*:",
     ("The .arobject scanning workflow is deprecated in iOS 27 in favor of the .referenceobject format. "
     "Only the new format works with trackingObjects, and one session cannot mix the two. The new format "
     "needs iOS 27.")),
    ("combine-loaders", "FIX", r"\bload(?:Model|Anchor|BodyTracked)?Async\s*\(|\bLoadRequest\s*<",
     ("Combine-based RealityKit loading is deprecated since iOS 18. Use the async initializers, such as "
     "try await Entity(named:in:) and try await ModelEntity(named:in:). Those need iOS 18, so an app that supports "
     "iOS 17 keeps the old loader behind #available.")),
    ("visionos-classification", "FIX",
     r"\bMeshAnchor\.MeshClassification\b|\bPlaneAnchor\.Classification\b|\bgeometries\s*\(\s*of\s*:",
     "Deprecated in visionOS 26. Use SurfaceClassification, surfaceClassification and geometries(classifiedAs:)."),
    ("visionos-object-tracking-rate", "FIX", r"\b(?:stationary|moving)ObjectTrackingRate\b",
     "Deprecated in visionOS 27. Use ReferenceObject.Configuration.highFrameRateTrackingEnabled."),
    ("sync-load", "CHECK",
     (r"\b(?:Entity|ModelEntity|AnchorEntity|BodyTrackedEntity)\.load(?:Model|Anchor|BodyTracked)?\s*\("
     r"|\b(?:TextureResource|EnvironmentResource|AudioFileResource)\.load\s*\("),
     ("Synchronous loading blocks the main actor and is marked noasync. Load with the async initializers "
     "off the first frame, and show a placeholder meanwhile.")),
    ("scenekit-ar", "CHECK", r"\bARSCNView\b|\bARSKView\b",
     ("SceneKit and SpriteKit AR views get no new features and do not exist as AR renderers on visionOS. "
     "New work belongs in RealityKit; plan a migration for code that must keep evolving.")),
    ("debug-visuals", "CHECK",
     r"\.show(?:FeaturePoints|WorldOrigin|AnchorOrigins|AnchorGeometry|SceneUnderstanding|Physics|Statistics)\b",
     "Debug visualization. Make sure it is compiled out of release builds (#if DEBUG)."),
]

# (id, level, file must match, project must also match somewhere, advice)
GATE_RULES = [
    ("ungated-scene-reconstruction", "CHECK", r"\.sceneReconstruction\s*=", r"supportsSceneReconstruction",
     ("Scene reconstruction needs LiDAR. Gate it with ARWorldTrackingConfiguration.supportsSceneReconstruction(_:) "
     "and keep a plane-based fallback.")),
    ("ungated-frame-semantics", "CHECK", r"\bframeSemantics\b", r"supportsFrameSemantics",
     ("Frame semantics vary by device. Gate each with supportsFrameSemantics(_:) before inserting it; an "
     "unsupported option raises an exception at run time.")),
    ("ungated-face-tracking", "CHECK", r"\bARFaceTrackingConfiguration\s*\(", r"ARFaceTrackingConfiguration\.isSupported",
     "Check ARFaceTrackingConfiguration.isSupported. From iOS 14, devices with an Apple Neural Engine can track faces without TrueDepth."),
    ("ungated-room-capture", "CHECK", r"\bRoomCapture(?:Session|View)\s*\(", r"RoomCaptureSession\s*\.\s*isSupported",
     "Room capture needs LiDAR. Check RoomCaptureSession.isSupported before creating the scanner and offer a fallback."),
    ("ungated-body-tracking", "CHECK", r"\bARBodyTrackingConfiguration\s*\(", r"ARBodyTrackingConfiguration\.isSupported",
     "Body tracking is not on every device. Check ARBodyTrackingConfiguration.isSupported."),
    ("ungated-geo-tracking", "CHECK", r"\bARGeoTrackingConfiguration\s*\(", r"checkAvailability",
     ("Geotracking works only on supported devices in covered locations. Check isSupported, then "
     "checkAvailability, and handle the unavailable case in the UI.")),
    ("ungated-user-face-tracking", "CHECK", r"\buserFaceTrackingEnabled\s*=", r"supportsUserFaceTracking",
     "Simultaneous front and back camera tracking is device-dependent. Check supportsUserFaceTracking."),
]

# (id, level, sources must match, configuration must contain, advice)
KEY_RULES = [
    ("missing-camera-usage", "FIX",
     r"\b(?:ARSession|ARView|ARSCNView|ARCoachingOverlayView|RealityViewCameraContent|ObjectCaptureSession|RoomCaptureView|RoomCaptureSession)\b(?!\s*\.\s*isSupported\b)",
     r"NSCameraUsageDescription",
     ("NSCameraUsageDescription is missing. iOS ends the app the first time an AR session asks for the camera "
     "without it. Say what the camera is for in the user's terms.")),
    ("missing-location-usage", "FIX", r"\bARGeoTrackingConfiguration\b|\bARGeoAnchor\b",
     r"NSLocation(?:WhenInUse|AlwaysAndWhenInUse)UsageDescription",
     "Geotracking needs location permission, so the app needs a location usage description."),
    ("missing-hands-usage", "FIX", r"\bHandTrackingProvider\b|\.handTracking\b",
     r"NSHandsTrackingUsageDescription",
     "Hand tracking on visionOS needs NSHandsTrackingUsageDescription, or authorization is denied."),
    ("missing-accessory-usage", "FIX", r"\bAccessoryTrackingProvider\b|\.accessoryTracking\b",
     r"NSAccessoryTrackingUsageDescription",
     "Explain why the app tracks spatial accessories in NSAccessoryTrackingUsageDescription."),
    ("missing-main-camera-usage", "FIX", r"\bCameraFrameProvider\b",
     r"NSMainCameraUsageDescription",
     "Main camera access needs NSMainCameraUsageDescription. Verify enterprise access separately."),
    ("missing-world-sensing-usage", "FIX",
     r"\b(?:PlaneDetection|SceneReconstruction|ImageTracking|ObjectTracking|RoomTracking|EnvironmentLightEstimation)Provider\b|\.worldSensing\b",
     r"NSWorldSensingUsageDescription",
     "World-sensing data providers on visionOS need NSWorldSensingUsageDescription, or authorization is denied."),
]

# (id, level, sources must match, sources must also match, advice)
PRESENCE_RULES = [
    ("no-coaching", "CHECK", r"\bARWorldTrackingConfiguration\b|\bSpatialTrackingSession\b|\.spatialTracking\b", r"\bARCoachingOverlayView\b",
     ("No coaching overlay found. People need guidance while tracking initializes or relocalizes; "
     "ARCoachingOverlayView gives the system-standard prompts, or supply an equivalent.")),
    ("no-session-pause", "CHECK", r"\b(?:session|captureSession|tracking)\.run\s*\(", r"\b(?:session|captureSession|tracking)\.(?:pause|stop)\s*\(",
     "No session shutdown found. Pause ARSession or stop the capture or tracking session when the screen closes."),
    ("no-interruption-handling", "CHECK", r"\bARSessionDelegate\b|\bsession\.run\s*\(|\.session\.run\s*\(",
     r"sessionWasInterrupted|cameraDidChangeTrackingState|didFailWithError|sessionShouldAttemptRelocalization",
     ("No handling of tracking-state changes, interruptions or session failures found. A session that is "
     "interrupted or fails with no message leaves people looking at frozen or drifting content.")),
]

# (id, level, name of the enclosing function, pattern inside it, advice)
SCOPE_RULES = [
    ("session-run-in-update", "CHECK", r"updateUIView(?:Controller)?", r"\bsession\.run\s*\(|\bsession\.pause\s*\(",
     ("SwiftUI calls this function after every state change, so the session restarts whenever any observed value "
     "changes, and reset options move or drop placed content. Run the session once, and again only when the configuration differs.")),
]

# (id, level, closure passed to a scene subscription, advice)
CAPTURE_RULE = ("strong-self-in-scene-subscription", "CHECK",
                re.compile(r"\.subscribe\s*\(\s*to\s*:[^{]*\{(?P<head>[^\n]*)\n(?P<body>(?:.*\n){0,6})"),
                ("The scene keeps this closure, and the closure keeps self. If self also stores the subscription, neither is "
                "released and the AR session can keep running after the screen closes. Capture self weakly and pause the session on dismantle."))

CAPABILITY_RULE = ("arkit-required-capability", "NOTE", r"UIRequiredDeviceCapabilities[\s\S]{0,400}?\barkit\b",
                   ("UIRequiredDeviceCapabilities includes arkit. That hides the app from devices without ARKit, "
                   "which is right only when AR is the app's core function."))


def project_files(root):
    for path in sorted(root.rglob("*")):
        if not path.is_file() or any(part in SKIPPED_DIRS or part.endswith(".xcframework") for part in path.relative_to(root).parts):
            continue
        if path.suffix in SOURCE_SUFFIXES:
            yield "source", path
        elif path.name in CONFIG_NAMES or path.suffix in CONFIG_SUFFIXES:
            yield "config", path


def function_bodies(text, name_pattern):
    """Yield (first line number, body) for each Swift function whose name matches, by counting braces."""
    for match in re.finditer(r"\bfunc\s+(?:" + name_pattern + r")\s*\(", text):
        start = text.find("{", match.end())
        if start < 0:
            continue
        depth = 0
        for index in range(start, len(text)):
            depth += {"{": 1, "}": -1}.get(text[index], 0)
            if depth == 0:
                yield text.count("\n", 0, start) + 1, text[start:index]
                break


def strip_comment(line):
    # A comment that mentions an old API is not a use of it.
    return re.sub(r"//.*$", "", line)


def detected_platform(configuration, sources):
    platforms = set()
    for value in re.findall(r"(?im)\b(?:platform|SDKROOT|SUPPORTED_PLATFORMS)\s*[:=]\s*([^;\n}]+)", configuration):
        if re.search(r"(?i)\b(?:ios|iphoneos|iphonesimulator)\b", value):
            platforms.add("ios")
        if re.search(r"(?i)\b(?:visionos|xros|xrsimulator)\b", value):
            platforms.add("visionos")
    if not platforms:
        if re.search(r"\b(?:ARKitSession|ImmersiveSpace|WorldTrackingProvider|PlaneDetectionProvider|HandTrackingProvider"
                     r"|AccessoryTrackingProvider|CameraFrameProvider)\b", sources):
            platforms.add("visionos")
        if re.search(r"\b(?:ARSession|ARView|ARWorldTrackingConfiguration|RoomCaptureView|RoomCaptureSession|RealityViewCameraContent)\b"
                     r"|\.camera\s*=\s*\.spatialTracking\b", sources):
            platforms.add("ios")
    return platforms


def platform_source(text, platform):
    """Preserve line numbers and leave unfamiliar conditional expressions visible."""
    lines = []
    active = True
    stack = []
    for line in text.splitlines():
        directive = re.match(r"^\s*#(if|elseif|else|endif)\b(.*)", line)
        if directive:
            kind, expression = directive.groups()
            if kind == "if":
                stack.append((active, False))
            if stack:
                parent, taken = stack[-1]
                if kind == "endif":
                    active = stack.pop()[0]
                elif kind == "else":
                    active = parent and not taken
                else:
                    match = re.fullmatch(r"(!?)\s*os\((iOS|visionOS)\)", expression.strip())
                    matches = match and ((match[2].lower() == platform) != bool(match[1]))
                    active = parent and not taken and (not match or matches)
                    stack[-1] = (parent, taken or bool(matches))
        lines.append(line if active else "")
    return "\n".join(lines)


def scan(root, platform=None, source_paths=(), plist=None):
    sources, configuration = {}, {}
    info = None
    for kind, path in project_files(root):
        if kind == "source" and source_paths and not any(path == base or base in path.parents for base in source_paths):
            continue
        if kind == "config" and plist:
            continue
        try:
            data = path.read_bytes()
            text = str(plistlib.loads(data)) if data.startswith(b"bplist") else data.decode(errors="replace")
        except OSError as error:
            print(f"skipped {path}: {error}", file=sys.stderr)
            continue
        if kind == "source":
            text = re.sub(r"/\*.*?\*/|//[^\n]*", lambda m: "\n" * m[0].count("\n"), text, flags=re.DOTALL)
        (sources if kind == "source" else configuration)[path.relative_to(root).as_posix()] = text
    if plist:
        info = plistlib.loads(plist.read_bytes())
        if not isinstance(info, dict):
            raise plistlib.InvalidFileException("Expected an Info.plist dictionary")
        # Built plists identify their target even when the source is shared.
        target = info.get("DTPlatformName") or info.get("CFBundleSupportedPlatforms")
        if target and not platform:
            inferred = detected_platform(f"SUPPORTED_PLATFORMS = {target}", "")
            if len(inferred) == 1:
                platform = inferred.pop()
        configuration[str(plist)] = str(info)
    settings = "\n".join(configuration.values())
    platforms = {platform} if platform else detected_platform(settings, "\n".join(sources.values()))
    if len(platforms) == 2:
        reports = [scan_target(sources, configuration, name, ambiguous=True) for name in sorted(platforms)]
        return {"sources": len(sources), "configuration": len(configuration),
                "frameworks": sorted(set().union(*(row["frameworks"] for row in reports))),
                "findings": [finding for row in reports for finding in row["findings"]]}
    multiple = (sum(name.lower().endswith(".plist") for name in configuration) > 1
                or settings.count("isa = PBXNativeTarget;") > 1
                or len(re.findall(r"(?m)^\s*platform:\s*\w+", settings)) > 1)
    return scan_target(sources, configuration, next(iter(platforms), None), ambiguous=multiple,
                       built_info=info)


def scan_target(sources, configuration, platform, ambiguous, built_info=None):
    if platform:
        sources = {name: platform_source(text, platform) for name, text in sources.items()}
    all_sources = "\n".join(sources.values())
    all_configuration = "\n".join(configuration.values())
    findings = []

    def first_lines(pattern):
        compiled = re.compile(pattern)
        locations = []
        for name, text in sources.items():
            # A capability list may span lines. Report each matching start line once.
            offset, number = 0, 1
            for match in compiled.finditer(text):
                number += text.count("\n", offset, match.start())
                offset = match.start()
                location = f"{name}:{number}"
                if not locations or locations[-1] != location:
                    locations.append(location)
        return locations

    for rule, level, pattern, advice in LINE_RULES:
        locations = first_lines(pattern)
        if locations:
            findings.append({"id": rule, "level": level, "advice": advice, "locations": locations})

    for rule, level, pattern, gate, advice in GATE_RULES:
        if re.search(gate, all_sources):
            continue
        locations = first_lines(pattern)
        if locations:
            findings.append({"id": rule, "level": level, "advice": advice, "locations": locations})

    for rule, level, pattern, key, advice in KEY_RULES:
        if platform == "visionos":
            if rule in ("missing-camera-usage", "missing-location-usage"):
                continue
            if rule == "missing-world-sensing-usage":
                pattern += r"|tracking\s*:\s*\[[^\]]*\.(?:plane|image|object)\b"
            if rule == "missing-hands-usage":
                pattern += r"|tracking\s*:\s*\[[^\]]*\.hand\b"
            if rule == "missing-accessory-usage":
                pattern += r"|tracking\s*:\s*\[[^\]]*\.accessory\b"
        if platform == "ios":
            if rule not in ("missing-camera-usage", "missing-location-usage"):
                continue
            if rule == "missing-camera-usage":
                pattern += r"|\bSpatialTrackingSession\b|\.spatialTracking\b"
        if built_info is not None:
            if any(re.fullmatch(key, name) and isinstance(value, str) and value.strip()
                   for name, value in built_info.items()):
                continue
        elif not ambiguous and re.search(key, all_configuration):
            continue
        locations = first_lines(pattern)
        if not locations:
            continue
        if not configuration or ambiguous:
            level = "NOTE"
            advice = f"Confirm {key} for this target. Use --platform, --sources and --plist to isolate its files."
        findings.append({"id": rule, "level": level, "advice": advice, "locations": locations[:1]})

    for rule, level, pattern, companion, advice in PRESENCE_RULES:
        if rule == "no-coaching" and platform != "ios":
            continue
        if rule == "no-interruption-handling" and (platform == "visionos" or not re.search(
                r"\b(?:ARSessionDelegate|ARSession|ARView|ARSCNView|ARWorldTrackingConfiguration)\b", all_sources)):
            continue
        if re.search(companion, all_sources):
            continue
        locations = first_lines(pattern)
        if locations:
            findings.append({"id": rule, "level": level, "advice": advice, "locations": locations})

    for rule, level, function_name, pattern, advice in SCOPE_RULES:
        locations = [f"{name}:{first + offset}" for name, text in sources.items()
                     for first, body in function_bodies(text, function_name)
                     for offset, line in enumerate(body.splitlines()) if re.search(pattern, strip_comment(line))]
        if locations:
            findings.append({"id": rule, "level": level, "advice": advice, "locations": locations})

    rule, level, closure, advice = CAPTURE_RULE
    locations = [f"{name}:{text.count(chr(10), 0, match.start()) + 1}" for name, text in sources.items()
                 for match in closure.finditer(text)
                 if "[" not in match["head"].split(" in")[0] and re.search(r"\bself\b", match["head"] + match["body"])]
    if locations:
        findings.append({"id": rule, "level": level, "advice": advice, "locations": locations})

    rule, level, pattern, advice = CAPABILITY_RULE
    holders = [name for name, text in configuration.items() if re.search(pattern, text)]
    if holders:
        findings.append({"id": rule, "level": level, "advice": advice, "locations": holders})

    frameworks = sorted(set(re.findall(r"^\s*import\s+(ARKit|RealityKit|SceneKit|RoomPlan|QuickLook|USDKit|CompositorServices|TabletopKit)\b", all_sources, re.MULTILINE)))
    if platform:
        for finding in findings:
            finding["platform"] = platform
    return {"sources": len(sources), "configuration": len(configuration), "frameworks": frameworks, "findings": findings}


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("project", metavar="PROJECT_DIR", type=Path)
    parser.add_argument("--platform", choices=("ios", "visionos"), help="select the platform for shared code")
    parser.add_argument("--sources", action="append", type=Path, default=[], help="target source directory or file, relative to project (repeatable)")
    parser.add_argument("--plist", type=Path, help="check only this target's built Info.plist, relative to project")
    parser.add_argument("--json", action="store_true", help="print the findings as JSON")
    arguments = parser.parse_args()
    if not arguments.project.is_dir():
        parser.error(f"not a directory: {arguments.project}")

    sources = [arguments.project / path for path in arguments.sources]
    plist = arguments.project / arguments.plist if arguments.plist else None
    if any(not path.exists() for path in sources) or (plist and not plist.is_file()):
        parser.error("check --sources and --plist paths relative to PROJECT_DIR")
    try:
        result = scan(arguments.project, arguments.platform, sources, plist)
    except (OSError, plistlib.InvalidFileException) as error:
        parser.error(f"cannot read project configuration: {error}")
    if arguments.json:
        print(json.dumps(result, indent=2))
        return 0

    print(f"Scanned {result['sources']} source files and {result['configuration']} configuration files in {arguments.project}")
    print(f"AR frameworks imported: {', '.join(result['frameworks']) or 'none found'}")
    if not result["findings"]:
        print("No findings. That means no known outdated pattern matched, not that the AR experience is good.")
        return 0
    order = {"FIX": 0, "CHECK": 1, "NOTE": 2}
    for finding in sorted(result["findings"], key=lambda item: order[item["level"]]):
        platform = f" [{finding['platform']}]" if "platform" in finding else ""
        print(f"\n[{finding['level']}]{platform} {finding['id']} ({len(finding['locations'])})")
        print(f"   {finding['advice']}")
        for location in finding["locations"][:MAX_LOCATIONS]:
            print(f"   - {location}")
        if len(finding["locations"]) > MAX_LOCATIONS:
            print(f"   - … {len(finding['locations']) - MAX_LOCATIONS} more")
    return 0


if __name__ == "__main__":
    sys.exit(main())
