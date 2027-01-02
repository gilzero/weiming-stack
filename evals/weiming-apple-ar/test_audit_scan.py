# @file: test_audit_scan.py
# @desc: verify target permissions and session handling
import plistlib
import tempfile
import unittest
from pathlib import Path

import support

# isort: split
import audit_scan


class AuditTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.source = self.root / "Feature.swift"
        self.project = self.root / "project.yml"

    def findings(self, **kwargs):
        return {f["id"]: f for f in audit_scan.scan(self.root, **kwargs)["findings"]}

    def test_room_capture_needs_camera_and_support(self):
        self.project.write_text("platform: iOS")
        for name in ["RoomCaptureView", "RoomCaptureSession"]:
            self.source.write_text(f"import RoomPlan\nlet capture = {name}()")
            findings = self.findings()
            self.assertEqual(findings["missing-camera-usage"]["level"], "FIX")
            self.assertIn("ungated-room-capture", findings)
        self.project.write_text("platform: iOS\nNSCameraUsageDescription: Scan your room")
        self.source.write_text("if RoomCaptureSession.isSupported { _ = RoomCaptureView() }")
        self.assertFalse(self.findings())

    def test_support_query_does_not_request_the_camera(self):
        self.project.write_text("platform: iOS")
        self.source.write_text("let available = RoomCaptureSession.isSupported")
        self.assertFalse(self.findings())

    def test_multiline_spatial_tracking_requests_both_permissions(self):
        self.project.write_text("platform: visionOS")
        self.source.write_text("""let session = SpatialTrackingSession()
_ = await session.run(.init(tracking: [
    .hand,
    .plane
]))
await session.stop()
""")
        findings = self.findings()
        self.assertEqual(set(findings), {"missing-world-sensing-usage", "missing-hands-usage"})
        self.assertEqual(findings["missing-hands-usage"]["locations"], ["Feature.swift:2"])

    def test_visionos_spatial_tracking(self):
        self.project.write_text("platform: visionOS")
        self.source.write_text("""let session = SpatialTrackingSession()
_ = await session.run(.init(tracking: [.plane]))
await session.stop()
""")
        self.assertEqual(set(self.findings()), {"missing-world-sensing-usage"})
        self.project.write_text(
            "platform: visionOS\nNSWorldSensingUsageDescription: Find a surface"
        )
        self.assertFalse(self.findings())
        self.source.write_text(self.source.read_text().replace(".plane", ".hand"))
        self.assertEqual(set(self.findings()), {"missing-hands-usage"})

    def test_visionos_provider_session_needs_no_ios_overlay(self):
        self.source.write_text(
            "let session = ARKitSession()\ntry await session.run([world])\nsession.stop()"
        )
        self.assertFalse(self.findings())

    def test_target_plist_and_conditional_source_isolation(self):
        self.project.write_text("platform: iOS\nplatform: visionOS")
        self.source.write_text("""#if os(iOS)
let view = ARView(frame: .zero)
#else
let tracker = HandTrackingProvider()
#endif""")
        tablet, headset = self.root / "Phone.plist", self.root / "Headset.plist"
        tablet.write_bytes(plistlib.dumps({}))
        headset.write_bytes(
            plistlib.dumps(
                {
                    "NSHandsTrackingUsageDescription": "Hands",
                    "NSCameraUsageDescription": "Other target",
                },
                fmt=plistlib.FMT_BINARY,
            )
        )
        self.assertEqual(self.findings()["missing-camera-usage"]["level"], "NOTE")
        self.assertFalse(self.findings(platform="visionos", plist=headset))
        result = self.findings(platform="ios", plist=tablet)
        self.assertEqual(set(result), {"missing-camera-usage"})
        self.assertEqual(result["missing-camera-usage"]["locations"], ["Feature.swift:2"])

    def test_shared_source_and_target_filter(self):
        self.source.write_text("let session = SpatialTrackingSession()\nawait session.stop()")
        (self.root / "Other.swift").write_text("let hand = HandTrackingProvider()")
        self.project.write_text("platform: iOS")
        findings = self.findings(source_paths=[self.source])
        self.assertIn("missing-camera-usage", findings)
        self.assertNotIn("missing-hands-usage", findings)

    def test_face_and_commented_out_guard(self):
        self.source.write_text(
            "// ARFaceTrackingConfiguration.isSupported\nlet configuration = ARFaceTrackingConfiguration()"
        )
        self.assertIn("Neural Engine", self.findings()["ungated-face-tracking"]["advice"])

    def test_room_decor_fixture(self):
        results = audit_scan.scan(support.ROOT / "evals/weiming-apple-ar/files/RoomDecor")
        self.assertEqual(
            {f["id"] for f in results["findings"]},
            {
                "sync-load",
                "debug-visuals",
                "ungated-scene-reconstruction",
                "ungated-frame-semantics",
                "no-coaching",
                "no-session-pause",
                "no-interruption-handling",
                "session-run-in-update",
                "strong-self-in-scene-subscription",
            },
        )
