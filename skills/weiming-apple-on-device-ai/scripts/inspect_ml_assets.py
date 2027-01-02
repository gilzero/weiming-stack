#!/usr/bin/env python3
# @file: inspect_ml_assets.py
# @desc: audit Core ML and Swift AI
"""Inspect Core ML bundles and scan Swift code for common on-device AI pitfalls.

Usage:
    python3 inspect_ml_assets.py <project-dir> [--json]

Standard library only, Python 3.9+, read-only. Measures .mlpackage/.mlmodel/.mlmodelc
footprint against mobile size budgets and flags missing availability checks,
swallowed model errors, and missing Speech usage keys.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from pathlib import Path

SKIP_DIRS = {".git", ".build", "build", "DerivedData", "Pods", "Carthage", "node_modules", ".swiftpm"}
WARN_BYTES = 50 * 1_048_576
HIGH_BYTES = 200 * 1_048_576

SWALLOWED_AI_ERROR = re.compile(
    r"\btry\?\s+(?:await\s+)?(?:MLModel\b|LanguageModelSession\b|[\w.]+\.(?:respond|streamResponse|prediction|perform)\s*\()"
)


def bundle_size(path: Path) -> int:
    if path.is_file():
        return path.stat().st_size
    total = 0
    for root, _, files in os.walk(path):
        for name in files:
            total += (Path(root) / name).stat().st_size
    return total


def check_model_size(rel: str, size: int, findings: list[dict[str, str]]) -> None:
    if size > HIGH_BYTES:
        findings.append({
            "severity": "high",
            "rule": "model-size-high",
            "file": rel,
            "message": f"Model is {size / 1_048_576:.1f} MB (>200 MB); move to on-demand/Background Assets and quantize.",
        })
    elif size > WARN_BYTES:
        findings.append({
            "severity": "medium",
            "rule": "model-size-warn",
            "file": rel,
            "message": f"Model is {size / 1_048_576:.1f} MB (>50 MB); consider int8/int4 palettization or on-demand download.",
        })


def scan_project(project_dir: Path) -> dict[str, object]:
    models: list[dict[str, object]] = []
    findings: list[dict[str, str]] = []
    swift_texts: list[tuple[Path, str]] = []
    config_texts: list[str] = []

    for base, dirs, files in os.walk(project_dir):
        base_path = Path(base)
        pruned: list[str] = []
        for directory in sorted(dirs):
            if directory in SKIP_DIRS:
                continue
            full = base_path / directory
            if directory.endswith((".mlpackage", ".mlmodelc")):
                size = bundle_size(full)
                rel = full.relative_to(project_dir).as_posix()
                models.append({"path": rel, "bytes": size, "mb": round(size / 1_048_576, 2)})
                check_model_size(rel, size, findings)
                continue
            pruned.append(directory)
        dirs[:] = pruned

        for filename in sorted(files):
            full = base_path / filename
            rel = full.relative_to(project_dir).as_posix()
            if filename.endswith(".mlmodel"):
                size = full.stat().st_size
                models.append({"path": rel, "bytes": size, "mb": round(size / 1_048_576, 2)})
                check_model_size(rel, size, findings)
            elif filename.endswith(".swift"):
                swift_texts.append((full, full.read_text(encoding="utf-8", errors="replace")))
            elif (
                filename in ("project.yml", "project.pbxproj")
                or filename.endswith(".xcconfig")
                or (filename.endswith((".plist", ".yml", ".yaml")) and "Info" in filename)
            ):
                config_texts.append(full.read_text(encoding="utf-8", errors="replace"))

    combined_swift = "\n".join(text for _, text in swift_texts)
    combined_cfg = "\n".join(config_texts)

    uses_fm = "LanguageModelSession" in combined_swift or "SystemLanguageModel" in combined_swift
    if uses_fm and ".availability" not in combined_swift:
        findings.append({
            "severity": "high",
            "rule": "foundation-models-no-availability",
            "file": str(project_dir),
            "message": "Uses FoundationModels without checking SystemLanguageModel.default.availability for unsupported hardware or disabled Apple Intelligence.",
        })

    uses_speech = bool(
        re.search(r"\b(?:SpeechAnalyzer|SpeechTranscriber|DictationTranscriber|SFSpeechRecognizer)\b", combined_swift)
    )
    if uses_speech and "NSSpeechRecognitionUsageDescription" not in combined_cfg:
        findings.append({
            "severity": "high",
            "rule": "missing-speech-usage-string",
            "file": str(project_dir),
            "message": "Uses Speech framework without NSSpeechRecognitionUsageDescription in Info.plist, project.yml, project.pbxproj or xcconfig.",
        })

    for path, text in swift_texts:
        rel = path.relative_to(project_dir).as_posix()
        for line_no, line in enumerate(text.splitlines(), 1):
            stripped = line.lstrip()
            if stripped.startswith("//"):
                continue
            if SWALLOWED_AI_ERROR.search(line):
                findings.append({
                    "severity": "medium",
                    "rule": "swallowed-ai-error",
                    "file": f"{rel}:{line_no}",
                    "message": "try? swallows model load, guardrail or refusal errors; handle failures explicitly.",
                })
            if re.search(r"\bMLModelConfiguration\(\)", line) and "computeUnits" not in text:
                findings.append({
                    "severity": "low",
                    "rule": "implicit-compute-units",
                    "file": f"{rel}:{line_no}",
                    "message": "MLModelConfiguration relies on implicit computeUnits; verify GPU contention if paired with Metal/RealityKit.",
                })

    return {
        "project": str(project_dir),
        "swift_files": len(swift_texts),
        "models": models,
        "high": sum(1 for item in findings if item["severity"] == "high"),
        "medium": sum(1 for item in findings if item["severity"] == "medium"),
        "low": sum(1 for item in findings if item["severity"] == "low"),
        "findings": findings,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Inspect Core ML models and audit Swift on-device AI code.")
    parser.add_argument("project_dir", type=Path)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    if not args.project_dir.is_dir():
        print(f"Missing project directory: {args.project_dir}", file=sys.stderr)
        return 2
    result = scan_project(args.project_dir)
    if args.json:
        print(json.dumps(result, indent=2))
    else:
        print(
            f"Scanned {result['swift_files']} Swift file(s) and {len(result['models'])} Core ML asset(s): "
            f"{result['high']} high, {result['medium']} medium, {result['low']} low."
        )
        for model in result["models"]:
            print(f"  MODEL  {model['mb']:6.2f} MB  {model['path']}")
        for item in result["findings"]:
            print(f"  [{item['severity'].upper()}] {item['file']} ({item['rule']}): {item['message']}")
    return 1 if result["high"] else 0


if __name__ == "__main__":
    sys.exit(main())
