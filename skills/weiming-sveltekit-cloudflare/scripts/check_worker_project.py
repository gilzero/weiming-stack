#!/usr/bin/env python3
# @file: check_worker_project.py
# @desc: audit SvelteKit Hono Cloudflare Worker repos
"""Offline configuration and hygiene audit for SvelteKit/Hono Cloudflare Workers repos.

Usage:
    python3 check_worker_project.py <project-dir> [--json]

Standard library only, Python 3.9+, read-only. Checks wrangler.jsonc/json/toml,
tsconfig strictness, package.json scripts, .gitignore/.env hygiene, and TS anti-patterns.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from pathlib import Path

SKIP_DIRS = {".git", "node_modules", ".svelte-kit", ".wrangler", "dist", "build", ".venv", "__pycache__"}
ENV_SECRET_PATTERN = re.compile(r"^[A-Z0-9_]*(?:KEY|TOKEN|SECRET|PASSWORD)\s*=\s*(.+)$")
PLACEHOLDER_VALUES = {"", "please_fill_in", "your_key_here", "changeme", "<from-console>", "<placeholder>"}
SVELTE_SCRIPT_BLOCK = re.compile(r"(?is)<script\b[^>]*>(.*?)</script>")
SILENT_CATCH = re.compile(r"\bcatch\s*(?:\([^)]*\))?\s*\{\s*\}")
TS_ANY = re.compile(r":\s*any\b|\bas\s+any\b")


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
    cleaned = "".join(out)
    return re.sub(r",(\s*[}\]])", r"\1", cleaned)


def extract_script_segments(path: Path, text: str) -> list[tuple[int, str]]:
    if path.suffix != ".svelte":
        return [(1, text)]
    segments: list[tuple[int, str]] = []
    for match in SVELTE_SCRIPT_BLOCK.finditer(text):
        start_line = text[: match.start(1)].count("\n") + 1
        segments.append((start_line, match.group(1)))
    return segments


def audit_project(project_dir: Path) -> dict[str, object]:
    issues: list[dict[str, str]] = []

    def add(severity: str, rule: str, path: str, message: str) -> None:
        issues.append({"severity": severity, "rule": rule, "path": path, "message": message})

    wrangler_jsonc = project_dir / "wrangler.jsonc"
    wrangler_json = project_dir / "wrangler.json"
    wrangler_toml = project_dir / "wrangler.toml"
    wrangler_file = next((p for p in (wrangler_jsonc, wrangler_json, wrangler_toml) if p.is_file()), None)
    if wrangler_file is None:
        add("high", "missing-wrangler-config", str(project_dir), "No wrangler.jsonc, wrangler.json or wrangler.toml found.")
    elif wrangler_file.suffix in (".json", ".jsonc"):
        try:
            cfg = json.loads(strip_jsonc(wrangler_file.read_text(encoding="utf-8")))
        except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
            add("high", "invalid-wrangler-json", wrangler_file.name, f"Invalid JSONC in {wrangler_file.name}: {exc}")
        else:
            if not isinstance(cfg, dict):
                add("high", "invalid-wrangler-json", wrangler_file.name, f"Expected JSON object in {wrangler_file.name}.")
            else:
                if "pages_build_output_dir" in cfg:
                    add("medium", "legacy-pages-config", wrangler_file.name, "Uses legacy Cloudflare Pages output config; prefer Workers with Static Assets.")
                obs = cfg.get("observability")
                obs_enabled = obs is True or (isinstance(obs, dict) and obs.get("enabled") is True)
                if not obs_enabled:
                    add("low", "observability-disabled", wrangler_file.name, "Enable observability.enabled = true in wrangler config.")
    else:
        toml_text = wrangler_file.read_text(encoding="utf-8", errors="replace")
        if re.search(r"(?m)^\s*pages_build_output_dir\s*=", toml_text):
            add("medium", "legacy-pages-config", wrangler_file.name, "Uses legacy Cloudflare Pages output config; prefer Workers with Static Assets.")
        has_obs = bool(
            re.search(r"(?ms)^\[observability\].*?^\s*enabled\s*=\s*true\b", toml_text)
            or re.search(r"(?m)^\s*observability\s*=\s*\{\s*enabled\s*=\s*true\s*\}", toml_text)
        )
        if not has_obs:
            add("low", "observability-disabled", wrangler_file.name, "Enable [observability] enabled = true in wrangler.toml.")

    pkg_file = project_dir / "package.json"
    if pkg_file.is_file():
        try:
            pkg = json.loads(pkg_file.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
            add("high", "invalid-package-json", "package.json", f"Invalid package.json: {exc}")
        else:
            if isinstance(pkg, dict):
                deps = {**(pkg.get("dependencies") or {}), **(pkg.get("devDependencies") or {})}
                if "next" in deps:
                    add("high", "nextjs-forbidden", "package.json", "Next.js dependency found; prefer SvelteKit 3 / Svelte 5 or Hono.")
                for script_name, cmd in (pkg.get("scripts") or {}).items():
                    if not isinstance(cmd, str):
                        continue
                    if "drizzle-kit push" in cmd:
                        add("high", "drizzle-push-script", f"package.json#scripts.{script_name}", "Avoid drizzle-kit push for D1; use versioned Wrangler SQL migrations.")
                    if re.search(r"\b(?:npm|pnpm|yarn)\s+(?:run|install|exec)\b", cmd):
                        add("medium", "non-bun-script", f"package.json#scripts.{script_name}", "Use bun instead of npm/pnpm/yarn in package scripts.")

    tsconfig_file = project_dir / "tsconfig.json"
    if tsconfig_file.is_file():
        try:
            tsconfig = json.loads(strip_jsonc(tsconfig_file.read_text(encoding="utf-8")))
            compiler = tsconfig.get("compilerOptions", {}) if isinstance(tsconfig, dict) else {}
            for flag in ("strict", "noUncheckedIndexedAccess", "noImplicitReturns"):
                if compiler.get(flag) is not True:
                    add("medium", f"tsconfig-{flag}", "tsconfig.json", f"Enable compilerOptions.{flag}: true.")
        except (OSError, UnicodeDecodeError, json.JSONDecodeError):
            add("medium", "invalid-tsconfig", "tsconfig.json", "Could not parse tsconfig.json.")

    gitignore = project_dir / ".gitignore"
    gitignore_text = gitignore.read_text(encoding="utf-8", errors="replace") if gitignore.is_file() else ""
    ignores_all_env = bool(re.search(r"(?m)^\s*\.env\*\s*$", gitignore_text))
    ignores_dot_env = ignores_all_env or bool(re.search(r"(?m)^\s*\.env\s*$", gitignore_text))
    ignores_env_variants = ignores_all_env or bool(
        re.search(r"(?m)^\s*\.env\.(?:\*|local)\s*$", gitignore_text)
    )
    if not ignores_dot_env:
        add("high", "env-not-gitignored", ".gitignore", "Add .env and .env.* to .gitignore before storing local secrets.")
    elif not ignores_env_variants:
        add("medium", "env-local-not-gitignored", ".gitignore", "Add .env.* or .env.local to .gitignore so variant secret files stay untracked.")

    env_example = project_dir / ".env.example"
    if env_example.is_file():
        for line_no, line in enumerate(env_example.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
            stripped = line.strip()
            if not stripped or stripped.startswith("#"):
                continue
            match = ENV_SECRET_PATTERN.match(stripped)
            if match:
                val = match.group(1).strip().strip("\"'")
                if val.lower() not in PLACEHOLDER_VALUES and not val.startswith("<") and len(val) >= 16:
                    add("high", "secret-in-env-example", f".env.example:{line_no}", "Possible real credential in .env.example; use please_fill_in placeholder.")

    src_dir = project_dir / "src"
    scanned_ts = 0
    if src_dir.is_dir():
        for base, dirs, files in os.walk(src_dir):
            dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS)
            for name in sorted(files):
                if not name.endswith((".ts", ".svelte")):
                    continue
                full = Path(base) / name
                rel = full.relative_to(project_dir).as_posix()
                scanned_ts += 1
                text = full.read_text(encoding="utf-8", errors="replace")
                for start_line, segment in extract_script_segments(full, text):
                    for offset, line in enumerate(segment.splitlines()):
                        stripped = line.lstrip()
                        if stripped.startswith(("//", "/*", "*")):
                            continue
                        code_part = line.split("//", 1)[0]
                        if TS_ANY.search(code_part):
                            add("medium", "ts-any", f"{rel}:{start_line + offset}", "Avoid explicit any; use unknown with type guards.")
                    for match in SILENT_CATCH.finditer(segment):
                        line_no = start_line + segment[: match.start()].count("\n")
                        add("high", "silent-catch", f"{rel}:{line_no}", "Silent catch block swallows errors; log with pino and fail fast.")

    return {
        "project": str(project_dir),
        "ts_files_scanned": scanned_ts,
        "high": sum(1 for item in issues if item["severity"] == "high"),
        "medium": sum(1 for item in issues if item["severity"] == "medium"),
        "low": sum(1 for item in issues if item["severity"] == "low"),
        "issues": issues,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Audit SvelteKit/Hono Cloudflare Worker repositories offline.")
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
            f"Scanned {result['ts_files_scanned']} source file(s): "
            f"{result['high']} high, {result['medium']} medium, {result['low']} low."
        )
        for item in result["issues"]:
            print(f"  [{item['severity'].upper()}] {item['path']} ({item['rule']}): {item['message']}")
    return 1 if result["high"] else 0


if __name__ == "__main__":
    sys.exit(main())
