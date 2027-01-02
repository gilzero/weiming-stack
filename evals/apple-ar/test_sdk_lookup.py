# @file: test_sdk_lookup.py
# @desc: exercise imported names and availability
import io
import shutil
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

import support  # noqa: F401

# isort: split
import sdk_lookup as sdk


class LookupTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        module = self.root / "System/Library/Frameworks/ARKit.framework"
        headers = module / "Headers"
        headers.mkdir(parents=True)
        (headers / "Types.h").write_text("""API_AVAILABLE(ios(13.0))
typedef NS_ENUM(NSInteger, ARRaycastTarget) {
    ARRaycastTargetExistingPlaneGeometry,
    ARRaycastTargetEstimatedPlane API_AVAILABLE(ios(14.0))
} NS_SWIFT_NAME(ARRaycastQuery.Target);
typedef NS_OPTIONS(NSUInteger, ARSessionRunOptions) {
    ARSessionRunOptionResetTracking = 1,
    ARSessionRunOptionRemoveExistingAnchors = 2
} NS_SWIFT_NAME(ARSession.RunOptions);
@interface ARPlaneAnchor : NSObject
@property (class, readonly, getter=isClassificationSupported) BOOL classificationSupported API_AVAILABLE(ios(12.0));
- (void)previous API_DEPRECATED("Use better instead", ios(13.0, 27.0));
@end
""")
        overlay = self.root / "usr/lib/swift/ARKit.swiftmodule"
        overlay.mkdir(parents=True)
        (overlay / "arm64-apple-ios.swiftinterface").write_text("""@available(iOS 18.0, *)
extension Example::Entity {
  public init(named name: Swift::String, in bundle: Foundation::Bundle? = nil) async throws
  public init()
  public func stop(pauseARSession: Swift::Bool = true)
  @available(iOS 27.0, *)
  public func draw()
}
""")

    def lookup(self, *names, status=0):
        output = io.StringIO()
        with redirect_stdout(output):
            result = sdk.lookup(self.root, ("ARKit",), names, "iOS")
        self.assertEqual(result, status, output.getvalue())
        return output.getvalue()

    def test_getter_and_enum_imports(self):
        result = self.lookup(
            "ARPlaneAnchor.isClassificationSupported",
            "ARRaycastQuery.Target.existingPlaneGeometry",
            "ARSession.RunOptions.resetTracking",
            "removeExistingAnchors",
            "ARRaycastTargetEstimatedPlane",
        )
        self.assertIn("ios(12.0)", result)
        self.assertIn("enclosing: API_AVAILABLE(ios(13.0))", result)
        self.assertNotIn("ios(14.0)", result.split("== ARRaycastTargetEstimatedPlane")[0])
        self.assertIn("available: API_AVAILABLE(ios(14.0))", result)

    def test_swift_labels_owner_and_availability(self):
        result = self.lookup("Entity.init(named:in:)")
        self.assertIn("async throws", result)
        self.assertIn("enclosing: @available(iOS 18.0", result)
        self.assertNotIn("public init()", result)
        self.assertIn("public init()", self.lookup("Entity.init()"))
        self.assertIn("func stop(", self.lookup("Entity.stop(pauseARSession:)"))

    def test_no_guesses_from_wrong_owner_or_deprecation_note(self):
        result = self.lookup(
            "Other.init()",
            "Entity.init(named:)",
            "Entity.stop()",
            "better",
            "doesNotExist",
            status=1,
        )
        self.assertEqual(result.count("inconclusive"), 5)

    def test_version_queries(self):
        output = io.StringIO()
        with redirect_stdout(output):
            sdk.list_introduced(self.root, ("ARKit",), "iOS", "27", 10)
            sdk.list_deprecated(self.root, ("ARKit",), "iOS", "26", 10)
        self.assertIn("func draw()", output.getvalue())
        self.assertIn("Use better instead", output.getvalue())

    @unittest.skipUnless(shutil.which("xcodebuild"), "needs Xcode")
    def test_actual_device_sdk_regressions(self):
        with redirect_stdout(io.StringIO()):
            result = sdk.lookup(
                sdk.sdk_path("iphoneos"),
                ("ARKit", "RealityFoundation", "RoomPlan"),
                [
                    "isClassificationSupported",
                    "isCollaborationEnabled",
                    "existingPlaneGeometry",
                    "resetTracking",
                    "removeExistingAnchors",
                    "Entity.init(named:in:)",
                    "RoomCaptureSession.init(arSession:)",
                    "RoomCaptureSession.stop()",
                    "RoomCaptureSession.stop(pauseARSession:)",
                ],
                "iOS",
            )
        self.assertEqual(result, 0)
