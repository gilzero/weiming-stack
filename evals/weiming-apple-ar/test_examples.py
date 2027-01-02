# @file: test_examples.py
# @desc: typecheck documented deployment targets
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from support import ROOT

REFERENCES = ROOT / "skills/weiming-apple-ar/references"


def examples(guide):
    return re.findall(r"```swift\n(.*?)```", (REFERENCES / f"{guide}.md").read_text(), re.DOTALL)


@unittest.skipUnless(shutil.which("xcodebuild"), "needs the iOS SDK")
class ExampleTests(unittest.TestCase):
    def test_documented_examples(self):
        sdk = subprocess.check_output(
            ["xcrun", "--sdk", "iphoneos", "--show-sdk-path"], text=True
        ).strip()
        scanner, processor, structure = examples("roomplan")
        reality = examples("realitykit")
        hierarchy = next(block for block in reality if "func loadHierarchy" in block)
        thermal = (
            """import SwiftUI
struct ThermalView: View {
    struct Quality {
        func reduce() {}
        func restore() {}
    }
    let quality = Quality()
    var body: some View {
        Text("Test")
"""
            + examples("performance")[0]
            + "\n    }\n}"
        )
        samples = {
            16: scanner + processor,
            17: structure + hierarchy + thermal,
            18: reality[0] + reality[2],
        }
        with tempfile.TemporaryDirectory() as temp:
            source = Path(temp) / "ExamplesTest.swift"
            for version, code in samples.items():
                source.write_text(code)
                for mode in ("5", "6"):
                    with self.subTest(ios=version, swift=mode):
                        result = subprocess.run(
                            [
                                "xcrun",
                                "--sdk",
                                "iphoneos",
                                "swiftc",
                                "-typecheck",
                                "-parse-as-library",
                                "-swift-version",
                                mode,
                                "-warnings-as-errors",
                                "-sdk",
                                sdk,
                                "-target",
                                f"arm64-apple-ios{version}.0",
                                str(source),
                            ],
                            text=True,
                            capture_output=True,
                            check=False,
                        )
                        self.assertEqual(result.returncode, 0, result.stderr)
