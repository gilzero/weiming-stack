#!/usr/bin/env python3
# @file: check_play_assets.py
# @desc: validate Google Play listings and media
"""Validate Google Play Store listing text and graphics offline.

Usage:
    python3 check_play_assets.py <play-dir> [--json] [--strict-tablet]

Standard library only, Python 3.9+. Checks Gradle Play Publisher directories
(play/listings/<locale>/... or play/<locale>/...) and release notes against
Google Play character limits, exact image dimensions, aspect ratios, file size
caps and PNG alpha-channel prohibitions.
"""

from __future__ import annotations

import argparse
import json
import re
import struct
import sys
from pathlib import Path

TEXT_LIMITS = {
    "title.txt": 30,
    "short-description.txt": 80,
    "full-description.txt": 4000,
}
RELEASE_NOTE_LIMIT = 500
PROHIBITED_COPY = re.compile(
    r"(?i)(?:(?<!\w)#1\b|\b(?:best app|top rated|download now|install now|free download|50% off)\b)"
)
IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg"}
MB = 1_048_576

BUCKET_ALIASES = {
    "icon": "icon",
    "feature-graphic": "feature-graphic",
    "phone-screenshots": "phone-screenshots",
    "tablet-screenshots": "tablet-7",
    "seven-inch-screenshots": "tablet-7",
    "large-tablet-screenshots": "tablet-10",
    "ten-inch-screenshots": "tablet-10",
    "wear-screenshots": "wear",
    "tv-screenshots": "tv",
    "tv-banner": "tv-banner",
}


def png_has_trns_chunk(raw: bytes) -> bool:
    pos = 8
    total = len(raw)
    while pos + 8 <= total:
        length = struct.unpack(">I", raw[pos : pos + 4])[0]
        chunk_type = raw[pos + 4 : pos + 8]
        if chunk_type == b"tRNS":
            return True
        if chunk_type in (b"IDAT", b"IEND"):
            return False
        next_pos = pos + 12 + length
        if next_pos <= pos or next_pos > total:
            return False
        pos = next_pos
    return False


def inspect_image(path: Path) -> dict[str, object]:
    try:
        raw = path.read_bytes()
    except OSError as exc:
        return {"error": f"unreadable image: {exc}", "bytes": 0}
    size = len(raw)
    suffix = path.suffix.lower()
    if suffix == ".png":
        if len(raw) < 26 or not raw.startswith(b"\x89PNG\r\n\x1a\n"):
            return {"error": "invalid PNG header", "bytes": size}
        width, height = struct.unpack(">II", raw[16:24])
        if width <= 0 or height <= 0:
            return {"error": f"invalid PNG dimensions {width}x{height}", "bytes": size}
        color_type = raw[25]
        # PNG color types 4 (grey+alpha) and 6 (RGBA) carry an alpha channel.
        has_alpha = color_type in (4, 6) or png_has_trns_chunk(raw)
        return {
            "width": width,
            "height": height,
            "bytes": size,
            "format": "png",
            "has_alpha": has_alpha,
        }
    if suffix in (".jpg", ".jpeg"):
        if len(raw) < 4 or not raw.startswith(b"\xff\xd8"):
            return {"error": "invalid JPEG header", "bytes": size}
        pos = 2
        while pos + 4 <= len(raw):
            if raw[pos] != 0xFF:
                break
            while pos < len(raw) and raw[pos] == 0xFF:
                pos += 1
            if pos >= len(raw):
                break
            marker = raw[pos]
            pos += 1
            if marker in (0xD9, 0xDA):
                break
            if pos + 2 > len(raw):
                break
            length = struct.unpack(">H", raw[pos : pos + 2])[0]
            if length < 2 or pos + length > len(raw):
                break
            if 0xC0 <= marker <= 0xCF and marker not in (0xC4, 0xC8, 0xCC) and length >= 7:
                height, width = struct.unpack(">HH", raw[pos + 3 : pos + 7])
                if width <= 0 or height <= 0:
                    return {"error": f"invalid JPEG dimensions {width}x{height}", "bytes": size}
                return {
                    "width": width,
                    "height": height,
                    "bytes": size,
                    "format": "jpeg",
                    "has_alpha": False,
                }
            pos += length
        return {"error": "could not read JPEG SOF dimensions", "bytes": size}
    return {"error": f"unsupported image extension {suffix}", "bytes": size}


def find_locales(play_dir: Path) -> list[Path]:
    listings_dir = play_dir / "listings"
    base = listings_dir if listings_dir.is_dir() else play_dir
    locales: list[Path] = []
    for child in sorted(base.iterdir()):
        if not child.is_dir() or child.name in ("release-notes", "products", "subscriptions"):
            continue
        if child.name.startswith("."):
            continue
        locales.append(child)
    return locales


def read_text_strict(path: Path) -> tuple[str | None, str | None]:
    try:
        return path.read_text(encoding="utf-8"), None
    except (OSError, UnicodeDecodeError) as exc:
        return None, f"could not read UTF-8 text: {exc}"


