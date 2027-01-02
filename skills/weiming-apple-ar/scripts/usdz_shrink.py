#!/usr/bin/env python3
# @file: usdz_shrink.py
# @desc: resize textures and repack USDZ
"""Shrink a vendor USDZ for on-demand AR delivery.

Usage: usdz_shrink.py IN.usdz OUT.usdz [--max-texture 2048] [--jpeg-quality 85] [--keep-png]

Caps every PNG and JPEG texture at --max-texture pixels a side, converts opaque PNGs that are not
normal maps to JPEG, repacks with Apple's usdzip, then validates with usdchecker --arkit.
Checks shader texture bindings before replacing the destination.

Needs macOS with usdcat, usdzip, usdchecker and sips. usdzip flattens the scene, so run this on
single-variant product models, and look at the result before publishing it.
Exit status: 0 written and valid, 1 validation failed, 2 usage, package or tool error.
"""
from __future__ import annotations

import argparse
import hashlib
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

REQUIRED_TOOLS = ("usdcat", "usdzip", "usdchecker", "sips")
LAYER_SUFFIXES = {".usda", ".usdc", ".usd"}
TEXTURE_SUFFIXES = {".png", ".jpg", ".jpeg"}
SHADER_START = re.compile(r'^\s*def Shader "([^"]+)"')
SHADER_FILE = re.compile(r"asset inputs:file = @([^@\n]+)@")
NORMAL_SOURCE = re.compile(r"inputs:normal\.connect = <[^>]*/([^/.>]+)\.outputs:\w+>")
NORMAL_NAME = re.compile(r"normal|nrm|_nor(?![a-z])|_n$", re.IGNORECASE)
PNG_REFERENCE = re.compile(r"@([^@\n]+\.png)@", re.IGNORECASE)
ASSET_REFERENCE = re.compile(r"@([^@\n]+)@")
PRIM = re.compile(r'^(\s*)(?:def|over|class)\s+(?:\w+\s+)?"([^"]+)"')


class ShrinkError(Exception):
    """A required tool failed or the package is not laid out as a USDZ should be."""


class ValidationError(ShrinkError):
    """The new package failed a check and cannot replace the destination."""


def run(*command: str) -> str:
    result = subprocess.run(command, check=False, capture_output=True, text=True)
    if result.returncode != 0:
        detail = (result.stderr or result.stdout).strip()[:400]
        raise ShrinkError(f"{' '.join(command[:2])} failed: {detail}")
    return result.stdout


def image_properties(texture: Path) -> tuple[int, int, bool]:
    listing = run("sips", "-g", "pixelWidth", "-g", "pixelHeight", "-g", "hasAlpha", str(texture))
    width = re.search(r"pixelWidth: (\d+)", listing)
    height = re.search(r"pixelHeight: (\d+)", listing)
    if not width or not height:
        raise ShrinkError(f"sips could not read the size of {texture.name}")
    return int(width.group(1)), int(height.group(1)), "hasAlpha: yes" in listing


def normal_maps(layer: Path, text: str) -> set[Path]:
    """Textures wired into a material's normal input, which lossy compression damages visibly."""
    normal_shaders = set(NORMAL_SOURCE.findall(text))
    found: set[Path] = set()
    shader = None
    for line in text.splitlines():
        start = SHADER_START.match(line)
        if start:
            shader = start.group(1)
            continue
        file = SHADER_FILE.search(line)
        if file and shader in normal_shaders:
            found.add((layer.parent / file.group(1)).resolve())
    return found


def retarget(layer: Path, text: str, converted: dict[Path, Path]) -> str:
    def swap(reference: re.Match[str]) -> str:
        relative = Path(reference.group(1))
        replacement = converted.get((layer.parent / relative).resolve())
        if replacement:
            return f"@{relative.with_name(replacement.name).as_posix()}@"
        return reference.group(0)

    return PNG_REFERENCE.sub(swap, text)


