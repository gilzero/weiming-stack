# @file: bundle.py
# @desc: Package standalone Weiming Stack archives
import json
import stat
from collections.abc import Iterator
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

ROOT = Path(__file__).resolve().parents[1]
ROOT_FILES = (
    "README.md",
    "NOTICE.md",
    "LICENSE",
    ".claude-plugin/icon.png",
    "plugin.json",
    ".claude-plugin/plugin.json",
    "sources.json",
    "setup",
    "doctor",
    "upgrade",
    "SHA256SUMS",
)
FORMATS = {".md", ".py", ".sh", ".json", ".js", ".ts", ".swift", ".yaml", ".css", ".jpg"}


def files(root: Path) -> Iterator[Path]:
    for name in ROOT_FILES:
        yield root / name
    for path in sorted((root / "skills").rglob("*")):
        if path.is_symlink():
            raise ValueError(f"Skills must be self-contained. Found link {path}")
        if path.is_dir() or "__pycache__" in path.parts or path.name == ".DS_Store":
            continue
        if (
            any(part.startswith(".") for part in path.relative_to(root).parts)
            or path.suffix not in FORMATS
            and path.name != "LICENSE"
        ):
            raise ValueError(f"Review unexpected file before bundling {path}")
        yield path


def build(root: Path, destination: Path) -> Path:
    version = json.loads((root / "plugin.json").read_text())["version"]
    destination.mkdir(parents=True, exist_ok=True)
    archive = destination / f"weiming-stack-{version}.zip"
    partial = archive.with_suffix(".tmp")
    with ZipFile(partial, "w") as output:
        for path in files(root):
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
    print(build(ROOT, ROOT / "dist"))
