#!/usr/bin/env python3
# @file: usdz_report.py
# @desc: measure USDZ against AR budgets
"""Measure a USDZ file: size, textures, geometry, scene settings, and Apple's own validation.

Usage: usdz_report.py FILE.usdz [FILE.usdz ...] [--json] [--skip-geometry]

Reads only. Uses the usdchecker and usdcat tools that ship with macOS; a section whose tool is
missing says so instead of failing. --skip-geometry avoids flattening very large scenes.
The polygon estimate is null with a reason for instancing or varying topology.
Exit status: 0 when every file was read, 1 if usdchecker failed a file, 2 on a usage error.
"""
import argparse
import io
import json
import re
import shutil
import struct
import subprocess
import sys
import zipfile
from pathlib import Path

TEXTURE_SUFFIXES = {".png", ".jpg", ".jpeg", ".exr", ".heic", ".ktx", ".ktx2", ".avif"}
LAYER_SUFFIXES = {".usdc", ".usda", ".usd"}
FACE_COUNTS = re.compile(r"\bint\[\]\s+faceVertexCounts(\.timeSamples)?\s*=\s*(\[[^\]]*\]|\{[^}]*\})")


def image_size(data, suffix):
    """Pixel size from a PNG or JPEG header; other formats are reported by byte size only."""
    stream = io.BytesIO(data) if isinstance(data, bytes) else data
    if suffix == ".png":
        header = stream.read(24)
        if header.startswith(b"\x89PNG\r\n\x1a\n") and len(header) == 24:
            return struct.unpack(">II", header[16:24])
    if suffix in (".jpg", ".jpeg") and stream.read(2) == b"\xff\xd8":
        # Multiple metadata segments can precede the first frame.
        while stream.read(1) == b"\xff":
            marker = stream.read(1)
            while marker == b"\xff":
                marker = stream.read(1)
            if not marker or marker in (b"\xd9", b"\xda"):
                break
            length = int.from_bytes(stream.read(2), "big")
            if length < 2:
                break
            segment = stream.read(length - 2)
            if 0xC0 <= marker[0] <= 0xCF and marker[0] not in (0xC4, 0xC8, 0xCC):
                if len(segment) < 5:
                    break
                height, width = struct.unpack(">HH", segment[1:5])
                return width, height
    return None


def package_contents(path):
    textures, layers, others = [], [], []
    with zipfile.ZipFile(path) as package:
        for entry in package.infolist():
            if entry.is_dir():
                continue
            suffix = Path(entry.filename).suffix.lower()
            if suffix in TEXTURE_SUFFIXES:
                with package.open(entry) as texture:
                    size = image_size(texture, suffix)
                textures.append({"name": entry.filename, "bytes": entry.file_size, "pixels": list(size) if size else None})
            elif suffix in LAYER_SUFFIXES:
                layers.append({"name": entry.filename, "bytes": entry.file_size})
            else:
                others.append({"name": entry.filename, "bytes": entry.file_size})
    return textures, layers, others


