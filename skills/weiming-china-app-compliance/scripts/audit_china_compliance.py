#!/usr/bin/env python3
# @file: audit_china_compliance.py
# @desc: audit China ICP AIGC PIPL readiness
"""Offline readiness audit for mainland China app compliance.

Usage:
    python3 audit_china_compliance.py <project-dir> [--json]

Standard library only, Python 3.9+, read-only. Scans source and localization
files (.xcstrings, .strings, strings.xml, i18n JSON, HTML, Swift/Kotlin/TS/JS/WXML)
for ICP filing numbers (-XA / -XX / -XK), privacy policy and account-deletion cues,
AI/LLM endpoints requiring CAC AIGC declarations, and WeChat privacy/UGC hooks.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from pathlib import Path

SKIP_DIRS = {".git", "node_modules", ".build", "build", "DerivedData", "Pods", ".gradle", ".venv", "__pycache__", "dist"}
SOURCE_SUFFIXES = {
    ".swift",
    ".kt",
    ".java",
    ".ts",
    ".tsx",
    ".js",
    ".svelte",
    ".vue",
    ".wxml",
    ".html",
    ".xcstrings",
    ".strings",
    ".xml",
}
LOCALE_DIR_HINTS = {"locales", "locale", "i18n", "l10n", "lang", "translations"}

ICP_APP_PATTERN = re.compile(
    r"[京津沪渝冀豫云辽黑湘皖鲁新苏浙赣鄂桂甘晋蒙陕吉闽贵粤青藏川宁琼]ICP备\d{8,12}号-\d+[AXK]"
)
AUTH_PATTERN = re.compile(r"(?i)\b(?:signIn|signUp|createAccount|registerUser|loginWith|wx\.login)\b")
DELETION_PATTERN = re.compile(r"(?i)(?:deleteAccount|delete_account|removeAccount|注销账号|注销账户|账号注销)")
PRIVACY_POLICY_PATTERN = re.compile(r"(?i)(?:privacy[_-]?policy|隐私政策|隐私协议|隐私保护指引)")
AI_ENDPOINT_PATTERN = re.compile(
    r"(?i)(?:chat/completions|api\.openai\.com|api\.anthropic\.com|generativelanguage\.googleapis\.com|"
    r"gateway\.ai\.cloudflare\.com|FoundationModels|LanguageModelSession|dashscope|ark\.cn-beijing|"
    r"api\.deepseek\.com|open\.bigmodel\.cn|aip\.baidubce\.com|hunyuan|minimax|moonshot)"
)
WECHAT_UGC_PATTERN = re.compile(r"\b(?:msgSecCheck|mediaCheckAsync|gameMsgSecCheck)\b")
WECHAT_PRIVACY_PATTERN = re.compile(r"\bwx\.(?:requirePrivacyAuthorize|getPrivacySetting|onNeedPrivacyAuthorization)\b")


def detect_wechat_project(project_dir: Path) -> bool:
    if (project_dir / "app.json").is_file() or (project_dir / "game.json").is_file():
        return True
    cfg_path = project_dir / "project.config.json"
    if cfg_path.is_file():
        try:
            cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, json.JSONDecodeError):
            return True
        if isinstance(cfg, dict):
            if "appid" in cfg or "miniprogramRoot" in cfg or "minigameRoot" in cfg:
                return True
            for key in ("miniprogramRoot", "minigameRoot"):
                val = cfg.get(key)
                if isinstance(val, str) and val.strip():
                    sub = project_dir / val.strip()
                    if (sub / "app.json").is_file() or (sub / "game.json").is_file():
                        return True
    return False


def should_scan_file(path: Path, rel_parts: tuple[str, ...]) -> bool:
    suffix = path.suffix.lower()
    if suffix in SOURCE_SUFFIXES:
        return True
    lower_name = path.name.lower()
    if suffix == ".md" and ("privacy" in lower_name or "隐私" in path.name):
        return True
    if suffix == ".json":
        parent_names = {part.lower() for part in rel_parts[:-1]}
        if parent_names & LOCALE_DIR_HINTS or "zh" in lower_name:
            return True
    return False


def read_scannable_text(path: Path) -> str:
    text = path.read_text(encoding="utf-8", errors="replace")
    if path.suffix.lower() in (".xcstrings", ".json"):
        try:
            decoded = json.loads(text)
            return json.dumps(decoded, ensure_ascii=False)
        except json.JSONDecodeError:
            return text
    return text


def audit_project(project_dir: Path) -> dict[str, object]:
    issues: list[dict[str, str]] = []
    scanned = 0
    combined: list[str] = []
    is_wechat = detect_wechat_project(project_dir)
    icp_numbers: set[str] = set()

    for base, dirs, files in os.walk(project_dir):
        dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS)
        base_path = Path(base)
        for name in sorted(files):
            full = base_path / name
            rel_parts = full.relative_to(project_dir).parts
            if not should_scan_file(full, rel_parts):
                continue
            scanned += 1
            text = read_scannable_text(full)
            combined.append(text)
            for match in ICP_APP_PATTERN.finditer(text):
                icp_numbers.add(match.group(0))

    corpus = "\n".join(combined)
    has_auth = bool(AUTH_PATTERN.search(corpus))
    has_deletion = bool(DELETION_PATTERN.search(corpus))
    has_privacy = bool(PRIVACY_POLICY_PATTERN.search(corpus))
    has_ai = bool(AI_ENDPOINT_PATTERN.search(corpus))
    has_wechat_privacy = bool(WECHAT_PRIVACY_PATTERN.search(corpus))
    has_ugc_check = bool(WECHAT_UGC_PATTERN.search(corpus))

    if not has_privacy:
        issues.append({"severity": "high", "rule": "missing-privacy-policy-cue", "message": "No privacy policy reference (隐私政策 / privacyPolicy) detected in app code or localization files; PIPL and all China storefronts require an explicit un-prechecked privacy notice before data collection."})
    if has_auth and not has_deletion:
        issues.append({"severity": "high", "rule": "missing-account-deletion", "message": "Account/login code detected without an in-app account deletion flow (注销账号 / deleteAccount)."})
    if not icp_numbers:
        expected = "<省>ICP备XXXXXXXXXX号-XX" if is_wechat else "<省>ICP备XXXXXXXXXX号-XA"
        issues.append({"severity": "medium", "rule": "missing-icp-number-display", "message": f"No MIIT ICP filing number ({expected}) found in source or localization files; confirm filing status before China Mainland release."})
    if has_ai:
        issues.append({"severity": "medium", "rule": "aigc-declaration-required", "message": "Generative AI / LLM integration detected; confirm CAC model/algorithm filing or provider authorization and complete App Store Connect AIGC & Security Assessment declarations (or disable for China Mainland)."})
    if is_wechat and not has_wechat_privacy:
        issues.append({"severity": "medium", "rule": "wechat-privacy-hook-missing", "message": "WeChat project lacks wx.getPrivacySetting / wx.requirePrivacyAuthorize references; verify whether any sensitive wx.* APIs are called."})
    if is_wechat and has_ai and not has_ugc_check:
        issues.append({"severity": "high", "rule": "wechat-ugc-moderation-missing", "message": "WeChat project with AI/interactive content shows no msgSecCheck/mediaCheckAsync/gameMsgSecCheck server-side moderation references."})

    return {
        "project": str(project_dir),
        "files_scanned": scanned,
        "is_wechat": is_wechat,
        "icp_numbers_found": sorted(icp_numbers),
        "signals": {
            "has_auth": has_auth,
            "has_account_deletion": has_deletion,
            "has_privacy_policy": has_privacy,
            "has_generative_ai": has_ai,
        },
        "high": sum(1 for item in issues if item["severity"] == "high"),
        "medium": sum(1 for item in issues if item["severity"] == "medium"),
        "issues": issues,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Audit mainland China app distribution compliance cues offline.")
    parser.add_argument("project_dir", type=Path)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    if not args.project_dir.is_dir():
        print(f"Missing project directory: {args.project_dir}", file=sys.stderr)
        return 2
    result = audit_project(args.project_dir)
    if args.json:
        print(json.dumps(result, indent=2, ensure_ascii=False))
    else:
        print(
            f"Scanned {result['files_scanned']} file(s): {result['high']} high, {result['medium']} medium."
        )
        for item in result["issues"]:
            print(f"  [{item['severity'].upper()}] ({item['rule']}): {item['message']}")
    return 1 if result["high"] else 0


if __name__ == "__main__":
    sys.exit(main())
