# @file: projects.py
# @desc: Synchronize reviewed application skill snapshots
import argparse
import hashlib
import json
import os
import re
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path

import yaml
from scripts.bundle import ROOT, iter_skill_files, parse_skill_frontmatter


@dataclass(frozen=True)
class ConsumerProject:
    skills_dir: str
    skill_names: tuple[str, ...]
    export_aliases: tuple[tuple[str, str], ...] = ()

    def target_name(self, skill_name: str) -> str:
        for source, target in self.export_aliases:
            if source == skill_name:
                return target
        return skill_name

    def source_name(self, exported_name: str) -> str:
        for source, target in self.export_aliases:
            if target == exported_name:
                return source
        return exported_name


CONSUMER_PROJECTS: dict[str, ConsumerProject] = {
    "case-agent": ConsumerProject(
        "src/lib/server/agent/skills",
        ("weiming-evidence-update", "weiming-research-brief"),
        export_aliases=(
            ("weiming-evidence-update", "evidence-update"),
            ("weiming-research-brief", "research-brief"),
        ),
    ),
    "coffee-planet": ConsumerProject(
        "skills/skills",
        ("weiming-specialty-coffee-atlas",),
        export_aliases=(("weiming-specialty-coffee-atlas", "specialty-coffee-atlas"),),
    ),
    "health-game-beta": ConsumerProject(
        ".agents/skills", ("weiming-apple-liquid-glass", "weiming-wechat-minigame")
    ),
    "xiangqi-weiming": ConsumerProject(".agents/skills", ("weiming-wechat-minigame",)),
}
SNAPSHOT_MANIFEST_NAME = ".weiming-stack.json"
LEGACY_WECHAT_GAME_LOCK_KEYS = ("weixin-game", "wechat-minigame", "weiming-wechat-minigame")


class SyncConflict(ValueError):
    pass


def export_skill_snapshot(skill_name: str, *, exported_name: str | None = None) -> dict[str, bytes]:
    directory = ROOT / "skills" / skill_name
    target_name = exported_name or skill_name
    is_case_agent_skill = skill_name in CONSUMER_PROJECTS["case-agent"].skill_names
    exported_files: dict[str, bytes] = {}
    for file_path in iter_skill_files(directory):
        relative = file_path.relative_to(directory)
        if is_case_agent_skill and relative.parts[0] not in ("SKILL.md", "references"):
            continue
        exported_files[str(relative)] = file_path.read_bytes()
    if is_case_agent_skill:
        meta, body = parse_skill_frontmatter(exported_files["SKILL.md"].decode())
        _, marker, instructions = body.partition("<!-- case-agent -->\n")
        if not marker or not instructions.strip():
            raise SyncConflict(f"Missing Case Agent instructions for {skill_name}")
        version = str(meta["metadata"]["version"])
        exported_header = yaml.safe_dump(
            {"name": target_name, "description": meta["description"], "version": version},
            sort_keys=False,
            allow_unicode=True,
            width=10000,
        )
        exported_files["SKILL.md"] = f"---\n{exported_header}---\n{instructions}".encode()
    elif target_name != skill_name:
        skill_md = exported_files["SKILL.md"].decode()
        skill_md = re.sub(
            rf"(?m)^name:\s*{re.escape(skill_name)}\s*$",
            f"name: {target_name}",
            skill_md,
            count=1,
        )
        exported_files["SKILL.md"] = skill_md.encode()
        if "agents/openai.yaml" in exported_files:
            openai_yaml = exported_files["agents/openai.yaml"].decode()
            openai_yaml = openai_yaml.replace(f"${skill_name}", f"${target_name}")
            exported_files["agents/openai.yaml"] = openai_yaml.encode()
    return exported_files


def run_git(repo: Path, *args: str) -> str:
    return subprocess.check_output(["git", *args], cwd=repo, text=True).strip()


def sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def plan_project_updates(repo: Path, *, prune_retired: bool = False) -> dict[Path, bytes | None]:
    consumer = CONSUMER_PROJECTS[repo.name]
    if (
        repo.is_symlink()
        or not (repo / ".git").exists()
        or Path(run_git(repo, "rev-parse", "--show-toplevel")) != repo
    ):
        raise SyncConflict(f"Expected a standalone checkout at {repo}")
    destination = repo / consumer.skills_dir
    if destination.resolve() != destination or not destination.is_dir():
        raise SyncConflict(f"Expected local skill directory {destination}")
    manifest_path = repo / SNAPSHOT_MANIFEST_NAME
    if manifest_path.is_symlink():
        raise SyncConflict(f"Unexpected link {manifest_path}")
    previous_hashes: dict[str, str] = (
        json.loads(manifest_path.read_bytes())["files"] if manifest_path.exists() else {}
    )
    desired: dict[Path, bytes] = {}
    for skill_name in consumer.skill_names:
        target_name = consumer.target_name(skill_name)
        for relative, content in export_skill_snapshot(
            skill_name, exported_name=target_name
        ).items():
            target = destination / target_name / relative
            if target.resolve() != target:
                raise SyncConflict(f"Unexpected link at {target}")
            desired[target] = content
    current_hashes = {
        str(file_path.relative_to(repo)): sha256_hex(content)
        for file_path, content in desired.items()
    }
    obsolete = sorted(previous_hashes.keys() - current_hashes.keys())
    if obsolete and not prune_retired:
        raise SyncConflict(f"Review retired paths in {repo.name} before removing them: {obsolete}")
    manifest_payload = {"source": "gilzero/weiming-stack", "files": current_hashes}
    existing_manifest = manifest_path.read_bytes() if manifest_path.exists() else None
    manifest_indent: int | str = (
        "\t" if existing_manifest and existing_manifest.startswith(b"{\n\t") else 2
    )
    desired[manifest_path] = (
        json.dumps(manifest_payload, indent=manifest_indent, sort_keys=True) + "\n"
    ).encode()
    if "weiming-wechat-minigame" in consumer.skill_names:
        registry_path = repo / "skills-lock.json"
        if registry_path.is_symlink():
            raise SyncConflict(f"Unexpected link {registry_path}")
        if registry_path.exists():
            config = json.loads(registry_path.read_bytes())
            changed_registry = False
            for lock_key in LEGACY_WECHAT_GAME_LOCK_KEYS:
                game_entry = config["skills"].get(lock_key)
                if game_entry:
                    if game_entry["source"] != "gilzero/weixin-game-skill":
                        raise SyncConflict(
                            f"Review the competing {lock_key} source in {registry_path}"
                        )
                    del config["skills"][lock_key]
                    changed_registry = True
            if changed_registry:
                desired[registry_path] = (
                    json.dumps(config, indent=2, ensure_ascii=False) + "\n"
                ).encode()
    updates: dict[Path, bytes | None] = {}
    for retired_rel in obsolete:
        retired_path = repo / retired_rel
        if retired_path.is_symlink() or retired_path.resolve() != retired_path:
            raise SyncConflict(f"Unexpected link at retired path {retired_path}")
        if retired_path.exists():
            if sha256_hex(retired_path.read_bytes()) != previous_hashes[retired_rel]:
                raise SyncConflict(
                    f"Local edits in retired file {retired_path}. Reconcile before pruning."
                )
            updates[retired_path] = None
    for file_path, content in desired.items():
        relative_path = str(file_path.relative_to(repo))
        existing_bytes = file_path.read_bytes() if file_path.exists() else None
        if existing_bytes == content:
            continue
        if file_path == manifest_path and existing_bytes is not None:
            try:
                if json.loads(existing_bytes) == manifest_payload:
                    continue
            except json.JSONDecodeError:
                pass
        if (
            relative_path in previous_hashes
            and existing_bytes is not None
            and sha256_hex(existing_bytes) != previous_hashes[relative_path]
        ):
            raise SyncConflict(f"Local edits in {file_path}. Reconcile them in the stack first.")
        if (
            file_path != manifest_path
            and relative_path not in previous_hashes
            and existing_bytes is not None
            and run_git(repo, "status", "--porcelain", "--", relative_path)
        ):
            raise SyncConflict(f"Uncommitted file {file_path}. Review before replacing.")
        updates[file_path] = content
    return updates


def apply_project_updates(repo: Path, updates: dict[Path, bytes | None]) -> None:
    consumer = CONSUMER_PROJECTS[repo.name]
    skills_root = repo / consumer.skills_dir
    for target, content in updates.items():
        if content is None:
            if target.exists():
                target.unlink()
            parent = target.parent
            while parent != skills_root and parent != repo and parent.exists():
                if any(parent.iterdir()):
                    break
                parent.rmdir()
                parent = parent.parent
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        source = None
        if target.parent != repo:
            rel_parts = target.relative_to(skills_root).parts
            source = ROOT / "skills" / consumer.source_name(rel_parts[0]) / Path(*rel_parts[1:])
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
    parser.add_argument(
        "--prune-retired",
        action="store_true",
        help="Remove unmodified files whose skill paths were retired or renamed",
    )
    parser.add_argument("--root", type=Path, default=ROOT.parent)
    parser.add_argument("--project", choices=sorted(CONSUMER_PROJECTS))
    args = parser.parse_args()
    parent_dir = args.root.resolve()
    planned_by_repo: dict[Path, dict[Path, bytes | None]] = {}
    selected_names = [args.project] if args.project else list(CONSUMER_PROJECTS)
    for project_name in selected_names:
        repo = parent_dir / project_name
        if not repo.exists() and not args.project:
            continue
        if args.managed and not (repo / SNAPSHOT_MANIFEST_NAME).exists():
            continue
        planned_by_repo[repo] = plan_project_updates(repo, prune_retired=args.prune_retired)
    if not planned_by_repo:
        print("No sibling projects found")
    for repo, updates in planned_by_repo.items():
        if args.sync and updates:
            apply_project_updates(repo, updates)
            if plan_project_updates(repo):
                raise SyncConflict(f"Verification failed for {repo.name}")
        print(
            repo.name,
            "current"
            if not updates
            else f"{len(updates)} files " + ("updated" if args.sync else "differ"),
        )
        if (
            any(path.name != SNAPSHOT_MANIFEST_NAME for path in updates)
            and args.sync
            and repo.name == "case-agent"
        ):
            print(
                "After a runtime change, regenerate and review the app catalog with bun run skills:sync."
            )
    if any(planned_by_repo.values()) and not args.sync:
        raise SystemExit("Review the differences, then run ./projects --sync.")


if __name__ == "__main__":
    try:
        main()
    except SyncConflict as exc:
        raise SystemExit(str(exc)) from exc
