#!/usr/bin/env python3
# @file: audit_privacy_manifest.py
# @desc: audit PrivacyInfo XcodeGen and signing settings
"""Offline audit of PrivacyInfo.xcprivacy, encryption compliance and signing settings.

Usage:
    python3 audit_privacy_manifest.py <project-dir> [--json]

Standard library only, Python 3.9+, read-only. Matches Required Reason API usage
in Swift/Obj-C sources against PrivacyInfo.xcprivacy declarations (including non-empty
reason arrays) and inspects project.yml, Info.plist, project.pbxproj and xcconfig for
ITSAppUsesNonExemptEncryption, automatic signing and leaked signing artifacts.
"""

from __future__ import annotations

import argparse
import json
import os
import plistlib
import re
import sys
from pathlib import Path

SKIP_DIRS = {".git", ".build", "build", "DerivedData", "Pods", "Carthage", "node_modules", ".swiftpm"}
SIGNING_SECRET_SUFFIXES = {".p8", ".p12", ".mobileprovision"}

REQUIRED_REASON_RULES = (
    (
        "NSPrivacyAccessedAPICategoryUserDefaults",
        "CA92.1",
        re.compile(r"\bUserDefaults\b|@AppStorage\b|\bNSUserDefaults\b"),
    ),
    (
        "NSPrivacyAccessedAPICategoryFileTimestamp",
        "C617.1",
        re.compile(
            r"\.(?:creationDateKey|contentModificationDateKey|contentAccessDateKey|fileModificationDate)\b"
            r"|\bFileAttributeKey\.(?:creationDate|modificationDate)\b|\b(?:f?stat|lstat)\s*\("
        ),
    ),
    (
        "NSPrivacyAccessedAPICategorySystemBootTime",
        "35F9.1",
        re.compile(r"\bsystemUptime\b|\bmach_absolute_time\s*\(|\bCACurrentMediaTime\s*\("),
    ),
    (
        "NSPrivacyAccessedAPICategoryDiskSpace",
        "E174.1",
        re.compile(
            r"\bvolumeAvailableCapacity(?:ForImportantUsage|ForOpportunisticUsage)?Key\b"
            r"|\bsystemFreeSize\b|\bstatfs\s*\("
        ),
    ),
    (
        "NSPrivacyAccessedAPICategoryActiveKeyboards",
        "54BD.1",
        re.compile(r"\bactiveInputModes\b"),
    ),
)

FILE_CONTEXT_HINT = re.compile(
    r"\b(?:FileManager|URLResourceValues|resourceValues|attributesOfItem|FileAttributeKey)\b"
)
FILE_PROP_ACCESS = re.compile(r"\.(?:creationDate|modificationDate)\b")


def parse_privacy_manifest(path: Path) -> tuple[set[str], list[str]]:
    data = plistlib.loads(path.read_bytes())
    declared: set[str] = set()
    missing_reasons: list[str] = []
    for entry in data.get("NSPrivacyAccessedAPITypes", []):
        if not isinstance(entry, dict) or not entry.get("NSPrivacyAccessedAPIType"):
            continue
        category = str(entry["NSPrivacyAccessedAPIType"])
        reasons = entry.get("NSPrivacyAccessedAPITypeReasons")
        valid_reasons = [r for r in reasons if isinstance(r, str) and r.strip()] if isinstance(reasons, list) else []
        if not valid_reasons:
            missing_reasons.append(category)
        else:
            declared.add(category)
    return declared, missing_reasons


