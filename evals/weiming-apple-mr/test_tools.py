# @file: test_tools.py
# @desc: exercise skill tools and sample coverage
import io
import json
import os
import plistlib
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

import check_examples

SCRIPTS = check_examples.SKILL / "scripts"
sys.path.insert(0, str(SCRIPTS))
import audit_scan
import sdk_lookup
import usdz_report
import usdz_shrink


class WorkspaceTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)


class AssetTests(WorkspaceTest):
    def test_original_is_protected_through_aliases(self):
        original = self.root / "Original.usdz"
        original.write_bytes(b"source bytes")
        link = self.root / "hardlink.usdz"
        os.link(original, link)
        alias = self.root / "alias.usdz"
        alias.symlink_to(original)
        targets = [original, link, alias]
        lower = self.root / "original.usdz"
        if lower.exists():
            targets.append(lower)
        for target in targets:
            with (
                self.subTest(target=target),
                self.assertRaisesRegex(usdz_shrink.ShrinkError, "must differ"),
            ):
                usdz_shrink.shrink(original, target, 2048, 85, False)
        self.assertEqual(original.read_bytes(), b"source bytes")

    def test_invalid_package_preserves_existing_output(self):
        source, target = self.root / "source.usdz", self.root / "target.usdz"
        with zipfile.ZipFile(source, "w") as package:
            package.writestr("note.txt", "missing layer")
        target.write_bytes(b"previous result")
        with self.assertRaisesRegex(usdz_shrink.ShrinkError, "USD layer"):
            usdz_shrink.shrink(source, target, 2048, 85, False)
        self.assertEqual(target.read_bytes(), b"previous result")

    def test_polygon_counts(self):
        self.assertEqual(
            usdz_report.triangle_estimate("int[] faceVertexCounts = [3, 4, 5]", 1), (6, None)
        )
        samples = "int[] faceVertexCounts.timeSamples = {0: [3], 1: [3],}"
        self.assertEqual(usdz_report.triangle_estimate(samples, 1), (1, None))
        for text in [
            samples.replace("1: [3]", "1: [4]"),
            "",
            "instanceable = true",
            "def PointInstancer",
        ]:
            with self.subTest(scene=text):
                count, reason = usdz_report.triangle_estimate(text, 1)
                self.assertIsNone(count)
                self.assertTrue(reason)

    @unittest.skipUnless(
        all(shutil.which(tool) for tool in usdz_shrink.REQUIRED_TOOLS), "needs Apple USD tools"
    )
    def test_report_and_repack(self):
        scene = self.root / "Triangle.usda"
        scene.write_text("""#usda 1.0
(
    defaultPrim = "Triangle"
    metersPerUnit = 1
    upAxis = "Y"
)
def Mesh "Triangle" {
    int[] faceVertexCounts.timeSamples = {0: [3], 1: [3]}
    int[] faceVertexIndices = [0, 1, 2]
    point3f[] points = [(0,0,0), (1,0,0), (1,1,0)]
    uniform token subdivisionScheme = "none"
}
""")
        source, target = self.root / "Input.usdz", self.root / "Result.usdz"
        subprocess.run(["usdzip", source.name, scene.name], cwd=self.root, check=True)
        original = source.read_bytes()
        usdz_shrink.shrink(source, target, 2048, 85, False)
        self.assertEqual(source.read_bytes(), original)
        output = subprocess.check_output(
            [sys.executable, SCRIPTS / "usdz_report.py", "--json", target]
        )
        (item,) = json.loads(output)
        self.assertTrue(item["validation"]["passed"])
        self.assertEqual(item["geometry"]["triangles"], 1)