def megabytes(path: Path) -> str:
    return f"{path.stat().st_size / 1_048_576:.1f} MB"


def unpack(source: Path, work: Path) -> list[Path]:
    """Extract regular files exclusively, keeping the exact paths that were written."""
    files: list[Path] = []
    work.mkdir()
    with zipfile.ZipFile(source) as package:
        for entry in package.infolist():
            name = entry.filename
            relative = Path(name)
            if relative.is_absolute() or ".." in relative.parts or "\\" in name or not relative.parts:
                raise ShrinkError(f"unsafe package path: {name!r}")
            if entry.is_dir():
                continue
            if stat.S_IFMT(entry.external_attr >> 16) not in (0, stat.S_IFREG):
                raise ShrinkError(f"expected a regular file: {name!r}")
            if entry.compress_type != zipfile.ZIP_STORED or entry.flag_bits & 1:
                raise ShrinkError(f"USDZ requires uncompressed, unencrypted files: {name!r}")
            path = work / relative
            if not files and path.suffix.lower() not in LAYER_SUFFIXES:
                raise ShrinkError(f"{source.name} does not start with a USD layer")
            path.parent.mkdir(parents=True, exist_ok=True)
            with package.open(entry) as reader, path.open("xb") as writer:
                shutil.copyfileobj(reader, writer)
            files.append(path)
    if not files:
        raise ShrinkError(f"{source.name} has no USD layer")
    return files


def read_layers(files: list[Path], work: Path) -> dict[Path, str]:
    layers = {}
    for layer in files:
        if layer.suffix.lower() not in LAYER_SUFFIXES:
            continue
        text = run("usdcat", str(layer))
        for reference in ASSET_REFERENCE.findall(text):
            path = (layer.parent / reference).resolve()
            if Path(reference).is_absolute() or not path.is_relative_to(work) or not path.is_file():
                raise ShrinkError(f"{layer.name} references an external or missing asset: {reference!r}")
        layers[layer] = text
    return layers


def texture_bindings(root: Path, work: Path) -> dict[tuple[str, ...], Path]:
    """Compare composed shader paths even when usdzip renames texture directories."""
    prim_path: dict[int, str] = {}
    bindings = {}
    for line in run("usdcat", "--flatten", str(root)).splitlines():
        if prim := PRIM.match(line):
            depth = len(prim.group(1))
            prim_path = {level: name for level, name in prim_path.items() if level < depth}
            prim_path[depth] = prim.group(2)
        if asset := SHADER_FILE.search(line):
            texture = (root.parent / asset.group(1)).resolve()
            if not texture.is_relative_to(work) or not texture.is_file():
                raise ShrinkError(f"unresolved texture: {asset.group(1)}")
            bindings[tuple(prim_path.values())] = texture
    return bindings


def fingerprint(path: Path) -> bytes:
    digest = hashlib.sha256()
    with path.open("rb") as data:
        for chunk in iter(lambda: data.read(1 << 20), b""):
            digest.update(chunk)
    return digest.digest()


def jpeg_destination(texture: Path) -> Path:
    target = texture.with_suffix(".jpg")
    number = 1
    while target.exists():
        target = texture.with_name(f"{texture.stem}-{number}.jpg")
        number += 1
    return target