def validate_bucket(
    bucket_kind: str, files: list[Path], locale_name: str, issues: list[dict[str, str]]
) -> None:
    def add(severity: str, path: Path, message: str) -> None:
        issues.append({"severity": severity, "locale": locale_name, "path": str(path), "message": message})

    if bucket_kind == "feature-graphic":
        if len(files) != 1:
            add("error", files[0].parent if files else Path("feature-graphic"), f"expected exactly 1 feature graphic, found {len(files)}")
        for path in files:
            info = inspect_image(path)
            if "error" in info:
                add("error", path, str(info["error"]))
                continue
            if (info["width"], info["height"]) != (1024, 500):
                add("error", path, f"feature graphic must be 1024x500 px (found {info['width']}x{info['height']})")
            if info["has_alpha"]:
                add("error", path, "feature graphic must be an opaque 24-bit PNG or JPEG (alpha channel found)")
            if int(info["bytes"]) > 15 * MB:
                add("error", path, "feature graphic exceeds 15 MB limit")
        return

    if bucket_kind == "icon":
        if len(files) != 1:
            add("error", files[0].parent if files else Path("icon"), f"expected exactly 1 app icon, found {len(files)}")
        for path in files:
            info = inspect_image(path)
            if "error" in info:
                add("error", path, str(info["error"]))
                continue
            if info["format"] != "png" or (info["width"], info["height"]) != (512, 512):
                add("error", path, f"app icon must be a 512x512 PNG (found {info['format']} {info['width']}x{info['height']})")
            if int(info["bytes"]) > 1 * MB:
                add("error", path, "app icon exceeds 1 MB limit")
        return

    if bucket_kind == "tv-banner":
        if len(files) != 1:
            add("error", files[0].parent if files else Path("tv-banner"), f"expected exactly 1 TV banner, found {len(files)}")
        for path in files:
            info = inspect_image(path)
            if "error" in info:
                add("error", path, str(info["error"]))
                continue
            if (info["width"], info["height"]) != (1280, 720):
                add("error", path, f"TV banner must be 1280x720 px (found {info['width']}x{info['height']})")
            if info["has_alpha"]:
                add("error", path, "TV banner must be opaque (alpha channel found)")
        return

    if bucket_kind == "phone-screenshots":
        if not (2 <= len(files) <= 8):
            add("error", files[0].parent if files else Path("phone-screenshots"), f"phone-screenshots requires 2-8 images (found {len(files)})")
    elif bucket_kind in ("tablet-7", "tablet-10", "wear", "tv") and len(files) > 8:
        add("error", files[0].parent, f"{bucket_kind} accepts at most 8 images (found {len(files)})")

    for path in files:
        info = inspect_image(path)
        if "error" in info:
            add("error", path, str(info["error"]))
            continue
        width = int(info["width"])
        height = int(info["height"])
        short_edge, long_edge = min(width, height), max(width, height)
        if info["has_alpha"]:
            add("error", path, "screenshot must be opaque 24-bit PNG or JPEG (alpha channel found)")
        if int(info["bytes"]) > 8 * MB:
            add("error", path, "screenshot exceeds 8 MB limit")
        if bucket_kind == "phone-screenshots":
            if short_edge < 320 or long_edge > 3840:
                add("error", path, f"phone screenshot edges must be 320-3840 px (found {width}x{height})")
            if long_edge > short_edge * 2:
                add("error", path, f"phone screenshot aspect ratio exceeds 2:1 (found {width}x{height})")
        elif bucket_kind in ("tablet-7", "tablet-10"):
            if short_edge < 1080 or long_edge > 7680:
                add("error", path, f"tablet screenshot needs short edge >= 1080 and long <= 7680 px (found {width}x{height})")
        elif bucket_kind == "wear":
            if width != height or width < 384:
                add("error", path, f"Wear OS screenshot must be 1:1 and >= 384x384 px (found {width}x{height})")
        elif bucket_kind == "tv" and (
            width < 1920 or height < 1080 or abs(width / height - 16 / 9) > 0.02
        ):
            add("error", path, f"Android TV screenshot must be 16:9 and >= 1920x1080 px (found {width}x{height})")


