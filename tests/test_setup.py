import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from scripts.bundle import ROOT, build_release_archive


class SetupTests(unittest.TestCase):
    def setUp(self) -> None:
        self.home = Path(
            self.enterContext(tempfile.TemporaryDirectory(prefix="stack test "))
        ).resolve()
        self.environment = {
            "HOME": str(self.home),
            "PATH": os.environ["PATH"],
        }
        self.codex = self.home / ".agents/skills"
        self.claude = self.home / ".claude/skills"
        self.names = {p.name for p in (ROOT / "skills").iterdir() if p.is_dir()}

    def setup_stack(self, *args: str, root: Path = ROOT, success: bool = True) -> str:
        result = subprocess.run(
            [root / "setup", *args],
            check=False,
            cwd=self.home,
            env=self.environment,
            text=True,
            capture_output=True,
        )
        self.assertEqual(result.returncode == 0, success, result.stdout + result.stderr)
        return result.stdout

    def test_isolated_round_trip(self) -> None:
        self.assertEqual(set(self.setup_stack("--list").splitlines()), self.names)
        self.assertIn("missing", self.setup_stack("--status"))
        self.setup_stack("--dry-run")
        self.assertEqual(list(self.home.iterdir()), [])
        self.setup_stack()
        self.setup_stack()
        for folder in (self.codex, self.claude):
            self.assertEqual({p.name for p in folder.iterdir()}, self.names)
            for name in self.names:
                self.assertTrue((folder / name).is_symlink())
                self.assertEqual((folder / name).resolve(), ROOT / "skills" / name)
        self.setup_stack("--host", "claude", "--uninstall")
        self.assertEqual(list(self.claude.iterdir()), [])
        self.assertTrue((self.codex / "weiming-stack/SKILL.md").is_file())
        self.setup_stack("--uninstall")
        self.assertEqual(list(self.codex.iterdir()), [])

    def test_preserves_independent_skills_and_restores_backups(self) -> None:
        existing = self.codex / "weiming-apple-ar"
        existing.mkdir(parents=True)
        original = "---\nname: weiming-apple-ar\n---\nMy local edits\n"
        (existing / "SKILL.md").write_text(original)
        external = self.home / "my original"
        external.mkdir()
        (external / "SKILL.md").write_text("---\nname: weiming-apple-mr\n---\n")
        linked = self.codex / "weiming-apple-mr"
        linked.symlink_to("../../my original")
        other = self.codex / "unrelated"
        other.write_text("keep")
        self.setup_stack()
        self.assertFalse(existing.is_symlink())
        self.assertEqual(linked.resolve(), external)
        self.setup_stack("--adopt", "--dry-run")
        self.assertEqual((existing / "SKILL.md").read_text(), original)
        self.setup_stack("--adopt")
        self.setup_stack("--adopt")
        for path in (existing, linked):
            self.assertEqual(path.resolve(), ROOT / "skills" / path.name)
        self.setup_stack("--uninstall")
        self.assertEqual((existing / "SKILL.md").read_text(), original)
        self.assertEqual(os.readlink(linked), "../../my original")
        self.assertEqual(linked.resolve(), external)
        self.assertEqual(other.read_text(), "keep")

    def test_invalid_adoption_fails_before_writes(self) -> None:
        self.claude.mkdir(parents=True)
        broken = self.claude / "weiming-wechat-minigame"
        broken.symlink_to("./absent")
        self.setup_stack("--adopt", success=False)
        self.assertFalse(self.codex.exists())
        self.assertEqual(os.readlink(broken), "./absent")
        self.setup_stack("--host", "unknown", success=False)
        self.setup_stack("--project", success=False)
        self.setup_stack("--uninstall", "--adopt", success=False)

    def test_project_and_custom_host(self) -> None:
        project = self.home / "new project"
        project.mkdir()
        self.environment["CLAUDE_CONFIG_DIR"] = str(self.home / "custom")
        self.setup_stack("--project", str(project), "--host", "claude")
        self.assertTrue((project / ".claude/skills/weiming-apple-ar/SKILL.md").is_file())
        self.assertFalse((project / ".agents").exists())
        self.assertFalse((self.home / "custom").exists())
        self.setup_stack("--host", "claude")
        self.assertTrue((self.home / "custom/skills/weiming-apple-ar/SKILL.md").is_file())
        self.assertFalse(self.codex.exists())
        (project / ".agents").symlink_to(self.home / "custom")
        self.setup_stack("--project", str(project), success=False)

    def test_archive_runs_independently(self) -> None:
        archive = build_release_archive(ROOT, self.home)
        destination = self.home / "extracted stack"
        subprocess.run(["unzip", "-q", archive, "-d", destination], check=True)
        root = destination / "weiming-stack"
        self.setup_stack(root=root)
        for skill in self.names:
            entry = self.codex / skill / "SKILL.md"
            self.assertEqual(entry.resolve(), root / "skills" / skill / "SKILL.md")
            self.assertEqual(
                entry.read_bytes(), (ROOT / "skills" / skill / "SKILL.md").read_bytes()
            )
        script = self.codex / "weiming-apple-hig-native/scripts/contrast.py"
        result = subprocess.check_output(
            [sys.executable, script, "#000", "#fff"],
            text=True,
            env=self.environment,
        )
        self.assertIn("21.00", result)
        self.assertTrue(
            os.access(self.codex / "weiming-wechat-minigame/scripts/wx-doc.sh", os.X_OK)
        )
        self.assertTrue((self.claude / "weiming-wechat-minigame/assets/starter/game.js").is_file())
        self.setup_stack("--uninstall")
        self.assertTrue((self.claude / "weiming-apple-ar").is_symlink())
        self.setup_stack("--uninstall", root=root)
        self.assertEqual(list(self.claude.iterdir()), [])

    def test_prunes_dangling_retired_links_from_same_stack(self) -> None:
        self.setup_stack()
        retired = self.codex / "legacy-renamed-skill"
        retired.symlink_to(ROOT / "skills/legacy-renamed-skill")
        unrelated = self.codex / "external-broken"
        unrelated.symlink_to(self.home / "somewhere-else")
        status = self.setup_stack("--status")
        self.assertIn("retired", status)
        self.assertIn("legacy-renamed-skill", status)
        self.setup_stack()
        self.assertFalse(retired.exists() or retired.is_symlink())
        self.assertTrue(unrelated.is_symlink())