def shrink(source: Path, destination: Path, max_texture: int, jpeg_quality: int, keep_png: bool) -> None:
    # Case-only aliases on macOS can have distinct resolved path strings.
    if destination.resolve() == source.resolve() or (destination.exists() and source.samefile(destination)):
        raise ShrinkError("OUT.usdz must differ from IN.usdz")
    with tempfile.TemporaryDirectory(dir=destination.parent) as scratch:
        staging = Path(scratch).resolve()
        work = staging / "source"
        files = unpack(source, work)
        root = files[0]
        layers = read_layers(files, work)
        original = texture_bindings(root, work)
        keep_lossless: set[Path] = set()
        for layer, text in layers.items():
            keep_lossless |= normal_maps(layer, text)

        converted: dict[Path, Path] = {}
        for texture in files:
            if texture.suffix.lower() not in TEXTURE_SUFFIXES:
                continue
            width, height, has_alpha = image_properties(texture)
            steps = []
            if max(width, height) > max_texture:
                run("sips", "-Z", str(max_texture), str(texture))
                resized = image_properties(texture)
                steps.append(f"{width}×{height} → {resized[0]}×{resized[1]}")
            is_normal = texture in keep_lossless or bool(NORMAL_NAME.search(texture.stem))
            if texture.suffix.lower() == ".png" and not (keep_png or has_alpha or is_normal):
                target = jpeg_destination(texture)
                run("sips", "-s", "format", "jpeg", "-s", "formatOptions", str(jpeg_quality),
                    str(texture), "--out", str(target))
                texture.unlink()
                converted[texture] = target
                steps.append("PNG → JPEG")
            print(f"  {texture.relative_to(work)}: {', '.join(steps) or 'unchanged'}")

        for layer, text in layers.items():
            updated = retarget(layer, text, converted)
            if updated == text:
                continue
            if layer.suffix.lower() == ".usda":
                layer.write_text(updated)
                continue
            # A binary layer is rewritten through text, because usdcat picks the format from the file name.
            with tempfile.NamedTemporaryFile(dir=layer.parent, suffix=".usda", mode="w") as replacement:
                replacement.write(updated)
                replacement.flush()
                run("usdcat", replacement.name, "-o", str(layer))

        package = staging / "output.usdz"
        run("usdzip", "--arkitAsset", str(root), str(package))
        try:
            run("usdchecker", "--arkit", str(package))
        except ShrinkError as error:
            raise ValidationError(str(error)) from error
        check = staging / "check"
        packed = unpack(package, check)
        read_layers(packed, check)
        actual = texture_bindings(packed[0], check)
        expected = {key: converted.get(path, path) for key, path in original.items()}
        if actual.keys() != expected.keys() or any(fingerprint(actual[key]) != fingerprint(path)
                                                   for key, path in expected.items()):
            raise ValidationError("repacking changed shader texture bindings")
        package.replace(destination)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("source", metavar="IN.usdz", type=Path)
    parser.add_argument("destination", metavar="OUT.usdz", type=Path)
    parser.add_argument("--max-texture", type=int, default=2048, help="longest texture side in pixels (default 2048)")
    parser.add_argument("--jpeg-quality", type=int, default=85, help="JPEG quality 1-100 (default 85)")
    parser.add_argument("--keep-png", action="store_true", help="resize only; never convert PNG to JPEG")
    arguments = parser.parse_args()

    missing = [tool for tool in REQUIRED_TOOLS if not shutil.which(tool)]
    if missing:
        parser.error(f"missing tools: {', '.join(missing)} (macOS with Xcode command-line tools is required)")
    if not arguments.source.is_file() or not zipfile.is_zipfile(arguments.source):
        parser.error(f"not a USDZ package: {arguments.source}")
    if arguments.max_texture < 1 or not 1 <= arguments.jpeg_quality <= 100:
        parser.error("use a positive --max-texture and a --jpeg-quality between 1 and 100")

    print(f"{arguments.source.name} ({megabytes(arguments.source)})")
    try:
        shrink(arguments.source, arguments.destination, arguments.max_texture, arguments.jpeg_quality, arguments.keep_png)
    except ValidationError as problem:
        print(f"validation failed: {problem}", file=sys.stderr)
        return 1
    except (ShrinkError, OSError, zipfile.BadZipFile) as problem:
        print(f"error: {problem}", file=sys.stderr)
        return 2
    print(f"→ {arguments.destination.name} ({megabytes(arguments.destination)}), usdchecker --arkit and bindings passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
