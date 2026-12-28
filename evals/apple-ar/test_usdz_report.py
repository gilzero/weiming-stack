# @file: test_usdz_report.py
# @desc: check geometry timing and validation results
import io
import json
import subprocess
import sys
import tempfile
import unittest
import zipfile
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import support  # noqa: F401

# isort: split
import usdz_report as report


class ReportTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / "scene.usdz"
        with zipfile.ZipFile(self.path, "w") as package:
            package.writestr("room.usda", "#usda 1.0")
            package.writestr("tiny.png", b"\x89PNG\r\n\x1a\n" + b"\0" * 8 + b"\0\0\0\x04\0\0\0\x02")

    def test_jpeg_dimensions_after_large_metadata(self):
        metadata = b"\xff\xe2\xff\xff" + bytes(65533)
        frame = b"\xff\xc0\x00\x0b\x08\x00\x20\x00\x40\x01\x01\x11\x00"
        with zipfile.ZipFile(self.path, "a") as package:
            package.writestr("large.jpg", b"\xff\xd8" + metadata + frame)
            package.writestr("truncated.jpeg", b"\xff\xd8\xff\xc0\x00\x0b")
        textures, _, _ = report.package_contents(self.path)
        self.assertEqual(textures[1]["pixels"], [64, 32])
        self.assertIsNone(textures[2]["pixels"])

    def test_timing_and_geometry(self):
        for start, end, rate, expected in (
            ("1000", "1024", "24", "1.0"),
            ("-24", "0", "2.4e1", "1.0"),
            ("0", "24", "0", None),
            ("5", "0", "1", None),
        ):
            with self.subTest(start=start):
                scene = f"""startTimeCode = {start}
endTimeCode = {end}
timeCodesPerSecond = {rate}
metersPerUnit = 0.01
upAxis = "Y"
def Mesh "Sample" {{
    int[] faceVertexCounts = [3,4,5]
}}
"""
                result = subprocess.CompletedProcess([], 0, stdout=scene, stderr="")
                with patch.object(report, "run_tool", return_value=(result, None)):
                    item = report.report(self.path, False)
                self.assertEqual(item["geometry"]["triangles"], 6)
                self.assertEqual(item["geometry"]["metersPerUnit"], "0.01")
                self.assertEqual(item["textures"][0]["pixels"], [4, 2])
                output = io.StringIO()
                with redirect_stdout(output):
                    report.print_report(item)
                if expected:
                    self.assertIn(f"animation ≈ {expected} s", output.getvalue())
                else:
                    self.assertNotIn("animation ≈", output.getvalue())

    def test_validation_groups_messages_and_sets_exit_status(self):
        failed = subprocess.CompletedProcess([], 1, stdout="Error: (Rule) wrong\n" * 2, stderr="")
        with (
            patch.object(report, "run_tool", return_value=(failed, None)) as tool,
            patch.object(sys, "argv", ["report", "--json", "--skip-geometry", str(self.path)]),
            redirect_stdout(io.StringIO()) as output,
        ):
            self.assertEqual(report.main(), 1)
        tool.assert_called_once_with("usdchecker", ["--arkit", str(self.path)])
        item = json.loads(output.getvalue())[0]
        self.assertFalse(item["validation"]["passed"])
        self.assertIn("×2", item["validation"]["messages"][0])

    def test_missing_tools_are_not_a_pass(self):
        with patch.object(report.shutil, "which", return_value=None):
            item = report.report(self.path, False)
        self.assertIn("unavailable", item["geometry"])
        self.assertIn("unavailable", item["validation"])
