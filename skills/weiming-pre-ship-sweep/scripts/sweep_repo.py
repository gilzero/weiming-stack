#!/usr/bin/env python3
# @file: sweep_repo.py
# @desc: run offline release readiness verifiers
"""Run all applicable Weiming Stack offline pre-ship verifiers for a repository.

Usage:
    python3 sweep_repo.py <repo-dir> [--lanes a,b] [--china] [--strict-tablet]
                          [--catalog path/to/places.json] [--json]

Standard library only, Python 3.9+, strictly read-only. Detects platform lanes
present in <repo-dir>, runs each matching bundled skill script with --json, and
emits a consolidated SHIP or NOT YET report.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from pathlib import Path

SKILLS_ROOT = Path(__file__).resolve().parents[2]
SKIP_DIRS = {
    ".git",
    "node_modules",
    ".build",
    "build",
    "DerivedData",
    "Pods",
    "Carthage",
    ".gradle",
    ".svelte-kit",
    ".wrangler",
    ".venv",
    "__pycache__",
    "dist",
}

LANE_SCRIPTS: dict[str, tuple[str, str]] = {
    "apple-bootstrap": ("weiming-apple-cli-bootstrap", "scripts/audit_privacy_manifest.py"),
    "apple-ai": ("weiming-apple-on-device-ai", "scripts/inspect_ml_assets.py"),
    "apple-surfaces": ("weiming-apple-system-surfaces", "scripts/audit_surfaces.py"),
    "android-assets": ("weiming-android-store-assets", "scripts/check_play_assets.py"),
    "wechat": ("weiming-wechat-release", "scripts/preflight_wechat.py"),
    "worker": ("weiming-sveltekit-cloudflare", "scripts/check_worker_project.py"),
    "iap": ("weiming-mobile-iap", "scripts/check_billing_setup.py"),
    "china": ("weiming-china-app-compliance", "scripts/audit_china_compliance.py"),
    "atlas": ("weiming-place-atlas-curation", "scripts/check_place_pins.py"),
}

LANE_ALIASES: dict[str, tuple[str, ...]] = {
    "apple": ("apple-bootstrap", "apple-ai", "apple-surfaces"),
    "ai": ("apple-ai",),
    "surfaces": ("apple-surfaces",),
    "android": ("android-assets",),
    "wechat": ("wechat",),
    "worker": ("worker",),
    "web": ("worker",),
    "iap": ("iap",),
    "china": ("china",),
    "atlas": ("atlas",),
}

AI_HINTS = re.compile(r"\b(?:FoundationModels|CoreML|Vision|Speech|LanguageModelSession|MLModel)\b")
SURFACE_HINTS = re.compile(r"\b(?:WidgetKit|ActivityKit|AppIntents|ActivityAttributes|ControlWidget)\b")
IAP_HINTS = re.compile(r"\b(?:StoreKit|BillingClient|com\.android\.billingclient)\b")


def find_play_dirs(repo_dir: Path) -> list[Path]:
    found: list[Path] = []
    for candidate in (
        repo_dir / "app/src/main/play",
        repo_dir / "src/main/play",
        repo_dir / "play",
    ):
        if candidate.is_dir() and (
            (candidate / "listings").is_dir() or (candidate / "release-notes").is_dir()
        ):
            found.append(candidate)
    if found:
        return found
    for base, dirs, _ in os.walk(repo_dir):
        dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS)
        base_path = Path(base)
        if base_path.name == "play" and (
            (base_path / "listings").is_dir() or (base_path / "release-notes").is_dir()
        ):
            found.append(base_path)
    return found


def detect_lanes(repo_dir: Path, include_china: bool, catalog_path: Path | None) -> dict[str, Path]:
    lanes: dict[str, Path] = {}
    has_swift = False
    has_apple_project = False
    has_apple_ai = False
    has_apple_surfaces = False
    has_iap = False
    has_wechat = (
        (repo_dir / "app.json").is_file()
        or (repo_dir / "game.json").is_file()
        or (repo_dir / "project.config.json").is_file()
    )
    has_worker = any(
        (repo_dir / name).is_file() for name in ("wrangler.jsonc", "wrangler.json", "wrangler.toml")
    )

    for base, dirs, files in os.walk(repo_dir):
        base_path = Path(base)
        pruned: list[str] = []
        for directory in sorted(dirs):
            if directory in SKIP_DIRS:
                continue
            if directory.endswith(".xcodeproj"):
                has_apple_project = True
            if directory.endswith((".mlpackage", ".mlmodelc")):
                has_apple_ai = True
                continue
            pruned.append(directory)
        dirs[:] = pruned

        for name in sorted(files):
            full = base_path / name
            if name in ("project.yml", "PrivacyInfo.xcprivacy"):
                has_apple_project = True
            elif name.endswith(".mlmodel"):
                has_apple_ai = True
            elif name.endswith(".entitlements"):
                has_apple_surfaces = True
            elif name.endswith(".storekit"):
                has_iap = True
            elif name.endswith(".swift"):
                has_swift = True
                text = full.read_text(encoding="utf-8", errors="replace")
                if AI_HINTS.search(text):
                    has_apple_ai = True
                if SURFACE_HINTS.search(text):
                    has_apple_surfaces = True
                if IAP_HINTS.search(text):
                    has_iap = True
            elif name.endswith((".kt", ".java", ".versions.toml")) or name in ("build.gradle", "build.gradle.kts"):
                text = full.read_text(encoding="utf-8", errors="replace")
                if IAP_HINTS.search(text):
                    has_iap = True

    if has_apple_project or has_swift:
        lanes["apple-bootstrap"] = repo_dir
    if has_apple_ai:
        lanes["apple-ai"] = repo_dir
    if has_apple_surfaces:
        lanes["apple-surfaces"] = repo_dir

    play_dirs = find_play_dirs(repo_dir)
    if play_dirs:
        lanes["android-assets"] = play_dirs[0]
    if has_wechat:
        lanes["wechat"] = repo_dir
    if has_worker:
        lanes["worker"] = repo_dir
    if has_iap:
        lanes["iap"] = repo_dir
    if include_china:
        lanes["china"] = repo_dir
    if catalog_path is not None:
        lanes["atlas"] = catalog_path

    return lanes


def resolve_requested_lanes(raw_lanes: str | None) -> set[str] | None:
    if not raw_lanes:
        return None
    selected: set[str] = set()
    for token in raw_lanes.split(","):
        key = token.strip().lower()
        if not key:
            continue
        if key in LANE_SCRIPTS:
            selected.add(key)
        elif key in LANE_ALIASES:
            selected.update(LANE_ALIASES[key])
        else:
            raise ValueError(f"Unknown lane {key!r}. Valid lanes: {', '.join(sorted(set(LANE_SCRIPTS) | set(LANE_ALIASES)))}")
    return selected


def run_lane(lane: str, target: Path, strict_tablet: bool) -> dict[str, object]:
    skill_name, rel_script = LANE_SCRIPTS[lane]
    script_path = SKILLS_ROOT / skill_name / rel_script
    if not script_path.is_file():
        return {
            "lane": lane,
            "skill": skill_name,
            "target": str(target),
            "status": "skipped",
            "blockers": 0,
            "should_fix": 0,
            "polish": 0,
            "reason": f"Script unavailable at {script_path}",
            "items": [],
        }

    cmd = [sys.executable, str(script_path), str(target), "--json"]
    if lane == "android-assets" and strict_tablet:
        cmd.append("--strict-tablet")

    proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if proc.returncode not in (0, 1):
        return {
            "lane": lane,
            "skill": skill_name,
            "target": str(target),
            "status": "error",
            "blockers": 1,
            "should_fix": 0,
            "polish": 0,
            "reason": (proc.stderr or proc.stdout).strip() or f"Exited with code {proc.returncode}",
            "items": [],
        }

    try:
        payload = json.loads(proc.stdout)
    except json.JSONDecodeError as exc:
        return {
            "lane": lane,
            "skill": skill_name,
            "target": str(target),
            "status": "error",
            "blockers": 1,
            "should_fix": 0,
            "polish": 0,
            "reason": f"Malformed JSON from {script_path.name}: {exc}",
            "items": [],
        }

    items = payload.get("issues") if "issues" in payload else payload.get("findings", [])
    blockers = int(payload.get("errors", 0)) + int(payload.get("high", 0))
    should_fix = int(payload.get("warnings", 0)) + int(payload.get("medium", 0))
    polish = int(payload.get("low", 0))
    status = "blocked" if blockers else ("warnings" if should_fix or polish else "clean")
    return {
        "lane": lane,
        "skill": skill_name,
        "target": str(target),
        "status": status,
        "blockers": blockers,
        "should_fix": should_fix,
        "polish": polish,
        "items": items if isinstance(items, list) else [],
    }


def sweep_repo(
    repo_dir: Path,
    *,
    requested_lanes: set[str] | None = None,
    include_china: bool = False,
    strict_tablet: bool = False,
    catalog_path: Path | None = None,
) -> dict[str, object]:
    detected = detect_lanes(repo_dir, include_china=include_china, catalog_path=catalog_path)
    if requested_lanes is not None:
        selected_targets: dict[str, Path] = {}
        for lane in sorted(requested_lanes):
            if lane in detected:
                selected_targets[lane] = detected[lane]
            elif lane == "atlas":
                candidate = catalog_path or (repo_dir / "places.json")
                if candidate.is_file():
                    selected_targets[lane] = candidate
            else:
                selected_targets[lane] = repo_dir
        lanes_to_run = selected_targets
    else:
        lanes_to_run = detected

    results = [run_lane(lane, target, strict_tablet=strict_tablet) for lane, target in sorted(lanes_to_run.items())]
    total_blockers = sum(int(r["blockers"]) for r in results)
    total_should_fix = sum(int(r["should_fix"]) for r in results)
    total_polish = sum(int(r["polish"]) for r in results)
    verdict = "NOT YET" if total_blockers else "SHIP"

    return {
        "repo": str(repo_dir),
        "verdict": verdict,
        "lanes_run": [str(r["lane"]) for r in results],
        "blockers": total_blockers,
        "should_fix": total_should_fix,
        "polish": total_polish,
        "results": results,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run all applicable offline pre-ship verifiers for a repo.")
    parser.add_argument("repo_dir", type=Path)
    parser.add_argument("--lanes", type=str, help="Comma-separated lanes or aliases (apple,android,wechat,worker,iap,china,atlas)")
    parser.add_argument("--china", action="store_true", help="Include mainland China compliance lane")
    parser.add_argument("--strict-tablet", action="store_true", help="Require >= 4 tablet screenshots in Android store lane")
    parser.add_argument("--catalog", type=Path, help="Optional place atlas JSON file to check")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)

    if not args.repo_dir.is_dir():
        print(f"Missing repository directory: {args.repo_dir}", file=sys.stderr)
        return 2
    if args.catalog is not None and not args.catalog.is_file():
        print(f"Missing catalog file: {args.catalog}", file=sys.stderr)
        return 2
    try:
        requested = resolve_requested_lanes(args.lanes)
    except ValueError as exc:
        print(str(exc), file=sys.stderr)
        return 2

    report = sweep_repo(
        args.repo_dir,
        requested_lanes=requested,
        include_china=args.china,
        strict_tablet=args.strict_tablet,
        catalog_path=args.catalog,
    )
    if args.json:
        print(json.dumps(report, indent=2, ensure_ascii=False))
    else:
        print(
            f"VERDICT: {report['verdict']} "
            f"({len(report['lanes_run'])} lane(s): {report['blockers']} blocker(s), "
            f"{report['should_fix']} should-fix, {report['polish']} polish)"
        )
        for lane_result in report["results"]:
            status = str(lane_result["status"]).upper()
            print(f"  [{status}] {lane_result['lane']} ({lane_result['skill']}) -> {lane_result['blockers']}B/{lane_result['should_fix']}S/{lane_result['polish']}P")
            for item in lane_result["items"]:
                if isinstance(item, dict):
                    sev = str(item.get("severity", "info")).upper()
                    rule = item.get("rule") or item.get("locale") or "-"
                    loc = item.get("path") or item.get("file") or item.get("id") or ""
                    prefix = f"{loc} " if loc else ""
                    print(f"      - [{sev}] {prefix}({rule}): {item.get('message', '')}")
    return 1 if report["blockers"] else 0


if __name__ == "__main__":
    sys.exit(main())
