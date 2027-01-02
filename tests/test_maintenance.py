import hashlib
import json
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import yaml
from scripts.bundle import ROOT, iter_bundle_files
from scripts.projects import (
    CONSUMER_PROJECTS,
    SNAPSHOT_MANIFEST_NAME,
    SyncConflict,
    apply_project_updates,
    export_skill_snapshot,
    plan_project_updates,
)


def git(folder: Path, *args: str) -> str:
    return subprocess.check_output(
        [
            "git",
            "-c",
            "user.name=Stack Test",
            "-c",
            "user.email=test@example.invalid",
            "-c",
            "commit.gpgsign=false",
            "-c",
            "core.hooksPath=/dev/null",
            *args,
        ],
        cwd=folder,
        text=True,
    ).strip()


class MaintenanceTests(unittest.TestCase):
    def setUp(self) -> None:
        self.folder = Path(
            self.enterContext(tempfile.TemporaryDirectory(prefix="stack qc "))
        ).resolve()
        self.env = {"HOME": str(self.folder), "PATH": os.environ["PATH"]}

    def copy_bundle_tree(self, destination: Path) -> None:
        destination.mkdir(parents=True, exist_ok=True)
        for source_file in iter_bundle_files(ROOT):
            target_file = destination / source_file.relative_to(ROOT)
            target_file.parent.mkdir(exist_ok=True, parents=True)
            shutil.copy(source_file, target_file)

    def test_upgrade_validates_before_switching(self) -> None:
        source = self.folder / "origin"
        client = self.folder / "checkout"
        self.copy_bundle_tree(source)
        git(source, "init", "-qb", "main")
        git(source, "add", ".")
        git(source, "commit", "-qm", "base")
        git(self.folder, "clone", "-q", str(source), str(client))
        first = git(client, "rev-parse", "HEAD")
        new = source / "skills/new-skill"
        new.mkdir()
        (new / "SKILL.md").write_text("---\nname: new-skill\ndescription: Example\n---\n")
        git(source, "add", ".")
        git(source, "commit", "-qm", "missing integrity record")

        def upgrade(success: bool) -> None:
            result = subprocess.run(
                [client / "upgrade", "--host", "codex"],
                cwd=self.folder,
                env=self.env,
                text=True,
                capture_output=True,
                check=False,
            )
            self.assertEqual(result.returncode == 0, success, result.stdout + result.stderr)

        upgrade(False)
        self.assertEqual(git(client, "rev-parse", "HEAD"), first)
        record = subprocess.check_output(
            ["shasum", "-a", "256", "skills/new-skill/SKILL.md"], cwd=source, text=True
        )
        with (source / "SHA256SUMS").open("a") as handle:
            handle.write(record)
        git(source, "commit", "-qam", "valid")
        upgrade(True)
        self.assertEqual(git(client, "rev-parse", "HEAD"), git(source, "rev-parse", "HEAD"))
        self.assertEqual(
            (self.folder / ".agents/skills/new-skill").resolve(), client / "skills/new-skill"
        )
        self.assertFalse((self.folder / ".claude").exists())
        (client / "my-notes").write_text("local")
        upgrade(False)
        self.assertEqual((client / "my-notes").read_text(), "local")

    def test_doctor_detects_missing_or_altered_files(self) -> None:
        destination = self.folder / "runtime"
        self.copy_bundle_tree(destination)
        subprocess.run([destination / "doctor", "--bundle"], check=True, env=self.env)
        bad_flag = subprocess.run(
            [destination / "doctor", "--host", "--bundle"],
            env=self.env,
            check=False,
            capture_output=True,
        )
        self.assertEqual(bad_flag.returncode, 2)
        path = destination / "skills/weiming-apple-release/references/runbook.md"
        path.write_text("tampered")
        result = subprocess.run(
            [destination / "doctor", "--bundle"], env=self.env, check=False, capture_output=True
        )
        self.assertNotEqual(result.returncode, 0)
        self.assertIn(b"runbook.md", result.stderr)

    def test_projects_preserve_local_changes(self) -> None:
        for name, consumer in CONSUMER_PROJECTS.items():
            repo = self.folder / name
            (repo / consumer.skills_dir).mkdir(parents=True)
            git(repo, "init", "-qb", "main")
            if "weiming-wechat-minigame" in consumer.skill_names:
                registry = {
                    "skills": {
                        "weixin-game": {"source": "gilzero/weixin-game-skill"},
                        "other": {"source": "someone/else"},
                    }
                }
                (repo / "skills-lock.json").write_text(json.dumps(registry))
                git(repo, "add", "skills-lock.json")
                git(repo, "commit", "-qm", "seed")
            apply_project_updates(repo, plan_project_updates(repo))
            self.assertEqual(plan_project_updates(repo), {})
            if "weiming-wechat-minigame" in consumer.skill_names:
                self.assertEqual(
                    list(json.loads((repo / "skills-lock.json").read_text())["skills"]), ["other"]
                )
            first_target = consumer.target_name(consumer.skill_names[0])
            file = repo / consumer.skills_dir / first_target / "SKILL.md"
            if name == "case-agent":
                self.assertIn("\nversion: ", file.read_text())
                self.assertNotIn("<!-- case-agent -->", file.read_text())
            file.write_text("user changes")
            with self.assertRaises(SyncConflict):
                plan_project_updates(repo)
            self.assertEqual(file.read_text(), "user changes")

    def test_projects_handle_tab_locks_missing_registry_and_yaml_colons(self) -> None:
        shutil.copytree(
            ROOT / "skills/weiming-research-brief",
            self.folder / "custom/skills/weiming-research-brief",
        )
        (self.folder / "custom/skills/weiming-research-brief/SKILL.md").write_text(
            "---\nname: weiming-research-brief\n"
            'description: "Research: compare sources #1 and #2"\n'
            'metadata:\n  version: "2026-11-01.1"\n---\nIntro\n<!-- case-agent -->\nHost instructions\n'
        )
        with patch("scripts.projects.ROOT", self.folder / "custom"):
            exported = export_skill_snapshot(
                "weiming-research-brief", exported_name="research-brief"
            )["SKILL.md"].decode()
        _, header, body = exported.split("---\n", 2)
        parsed = yaml.safe_load(header)
        self.assertEqual(parsed["name"], "research-brief")
        self.assertEqual(parsed["description"], "Research: compare sources #1 and #2")
        self.assertEqual(parsed["version"], "2026-11-01.1")
        self.assertEqual(body, "Host instructions\n")

        case_dir = self.folder / "case-agent"
        (case_dir / CONSUMER_PROJECTS["case-agent"].skills_dir).mkdir(parents=True)
        git(case_dir, "init", "-qb", "main")
        apply_project_updates(case_dir, plan_project_updates(case_dir))
        lock_file = case_dir / SNAPSHOT_MANIFEST_NAME
        tab_formatted = (
            json.dumps(json.loads(lock_file.read_text()), indent="\t", sort_keys=True) + "\n"
        )
        lock_file.write_text(tab_formatted)
        self.assertEqual(plan_project_updates(case_dir), {})

        game_dir = self.folder / "xiangqi-weiming"
        (game_dir / CONSUMER_PROJECTS["xiangqi-weiming"].skills_dir).mkdir(parents=True)
        git(game_dir, "init", "-qb", "main")
        apply_project_updates(game_dir, plan_project_updates(game_dir))
        self.assertEqual(plan_project_updates(game_dir), {})

        # Retired paths fail closed by default, prune cleanly when unmodified, and block if edited.
        legacy = game_dir / ".agents/skills/weixin-game/SKILL.md"
        legacy.parent.mkdir(parents=True)
        legacy.write_text("legacy")
        git(game_dir, "add", ".")
        git(game_dir, "commit", "-qm", "seed retired")
        manifest = json.loads((game_dir / SNAPSHOT_MANIFEST_NAME).read_text())
        manifest["files"][".agents/skills/weixin-game/SKILL.md"] = hashlib.sha256(
            b"legacy"
        ).hexdigest()
        (game_dir / SNAPSHOT_MANIFEST_NAME).write_text(json.dumps(manifest, indent=2) + "\n")
        with self.assertRaises(SyncConflict):
            plan_project_updates(game_dir)
        legacy.write_text("locally edited legacy")
        with self.assertRaises(SyncConflict):
            plan_project_updates(game_dir, prune_retired=True)
        legacy.write_text("legacy")
        apply_project_updates(game_dir, plan_project_updates(game_dir, prune_retired=True))
        self.assertFalse(legacy.exists())
        self.assertFalse(legacy.parent.exists())
        self.assertEqual(plan_project_updates(game_dir), {})

    def test_doctor_checks_only_registered_siblings(self) -> None:
        stack = self.folder / "stack"
        self.copy_bundle_tree(stack)
        checker = stack / "projects"
        checker.write_text(
            '#!/bin/sh\necho "projects-ran:$1"\ntest "$1" = --managed || exit 2\nexit 9\n'
        )
        checker.chmod(0o755)
        subprocess.run([stack / "setup"], env=self.env, check=True, capture_output=True)
        subprocess.run([stack / "doctor"], env=self.env, check=True, capture_output=True)
        project = self.folder / "case-agent"
        project.mkdir()
        (project / ".weiming-stack.json").write_text("{}")
        probe = subprocess.run([stack / "doctor"], env=self.env, check=False, capture_output=True)
        self.assertEqual(probe.returncode, 9)

        # Unlinking one host still runs sibling project diagnostics; --project skips global siblings.
        subprocess.run(
            [stack / "setup", "--host", "codex", "--uninstall"],
            env=self.env,
            check=True,
            capture_output=True,
        )
        partial = subprocess.run(
            [stack / "doctor"], env=self.env, check=False, capture_output=True, text=True
        )
        self.assertNotEqual(partial.returncode, 0)
        self.assertIn("projects-ran:--managed", partial.stdout)

        scoped = self.folder / "scoped-app"
        scoped.mkdir()
        subprocess.run(
            [stack / "setup", "--project", str(scoped)],
            env=self.env,
            check=True,
            capture_output=True,
        )
        scoped_check = subprocess.run(
            [stack / "doctor", "--project", str(scoped)],
            env=self.env,
            check=False,
            capture_output=True,
            text=True,
        )
        self.assertEqual(scoped_check.returncode, 0, scoped_check.stdout + scoped_check.stderr)
        self.assertNotIn("projects-ran", scoped_check.stdout)

    def test_prompt_suites(self) -> None:
        suites = list((ROOT / "evals").glob("*/evals.json"))
        self.assertGreaterEqual(len(suites), 8)
        for file in suites:
            suite = json.loads(file.read_text())
            self.assertEqual(suite["skill_name"], file.parent.name)
            self.assertTrue((ROOT / "skills" / file.parent.name / "SKILL.md").is_file())
            self.assertEqual(len(suite["evals"]), len({case["id"] for case in suite["evals"]}))
            for case in suite["evals"]:
                self.assertTrue(case["prompt"].strip())
                self.assertTrue(case.get("assertions") or case.get("expectations"))
                for fixture in case["files"]:
                    self.assertTrue((ROOT / fixture).exists(), fixture)