def validate_play_dir(play_dir: Path, strict_tablet: bool = False) -> dict[str, object]:
    issues: list[dict[str, str]] = []
    locales = find_locales(play_dir)
    if not locales:
        issues.append({"severity": "error", "locale": "-", "path": str(play_dir), "message": "no locale directories found"})

    default_locale = None
    default_lang_file = play_dir / "default-language.txt"
    if default_lang_file.is_file():
        text, err = read_text_strict(default_lang_file)
        if err:
            issues.append({"severity": "error", "locale": "-", "path": str(default_lang_file), "message": err})
        elif text and text.strip():
            default_locale = text.strip()
    if default_locale is None and len(locales) == 1:
        default_locale = locales[0].name

    checked_locales: list[str] = []
    for locale_dir in locales:
        locale_name = locale_dir.name
        checked_locales.append(locale_name)
        for filename, limit in TEXT_LIMITS.items():
            text_file = locale_dir / filename
            if not text_file.is_file():
                continue
            raw_text, err = read_text_strict(text_file)
            if err is not None:
                issues.append({"severity": "error", "locale": locale_name, "path": str(text_file), "message": err})
                continue
            content = (raw_text or "").strip()
            if not content:
                issues.append({"severity": "error", "locale": locale_name, "path": str(text_file), "message": f"{filename} is empty"})
            elif len(content) > limit:
                issues.append({"severity": "error", "locale": locale_name, "path": str(text_file), "message": f"{filename} is {len(content)} chars (limit {limit})"})
            if PROHIBITED_COPY.search(content):
                issues.append({"severity": "warning", "locale": locale_name, "path": str(text_file), "message": "contains promotional phrase that commonly triggers Play policy rejection"})

        graphics_dir = locale_dir / "graphics"
        has_graphics_dir = graphics_dir.is_dir()
        graphics_root = graphics_dir if has_graphics_dir else locale_dir
        found_buckets: dict[str, int] = {}
        for folder_name, bucket_kind in BUCKET_ALIASES.items():
            bucket_dir = graphics_root / folder_name
            if not bucket_dir.is_dir():
                continue
            images = sorted(
                path for path in bucket_dir.iterdir() if path.is_file() and path.suffix.lower() in IMAGE_SUFFIXES
            )
            if not images:
                issues.append({"severity": "error", "locale": locale_name, "path": str(bucket_dir), "message": "graphics folder contains no PNG/JPEG images"})
                continue
            found_buckets[bucket_kind] = found_buckets.get(bucket_kind, 0) + len(images)
            validate_bucket(bucket_kind, images, locale_name, issues)

        is_primary = default_locale is None or locale_name == default_locale
        requires_graphics = is_primary or has_graphics_dir or bool(found_buckets)
        missing_severity = "error" if requires_graphics else "warning"
        if "feature-graphic" not in found_buckets:
            issues.append({
                "severity": missing_severity,
                "locale": locale_name,
                "path": str(graphics_root),
                "message": (
                    "missing mandatory feature-graphic (1024x500)"
                    if requires_graphics
                    else "no localized feature-graphic staged (will inherit default locale graphics)"
                ),
            })
        if "phone-screenshots" not in found_buckets:
            issues.append({
                "severity": missing_severity,
                "locale": locale_name,
                "path": str(graphics_root),
                "message": (
                    "missing mandatory phone-screenshots (2-8 images)"
                    if requires_graphics
                    else "no localized phone-screenshots staged (will inherit default locale graphics)"
                ),
            })
        if strict_tablet and requires_graphics:
            tablet_count = found_buckets.get("tablet-7", 0) + found_buckets.get("tablet-10", 0)
            if tablet_count < 4:
                issues.append({
                    "severity": "error",
                    "locale": locale_name,
                    "path": str(graphics_root),
                    "message": f"large-screen featuring requires at least 4 tablet screenshots (found {tablet_count})",
                })

    notes_root = play_dir / "release-notes"
    if notes_root.is_dir():
        for note_file in sorted(notes_root.rglob("*.txt")):
            raw_text, err = read_text_strict(note_file)
            if err is not None:
                issues.append({"severity": "error", "locale": note_file.parent.name, "path": str(note_file), "message": err})
                continue
            content = (raw_text or "").strip()
            if len(content) > RELEASE_NOTE_LIMIT:
                issues.append({"severity": "error", "locale": note_file.parent.name, "path": str(note_file), "message": f"release notes are {len(content)} chars (limit {RELEASE_NOTE_LIMIT})"})

    return {
        "play_dir": str(play_dir),
        "locales": checked_locales,
        "errors": sum(1 for item in issues if item["severity"] == "error"),
        "warnings": sum(1 for item in issues if item["severity"] == "warning"),
        "issues": issues,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Validate Google Play listing assets offline.")
    parser.add_argument("play_dir", type=Path, help="Path to app/src/main/play (or flavor play dir)")
    parser.add_argument("--json", action="store_true", help="Emit machine-readable JSON")
    parser.add_argument("--strict-tablet", action="store_true", help="Require >= 4 tablet screenshots")
    args = parser.parse_args(argv)
    if not args.play_dir.is_dir():
        print(f"Missing play directory: {args.play_dir}", file=sys.stderr)
        return 2
    report = validate_play_dir(args.play_dir, strict_tablet=args.strict_tablet)
    if args.json:
        print(json.dumps(report, indent=2))
    else:
        for issue in report["issues"]:
            print(f"[{issue['severity'].upper()}] ({issue['locale']}) {issue['path']}: {issue['message']}")
        print(
            f"Checked {len(report['locales'])} locale(s): {report['errors']} error(s), {report['warnings']} warning(s)."
        )
    return 1 if report["errors"] else 0


if __name__ == "__main__":
    sys.exit(main())
