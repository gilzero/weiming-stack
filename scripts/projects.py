# @file: projects.py
# @desc: Synchronize reviewed application skill snapshots
import argparse
import hashlib
import json
import os
import subprocess
import tempfile
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
CONSUMERS = {
    "case-agent": ("src/lib/server/agent/skills", ("evidence-update", "research-brief")),
    "coffee-planet": ("skills/skills", ("specialty-coffee-atlas",)),
    "health-game-beta": (".agents/skills", ("liquid-glass-modernization", "weixin-game")),
    "xiangqi-weiming": (".agents/skills", ("weixin-game",)),
}
LOCK = ".weiming-stack.json"


class SyncConflict(ValueError):
    pass


def export(name: str) -> dict[str, bytes]:
    directory = ROOT / "skills" / name
    embedded = name in CONSUMERS["case-agent"][1]
    data: dict[str, bytes] = {}
    for file in sorted(directory.rglob("*")):
        relative = file.relative_to(directory)
        if file.is_symlink():
            raise SyncConflict(f"Unexpected link {file}")
        if not file.is_file() or "__pycache__" in relative.parts or file.name == ".DS_Store":
            continue
        if embedded and relative.parts[0] not in ("SKILL.md", "references"):
            continue
        data[str(relative)] = file.read_bytes()
    if embedded:
        _, header, body = data["SKILL.md"].decode().split("---\n", 2)
        meta = yaml.safe_load(header)
        _, marker, instructions = body.partition("<!-- case-agent -->\n")
        if not marker or not instructions.strip():
            raise SyncConflict(f"Missing Case Agent instructions for {name}")
        version = meta["metadata"]["version"]
        data["SKILL.md"] = (
            f"---\nname: {name}\ndescription: {meta['description']}\nversion: {version}\n---\n"
            + instructions
        ).encode()
    return data


def git(repo: Path, *args: str) -> str:
    return subprocess.check_output(["git", *args], cwd=repo, text=True).strip()


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def plan(repo: Path) -> dict[Path, bytes]:
    folder, names = CONSUMERS[repo.name]
    if (
        repo.is_symlink()
        or not (repo / ".git").exists()
        or Path(git(repo, "rev-parse", "--show-toplevel")) != repo
    ):
        raise SyncConflict(f"Expected a standalone checkout at {repo}")
    destination = repo / folder
    if destination.resolve() != destination or not destination.is_dir():
        raise SyncConflict(f"Expected local skill directory {destination}")
    lock = repo / LOCK
    if lock.is_symlink():
        raise SyncConflict(f"Unexpected link {lock}")
    previous = json.loads(lock.read_bytes())["files"] if lock.exists() else {}
    desired: dict[Path, bytes] = {}
    for name in names:
        for relative, content in export(name).items():
            target = destination / name / relative
            if target.resolve() != target:
                raise SyncConflict(f"Unexpected link at {target}")
            desired[target] = content
    hashes = {str(file.relative_to(repo)): digest(content) for file, content in desired.items()}
    obsolete = previous.keys() - hashes.keys()
    if obsolete:
        raise SyncConflict(
            f"Review retired paths in {repo.name} before removing them: {sorted(obsolete)}"
        )
    desired[lock] = (
        json.dumps({"source": "gilzero/weiming-stack", "files": hashes}, indent=2, sort_keys=True)
        + "\n"
    ).encode()
    if "weixin-game" in names:
        registry = repo / "skills-lock.json"
        if registry.is_symlink():
            raise SyncConflict(f"Unexpected link {registry}")
        config = json.loads(registry.read_bytes())
        game = config["skills"].get("weixin-game")
        if game:
            if game["source"] != "gilzero/weixin-game-skill":
                raise SyncConflict(f"Review the competing weixin-game source in {registry}")
            del config["skills"]["weixin-game"]
            desired[registry] = (json.dumps(config, indent=2, ensure_ascii=False) + "\n").encode()
    updates = {}
    for file, content in desired.items():
        path = str(file.relative_to(repo))
        old = file.read_bytes() if file.exists() else None
        if old == content:
            continue
        if path in previous and old is not None and digest(old) != previous[path]:
            raise SyncConflict(f"Local edits in {file}. Reconcile them in the stack first.")
        if (
            file != lock
            and path not in previous
            and old is not None
            and git(repo, "status", "--porcelain", "--", path)
        ):
            raise SyncConflict(f"Uncommitted file {file}. Review before replacing.")
        updates[file] = content
    return updates


def apply(repo: Path, updates: dict[Path, bytes]) -> None:
    for target, content in updates.items():
        target.parent.mkdir(parents=True, exist_ok=True)
        source = (
            ROOT / "skills" / target.relative_to(repo / CONSUMERS[repo.name][0])
            if target.parent != repo
            else None
        )
        mode = 0o755 if source and os.access(source, os.X_OK) else 0o644
        with tempfile.NamedTemporaryFile(dir=target.parent, delete=False) as tmp:
            tmp.write(content)
        staged = Path(tmp.name)
        staged.chmod(mode)
        staged.replace(target)


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Check local application snapshots. Write only with --sync."
    )
    operation = parser.add_mutually_exclusive_group()
    operation.add_argument("--sync", action="store_true")
    operation.add_argument("--check", action="store_true")
    operation.add_argument("--managed", action="store_true", help="Only check registered siblings")
    parser.add_argument("--root", type=Path, default=ROOT.parent)
    parser.add_argument("--project", choices=sorted(CONSUMERS))
    args = parser.parse_args()
    home = args.root.resolve()
    plans = {}
    for name in [args.project] if args.project else CONSUMERS:
        repo = home / name
        if not repo.exists() and not args.project:
            continue
        if args.managed and not (repo / LOCK).exists():
            continue
        plans[repo] = plan(repo)
    if not plans:
        print("No sibling projects found")
    for repo, updates in plans.items():
        if args.sync and updates:
            apply(repo, updates)
            if plan(repo):
                raise SyncConflict(f"Verification failed for {repo.name}")
        print(
            repo.name,
            "current"
            if not updates
            else f"{len(updates)} files " + ("updated" if args.sync else "differ"),
        )
        if any(p.name != LOCK for p in updates) and args.sync and repo.name == "case-agent":
            print(
                "After a runtime change, regenerate and review the app catalog with bun run skills:sync."
            )
    if any(plans.values()) and not args.sync:
        raise SystemExit("Review the differences, then run ./projects --sync.")


if __name__ == "__main__":
    try:
        main()
    except SyncConflict as exc:
        raise SystemExit(str(exc)) from exc