def audit_project(project_dir: Path) -> dict[str, object]:
    issues: list[dict[str, str]] = []

    def add(severity: str, rule: str, path: str, message: str) -> None:
        issues.append({"severity": severity, "rule": rule, "path": path, "message": message})

    manifests: list[Path] = []
    source_files: list[Path] = []
    config_files: list[Path] = []

    for base, dirs, files in os.walk(project_dir):
        dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS)
        base_path = Path(base)
        for name in sorted(files):
            full = base_path / name
            rel = full.relative_to(project_dir).as_posix()
            if full.suffix.lower() in SIGNING_SECRET_SUFFIXES:
                add("high", "signing-secret-in-repo", rel, f"Signing or credential file '{name}' found inside project tree; keep keys and provisioning profiles outside Git.")
                continue
            if name == "PrivacyInfo.xcprivacy":
                manifests.append(full)
            elif full.suffix in (".swift", ".m", ".mm"):
                source_files.append(full)
            elif (
                name in ("project.yml", "project.pbxproj")
                or full.suffix == ".xcconfig"
                or (full.suffix == ".plist" and "Info" in name)
            ):
                config_files.append(full)

    used_categories: dict[str, str] = {}
    for src in source_files:
        text = src.read_text(encoding="utf-8", errors="replace")
        rel = src.relative_to(project_dir).as_posix()
        for category, _, pattern in REQUIRED_REASON_RULES:
            if category not in used_categories and pattern.search(text):
                used_categories[category] = rel
        if (
            "NSPrivacyAccessedAPICategoryFileTimestamp" not in used_categories
            and FILE_CONTEXT_HINT.search(text)
            and FILE_PROP_ACCESS.search(text)
        ):
            used_categories["NSPrivacyAccessedAPICategoryFileTimestamp"] = rel

    declared_categories: set[str] = set()
    if not manifests:
        add("high", "missing-privacy-manifest", str(project_dir), "Missing PrivacyInfo.xcprivacy manifest.")
    else:
        for manifest in manifests:
            rel = manifest.relative_to(project_dir).as_posix()
            try:
                declared, missing_reasons = parse_privacy_manifest(manifest)
            except (plistlib.InvalidFileException, OSError, ValueError) as exc:
                add("high", "invalid-privacy-manifest", rel, f"Could not parse plist: {exc}")
            else:
                declared_categories.update(declared)
                for category in missing_reasons:
                    add("high", "empty-privacy-reasons", rel, f"{category} has empty or missing NSPrivacyAccessedAPITypeReasons (triggers ITMS-91053).")

    reason_by_category = {cat: code for cat, code, _ in REQUIRED_REASON_RULES}
    for category, sample_file in sorted(used_categories.items()):
        if category not in declared_categories:
            add(
                "high",
                "undeclared-required-reason-api",
                sample_file,
                f"Uses {category} without declaring it in PrivacyInfo.xcprivacy (e.g. reason {reason_by_category[category]}).",
            )
    for category in sorted(declared_categories - set(used_categories)):
        add(
            "low",
            "unused-privacy-category",
            manifests[0].relative_to(project_dir).as_posix() if manifests else "PrivacyInfo.xcprivacy",
            f"Declares {category} but no direct usage was found in app source (confirm whether an embedded dependency requires it).",
        )

    has_encryption_key = False
    for cfg in config_files:
        rel = cfg.relative_to(project_dir).as_posix()
        text = cfg.read_text(encoding="utf-8", errors="replace")
        if "ITSAppUsesNonExemptEncryption" in text:
            has_encryption_key = True
        if cfg.name == "project.yml":
            if re.search(r"CODE_SIGN_STYLE\s*:\s*Manual\b", text):
                add("medium", "manual-signing", rel, "Uses manual signing in project.yml; prefer CODE_SIGN_STYLE: Automatic.")
            if re.search(r"PROVISIONING_PROFILE_SPECIFIER\s*:", text):
                add("medium", "hardcoded-provisioning-profile", rel, "Hardcoded PROVISIONING_PROFILE_SPECIFIER in project.yml; let automatic signing manage profiles.")
            if re.search(r"PRODUCT_BUNDLE_IDENTIFIER\s*:\s*[^\s#]+\.(?:dev|staging)\b", text, re.IGNORECASE):
                add("medium", "suffixed-bundle-id", rel, "Avoid .dev or .staging bundle ID suffixes; keep one canonical bundle ID per app.")

    if not has_encryption_key:
        add("medium", "missing-encryption-compliance", str(project_dir), "ITSAppUsesNonExemptEncryption not found in Info.plist, project.yml, project.pbxproj or xcconfig.")

    return {
        "project": str(project_dir),
        "manifests": [m.relative_to(project_dir).as_posix() for m in manifests],
        "used_categories": sorted(used_categories),
        "declared_categories": sorted(declared_categories),
        "high": sum(1 for item in issues if item["severity"] == "high"),
        "medium": sum(1 for item in issues if item["severity"] == "medium"),
        "low": sum(1 for item in issues if item["severity"] == "low"),
        "issues": issues,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Audit Apple PrivacyInfo.xcprivacy and CLI bootstrap compliance.")
    parser.add_argument("project_dir", type=Path)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    if not args.project_dir.is_dir():
        print(f"Missing project directory: {args.project_dir}", file=sys.stderr)
        return 2
    result = audit_project(args.project_dir)
    if args.json:
        print(json.dumps(result, indent=2))
    else:
        print(
            f"Audited {len(result['manifests'])} privacy manifest(s): "
            f"{result['high']} high, {result['medium']} medium, {result['low']} low."
        )
        for item in result["issues"]:
            print(f"  [{item['severity'].upper()}] {item['path']} ({item['rule']}): {item['message']}")
    return 1 if result["high"] else 0


if __name__ == "__main__":
    sys.exit(main())