def run_tool(name, arguments, timeout=180):
    if not shutil.which(name):
        return None, f"{name} is not installed"
    try:
        result = subprocess.run([name, *arguments], check=False, capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        return None, f"{name} did not finish in {timeout} s"
    return result, None


def triangle_estimate(text, meshes):
    # Flattening preserves prototype references. Counting their definitions once would understate the cost.
    if re.search(r'\binstanceable\s*=\s*true|\bdef PointInstancer\b|\bover "Flattened_Prototype_', text):
        return None, "instances require an expanded scene count"
    total = 0
    measured = 0
    for match in FACE_COUNTS.finditer(text):
        samples = re.findall(r"\[([^\]]*)\]", match[2])
        counts = set()
        for sample in samples:
            faces = [value.strip() for value in sample.split(",") if value.strip()]
            if any(not value.isdecimal() for value in faces):
                return None, "unrecognized face counts"
            counts.add(sum(max(0, int(value) - 2) for value in faces))
        if len(counts) != 1 or (match[1] and re.search(r"\bNone\b", match[2])):
            return None, "triangle count varies over time or has missing samples"
        total += counts.pop()
        measured += 1
    if measured != meshes:
        return None, "could not identify one face count attribute per mesh"
    return total, None


def geometry(path):
    result, problem = run_tool("usdcat", ["--flatten", str(path)])
    if problem:
        return {"unavailable": problem}
    if result.returncode != 0:
        return {"unavailable": result.stderr.strip()[:300] or "usdcat could not read the file"}
    text = result.stdout
    meshes = len(re.findall(r"^\s*def Mesh\b", text, re.MULTILINE))
    triangles, reason = triangle_estimate(text, meshes)

    def setting(pattern):
        found = re.search(pattern, text)
        return found.group(1) if found else None

    number = r"([-+]?(?:\d+\.?\d*|\.\d+)(?:[Ee][-+]?\d+)?)"
    return {
        "meshes": meshes,
        "triangles": triangles,
        "trianglesUnavailable": reason,
        "materials": len(re.findall(r"^\s*def Material\b", text, re.MULTILINE)),
        "skeletons": len(re.findall(r"^\s*def Skeleton\b", text, re.MULTILINE)),
        "animations": len(re.findall(r"^\s*def SkelAnimation\b", text, re.MULTILINE)),
        "upAxis": setting(r'upAxis\s*=\s*"(\w)"'),
        "metersPerUnit": setting(r"metersPerUnit\s*=\s*([\d.eE+-]+)"),
        "defaultPrim": setting(r'defaultPrim\s*=\s*"([^"]+)"'),
        "timeCodesPerSecond": setting(r"\btimeCodesPerSecond\s*=\s*" + number),
        "startTimeCode": setting(r"\bstartTimeCode\s*=\s*" + number),
        "endTimeCode": setting(r"\bendTimeCode\s*=\s*" + number),
    }


def validation(path):
    result, problem = run_tool("usdchecker", ["--arkit", str(path)])
    if problem:
        return {"unavailable": problem}
    # One broken material setting repeats per material, so report each kind of failure once with its count.
    kinds = {}
    for line in (result.stdout + result.stderr).splitlines():
        rule = re.search(r"^\s*(Error|Warning):\s*\(([^)]+)\)\s*(.*)", line)
        if rule:
            entry = kinds.setdefault((rule.group(1), rule.group(2)), {"count": 0, "example": rule.group(3).strip()})
            entry["count"] += 1
    messages = [f"{level} ×{entry['count']} {rule}: {entry['example']}" for (level, rule), entry in kinds.items()]
    return {"passed": result.returncode == 0, "messages": messages[:15], "more": max(0, len(messages) - 15)}


def megabytes(count):
    return f"{count / 1_048_576:.1f} MB"


def report(path, skip_geometry):
    textures, layers, others = package_contents(path)
    return {
        "file": str(path),
        "bytes": path.stat().st_size,
        "textures": sorted(textures, key=lambda item: -item["bytes"]),
        "layers": layers,
        "others": others,
        "geometry": {"unavailable": "skipped"} if skip_geometry else geometry(path),
        "validation": validation(path),
    }


def print_report(item):
    print(f"\n== {item['file']}")
    print(f"   size: {megabytes(item['bytes'])}")
    shape = item["geometry"]
    if "unavailable" in shape:
        print(f"   geometry: not measured ({shape['unavailable']})")
    else:
        count = (f"triangles unavailable ({shape['trianglesUnavailable']})" if shape["triangles"] is None
                 else f"{shape['triangles']:,} estimated triangles")
        print(f"   geometry: {count}, {shape['meshes']} mesh definitions, {shape['materials']} materials, "
              f"{shape['skeletons']} skeletons, {shape['animations']} skeletal animations")
        duration = ""
        start = float(shape["startTimeCode"] or 0)
        rate = float(shape["timeCodesPerSecond"] or 0)
        if shape["endTimeCode"] and rate > 0 and float(shape["endTimeCode"]) >= start:
            duration = f", animation ≈ {(float(shape['endTimeCode']) - start) / rate:.1f} s"
        print(f"   scene: upAxis {shape['upAxis'] or 'unset'}, metersPerUnit {shape['metersPerUnit'] or 'unset'}, "
              f"defaultPrim {shape['defaultPrim'] or 'unset'}{duration}")
    total = sum(texture["bytes"] for texture in item["textures"])
    print(f"   textures: {len(item['textures'])} files, {megabytes(total)} compressed")
    for texture in item["textures"][:10]:
        pixels = f"{texture['pixels'][0]}×{texture['pixels'][1]}" if texture["pixels"] else "size not read"
        print(f"     {pixels:>12}  {megabytes(texture['bytes']):>9}  {texture['name']}")
    if len(item["textures"]) > 10:
        print(f"     … {len(item['textures']) - 10} more")
    check = item["validation"]
    if "unavailable" in check:
        print(f"   usdchecker --arkit: not run ({check['unavailable']})")
    else:
        print(f"   usdchecker --arkit: {'passed' if check['passed'] else 'FAILED'}")
        for message in check["messages"]:
            print(f"     {message[:220]}")
        if check["more"]:
            print(f"     … {check['more']} more kinds of failure")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("files", nargs="+", metavar="FILE.usdz", type=Path)
    parser.add_argument("--json", action="store_true", help="print the measurements as JSON")
    parser.add_argument("--skip-geometry", action="store_true", help="do not flatten the scene to count triangles")
    arguments = parser.parse_args()

    reports = []
    for path in arguments.files:
        if not path.is_file():
            parser.error(f"not a file: {path}")
        if not zipfile.is_zipfile(path):
            parser.error(f"not a USDZ package: {path}")
        reports.append(report(path, arguments.skip_geometry))
    if arguments.json:
        print(json.dumps(reports, indent=2))
    else:
        for item in reports:
            print_report(item)
    return 1 if any(item["validation"].get("passed") is False for item in reports) else 0


if __name__ == "__main__":
    sys.exit(main())
