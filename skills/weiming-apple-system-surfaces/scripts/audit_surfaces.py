#!/usr/bin/env python3
# @file: audit_surfaces.py
# @desc: audit WidgetKit ActivityKit and AppIntents code
"""Offline audit for Apple WidgetKit, ActivityKit and AppIntents targets.

Usage:
    python3 audit_surfaces.py <project-dir> [--json]

Standard library only, Python 3.9+, read-only. Checks App Group parity across
entitlements and Swift suiteName references, NSSupportsLiveActivities wiring,
synchronous network fetches in widgets, WidgetKit containerBackground and
AppShortcutsProvider phrase hygiene.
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

SWIFT_APP_GROUP_REF = re.compile(
    r"""(?:UserDefaults\s*\(\s*suiteName\s*:|containerURL\s*\(\s*forSecurityApplicationGroupIdentifier\s*:)\s*"(group\.[^"]+)" """.strip()
)
LIVE_ACTIVITY_CONFIG_TRUE = re.compile(
    r"(?i)(?:INFOPLIST_KEY_)?NSSupportsLiveActivities\s*[:=]\s*(?:true|YES)\b"
)


def read_app_groups(path: Path) -> set[str]:
    data = plistlib.loads(path.read_bytes())
    groups = data.get("com.apple.security.application-groups", [])
    return {str(g) for g in groups if isinstance(g, str)} if isinstance(groups, list) else set()


def check_live_activities_enabled(config_files: list[Path]) -> bool:
    for cfg in config_files:
        if cfg.suffix == ".plist":
            try:
                data = plistlib.loads(cfg.read_bytes())
            except (plistlib.InvalidFileException, OSError, ValueError):
                text = cfg.read_text(encoding="utf-8", errors="replace")
                if re.search(r"<key>\s*NSSupportsLiveActivities\s*</key>\s*<true\s*/>", text):
                    return True
            else:
                if isinstance(data, dict) and data.get("NSSupportsLiveActivities") is True:
                    return True
        else:
            text = cfg.read_text(encoding="utf-8", errors="replace")
            if LIVE_ACTIVITY_CONFIG_TRUE.search(text):
                return True
    return False


def audit_project(project_dir: Path) -> dict[str, object]:
    issues: list[dict[str, str]] = []

    def add(severity: str, rule: str, path: str, message: str) -> None:
        issues.append({"severity": severity, "rule": rule, "path": path, "message": message})

    swift_files: list[tuple[str, str]] = []
    config_files: list[Path] = []
    all_entitlements: dict[str, set[str]] = {}

    for base, dirs, files in os.walk(project_dir):
        dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS)
        base_path = Path(base)
        for name in sorted(files):
            full = base_path / name
            rel = full.relative_to(project_dir).as_posix()
            if full.suffix == ".swift":
                swift_files.append((rel, full.read_text(encoding="utf-8", errors="replace")))
            elif full.suffix == ".entitlements":
                try:
                    all_entitlements[rel] = read_app_groups(full)
                except (plistlib.InvalidFileException, OSError, ValueError) as exc:
                    add("medium", "invalid-entitlements", rel, f"Could not parse entitlements plist: {exc}")
            elif (
                name in ("project.yml", "project.pbxproj")
                or full.suffix == ".xcconfig"
                or (full.suffix == ".plist" and "Info" in name)
            ):
                config_files.append(full)

    combined_swift = "\n".join(text for _, text in swift_files)

    uses_live_activity = bool(re.search(r"\bActivityAttributes\b|\bActivity<[^>]+>\.request\(", combined_swift))
    if uses_live_activity and not check_live_activities_enabled(config_files):
        add(
            "high",
            "missing-live-activities-plist-key",
            str(project_dir),
            "Uses ActivityKit without NSSupportsLiveActivities = true in Info.plist, project.yml, project.pbxproj or xcconfig.",
        )

    all_declared_groups: set[str] = set().union(*all_entitlements.values()) if all_entitlements else set()
    if len(all_entitlements) >= 2 and all_declared_groups:
        shared_by_all = set.intersection(*all_entitlements.values())
        if not shared_by_all:
            add(
                "high",
                "mismatched-app-groups",
                ", ".join(sorted(all_entitlements)),
                f"Entitlement files do not share a common App Group ({sorted(all_declared_groups)}); app and extensions cannot share state.",
            )

    referenced_groups: dict[str, str] = {}
    for rel, text in swift_files:
        for match in SWIFT_APP_GROUP_REF.finditer(text):
            referenced_groups.setdefault(match.group(1), rel)
    for group_id, rel in sorted(referenced_groups.items()):
        if group_id not in all_declared_groups:
            add(
                "high",
                "undeclared-app-group",
                rel,
                f"Code references App Group '{group_id}' which is not declared in any .entitlements file.",
            )

    for rel, text in swift_files:
        is_widget_file = "import WidgetKit" in text or "TimelineProvider" in text or "ActivityConfiguration" in text
        for line_no, line in enumerate(text.splitlines(), 1):
            stripped = line.lstrip()
            if stripped.startswith("//"):
                continue
            if is_widget_file and re.search(r"\bData\s*\(\s*contentsOf\s*:", line):
                add("high", "sync-fetch-in-widget", f"{rel}:{line_no}", "Synchronous Data(contentsOf:) in a widget/Live Activity risks watchdog termination and memory spikes; pre-stage small thumbnails in the App Group.")
            if re.search(r"\bIntentTimelineProvider\b", line) and "AppIntentTimelineProvider" not in line:
                add("low", "legacy-intent-timeline-provider", f"{rel}:{line_no}", "Legacy SiriKit IntentTimelineProvider found; prefer AppIntentTimelineProvider on iOS 17+.")
            if "AppShortcutParameterPresentationTitle" in line:
                add("low", "deprecated-shortcut-presentation", f"{rel}:{line_no}", "AppShortcutParameterPresentationTitle is deprecated; use init(for:summary:optionsCollections:).")

        if "AppShortcutsProvider" in text and "AppShortcut(" in text and "applicationName" not in text:
            add(
                "medium",
                "shortcut-missing-app-name",
                rel,
                "AppShortcutsProvider defines AppShortcut phrases without \\.applicationName; Siri requires the app name in every phrase.",
            )

    uses_home_lock_widget = bool(re.search(r"\b(?:StaticConfiguration|AppIntentConfiguration)\b", combined_swift))
    if uses_home_lock_widget and "containerBackground" not in combined_swift:
        add(
            "medium",
            "missing-widget-container-background",
            str(project_dir),
            "WidgetKit widget configuration has no containerBackground(for: .widget) modifier; required for modern Liquid Glass and tinted Home Screens.",
        )

    return {
        "project": str(project_dir),
        "swift_files": len(swift_files),
        "entitlement_files_with_groups": sum(1 for groups in all_entitlements.values() if groups),
        "high": sum(1 for item in issues if item["severity"] == "high"),
        "medium": sum(1 for item in issues if item["severity"] == "medium"),
        "low": sum(1 for item in issues if item["severity"] == "low"),
        "issues": issues,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Audit Apple WidgetKit, ActivityKit and AppIntents projects offline.")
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
            f"Scanned {result['swift_files']} Swift file(s): "
            f"{result['high']} high, {result['medium']} medium, {result['low']} low."
        )
        for item in result["issues"]:
            print(f"  [{item['severity'].upper()}] {item['path']} ({item['rule']}): {item['message']}")
    return 1 if result["high"] else 0


if __name__ == "__main__":
    sys.exit(main())
