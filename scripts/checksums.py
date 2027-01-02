# @file: checksums.py
# @desc: Sync derived manifests paired assets and checksums
import hashlib
import json
import re
import sys
import tomllib
from pathlib import Path

from scripts.bundle import ROOT, iter_bundle_files

CLAUDE_MANIFEST_KEYS = ("name", "version", "description", "author")
PAIRED_RUNTIME_FILES = (
    (
        "skills/weiming-apple-hig-native/scripts/contrast.py",
        "skills/weiming-apple-hig-web/scripts/contrast.py",
    ),
    (
        "skills/weiming-apple-hig-native/scripts/hig_page.py",
        "skills/weiming-apple-hig-web/scripts/hig_page.py",
    ),
    (
        "skills/weiming-apple-visionos/references/scenes.md",
        "skills/weiming-apple-mr/references/scenes.md",
    ),
    (
        "skills/weiming-apple-visionos/references/spatial-ui.md",
        "skills/weiming-apple-mr/references/spatial-ui.md",
    ),
    (
        "skills/weiming-apple-mr/scripts/sdk_lookup.py",
        "skills/weiming-apple-ar/scripts/sdk_lookup.py",
    ),
    (
        "skills/weiming-apple-mr/scripts/usdz_report.py",
        "skills/weiming-apple-ar/scripts/usdz_report.py",
    ),
    (
        "skills/weiming-apple-mr/scripts/usdz_shrink.py",
        "skills/weiming-apple-ar/scripts/usdz_shrink.py",
    ),
)


def sync_derived_files(root: Path, write: bool) -> None:
    plugin = json.loads((root / "plugin.json").read_text())
    claude_path = root / ".claude-plugin/plugin.json"
    expected_claude = {key: plugin[key] for key in CLAUDE_MANIFEST_KEYS}
    if json.loads(claude_path.read_text()) != expected_claude:
        if not write:
            raise SystemExit(".claude-plugin/plugin.json drifted from plugin.json. Run make lock.")
        claude_path.write_text(json.dumps(expected_claude, indent=2, ensure_ascii=False) + "\n")

    pyproject_path = root / "pyproject.toml"
    pyproject_text = pyproject_path.read_text()
    project = tomllib.loads(pyproject_text)["project"]
    if project["name"] != plugin["name"] or project["version"] != plugin["version"]:
        if not write:
            raise SystemExit("pyproject.toml metadata drifted from plugin.json. Run make lock.")
        updated = re.sub(
            r'(?m)^version\s*=\s*"[^"]+"$',
            f'version = "{plugin["version"]}"',
            pyproject_text,
            count=1,
        )
        updated = re.sub(
            r'(?m)^name\s*=\s*"[^"]+"$',
            f'name = "{plugin["name"]}"',
            updated,
            count=1,
        )
        pyproject_path.write_text(updated)

    for primary_rel, replica_rel in PAIRED_RUNTIME_FILES:
        primary = root / primary_rel
        replica = root / replica_rel
        primary_bytes = primary.read_bytes()
        if replica.read_bytes() != primary_bytes:
            if not write:
                raise SystemExit(
                    f"{replica_rel} drifted from {primary_rel}. Run make lock to synchronize."
                )
            replica.write_bytes(primary_bytes)


def compute_checksums(root: Path) -> str:
    checksum_path = root / "SHA256SUMS"
    return "".join(
        f"{hashlib.sha256(path.read_bytes()).hexdigest()}  {path.relative_to(root).as_posix()}\n"
        for path in iter_bundle_files(root)
        if path != checksum_path
    )


def main() -> None:
    write = sys.argv[1:] == ["--write"]
    if sys.argv[1:] and not write:
        raise SystemExit("Usage: python -m scripts.checksums [--write]")
    sync_derived_files(ROOT, write=write)
    checksum_path = ROOT / "SHA256SUMS"
    expected = compute_checksums(ROOT)
    if write:
        checksum_path.write_text(expected)
    elif checksum_path.read_text() != expected:
        raise SystemExit("Runtime files changed. Run make lock after reviewing them.")


if __name__ == "__main__":
    main()
