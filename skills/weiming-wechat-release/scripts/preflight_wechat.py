#!/usr/bin/env python3
# @file: preflight_wechat.py
# @desc: preflight WeChat package sizes and privacy
"""Offline preflight for WeChat Mini Program and Mini Game releases.

Usage:
    python3 preflight_wechat.py <project-dir> [--json]

Standard library only, Python 3.9+, read-only. Supports direct package roots,
project.config.json miniprogramRoot layouts, and packOptions.ignore rules.
Checks package/subpackage budgets, AppID placeholders, bundled upload keys,
insecure HTTP endpoints and privacy API wiring.
"""

from __future__ import annotations

import argparse
import fnmatch
import json
import os
import re
import sys
from pathlib import Path

SKIP_DIRS = {".git", "node_modules", ".venv", "__pycache__", ".idea", ".vscode"}
SKIP_SUFFIXES = {".map", ".DS_Store"}
KB = 1024
MB = 1024 * 1024

SENSITIVE_WX_APIS = re.compile(
    r"\bwx\.(?:getLocation|getFuzzyLocation|onLocationChange|chooseLocation|choosePoi|"
    r"chooseMedia|chooseImage|getClipboardData|setClipboardData|getPhoneNumber|"
    r"startRecord|saveImageToPhotosAlbum|saveVideoToPhotosAlbum|chooseAddress|"
    r"getUserProfile|getWeRunData|chooseInvoiceTitle|openBluetoothAdapter)\b"
)
SENSITIVE_WXML_ATTRS = re.compile(r"""open-type\s*=\s*['"](?:getPhoneNumber|chooseAvatar)['"]""")
PRIVACY_HANDLERS = re.compile(
    r"\bwx\.(?:getPrivacySetting|requirePrivacyAuthorize|onNeedPrivacyAuthorization)\b"
)
SECRET_LEAK = re.compile(
    r"""(?i)\b(?:appsecret|app_secret|session_key)\b\s*[:=]\s*['"][A-Za-z0-9_\-]{12,}['"]"""
)
INSECURE_NET_URL = re.compile(
    r"""(?i)\bwx\.(?:request|uploadFile|downloadFile|connectSocket)\s*\([\s\S]{0,240}?(?:http://|ws://|localhost\b|127\.0\.0\.1)"""
)


def strip_jsonc(text: str) -> str:
    out: list[str] = []
    in_string = False
    escaped = False
    i = 0
    length = len(text)
    while i < length:
        ch = text[i]
        nxt = text[i + 1] if i + 1 < length else ""
        if in_string:
            out.append(ch)
            if escaped:
                escaped = False
            elif ch == "\\":
                escaped = True
            elif ch == '"':
                in_string = False
            i += 1
            continue
        if ch == '"':
            in_string = True
            out.append(ch)
            i += 1
        elif ch == "/" and nxt == "/":
            i += 2
            while i < length and text[i] != "\n":
                i += 1
        elif ch == "/" and nxt == "*":
            i += 2
            while i + 1 < length and not (text[i] == "*" and text[i + 1] == "/"):
                i += 1
            i += 2
        else:
            out.append(ch)
            i += 1
    return re.sub(r",(\s*[}\]])", r"\1", "".join(out))


def load_json_safe(path: Path) -> tuple[dict[str, object] | None, str | None]:
    try:
        data = json.loads(strip_jsonc(path.read_text(encoding="utf-8")))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        return None, f"Could not parse {path.name}: {exc}"
    if not isinstance(data, dict):
        return None, f"Expected a JSON object in {path.name}."
    return data, None


def is_ignored_by_pack_options(rel: str, rules: list[object]) -> bool:
    parts = rel.split("/")
    filename = parts[-1]
    for rule in rules:
        if not isinstance(rule, dict):
            continue
        rule_type = str(rule.get("type", "")).lower()
        value = str(rule.get("value", "")).strip("/")
        if not value:
            continue
        if rule_type == "file" and (rel == value or filename == value):
            return True
        if rule_type == "folder" and (rel == value or rel.startswith(value + "/") or value in parts[:-1]):
            return True
        if rule_type == "suffix" and filename.endswith(value):
            return True
        if rule_type == "prefix" and filename.startswith(value):
            return True
        if rule_type == "glob" and (fnmatch.fnmatch(rel, value) or fnmatch.fnmatch(filename, value)):
            return True
        if rule_type == "regexp":
            try:
                if re.search(value, rel):
                    return True
            except re.error:
                continue
    return False