class AuditTests(WorkspaceTest):
    def test_accessory_and_enterprise_camera_are_separate(self):
        (self.root / "Equipment.swift").write_text(
            "let sensors = [AccessoryTrackingProvider.self, CameraFrameProvider.self]"
        )
        plist = self.root / "Info.plist"
        plist.write_bytes(
            plistlib.dumps(
                {
                    "NSCameraUsageDescription": "Take photos",
                    "NSAccessoryTrackingUsageDescription": "Track the stylus",
                }
            )
        )
        findings = audit_scan.scan(self.root, plist=plist)["findings"]
        self.assertEqual([f["id"] for f in findings], ["missing-main-camera-usage"])

    def test_built_plist_platform_and_camera_permission(self):
        (self.root / "Camera.swift").write_text(
            "import RealityKit\ncontent.camera = .spatialTracking"
        )
        plist = self.root / "Info.plist"
        for info in [
            {},
            {"DTPlatformName": "iphoneos"},
            {"CFBundleSupportedPlatforms": ["iPhoneOS"]},
        ]:
            for value in [None, " ", "Place a chair in your room"]:
                with self.subTest(info=info, value=value):
                    data = dict(info)
                    if value is not None:
                        data["NSCameraUsageDescription"] = value
                    plist.write_bytes(plistlib.dumps(data))
                    report = audit_scan.scan(self.root, plist=plist)
                    hits = [f for f in report["findings"] if f["id"] == "missing-camera-usage"]
                    self.assertEqual(len(hits), 0 if value and value.strip() else 1)
                    if hits:
                        self.assertEqual(hits[0]["locations"], ["Camera.swift:2"])
                        self.assertEqual(hits[0]["platform"], "ios")

    def test_built_plist_scopes_shared_code(self):
        (self.root / "Shared.swift").write_text(
            "#if os(iOS)\ncontent.camera = .spatialTracking\n#else\nlet hands = HandTrackingProvider()\n#endif"
        )
        plist = self.root / "Info.plist"
        plist.write_bytes(plistlib.dumps({"DTPlatformName": "xros"}, fmt=plistlib.FMT_BINARY))
        report = audit_scan.scan(self.root, plist=plist)
        self.assertEqual([f["id"] for f in report["findings"]], ["missing-hands-usage"])
        explicit = audit_scan.scan(self.root, "ios", plist=plist)
        self.assertIn("missing-camera-usage", [f["id"] for f in explicit["findings"]])


class LookupTests(WorkspaceTest):
    def setUp(self):
        super().setUp()
        module = self.root / "usr/lib/swift/Example.swiftmodule"
        module.mkdir(parents=True)
        (module / "arm64-apple-xros.swiftinterface").write_text("""@available(visionOS 2.0, *)
public struct Tool {
  @available(visionOS 27.0, *)
  public struct Configuration {
    @_Concurrency::MainActor @preconcurrency public func apply(_ work: @_Concurrency.MainActor () -> Swift.Void)
  }
  @available(visionOS, introduced: 2.0, deprecated: 100000.0)
  public func planned()
  @available(visionOS, introduced: 2.0, deprecated: 27.0)
  public func current()
}
""")

    def test_qualified_lookup_preserves_actor_and_availability(self):
        output = io.StringIO()
        with redirect_stdout(output):
            result = sdk_lookup.lookup(
                self.root, ["Example"], ["Tool.Configuration.apply"], "visionOS"
            )
        self.assertEqual(result, 0)
        self.assertIn(
            "@MainActor @preconcurrency public func apply(_ work: @MainActor", output.getvalue()
        )
        self.assertIn("@available(visionOS 27.0, *)", output.getvalue())

    def test_planned_changes_do_not_displace_real_deprecations(self):
        for planned, name in [(False, "current"), (True, "planned")]:
            output = io.StringIO()
            with redirect_stdout(output):
                sdk_lookup.list_deprecated(self.root, ["Example"], "visionOS", "27", 1, planned)
            self.assertIn(f"func {name}()", output.getvalue())


class SampleTests(WorkspaceTest):
    def test_unassigned_samples_fail(self):
        refs = self.root / "references"
        refs.mkdir()
        (refs / "example.md").write_text(
            "<!-- check: ios -->\n```swift\nimport ARKit\n```\n\n```swift\nlet value = 1\n```"
        )
        with (
            patch.object(check_examples, "SKILL", self.root),
            patch.object(check_examples, "compile_swift", return_value=True),
            redirect_stderr(io.StringIO()),
            redirect_stdout(io.StringIO()),
        ):
            self.assertEqual(check_examples.main(), 1)

    @unittest.skipUnless(shutil.which("xcrun"), "needs macOS and Xcode")
    def test_marker_alignment_across_rotated_frames(self):
        guide = (check_examples.SKILL / "references/applied-mr.md").read_text()
        (shared,) = [
            code for platform, code in check_examples.BLOCK.findall(guide) if platform == "shared"
        ]
        source = self.root / "main.swift"
        source.write_text(
            shared
            + """
var source = simd_float4x4(simd_quatf(angle: .pi / 2, axis: [0, 1, 0]))
source.columns.3 = [4, 1, 3, 1]
var target = simd_float4x4(simd_quatf(angle: -.pi / 2, axis: [0, 1, 0]))
target.columns.3 = [-1, 2, 0, 1]
var offset = matrix_identity_float4x4
offset.columns.3 = [0, 0.2, 1, 1]
let placement = MarkerPlacement(sourceFromMarker: source, sourceFromItem: source * offset)
let result = placement.pose(in: target)
precondition(simd_distance(result.columns.3, SIMD4<Float>(-2, 2.2, 0, 1)) < 0.00001)
precondition(simd_distance(result.columns.0, target.columns.0) < 0.00001)
"""
        )
        subprocess.run(["xcrun", "--sdk", "macosx", "swift", source], check=True)
