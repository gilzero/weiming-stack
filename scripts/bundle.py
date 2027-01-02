# @file: bundle.py
# @desc: Package standalone Weiming Stack archives
import json
import stat
from collections.abc import Iterator
from pathlib import Path
from typing import Any
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

import yaml

ROOT = Path(__file__).resolve().parents[1]
BUNDLED_CLI_SCRIPTS = ("setup", "doctor", "upgrade")
ROOT_FILES = (
    "README.md",
    "NOTICE.md",
    "LICENSE",
    ".claude-plugin/icon.png",
    "plugin.json",
    ".claude-plugin/plugin.json",
    "sources.json",
    *BUNDLED_CLI_SCRIPTS,
    "SHA256SUMS",
)
ALLOWED_SKILL_SUFFIXES = {
    ".md",
    ".py",
    ".sh",
    ".json",
    ".js",
    ".ts",
    ".swift",
    ".yaml",
    ".css",
    ".jpg",
}


def parse_skill_frontmatter(markdown: str) -> tuple[dict[str, Any], str]:
    if not markdown.startswith("---\n"):
        raise ValueError("Expected YAML frontmatter opening delimiter")
    _, raw_header, body = markdown.split("---\n", 2)
    parsed = yaml.safe_load(raw_header)
    if not isinstance(parsed, dict):
        raise TypeError("Expected mapping in YAML frontmatter")
    return parsed, body


def iter_skill_files(skill_dir: Path) -> Iterator[Path]:
    for path in sorted(skill_dir.rglob("*")):
        if path.is_symlink():
            raise ValueError(f"Skills must be self-contained. Found link {path}")
        if path.is_dir() or "__pycache__" in path.parts or path.name == ".DS_Store":
            continue
        yield path


def iter_bundle_files(root: Path) -> Iterator[Path]:
    for name in ROOT_FILES:
        yield root / name
    for path in iter_skill_files(root / "skills"):
        if (
            any(part.startswith(".") for part in path.relative_to(root).parts)
            or path.suffix not in ALLOWED_SKILL_SUFFIXES
            and path.name != "LICENSE"
        ):
            raise ValueError(f"Review unexpected file before bundling {path}")
        yield path


def build_release_archive(root: Path, destination: Path) -> Path:
    version = json.loads((root / "plugin.json").read_text())["version"]
    destination.mkdir(parents=True, exist_ok=True)
    archive = destination / f"weiming-stack-{version}.zip"
    partial = archive.with_suffix(".tmp")
    with ZipFile(partial, "w") as output:
        for path in iter_bundle_files(root):
            if path.is_symlink() or not path.resolve().is_relative_to(root):
                raise ValueError(f"Unexpected external file {path}")
            member = ZipInfo(f"weiming-stack/{path.relative_to(root).as_posix()}")
            member.create_system = 3
            mode = 0o755 if path.stat().st_mode & stat.S_IXUSR else 0o644
            member.external_attr = (stat.S_IFREG | mode) << 16
            output.writestr(member, path.read_bytes(), compress_type=ZIP_DEFLATED)
    partial.replace(archive)
    return archive


if __name__ == "__main__":
    print(build_release_archive(ROOT, ROOT / "dist"))