def preflight(project_dir: Path) -> dict[str, object]:
    issues: list[dict[str, str]] = []
    project_cfg_path = project_dir / "project.config.json"
    if not project_cfg_path.is_file() and (project_dir.parent / "project.config.json").is_file():
        project_cfg_path = project_dir.parent / "project.config.json"

    cfg: dict[str, object] = {}
    appid = None
    pack_ignores: list[object] = []
    if project_cfg_path.is_file():
        loaded_cfg, err = load_json_safe(project_cfg_path)
        if err:
            issues.append({"severity": "error", "rule": "invalid-project-config", "path": project_cfg_path.name, "message": err})
        elif loaded_cfg is not None:
            cfg = loaded_cfg
            appid = cfg.get("appid")
            if not appid or appid == "touristappid":
                issues.append({
                    "severity": "error",
                    "rule": "placeholder-appid",
                    "path": project_cfg_path.name,
                    "message": f"Invalid or placeholder appid {appid!r}; CLI uploads require a real or test AppID.",
                })
            pack_options = cfg.get("packOptions")
            if isinstance(pack_options, dict) and isinstance(pack_options.get("ignore"), list):
                pack_ignores = pack_options["ignore"]

    package_root = project_dir
    if not (package_root / "app.json").is_file() and not (package_root / "game.json").is_file():
        for root_key in ("miniprogramRoot", "minigameRoot"):
            raw_root = cfg.get(root_key)
            if isinstance(raw_root, str) and raw_root.strip():
                candidate = (project_cfg_path.parent / raw_root.strip()).resolve()
                if candidate.is_dir():
                    package_root = candidate
                    break

    app_json = package_root / "app.json"
    game_json = package_root / "game.json"
    sub_limit: int | None
    if app_json.is_file():
        kind = "miniprogram"
        manifest_path = app_json
        main_limit = 2 * MB
        sub_limit = 2 * MB
        total_limit = 20 * MB
    elif game_json.is_file():
        kind = "minigame"
        manifest_path = game_json
        main_limit = 4 * MB
        sub_limit = None
        total_limit = 30 * MB
    else:
        issues.append({
            "severity": "error",
            "rule": "missing-manifest",
            "path": str(project_dir),
            "message": "Expected app.json (Mini Program) or game.json (Mini Game) at project root or miniprogramRoot.",
        })
        return {
            "project": str(project_dir),
            "package_root": str(package_root),
            "kind": "unknown",
            "appid": appid,
            "errors": sum(1 for item in issues if item["severity"] == "error"),
            "warnings": sum(1 for item in issues if item["severity"] == "warning"),
            "issues": issues,
        }

    manifest, manifest_err = load_json_safe(manifest_path)
    if manifest_err or manifest is None:
        issues.append({"severity": "error", "rule": "invalid-manifest", "path": manifest_path.name, "message": manifest_err or "Invalid manifest."})
        return {
            "project": str(project_dir),
            "package_root": str(package_root),
            "kind": kind,
            "appid": appid,
            "errors": sum(1 for item in issues if item["severity"] == "error"),
            "warnings": sum(1 for item in issues if item["severity"] == "warning"),
            "issues": issues,
        }

    raw_subs = manifest.get("subpackages") or manifest.get("subPackages") or []
    sub_roots = sorted(
        {
            str(entry.get("root", "")).strip("/")
            for entry in raw_subs
            if isinstance(entry, dict) and entry.get("root")
        },
        key=len,
        reverse=True,
    )

    # Also check project_dir top-level for leaked upload private keys if package_root is a subdirectory.
    reported_keys: set[Path] = set()
    if package_root.resolve() != project_dir.resolve():
        for key_file in sorted(project_dir.glob("private.*.key")):
            reported_keys.add(key_file.resolve())
            issues.append({
                "severity": "error",
                "rule": "upload-key-in-repo",
                "path": key_file.name,
                "message": "WeChat upload private key found inside project tree; move it outside the repository.",
            })

    sizes: dict[str, int] = {"main": 0}
    for sub in sub_roots:
        sizes[sub] = 0

    sensitive_calls: list[str] = []
    has_privacy_handler = False

    for base, dirs, files in os.walk(package_root):
        dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS)
        base_path = Path(base)
        for name in sorted(files):
            full = base_path / name
            rel = full.relative_to(package_root).as_posix()
            if name.startswith("private.") and name.endswith(".key"):
                if full.resolve() not in reported_keys:
                    reported_keys.add(full.resolve())
                    issues.append({
                        "severity": "error",
                        "rule": "upload-key-in-repo",
                        "path": rel,
                        "message": "WeChat upload private key found inside project tree; move it outside the repository.",
                    })
                continue
            if full.suffix in SKIP_SUFFIXES or name == ".DS_Store" or is_ignored_by_pack_options(rel, pack_ignores):
                continue
            file_size = full.stat().st_size
            bucket = "main"
            for sub in sub_roots:
                if rel == sub or rel.startswith(sub + "/"):
                    bucket = sub
                    break
            sizes[bucket] += file_size

            if full.suffix in (".js", ".ts"):
                text = full.read_text(encoding="utf-8", errors="replace")
                if SECRET_LEAK.search(text):
                    issues.append({"severity": "error", "rule": "client-secret", "path": rel, "message": "Possible AppSecret or session_key literal in client code."})
                if INSECURE_NET_URL.search(text):
                    issues.append({"severity": "warning", "rule": "insecure-request-url", "path": rel, "message": "Non-HTTPS or localhost endpoint in wx network call; release builds require registered HTTPS/WSS domains."})
                if PRIVACY_HANDLERS.search(text):
                    has_privacy_handler = True
                for match in SENSITIVE_WX_APIS.finditer(text):
                    sensitive_calls.append(f"{rel}:{match.group(0)}")
            elif full.suffix == ".wxml":
                text = full.read_text(encoding="utf-8", errors="replace")
                for match in SENSITIVE_WXML_ATTRS.finditer(text):
                    sensitive_calls.append(f"{rel}:{match.group(0)}")

    total_bytes = sum(sizes.values())
    if sizes["main"] > main_limit:
        issues.append({"severity": "error", "rule": "main-package-size", "path": manifest_path.name, "message": f"Main package is {sizes['main'] / KB:.1f} KB (limit {main_limit // KB} KB)."})
    if sub_limit is not None:
        for sub in sub_roots:
            if sizes[sub] > sub_limit:
                issues.append({"severity": "error", "rule": "subpackage-size", "path": sub, "message": f"Subpackage '{sub}' is {sizes[sub] / KB:.1f} KB (limit {sub_limit // KB} KB)."})
    if total_bytes > total_limit:
        issues.append({"severity": "error", "rule": "total-package-size", "path": manifest_path.name, "message": f"Total package is {total_bytes / MB:.2f} MB (limit {total_limit // MB} MB)."})

    if sensitive_calls and not has_privacy_handler:
        sample = ", ".join(sorted(set(sensitive_calls))[:4])
        issues.append({"severity": "warning", "rule": "privacy-authorize-missing", "path": manifest_path.name, "message": f"Sensitive privacy APIs used ({sample}) without wx.getPrivacySetting/wx.requirePrivacyAuthorize handling."})

    return {
        "project": str(project_dir),
        "package_root": str(package_root),
        "kind": kind,
        "appid": appid,
        "sizes_bytes": sizes,
        "total_bytes": total_bytes,
        "errors": sum(1 for item in issues if item["severity"] == "error"),
        "warnings": sum(1 for item in issues if item["severity"] == "warning"),
        "issues": issues,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Offline WeChat Mini Program/Game release preflight.")
    parser.add_argument("project_dir", type=Path)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    if not args.project_dir.is_dir():
        print(f"Missing project directory: {args.project_dir}", file=sys.stderr)
        return 2
    result = preflight(args.project_dir)
    if args.json:
        print(json.dumps(result, indent=2))
    else:
        total_kb = int(result.get("total_bytes", 0)) / KB
        print(f"WeChat {result['kind']} preflight: total {total_kb:.1f} KB, {result['errors']} error(s), {result['warnings']} warning(s).")
        for item in result["issues"]:
            print(f"  [{item['severity'].upper()}] {item['path']} ({item['rule']}): {item['message']}")
    return 1 if result["errors"] else 0


if __name__ == "__main__":
    sys.exit(main())
