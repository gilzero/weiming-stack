import json
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from scripts.bundle import ROOT, files
from scripts.projects import CONSUMERS, SyncConflict, apply, plan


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

    def test_upgrade_validates_before_switching(self) -> None:
        source = self.folder / "origin"
        client = self.folder / "checkout"
        source.mkdir()
        git(source, "init", "-qb", "main")
        for file in files(ROOT):
            output = source / file.relative_to(ROOT)
            output.parent.mkdir(exist_ok=True, parents=True)
            shutil.copy(file, output)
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
        for source in files(ROOT):
            path = destination / source.relative_to(ROOT)
            path.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(source, path)
        subprocess.run([destination / "doctor", "--bundle"], check=True, env=self.env)
        path = destination / "skills/apple-release/references/runbook.md"
        path.write_text("tampered")
        result = subprocess.run(
            [destination / "doctor", "--bundle"], env=self.env, check=False, capture_output=True
        )
        self.assertNotEqual(result.returncode, 0)
        self.assertIn(b"runbook.md", result.stderr)

    def test_projects_preserve_local_changes(self) -> None:
        for name, (subdir, names) in CONSUMERS.items():
            repo = self.folder / name
            (repo / subdir).mkdir(parents=True)
            git(repo, "init", "-qb", "main")
            if "weixin-game" in names:
                registry = {
                    "skills": {
                        "weixin-game": {"source": "gilzero/weixin-game-skill"},
                        "other": {"source": "someone/else"},
                    }
                }
                (repo / "skills-lock.json").write_text(json.dumps(registry))
                git(repo, "add", "skills-lock.json")
                git(repo, "commit", "-qm", "seed")
            apply(repo, plan(repo))
            self.assertEqual(plan(repo), {})
            if "weixin-game" in names:
                self.assertEqual(
                    list(json.loads((repo / "skills-lock.json").read_text())["skills"]), ["other"]
                )
            file = repo / subdir / names[0] / "SKILL.md"
            if name == "case-agent":
                self.assertIn("\nversion: ", file.read_text())
                self.assertNotIn("<!-- case-agent -->", file.read_text())
            file.write_text("user changes")
            with self.assertRaises(SyncConflict):
                plan(repo)
            self.assertEqual(file.read_text(), "user changes")

    def test_doctor_checks_only_registered_siblings(self) -> None:
        stack = self.folder / "stack"
        stack.mkdir()
        for file in files(ROOT):
            out = stack / file.relative_to(ROOT)
            out.parent.mkdir(exist_ok=True, parents=True)
            shutil.copy(file, out)
        checker = stack / "projects"
        checker.write_text('#!/bin/sh\ntest "$1" = --managed || exit 2\nexit 9\n')
        checker.chmod(0o755)
        subprocess.run([stack / "setup"], env=self.env, check=True, capture_output=True)
        subprocess.run([stack / "doctor"], env=self.env, check=True, capture_output=True)
        project = self.folder / "case-agent"
        project.mkdir()
        (project / ".weiming-stack.json").write_text("{}")
        probe = subprocess.run([stack / "doctor"], env=self.env, check=False, capture_output=True)
        self.assertEqual(probe.returncode, 9)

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
