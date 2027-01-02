# @file: test_usdz_shrink.py
# @desc: verify safe texture conversion and publishing
import base64
import io
import shutil
import stat
import subprocess
import tempfile
import unittest
import zipfile
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import support  # noqa: F401

# isort: split
import usdz_shrink as shrink

SCENE = """#usda 1.0
(
    defaultPrim = "Root"
    upAxis = "Y"
    metersPerUnit = 1
)
def Xform "Root" {
    def Mesh "Tile" (prepend apiSchemas = ["MaterialBindingAPI"]) {
        rel material:binding = </Root/Wallpaper>
        int[] faceVertexCounts = [4]
        int[] faceVertexIndices = [0, 1, 2, 3]
        point3f[] points = [(0,0,0), (1,0,0), (1,1,0), (0,1,0)]
        uniform token subdivisionScheme = "none"
        float2[] primvars:st = [(0, 0), (1, 0), (1, 1), (0, 1)] (interpolation = "vertex")
    }
    def Material "Wallpaper" {
        token outputs:surface.connect = </Root/Wallpaper/Surface.outputs:surface>
        def Shader "Surface" {
            uniform token info:id = "UsdPreviewSurface"
            color3f inputs:diffuseColor.connect = </Root/Wallpaper/Color.outputs:rgb>
            color3f inputs:emissiveColor.connect = </Root/Wallpaper/Emission.outputs:rgb>
            token outputs:surface
        }
        def Shader "Color" {
            uniform token info:id = "UsdUVTexture"
            asset inputs:file = @sample.png@
            float2 inputs:st.connect = </Root/Wallpaper/UV.outputs:result>
            float3 outputs:rgb
        }
        def Shader "Emission" {
            uniform token info:id = "UsdUVTexture"
            asset inputs:file = @sample.jpg@
            float2 inputs:st.connect = </Root/Wallpaper/UV.outputs:result>
            float3 outputs:rgb
        }
        def Shader "UV" {
            uniform token info:id = "UsdPrimvarReader_float2"
            string inputs:varname = "st"
            float2 outputs:result
        }
    }
}
"""


class ShrinkTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.work = Path(temp.name).resolve()
        self.source = self.work / "vendor.usdz"
        self.destination = self.work / "smaller.usdz"
        self.destination.write_bytes(b"previous")
        with zipfile.ZipFile(self.source, "w") as package:
            package.writestr("room.usda", "#usda 1.0")

    def convert(self, keep_png=False):
        with redirect_stdout(io.StringIO()):
            shrink.shrink(self.source, self.destination, 2, 85, keep_png)

    def test_invalid_paths_and_links_never_reach_tools(self):
        link = zipfile.ZipInfo("link.png")
        link.external_attr = (stat.S_IFLNK | 0o777) << 16
        for name in ["../other.png", "/outside.png", "tex/../../other.png", "a\\b.png", link]:
            with self.subTest(name=name), patch.object(shrink, "run") as tool:
                with zipfile.ZipFile(self.source, "w") as package:
                    package.writestr("scene.usda", "#usda 1.0")
                    package.writestr(name, "other.png")
                with self.assertRaises(shrink.ShrinkError):
                    self.convert()
                tool.assert_not_called()
                self.assertEqual(self.destination.read_bytes(), b"previous")

    def test_missing_asset_stops_before_composition(self):
        with patch.object(
            shrink, "run", return_value="asset inputs:file = @../missing.png@"
        ) as tool:
            with self.assertRaisesRegex(shrink.ShrinkError, "external or missing"):
                self.convert()
            self.assertEqual(tool.call_count, 1)

    def test_reserves_an_unused_name_and_keeps_relative_references(self):
        image = self.work / "sofa.png"
        image.with_suffix(".jpg").touch()
        (self.work / "sofa-1.jpg").touch()
        target = shrink.jpeg_destination(image)
        self.assertEqual(target.name, "sofa-2.jpg")
        text = "@../sofa.png@ @../sofa.jpg@ @../sofa-1.jpg@"
        result = shrink.retarget(self.work / "m/a.usda", text, {image: target})
        self.assertEqual(result, "@../sofa-2.jpg@ @../sofa.jpg@ @../sofa-1.jpg@")

    def test_normal_connection_protects_opaque_image(self):
        text = "normal3f inputs:normal.connect = </Root/Wallpaper/Color.outputs:rgb>\n" + SCENE
        self.assertEqual(shrink.normal_maps(self.work / "a.usda", text), {self.work / "sample.png"})

    def test_input_cannot_be_output(self):
        self.destination = self.source
        with self.assertRaisesRegex(shrink.ShrinkError, "must differ"):
            self.convert()

    def test_failed_pack_or_validation_preserves_previous_output(self):
        for failure in ("usdzip", "usdchecker"):

            def run(command, *args, failure=failure):
                if command == failure:
                    raise shrink.ShrinkError("failed")
                if command == "usdzip":
                    Path(args[-1]).write_bytes(b"invalid")
                return ""

            with self.subTest(failure=failure), patch.object(shrink, "run", side_effect=run):
                error = shrink.ValidationError if failure == "usdchecker" else shrink.ShrinkError
                with self.assertRaises(error):
                    self.convert()
                self.assertEqual(self.destination.read_bytes(), b"previous")
                self.assertEqual(set(self.work.iterdir()), {self.source, self.destination})

    def test_changed_material_rejected_even_when_validator_passes(self):
        def tool(command, *args):
            if command == "usdzip":
                shutil.copyfile(self.source, args[-1])
            return ""

        with (
            patch.object(shrink, "run", side_effect=tool),
            patch.object(
                shrink,
                "texture_bindings",
                side_effect=[{("A",): self.source}, {("A",): self.destination}],
            ),
            self.assertRaisesRegex(shrink.ValidationError, "bindings"),
        ):
            self.convert()
        self.assertEqual(self.destination.read_bytes(), b"previous")

    @unittest.skipUnless(
        all(shutil.which(tool) for tool in shrink.REQUIRED_TOOLS), "needs Apple USD tools"
    )
    def test_apple_tools_preserve_distinct_shader_inputs(self):
        (self.work / "sample.png").write_bytes(
            base64.b64decode(
                "iVBORw0KGgoAAAANSUhEUgAAAAQAAAAECAIAAAAmkwkpAAAADElEQVR4nGNgIB0AAAA0AAF2Xq7DAAAAAElFTkSuQmCC"
            )
        )
        (self.work / "white.png").write_bytes(
            base64.b64decode(
                "iVBORw0KGgoAAAANSUhEUgAAAAIAAAABCAIAAAB7QOjdAAAAC0lEQVR4nGP4DwYAFPIF+6QNfF4AAAAASUVORK5CYII="
            )
        )
        subprocess.run(
            ["sips", "-s", "format", "jpeg", "white.png", "--out", "sample.jpg"],
            cwd=self.work,
            check=True,
            capture_output=True,
        )
        (self.work / "room.usda").write_text(SCENE)
        self.source = self.work / "original.usdz"
        shrink.run("usdzip", "--arkitAsset", str(self.work / "room.usda"), str(self.source))
        shrink.run("usdchecker", "--arkit", str(self.source))
        original = self.source.read_bytes()
        for keep in (True, False):
            with self.subTest(keep_png=keep):
                self.convert(keep)
                self.assertEqual(original, self.source.read_bytes())
                folder = self.work / str(keep)
                root = shrink.unpack(self.destination, folder)[0]
                bindings = shrink.texture_bindings(root, folder)
                color = bindings[("Root", "Wallpaper", "Color")]
                emission = bindings[("Root", "Wallpaper", "Emission")]
                self.assertEqual(emission.read_bytes(), (self.work / "sample.jpg").read_bytes())
                self.assertNotEqual(color.read_bytes(), emission.read_bytes())
                self.assertEqual(color.suffix, ".png" if keep else ".jpg")
                self.assertEqual(shrink.image_properties(color)[0], 2)
